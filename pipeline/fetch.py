#!/usr/bin/env python3
"""Extract official visa page data. Python 3.10+, no dependencies.

    python pipeline/fetch.py          subclass 485 (four pages)
    python pipeline/fetch.py 500      subclass 500, student (one page)
    python pipeline/fetch.py 189      subclass 189, skilled independent (points-tested)

Saves to the bronze layer, only when every page succeeds:

    bronze/homeaffairs/<visa>/<date>/results.json
    bronze/homeaffairs/<visa>/<date>/<page>/page.html
    bronze/homeaffairs/<visa>/<date>/<page>/meta.json

A second run on the same day gets its own <date>T<time> folder.
Stops at the first 403 (the site refusing the request).
"""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin
from urllib.error import HTTPError

LISTING = 'https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/'
VISAS = {
    '485': {'base': LISTING + 'temporary-graduate-485',
            'pages': ['', 'post-vocational-education-work', 'post-higher-education-work', 'second-post-higher-education-work']},
    '500': {'base': LISTING + 'student-500', 'pages': ['']},
    '189': {'base': LISTING + 'skilled-independent-189', 'pages': ['', 'points-tested', 'points-table']},
}
BRONZE_ROOT = Path(__file__).resolve().parent.parent / 'bronze' / 'homeaffairs'

class SchemaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.schemas = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'input' and 'PageSchemaHiddenField' in attrs.get('id', ''):
            self.schemas.append(json.loads(attrs['value']))

class TextParser(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.parts, self.links, self.url = [], [], url
        self.ignored = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'): self.ignored += 1
        if tag in ('p', 'li', 'br', 'div', 'tr', 'h2', 'h3'): self.parts.append('\n')
        if tag == 'a' and dict(attrs).get('href'):
            self.links.append(urljoin(self.url, dict(attrs)['href']))
    def handle_endtag(self, tag):
        if tag in ('script', 'style'): self.ignored = max(0, self.ignored-1)
        if tag in ('p', 'li', 'div', 'tr'): self.parts.append('\n')
    def handle_data(self, data):
        if not self.ignored: self.parts.append(data)

def normalize(value, url):
    if isinstance(value, dict): return {k: normalize(v, url) for k, v in value.items()}
    if isinstance(value, list): return [normalize(v, url) for v in value]
    if isinstance(value, str) and '<' in value and '>' in value:
        p = TextParser(url); p.feed(value)
        return {'text': '\n'.join(' '.join(s.split()) for s in ''.join(p.parts).splitlines() if s.strip()),
                'links': list(dict.fromkeys(p.links)), 'html': value}
    return value

def save_bronze(bronze_dir, result, raw_pages):
    """Write one complete run into a new dated folder and return that folder."""
    stamp = result['retrieved_at_utc']
    folder = bronze_dir / stamp[:10]
    if folder.exists():  # already fetched today: keep both versions
        folder = bronze_dir / stamp[:19].replace(':', '')
    folder.mkdir(parents=True)
    for page_name, body, meta in raw_pages:
        page_dir = folder / page_name
        page_dir.mkdir()
        (page_dir / 'page.html').write_bytes(body)
        (page_dir / 'meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    # Written last, so a folder with results.json is a finished run.
    (folder / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return folder

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('visa', nargs='?', default='485', choices=VISAS)
    parser.add_argument('--bronze', type=Path, help='bronze folder for this visa')
    args = parser.parse_args(argv)
    base, pages = VISAS[args.visa]['base'], VISAS[args.visa]['pages']
    bronze = args.bronze or BRONZE_ROOT / args.visa
    raw_pages = []  # kept in memory until every page has succeeded
    result = {'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
              'visa': args.visa,
              'scope': 'The listed visa pages only; linked supporting pages are not fetched. Raw source schemas retained. Not an eligibility assessment.',
              'pages': [], 'errors': []}
    for slug in pages:
        url = base + ('/' + slug if slug else '')
        try:
            request = Request(url, headers={'User-Agent': 'Visa485Research/1.0', 'Accept': 'text/html'})
            with urlopen(request, timeout=45) as response:
                body = response.read()
                final_url = response.url
                status_code = response.status
                html = body.decode(response.headers.get_content_charset() or 'utf-8')
            p = SchemaParser(); p.feed(html)
            if len(p.schemas) != 1: raise ValueError('Expected exactly one embedded schema; site structure may have changed')
            schema = p.schemas[0]
            if args.visa == '485':
                eligibility = schema.get('applicant', {}).get('eligibility') if slug else schema.get('eligibility')
                if not eligibility: raise ValueError('Missing eligibility data; refusing to report success')
                if slug and not eligibility.get('criteria'): raise ValueError('Empty eligibility criteria')
            else:
                # The layout of this page is not known yet: keep what is there, so it can be looked at.
                eligibility = schema.get('applicant', {}).get('eligibility') or schema.get('eligibility') or {}
                if not eligibility: print('WARNING: no eligibility block found on', url, flush=True)
            result['pages'].append({'url': url, 'final_url': final_url,
                'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
                'html_sha256': hashlib.sha256(body).hexdigest(),
                'title': schema.get('title'), 'eligibility': normalize(eligibility, url),
                'source_schema': schema})
            raw_pages.append((slug or 'overview', body, {
                'url': url, 'final_url': final_url,
                'fetched_at': result['pages'][-1]['retrieved_at_utc'],
                'status_code': status_code,
                'sha256': result['pages'][-1]['html_sha256'],
                'bytes': len(body)}))
            print('OK:', schema.get('title'), flush=True)
        except Exception as exc:
            result['errors'].append({'url': url, 'error': str(exc)})
            print('FAILED:', url, str(exc), flush=True)
            if isinstance(exc, HTTPError) and exc.code == 403:
                print('The site refused the request (403). Stopping.', flush=True)
                break
        time.sleep(1)
    result['complete'] = len(result['pages']) == len(pages) and not result['errors']
    if not result['complete']:
        print('Nothing saved: the run was incomplete.')
        return 1
    print('Saved', save_bronze(bronze, result, raw_pages))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
