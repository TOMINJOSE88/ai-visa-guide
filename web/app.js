"use strict";

const form = document.getElementById("form");
const SKILLS = ["overall", "listening", "reading", "writing", "speaking"];
const STREAMS = {
  "post-higher-education-work": "Post-Higher Education Work",
  "post-vocational-education-work": "Post-Vocational Education Work",
  "second-post-higher-education-work": "Second Post-Higher Education Work",
};
const CHECK_NAMES = {
  age: "age",
  months_since_course_completion: "course timing",
  study_calendar_months: "study months",
  study_academic_years: "study years",
  english_language_test: "English",
  skills_assessment_validity_years: "skills assessment",
  years_lived_in_designated_regional_area: "regional years",
};

let rules = [];

// ---------- small helpers ----------

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

const ruleByCheck = (check) => rules.find((r) => r.check === check);
const ruleById = (id) => rules.find((r) => r.rule_id === id);

function parseDate(text) {
  if (!text) return null;
  const [y, m, d] = text.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function addMonths(date, months) {
  const total = date.getUTCFullYear() * 12 + date.getUTCMonth() + months;
  const year = Math.floor(total / 12);
  const month = total % 12;
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(date.getUTCDate(), lastDay)));
}

function monthsBetween(from, to) {
  let months = (to.getUTCFullYear() - from.getUTCFullYear()) * 12 + (to.getUTCMonth() - from.getUTCMonth());
  if (to.getUTCDate() < from.getUTCDate()) months -= 1;
  return months;
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// ---------- start-up: load the rules ----------

async function start() {
  try {
    const response = await fetch("/rules");
    if (!response.ok) throw new Error(response.status);
    rules = await response.json();
  } catch {
    showFormError("Could not load the rules. Check that the API is running, then reload this page.");
    document.getElementById("rules-note").textContent = "";
    return;
  }
  buildEnglishOptions();
  buildExceptions();
  const today = new Date().toISOString().slice(0, 10);
  form.elements.application_date.value = today;
  const newest = rules.map((r) => r.verified_on).filter(Boolean).sort().pop();
  document.getElementById("rules-note").textContent =
    `${rules.length} rules in use. The newest was approved on ${formatDate(newest)}.`;
  drawTimeline();
  loadExamples();
}

function formatDate(text) {
  return parseDate(text)?.toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }) ?? "";
}

function buildEnglishOptions() {
  const english = ruleByCheck("english_language_test");
  const select = form.elements.english_test;
  select.append(el("option", { value: "" }, "I haven't taken a test"));
  for (const name of Object.keys(english.value)) select.append(el("option", { value: name }, name));
  select.addEventListener("change", () => {
    const scores = english.value[select.value];
    document.getElementById("english-hint").textContent = scores
      ? "Minimum scores: " + SKILLS.map((s) => `${s} ${scores[s]}`).join(", ") + "."
      : "Pick a test to see its minimum scores.";
  });
}

function buildExceptions() {
  const labels = new Set();
  rules.forEach((r) => r.exceptions.forEach((e) => e.applies_if_any.forEach((l) => labels.add(l))));
  const box = document.getElementById("exceptions");
  for (const label of labels) {
    const text = label.charAt(0).toUpperCase() + label.slice(1);
    box.append(el("label", {}, el("input", { type: "checkbox", name: "exception", value: label }), text));
  }
}

// ---------- examples ----------

function fillForm(profile) {
  form.reset();
  form.querySelectorAll('input[name="exception"]').forEach((box) => { box.checked = false; });
  const plain = { ...profile };
  const scores = plain.english_scores ?? {};
  delete plain.english_scores;
  const claimed = plain.exceptions_claimed ?? [];
  delete plain.exceptions_claimed;
  for (const [name, value] of Object.entries(plain)) {
    const field = form.elements[name];
    if (!field) continue;
    if (field.type === "checkbox") field.checked = Boolean(value);
    else field.value = value ?? "";
  }
  for (const skill of SKILLS) form.elements[`score_${skill}`].value = scores[skill] ?? "";
  form.elements.english_test.dispatchEvent(new Event("change"));
  form.querySelectorAll('input[name="exception"]').forEach((box) => { box.checked = claimed.includes(box.value); });
  drawTimeline();
}

async function loadExamples() {
  let list;
  try {
    const response = await fetch("/examples");
    if (!response.ok) throw new Error(response.status);
    list = await response.json();
  } catch {
    document.querySelector(".examples").hidden = true;  // the form still works without them
    return;
  }
  const holder = document.getElementById("example-buttons");
  const note = document.getElementById("example-note");
  for (const example of list) {
    const button = el("button", { type: "button", "aria-pressed": "false" }, example.title);
    button.addEventListener("click", () => {
      holder.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
      fillForm(example.profile);
      note.textContent = example.story + " You can change any answer and check again.";
      form.requestSubmit();
    });
    holder.append(button);
  }
}

// ---------- the timeline ----------

function drawTimeline() {
  const applied = parseDate(form.elements.application_date.value);
  const empty = document.getElementById("timeline-empty");
  const timeline = document.getElementById("timeline");
  if (!applied || !rules.length) {
    empty.hidden = false;
    timeline.hidden = true;
    return;
  }
  empty.hidden = true;
  timeline.hidden = false;

  const timing = ruleByCheck("months_since_course_completion");
  const english = ruleByCheck("english_language_test");
  const skills = ruleByCheck("skills_assessment_validity_years");
  const englishSince = parseDate(english.conditions.test_taken_on_or_after);

  const lanes = [
    { name: "Course finished", date: parseDate(form.elements.course_completion_date.value),
      start: addMonths(applied, -timing.value), noun: "Finished", limit: `${timing.value}-month window` },
    { name: "English test", date: parseDate(form.elements.english_test_date.value),
      start: new Date(Math.max(addMonths(applied, -english.conditions.test_taken_within_months_before_applying), englishSince)),
      noun: "Tested", limit: `${english.conditions.test_taken_within_months_before_applying}-month window` },
    { name: "Skills assessment (post-vocational)", date: parseDate(form.elements.skills_assessment_date.value),
      start: addMonths(applied, -skills.value * 12), noun: "Assessed", limit: `${skills.value}-year window` },
  ];

  const rangeStart = addMonths(applied, -skills.value * 12 - 3);
  const rangeEnd = addMonths(applied, 3);
  const span = rangeEnd - rangeStart;
  const pct = (d) => Math.min(100, Math.max(0, ((d - rangeStart) / span) * 100));

  const chart = document.getElementById("chart");
  const status = document.getElementById("lane-status");
  chart.replaceChildren();
  status.replaceChildren();

  for (const lane of lanes) {
    const left = pct(lane.start);
    const width = pct(applied) - left;
    const cut = lane.name === "English test" && lane.start.getTime() === englishSince.getTime();
    const track = el("div", { class: "track" }, el("div", { class: "window" + (cut ? " cut" : ""), style: `left:${left}%;width:${width}%` }));
    let verdict = "Add the date to see where it falls.";
    let kind = "";
    if (lane.date) {
      const inside = lane.date >= lane.start && lane.date <= applied;
      kind = inside ? "in" : "out";
      track.append(el("div", { class: `marker ${kind}`, style: `left:${pct(lane.date)}%` }));
      const ago = monthsBetween(lane.date, applied);
      if (lane.date > applied) verdict = `${lane.noun} after the day you apply, which the rule doesn't allow.`;
      else if (inside) verdict = `${lane.noun} ${plural(ago, "month")} before you apply: inside the ${lane.limit}.`;
      else if (lane.name === "English test" && lane.date < englishSince) verdict = `Tested before ${formatDate(english.conditions.test_taken_on_or_after)}. The scores we check apply to later tests.`;
      else verdict = `${lane.noun} ${plural(ago, "month")} before you apply: outside the ${lane.limit}.`;
    }
    chart.append(el("div", { class: "lane" }, el("div", { class: "lane-name" }, lane.name), track));
    status.append(el("p", {}, el("strong", { class: kind ? `${kind}-text` : "" }, lane.name + ": "), verdict));
  }

  chart.append(el("div", { class: "apply-line", style: `left:${pct(applied)}%` }, el("span", {}, "Apply")));
  const ticks = el("div", { class: "ticks" });
  for (let year = rangeStart.getUTCFullYear() + 1; year <= rangeEnd.getUTCFullYear(); year++) {
    const at = pct(new Date(Date.UTC(year, 0, 1)));
    if (at > 4 && at < 96) ticks.append(el("span", { style: `left:${at}%` }, String(year)));
  }
  chart.append(ticks);
}

// ---------- sending the answers ----------

function numberOrNull(name) {
  const value = form.elements[name].value.trim();
  return value === "" ? null : Number(value);
}

function textOrNull(name) {
  return form.elements[name].value.trim() || null;
}

function buildProfile() {
  const scores = {};
  for (const skill of SKILLS) {
    const value = numberOrNull(`score_${skill}`);
    if (value !== null) scores[skill] = value;
  }
  return {
    age: numberOrNull("age"),
    passport_country: form.elements.passport_country.value.trim(),
    studied_in_australia: form.elements.studied_in_australia.checked,
    application_date: textOrNull("application_date"),
    course_completion_date: textOrNull("course_completion_date"),
    study_months: numberOrNull("study_months"),
    study_academic_years: numberOrNull("study_academic_years"),
    english_test: textOrNull("english_test"),
    english_test_date: textOrNull("english_test_date"),
    english_scores: scores,
    skills_assessment_date: textOrNull("skills_assessment_date"),
    skills_assessment_expiry: textOrNull("skills_assessment_expiry"),
    regional_years: numberOrNull("regional_years"),
    exceptions_claimed: [...form.querySelectorAll('input[name="exception"]:checked')].map((box) => box.value),
  };
}

function showFormError(message) {
  const box = document.getElementById("form-error");
  box.textContent = message;
  box.hidden = !message;
}

async function post(path, profile) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
  if (response.status === 422) {
    const detail = (await response.json()).detail ?? [];
    const fields = detail.map((d) => String(d.loc?.slice(-1)[0] ?? "").replaceAll("_", " ")).filter(Boolean);
    throw new Error("Check these answers: " + [...new Set(fields)].join(", ") + ".");
  }
  if (response.status === 429) {
    const wait = response.headers.get("Retry-After");
    throw new Error("You're checking too quickly." + (wait ? ` Try again in ${wait} seconds.` : " Please wait a moment."));
  }
    if (!response.ok) throw new Error("The checker returned an error. Try again in a moment.");
  return response.json();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showFormError("");
  const profile = buildProfile();
  const missing = [];
  if (profile.age === null) missing.push("age");
  if (!profile.passport_country) missing.push("passport country");
  if (profile.study_months === null) missing.push("months of study");
  if (missing.length) {
    showFormError("Please fill in: " + missing.join(", ") + ".");
    return;
  }
  const button = document.getElementById("submit");
  button.disabled = true;
  button.textContent = "Checking…";
  try {
    const [assessed, explained] = await Promise.all([post("/assess", profile), post("/explain", profile)]);
    showResults(assessed, explained);
  } catch (error) {
    showFormError(error.message === "Failed to fetch"
      ? "Could not reach the checker. Check that the API is running."
      : error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Check my eligibility";
  }
});

form.addEventListener("input", drawTimeline);

// ---------- showing the answer ----------

function withCitations(text, sources) {
  const nodes = [];
  // The model sometimes adds markdown bold or headings. Show plain text instead.
  const plain = text.replace(/\*\*/g, "").replace(/^#+\s*/gm, "");
  for (const part of plain.split(/(\[[^\[\]]+\])/)) {
    const id = part.slice(1, -1);
    if (part.startsWith("[") && sources[id]) {
      const name = CHECK_NAMES[ruleById(id)?.check] ?? "source";
      nodes.push(el("a", { class: "cite", href: sources[id], target: "_blank", rel: "noopener" }, `${name} rule`));
    } else {
      nodes.push(part);
    }
  }
  return nodes;
}

function showResults(assessed, explained) {
  const body = document.getElementById("results-body");
  body.replaceChildren();
  for (const answer of assessed) {
    const explanation = explained.find((e) => e.stream === answer.stream);
    const failed = answer.results.filter((r) => !r.passed).length;
    const verdict = answer.eligible
      ? "Meets every rule we checked"
      : `Fails ${plural(failed, "rule")} we checked`;

    const checks = el("ul", { class: "checks" });
    for (const result of answer.results) {
      const rule = ruleById(result.rule_id);
      const link = el("a", { href: rule.source_url, target: "_blank", rel: "noopener" }, "Read the source");
      checks.append(el("li", { class: result.passed ? "pass" : "fail" },
        el("span", { class: "mark", "aria-hidden": "true" }, result.passed ? "✓" : "✕"),
        el("div", {},
          el("span", { class: "sr-only" }, result.passed ? "Passed: " : "Failed: "),
          result.reason,
          el("small", {}, CHECK_NAMES[rule.check] + " — ", link))));
    }

    const left = el("div", {},
      el("h3", {}, STREAMS[answer.stream] ?? answer.stream),
      el("span", { class: `verdict ${answer.eligible ? "pass" : "fail"}` }, verdict));
    if (explanation) {
      left.append(el("p", { class: "explain" }, ...withCitations(explanation.text, explanation.sources)),
        el("p", { class: "by" }, explanation.written_by === "ai"
          ? "Explained by an AI service from the check results."
          : "Explained by the rules engine. The AI service wasn't used for this one."));
    }
    body.append(el("article", { class: "stream" }, left, checks));
  }
  const results = document.getElementById("results");
  results.hidden = false;
  results.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

start();
