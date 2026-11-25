"""Fetch one official page into the bronze layer.

Bronze = the raw page exactly as downloaded, plus a small meta.json
(URL, fetch time, HTTP status, SHA-256 hash). If the content has not
changed since the last fetch, nothing new is written.
"""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

URL = "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/temporary-graduate-485"
SOURCE_KEY = "homeaffairs/485"  # becomes the folder: bronze/homeaffairs/485/<date>/

# Identify yourself. Add a contact (email or repo URL) before running weekly.
USER_AGENT = "VisaGuideBot/0.1 (learning project; general information only)"

BRONZE_ROOT = Path(__file__).resolve().parent.parent / "bronze"


def sha256_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def latest_hash(source_dir: Path) -> str | None:
    """Hash from the most recent saved fetch of this source, or None."""
    if not source_dir.exists():
        return None
    metas = sorted(source_dir.glob("*/meta.json"))
    if not metas:
        return None
    return json.loads(metas[-1].read_text(encoding="utf-8"))["sha256"]


def fetch(url: str, source_key: str) -> str:
    """Fetch url into bronze. Returns 'saved' or 'unchanged'. Raises on HTTP errors."""
    response = httpx.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=30,
        follow_redirects=True,
    )
    response.raise_for_status()  # 4xx/5xx -> exception, so nothing gets written

    content = response.content  # raw bytes, saved exactly as received
    new_hash = sha256_of(content)

    source_dir = BRONZE_ROOT / source_key
    if new_hash == latest_hash(source_dir):
        return "unchanged"

    now = datetime.now(timezone.utc)
    folder = source_dir / now.strftime("%Y-%m-%d")
    if folder.exists():  # page changed twice in one day: keep both versions
        folder = source_dir / now.strftime("%Y-%m-%dT%H%M%S")
    folder.mkdir(parents=True)

    (folder / "page.html").write_bytes(content)
    meta = {
        "url": str(response.url),  # final URL after any redirects
        "fetched_at": now.isoformat(),
        "status_code": response.status_code,
        "sha256": new_hash,
        "bytes": len(content),
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return "saved"


def main() -> int:
    try:
        result = fetch(URL, SOURCE_KEY)
    except httpx.HTTPError as exc:
        print(f"FETCH FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"{result}: {URL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
