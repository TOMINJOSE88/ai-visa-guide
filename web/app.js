"use strict";

const SKILLS = ["overall", "listening", "reading", "writing", "speaking"];
const STREAMS = {
  "post-higher-education-work": "Post-Higher Education Work",
  "post-vocational-education-work": "Post-Vocational Education Work",
  "second-post-higher-education-work": "Second Post-Higher Education Work",
  student: "Student visa (subclass 500)",
  "points-tested": "Skilled Independent (subclass 189)",
};
const CHECK_NAMES = {
  age: "age",
  months_since_course_completion: "course timing",
  study_calendar_months: "study months",
  study_academic_years: "study years",
  english_language_test: "English",
  skills_assessment_validity_years: "skills assessment",
  years_lived_in_designated_regional_area: "regional years",
  studied_in_australia: "study in Australia",
  holds_first_485: "first 485",
  first_485_study_was_regional: "regional study",
  confirmation_of_enrolment: "enrolment",
  student_english: "English",
  student_health_cover: "health cover",
  student_funds: "money",
  student_apply_location: "where you apply",
  student_family: "family",
  student_school_age: "school age",
  student_welfare: "welfare",
  skilled_age: "age",
  skilled_visa_held: "current visa",
  skilled_skills_assessment: "skills assessment",
  skilled_english: "English",
  skilled_occupation: "occupation",
  skilled_points: "points",
};

// The same for the 189, from visa_engine/skilled.py.
const SKILLED_NOT_CHECKED = ["Whether you will be invited: people are ranked, and 65 points does not guarantee it",
  "Whether your work and study claims will be accepted", "Health requirement", "Character requirement",
  "Your visa history and any debt to the Australian Government", "Australian values statement"];

// What the Department judges for a student visa. Kept the same as visa_engine/student.py.
const NOT_CHECKED = ["Genuine Student requirement", "Character requirement", "Health requirement",
  "Your visa history and any debt to the Australian Government", "Australian values statement"];

// Passports that change a rule. "claim" must match the label in the gold rules exactly.
const PASSPORTS = [
  { label: "United Kingdom", claim: "citizen with a valid United Kingdom passport", exempt: true },
  { label: "United States", claim: "citizen with a valid United States passport", exempt: true },
  { label: "Canada", claim: "citizen with a valid Canadian passport", exempt: true },
  { label: "New Zealand", claim: "citizen with a valid New Zealand passport", exempt: true },
  { label: "Ireland", claim: "citizen with a valid Republic of Ireland passport", exempt: true },
  { label: "Hong Kong", claim: "holds a Hong Kong passport" },
  { label: "British National (Overseas)", claim: "holds a British National (Overseas) passport" },
];
const DEGREES = [
  { label: "A research masters", value: "completed a masters degree (research)" },
  { label: "A doctorate", value: "completed a doctoral degree" },
  { label: "Neither", value: "" },
];
const YES_NO = [{ label: "Yes", value: true }, { label: "No", value: false }];

let rules = [];
let answers = {};
let history = [];   // {id, question, hint, shown}
let checklists = [];
const ticked = new Set();

const stage = document.getElementById("stage");
const agent = document.getElementById("agent");
const trail = document.getElementById("trail");
let started = false;

// ---------- helpers ----------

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
const today = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
const niceDate = (text) => new Date(text + "T00:00:00Z").toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

const passport = () => PASSPORTS.find((p) => p.label === answers.passport);
const englishNeeded = () => !passport()?.exempt;

function minimumScore(skill) {
  const rule = ruleByCheck("english_language_test");
  const special = rule.exceptions.find((e) => e.value && e.applies_if_any.includes(passport()?.claim));
  return (special?.value ?? rule.value)[answers.english_test]?.[skill];
}

// ---------- the questions, in order ----------
// "when" decides whether a question is asked at all.

function questions() {
  const visa = { id: "visa", ask: "Which visa do you want to check?", type: "choice", options: [
    { label: "Temporary Graduate (485)", value: "485" },
    { label: "Student (500)", value: "500" },
    { label: "Skilled Independent (189)", value: "189" },
  ] };
  const branch = { "500": studentQuestions, "189": skilledQuestions }[answers.visa] ?? graduateQuestions;
  return [visa, ...branch()];
}

function passportQuestions(youngest) {
  return [
    { id: "age", ask: "How old are you?", type: "number", min: youngest, max: 100, whole: true },
    { id: "passport", ask: "Which passport do you hold?", type: "choice",
      options: [...PASSPORTS.map((p) => ({ label: p.label, value: p.label })), { label: "Another country", value: "other" }] },
    { id: "country", ask: "Which country is your passport from?", type: "text", when: () => answers.passport === "other" },
  ];
}

function graduateQuestions() {
  const tests = Object.keys(ruleByCheck("english_language_test").value);
  return [
    ...passportQuestions(15),
    { id: "degree", ask: "You're over 35, so an exception may matter. Have you completed a research masters or a doctorate?", type: "choice",
      options: DEGREES, when: () => answers.age > 35 && answers.age < 50 && !passport()?.claim?.startsWith("holds a") },
    { id: "studied_in_australia", ask: "Did you study in Australia?", type: "choice", options: YES_NO,
      hint: () => "Answer yes if your course was with a provider registered on CRICOS." },
    { id: "application_date", ask: "When will you apply for the visa?", type: "date", min: today(), shortcut: { label: "Today", value: today() } },
    { id: "course_completion_date", ask: "When did your course finish?", type: "date", skip: "I don't know yet" },
    { id: "study_months", ask: "How many calendar months did you study, all courses together?", type: "number", min: 0, max: 600, whole: true },
    { id: "study_academic_years", ask: "How many academic years of study is that?", type: "number", min: 0, max: 30, skip: "Not sure" },
    { id: "english_test", ask: "Which English test did you take?", type: "choice", when: englishNeeded,
      options: [...tests.map((t) => ({ label: t, value: t })), { label: "I haven't taken one", value: null }] },
    { id: "english_test_date", ask: "When did you take that test?", type: "date", max: today(), when: () => englishNeeded() && !!answers.english_test },
    ...SKILLS.map((skill) => ({
      id: "score_" + skill, ask: `What was your ${skill} score?`, type: "number", min: 0, max: 3000,
      hint: () => (minimumScore(skill) === undefined ? "" : `The minimum for ${answers.english_test} is ${minimumScore(skill)}.`),
      when: () => englishNeeded() && !!answers.english_test,
    })),
    { id: "has_skills", ask: "Do you have a skills assessment for your occupation?", type: "choice", options: YES_NO,
      hint: () => "This matters for the post-vocational stream." },
    { id: "skills_assessment_date", ask: "When was the skills assessment issued?", type: "date", max: today(), when: () => answers.has_skills },
    { id: "skills_assessment_expiry", ask: "When does it expire?", type: "date", skip: "No expiry date", when: () => answers.has_skills },
    { id: "regional_years", ask: "How many years have you lived in a designated regional area?", type: "number", min: 0, max: 50,
      skip: "None, or not sure", hint: () => "This matters for the second post-higher-education stream." },
    { id: "holds_first_485", type: "choice", options: YES_NO, when: () => answers.studied_in_australia,
      ask: "Do you now hold your first 485, from the Post-Higher Education Work or Post-Study Work stream?",
      hint: () => "A Replacement visa based on a Post-Study Work 485 also counts." },
    { id: "first_485_campus_regional", type: "choice", options: YES_NO, when: () => answers.holds_first_485 === true,
      ask: "Was the campus for that qualification in a designated regional area?" },
  ];
}

// ---------- skilled independent visa (189) ----------

const OCCUPATION_LIST = "https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list";

function skilledQuestions() {
  const inAustralia = () => answers.k_in_australia;
  const provisional = () => !!answers.k_provisional;
  const assessed = () => answers.k_assessment;
  const work = "Count only paid work of 20 hours a week or more, in your nominated or a closely related occupation, in the last 10 years.";
  const yesNo = (id, ask, more = {}) => ({ id, ask, type: "choice", options: YES_NO, ...more });
  // Work counts from the last 10 years only, and nobody has more years than their age allows.
  const mostWork = () => Math.min(10, answers.age - 15);
  const mostInAustralia = () => Math.max(mostWork() - (answers.k_overseas ?? 0), 0);
  return [
    { id: "age", ask: "How old are you?", type: "number", min: 16, max: 100, whole: true },
    yesNo("k_in_australia", "Are you in Australia now?"),
    { id: "k_visa_held", ask: "What kind of visa do you hold?", type: "choice", when: inAustralia, options: [
      { label: "A substantive visa (not a bridging visa)", value: "substantive" },
      { label: "Bridging visa A, B or C", value: "bridging_abc" }, { label: "Another, or none", value: "other" }] },
    { id: "k_provisional", ask: "Is your current or last substantive visa subclass 491 or 494?", type: "choice", options: [
      { label: "No", value: null }, { label: "Yes, 491", value: "491" }, { label: "Yes, 494", value: "494" }] },
    { id: "k_provisional_years", ask: "How many years have you held it?", type: "number", min: 0, max: 20, when: provisional },
    yesNo("k_occupation", "Is your occupation on the eligible skilled occupation list for the 189?", {
      link: { label: "Open the occupation list", url: OCCUPATION_LIST } }),
    yesNo("k_assessment", "Do you have a suitable skills assessment for that occupation?"),
    { id: "k_assessment_date", ask: "When was the skills assessment issued?", type: "date", max: today(), when: assessed },
    { id: "k_assessment_expiry", ask: "When does it expire?", type: "date", skip: "No expiry date", when: assessed },
    { id: "k_english", ask: "What is your level of English?", type: "choice",
      hint: () => "Home Affairs sets test scores for each level. Check yours if you're not sure.", options: [
        { label: "Below competent", value: "below" }, { label: "Competent", value: "competent" },
        { label: "Proficient", value: "proficient" }, { label: "Superior", value: "superior" }] },
    { id: "k_overseas", ask: "How many years of skilled work have you done outside Australia?", type: "number",
      min: 0, max: mostWork(), skip: "None", hint: () => work },
    { id: "k_australian", ask: "How many years of skilled work have you done in Australia?", type: "number",
      min: 0, max: mostInAustralia(), skip: "None", hint: () => work, when: () => mostInAustralia() > 0 },
    { id: "k_qualification", ask: "What is your highest qualification?", type: "choice", options: [
      { label: "Doctorate (PhD)", value: "doctorate" }, { label: "Bachelor degree or Masters", value: "bachelor" },
      { label: "Australian diploma or trade qualification", value: "diploma" },
      { label: "Another award your assessing authority recognises", value: "recognised" },
      { label: "None of these", value: null }] },
    yesNo("k_study", "Do you meet the Australian study requirement with an Australian degree, diploma or trade qualification?"),
    yesNo("k_regional", "Did you get it while living and studying in a regional area, not by distance?", { when: () => answers.k_study }),
    yesNo("k_specialist", "Do you have an Australian research masters or doctorate, with 2 years in science, technology, engineering, maths or IT?",
      { when: () => ["doctorate", "bachelor"].includes(answers.k_qualification) }),
    yesNo("k_professional", "Have you completed a Professional Year in Australia (accounting, IT or engineering) in the last 4 years?"),
    yesNo("k_language", "Do you hold a credentialled community language qualification (NAATI)?"),
    { id: "k_partner", ask: "Which describes your partner?", type: "choice", options: [
      { label: "I'm single, or my partner is an Australian citizen or permanent resident", value: "single_or_citizen" },
      { label: "Applying with me, under 45, with competent English and their own skills assessment in a listed occupation", value: "skilled" },
      { label: "Applying with me, with competent English", value: "competent_english" },
      { label: "None of these", value: "neither" }] },
  ];
}

function buildSkilledProfile() {
  const assessed = !!answers.k_assessment;
  return {
    age: answers.age,
    invitation_date: today(),
    in_australia: answers.k_in_australia,
    visa_held: answers.k_in_australia ? answers.k_visa_held : null,
    provisional_visa: answers.k_provisional,
    provisional_years: answers.k_provisional_years ?? 0,
    has_skills_assessment: assessed,
    skills_assessment_date: assessed ? answers.k_assessment_date : null,
    skills_assessment_expiry: assessed ? answers.k_assessment_expiry : null,
    occupation_on_list: answers.k_occupation,
    english_level: answers.k_english,
    overseas_years: answers.k_overseas ?? 0,
    australian_years: answers.k_australian ?? 0,
    qualification: answers.k_qualification,
    specialist_education: !!answers.k_specialist,
    australian_study: !!answers.k_study,
    professional_year: !!answers.k_professional,
    community_language: !!answers.k_language,
    regional_study: !!answers.k_regional,
    partner: answers.k_partner,
  };
}

// ---------- student visa (500) ----------

/** The exception labels written in one student rule. */
const labels = (check) => ruleByCheck(check).exceptions.flatMap((e) => e.applies_if_any);

/** A "does one of these apply to you?" question built from the rule's own wording. */
const which = (id, ask, check, when, from = 0) => ({
  id, ask, type: "choice", when,
  options: [{ label: "None of these", value: null }, ...labels(check).slice(from).map((l) => ({ label: l, value: l }))],
});

function studentQuestions() {
  const inAustralia = () => answers.s_from === "australia";
  const currentVisa = () => String(answers.s_visa === "other" ? answers.s_visa_number : answers.s_visa ?? "");
  const blocked = () => ruleByCheck("student_apply_location").value.blocked_visas.includes(currentVisa());
  const englishAsked = () => !passport()?.exempt && answers.s_english_exempt === null;
  const tested = () => englishAsked() && !!answers.english_test;
  const family = () => answers.s_partner || answers.s_children > 0;
  const tests = Object.keys(ruleByCheck("student_english").value.current);
  return [
    ...passportQuestions(5),
    { id: "s_from", ask: "Where will you apply from?", type: "choice",
      options: [{ label: "Outside Australia", value: "outside" }, { label: "In Australia", value: "australia" }] },
    { id: "s_visa", ask: "Which visa do you hold now?", type: "choice", when: inAustralia, options: [
      { label: "Temporary Graduate (485)", value: "485" }, { label: "Student (500)", value: "500" },
      { label: "Visitor (600)", value: "600" }, { label: "Working Holiday (417)", value: "417" },
      { label: "Another visa", value: "other" }] },
    { id: "s_visa_number", ask: "What is that visa's subclass number?", type: "number", min: 100, max: 999, whole: true,
      when: () => inAustralia() && answers.s_visa === "other" },
    which("s_location_exemption", "To apply in Australia you need an exemption. Which applies to you?",
      "student_apply_location", () => inAustralia() && !blocked()),
    { id: "application_date", ask: "When will you apply for the visa?", type: "date", min: today(), shortcut: { label: "Today", value: today() } },
    { id: "s_school", ask: "Are you coming to study at a school (up to Year 12)?", type: "choice", options: YES_NO },
    { id: "s_year", ask: "Which school year will you begin?", type: "number", min: 1, max: 12, whole: true, when: () => answers.s_school },
    { id: "s_welfare", ask: "You're under 18. Do you have welfare arrangements in place?", type: "choice", options: YES_NO,
      when: () => answers.age < ruleByCheck("student_welfare").value },
    { id: "s_coe", ask: "Do you have a Confirmation of Enrolment (CoE) for your course?", type: "choice", options: YES_NO },
    which("s_coe_other", "Some students don't need a CoE. Which of these are you?", "confirmation_of_enrolment", () => answers.s_coe === false),
    // The first English exemption is the passport one, which we already know from the passport.
    which("s_english_exempt", "Some students don't need an English score. Which applies to you?", "student_english",
      () => !passport()?.exempt, 1),
    { id: "english_test", ask: "Which English test did you take?", type: "choice", when: englishAsked,
      options: [...tests.map((t) => ({ label: t, value: t })), { label: "I haven't taken one", value: null }] },
    { id: "english_test_date", ask: "When did you take that test?", type: "date", max: today(), when: tested },
    { id: "s_online", ask: "Did you take the whole test online or at home?", type: "choice", options: YES_NO, when: tested },
    { id: "s_overall", ask: "What was your overall score?", type: "number", min: 0, max: 3000, when: tested },
    { id: "s_elicos", ask: "How many weeks of English course (ELICOS) are packaged with your main course?", type: "number",
      min: 0, max: 200, whole: true, skip: "None", when: tested },
    { id: "s_oshc", ask: "Do you have Overseas Student Health Cover (OSHC)?", type: "choice", options: YES_NO },
    which("s_oshc_other", "A few students don't need OSHC. Which of these are you?", "student_health_cover", () => answers.s_oshc === false),
    { id: "s_partner", ask: "Is a partner coming with you?", type: "choice", options: YES_NO, when: () => answers.age >= 18 },
    { id: "s_children", ask: "How many children are coming with you?", type: "number", min: 0, max: 12, whole: true, skip: "None", when: () => answers.age >= 18 },
    { id: "s_school_children", ask: "How many of those children are school age?", type: "number", min: 0, max: answers.s_children, whole: true,
      skip: "None", when: () => answers.s_children > 0 },
    which("s_family_exemption", "You can only include family with an exemption. Which applies?", "student_family", family),
    { id: "s_months", ask: "How many months will you stay to study?", type: "number", min: 1, max: 120, whole: true },
    { id: "s_fees", ask: "What are your course fees for the first 12 months, in AUD? Take off what you've already paid.",
      type: "number", min: 0, max: 1000000 },
    { id: "s_funds", ask: "How much money can you show for your stay, in AUD?", type: "number", min: 0, max: 100000000 },
    { id: "s_income", ask: "What is your parents' or partner's yearly income, in AUD?", type: "number", min: 0, max: 100000000,
      skip: "Skip this", hint: () => "A high enough income can be shown instead of savings." },
    { id: "s_travel", ask: "Where will you travel from?", type: "choice", when: () => answers.s_from === "outside", options: [
      { label: "East or Southern Africa", value: "east_or_southern_africa" }, { label: "West Africa", value: "west_africa" },
      { label: "Anywhere else", value: "elsewhere" }] },
    { id: "s_return_africa", ask: "Will you be returning to Africa afterwards?", type: "choice", options: YES_NO, when: inAustralia },
  ];
}

function buildStudentProfile() {
  const englishRule = ruleByCheck("student_english");
  const tested = !passport()?.exempt && answers.s_english_exempt === null && !!answers.english_test;
  const claimed = [
    passport()?.exempt ? englishRule.exceptions[0].applies_if_any[0] : answers.s_english_exempt,
    answers.s_location_exemption, answers.s_coe_other, answers.s_oshc_other, answers.s_family_exemption,
  ].filter(Boolean);
  return {
    age: answers.age,
    passport_country: answers.passport === "other" ? answers.country : answers.passport,
    application_date: answers.application_date,
    applying_from: answers.s_from,
    current_visa: answers.s_from === "australia" ? String(answers.s_visa === "other" ? answers.s_visa_number : answers.s_visa) : null,
    school_year: answers.s_school ? answers.s_year : null,
    has_welfare_arrangements: !!answers.s_welfare,
    has_coe: answers.s_coe,
    english_test: tested ? answers.english_test : null,
    english_test_date: tested ? answers.english_test_date : null,
    english_test_online: tested && answers.s_online,
    english_overall: tested ? answers.s_overall : null,
    elicos_weeks: tested ? answers.s_elicos ?? 0 : 0,
    has_oshc: answers.s_oshc,
    has_partner: !!answers.s_partner,
    children: answers.s_children ?? 0,
    school_age_children: answers.s_school_children ?? 0,
    stay_months: answers.s_months,
    course_fees: answers.s_fees,
    funds: answers.s_funds,
    family_annual_income: answers.s_income,
    travel_from: answers.s_travel ?? "elsewhere",
    returning_to_africa: !!answers.s_return_africa,
    exceptions_claimed: claimed,
  };
}

const nextQuestion = () => questions().find((q) => !(q.id in answers) && (!q.when || q.when()));

// ---------- one screen at a time ----------

/** A heading whose words arrive one after another. */
function headline(text) {
  const heading = el("h1", { tabindex: "-1" });
  text.split(" ").forEach((word, i) => heading.append(el("span", { style: `--i:${i}` }, word), " "));
  return heading;
}

const show = (...nodes) => stage.replaceChildren(...nodes);

function welcome() {
  const question = el("button", { type: "button", class: "quiet" }, "Or chat with me instead");
  question.addEventListener("click", () => openChat(true));
  const begin = el("button", { type: "button", class: "big" }, "Let's begin");
  begin.addEventListener("click", () => { started = true; render(); });
  const points = el("ul", { class: "points" }, el("li", {}, "Every rule has a source"), el("li", {}, "About 2 minutes"));
  show(el("div", { class: "card intro" },
    headline("G'day, I'm your guide to Australian visas."),
    el("p", {}, "I can check three visas: Temporary Graduate (485), Student (500) and Skilled Independent (189)."),
    points, begin, el("p", {}, question)));
  begin.focus({ preventScroll: true });
}

// Which part of the check a question belongs to. The bar follows the place in the full list,
// so it only moves forward, even when some questions are skipped.
function section(id) {
  if (id === "visa") return "Start";
  if (["k_in_australia", "k_visa_held", "k_provisional", "k_provisional_years"].includes(id)) return "Your visa";
  if (["k_occupation", "k_assessment", "k_assessment_date", "k_assessment_expiry"].includes(id)) return "Your occupation";
  if (id === "k_english") return "Your English";
  if (id.startsWith("k_")) return "Your points";
  if (["s_english_exempt", "s_online", "s_overall", "s_elicos"].includes(id)) return "Your English";
  if (["s_partner", "s_children", "s_school_children", "s_family_exemption"].includes(id)) return "Your family";
  if (["s_months", "s_fees", "s_funds", "s_income", "s_travel", "s_return_africa"].includes(id)) return "Your money";
  if (["age", "passport", "country", "degree"].includes(id)) return "About you";
  if (id.startsWith("english") || id.startsWith("score_")) return "Your English";
  if (id.startsWith("has_skills") || id.startsWith("skills_") || id === "regional_years" || id.includes("first_485")) return "Work and location";
  return "Your study";
}

function drawProgress(question) {
  const all = questions();
  const place = question ? all.findIndex((q) => q.id === question.id) : all.length;
  document.getElementById("progress").hidden = false;
  document.getElementById("bar").style.width = `${(place / all.length) * 100}%`;
  document.getElementById("step").textContent = question ? `${section(question.id)} · question ${history.length + 1}` : "All done";
}

function drawTrail() {
  trail.hidden = !history.length;
  trail.querySelector("summary").textContent = `Your answers (${history.length})`;
  trail.querySelector("ol").replaceChildren(...history.map((turn, index) => {
    const change = el("button", { type: "button", class: "quiet", "aria-label": `Change your answer to: ${turn.question}` }, "Change");
    change.addEventListener("click", () => backTo(index));
    return el("li", {}, el("div", {}, turn.question, el("strong", {}, turn.shown)), change);
  }));
}

function render() {
  run++;
  agent.classList.remove("thinking");
  drawTrail();
  if (!started) {
    document.getElementById("progress").hidden = true;
    return welcome();
  }
  const question = nextQuestion();
  drawProgress(question);
  if (!question) return finish();
  const hint = question.hint?.() ?? "";
  const card = el("div", { class: "card" }, headline(question.ask));
  if (hint) card.append(el("p", { class: "hint" }, hint));
  if (question.link) {
    card.append(el("p", { class: "hint" }, el("a", { href: question.link.url, target: "_blank", rel: "noopener" }, question.link.label)));
  }
  show(card);
  drawAnswerBox(card, question, hint);
}

function reply(question, hint, value, shown) {
  answers[question.id] = value;
  history.push({ id: question.id, question: question.ask, hint, shown });
  render();
}

/** Forget this answer and every one after it. */
function backTo(index) {
  for (const turn of history.splice(index)) delete answers[turn.id];
  trail.open = false;
  render();
}

const back = () => backTo(history.length - 1);

function drawAnswerBox(card, question, hint) {
  const area = el("div", { class: "answer" });
  const links = el("div", { class: "links" });
  const link = (label, action) => {
    const button = el("button", { type: "button", class: "quiet" }, label);
    button.addEventListener("click", action);
    links.append(button);
  };
  card.append(area);
  if (history.length) link("← Back", back);

  if (question.type === "choice") {
    const box = el("div", { class: question.options.some((o) => o.label.length > 40) ? "choices long" : "choices", role: "group", "aria-label": question.ask });
    question.options.forEach((option, i) => {
      const button = el("button", { type: "button", style: `--i:${i}` });
      if (i < 9) button.append(el("kbd", { "aria-hidden": "true" }, String(i + 1)));
      button.append(option.label);
      button.addEventListener("click", () => reply(question, hint, option.value, option.label));
      box.append(button);
    });
    area.append(box, links);
    box.firstElementChild.focus({ preventScroll: true });
    return;
  }

  const error = el("p", { class: "error", role: "alert" });
  const input = el("input", { type: question.type, "aria-label": question.ask, autocomplete: "off" });
  if (question.type === "date") {
    if (question.min) input.setAttribute("min", question.min);
    if (question.max) input.setAttribute("max", question.max);
  }
  if (question.type === "number") {
    input.setAttribute("step", question.whole ? "1" : "any");
    input.setAttribute("inputmode", question.whole ? "numeric" : "decimal");
    input.setAttribute("placeholder", "Type a number");
  }
  if (question.type === "text") {
    input.setAttribute("maxlength", "60");
    input.setAttribute("placeholder", "Type the country");
  }
  const form = el("form", { novalidate: "" }, input, el("button", { type: "submit" }, "Next →"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (question.type === "number") {
      const number = Number(text);
      if (text === "" || !Number.isFinite(number) || number < question.min || number > question.max || (question.whole && !Number.isInteger(number))) {
        error.textContent = `Type a ${question.whole ? "whole " : ""}number from ${question.min} to ${question.max}.`;
        return;
      }
      reply(question, hint, number, text);
    } else if (question.type === "date") {
      if (!/^(19|20)\d\d-\d\d-\d\d$/.test(text)) {
        error.textContent = "Pick a full date: day, month and year.";
        return;
      }
      if (question.min && text < question.min) { error.textContent = `Pick ${niceDate(question.min)} or later.`; return; }
      if (question.max && text > question.max) { error.textContent = `Pick ${niceDate(question.max)} or earlier.`; return; }
      reply(question, hint, text, niceDate(text));
    } else {
      if (!text) { error.textContent = "Type an answer first."; return; }
      reply(question, hint, text, text);
    }
  });
  if (question.shortcut) link(question.shortcut.label, () => reply(question, hint, question.shortcut.value, question.shortcut.label));
  if (question.skip) link(question.skip, () => reply(question, hint, null, question.skip));
  area.append(error, form, links);
  input.focus({ preventScroll: true });
}

// Number keys pick a choice.
document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.tagName === "INPUT") return;
  stage.querySelectorAll(".choices button")[Number(event.key) - 1]?.click();
});

// ---------- the answer ----------

function buildProfile() {
  const claimed = [passport()?.claim, answers.degree].filter(Boolean);
  const tested = englishNeeded() && !!answers.english_test;
  return {
    age: answers.age,
    passport_country: answers.passport === "other" ? answers.country : answers.passport,
    studied_in_australia: answers.studied_in_australia,
    application_date: answers.application_date,
    course_completion_date: answers.course_completion_date,
    study_months: answers.study_months,
    study_academic_years: answers.study_academic_years,
    english_test: tested ? answers.english_test : null,
    english_test_date: tested ? answers.english_test_date : null,
    english_scores: tested ? Object.fromEntries(SKILLS.map((s) => [s, answers["score_" + s]])) : {},
    skills_assessment_date: answers.has_skills ? answers.skills_assessment_date : null,
    skills_assessment_expiry: answers.has_skills ? answers.skills_assessment_expiry : null,
    regional_years: answers.regional_years,
    holds_first_485: answers.studied_in_australia ? answers.holds_first_485 : null,
    first_485_campus_regional: answers.holds_first_485 ? answers.first_485_campus_regional : null,
    exceptions_claimed: claimed,
  };
}

async function post(path, profile) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(profile) });
  if (response.status === 429) {
    const wait = response.headers.get("Retry-After");
    throw new Error("You're checking too quickly." + (wait ? ` Try again in ${wait} seconds.` : ""));
  }
  if (!response.ok) throw new Error("The checker returned an error. Try again in a moment.");
  return response.json();
}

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

// The official wording, as copied: paragraphs and bullet points.
function officialText(group) {
  const nodes = [];
  let list = null;
  for (const block of group.blocks) {
    if (block.kind === "item") {
      if (!list) nodes.push(list = el("ul"));
      list.append(el("li", {}, block.text));
    } else {
      list = null;
      nodes.push(el("p", {}, block.text));
    }
  }
  if (group.links.length) {
    nodes.push(el("p", { class: "by" }, "Links: ", ...group.links.flatMap((link, i) =>
      [i ? " · " : "", el("a", { href: link.url, target: "_blank", rel: "noopener" }, link.label)])));
  }
  return nodes;
}

function checklistItem(stream, group) {
  const key = stream + "|" + group.title;
  const box = el("input", { type: "checkbox", "aria-label": `I have my ${group.title.toLowerCase()}` });
  box.checked = ticked.has(key);
  box.addEventListener("change", () => (box.checked ? ticked.add(key) : ticked.delete(key)));
  return el("li", {}, box, el("details", {}, el("summary", {}, group.title), ...officialText(group)));
}

function documentList(stream) {
  const found = checklists.find((c) => c.stream === stream);
  if (!found) return null;
  const items = (family) => el("ul", { class: "docs" },
    ...found.groups.filter((g) => g.family === family).map((g) => checklistItem(stream, g)));
  return el("section", { class: "documents" },
    el("h3", {}, "Documents you may need"),
    el("p", { class: "by" }, "Tick what you have. Open a line to read what Home Affairs asks for."),
    items(false),
    el("details", {}, el("summary", {}, "If you include a partner or children"), items(true)),
    el("p", { class: "by" }, `Copied from Home Affairs on ${niceDate(found.copied_on)}. It may have changed: `,
      el("a", { href: found.source_url, target: "_blank", rel: "noopener" }, "check the current page"), "."));
}

function resultCard(answer, explanation) {
  const failed = answer.results.filter((r) => !r.passed).length;
  const checks = el("ul", { class: "checks" });
  for (const result of answer.results) {
    const rule = ruleById(result.rule_id);
    checks.append(el("li", { class: result.passed ? "pass" : "fail" },
      el("span", { class: "mark", "aria-hidden": "true" }, result.passed ? "✓" : "✕"),
      el("div", {},
        el("span", { class: "sr-only" }, result.passed ? "Passed: " : "Failed: "),
        result.reason,
        el("small", {}, CHECK_NAMES[rule.check] + ": ", el("a", { href: rule.source_url, target: "_blank", rel: "noopener" }, "read the source")))));
  }
  const node = el("div", { class: "card result", role: "tabpanel" },
    el("h2", {}, STREAMS[answer.stream] ?? answer.stream),
    el("span", { class: `verdict ${answer.eligible ? "pass" : "fail"}` },
      answer.eligible ? "Meets every rule we checked" : `Fails ${failed} ${failed === 1 ? "rule" : "rules"} we checked`));
  // The engine's fallback text only repeats the list below, so show the list itself, already open.
  const fromAi = explanation?.written_by === "ai";
  if (fromAi) {
    node.append(el("p", { class: "explain" }, ...withCitations(explanation.text, explanation.sources)),
      el("p", { class: "by" }, "Explained by an AI service."));
  }
  const list = el("details", {}, el("summary", {}, "See each rule"), checks);
  list.open = !fromAi;
  node.append(list);
  const judged = { "500": NOT_CHECKED, "189": SKILLED_NOT_CHECKED }[answer.visa];
  if (judged) {
    node.append(el("p", { class: "by" }, "Not checked here. The Department decides these:"),
      el("ul", { class: "by" }, ...judged.map((item) => el("li", {}, item))));
  }
  const documents = answer.eligible && documentList(answer.stream);
  if (documents) node.append(documents);
  return node;
}

/** The student visa has no streams, so there is a single card and no tabs. */
function showStudentResult(answer, explanation) {
  const failed = answer.results.filter((r) => !r.passed).length;
  const title = headline(failed ? `You don't meet ${failed} of the rules we checked.` : "You meet every rule we checked.");
  show(el("div", { class: "card intro" }, title, el("p", {}, "This is not a visa decision.")),
    el("div", { style: "height:.8rem" }), resultCard(answer, explanation));
  title.focus({ preventScroll: true });
}

/** The 189 is about points, so they come first, line by line. */
function showSkilledResult(answer) {
  const total = Object.values(answer.points).reduce((sum, n) => sum + n, 0);
  const title = headline(answer.pass_mark === null ? "The points rule is not available."
    : `You may have ${total} points. The minimum is ${answer.pass_mark}.`);
  const failed = answer.results.filter((r) => !r.passed).length;
  const rows = Object.entries(answer.points).map(([name, points]) =>
    el("li", {}, el("span", {}, name), el("span", { class: "meter", "aria-hidden": "true" },
      el("i", { style: `width:${(points / 30) * 100}%` })), el("b", {}, String(points))));
  show(el("div", { class: "card intro" }, title,
      el("p", {}, failed ? `${failed} of the rules we checked ${failed === 1 ? "is" : "are"} not met.` : "You meet every rule we checked."),
      el("ul", { class: "points-table" }, ...rows),
      el("p", {}, "Meeting the minimum does not mean you will be invited.")),
    el("div", { style: "height:.8rem" }), resultCard(answer));
  title.focus({ preventScroll: true });
}

function showResults(assessed, explained) {
  const tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Visa streams" });
  const panel = el("div");
  const open = (index) => {
    [...tabs.children].forEach((tab, i) => tab.setAttribute("aria-selected", String(i === index)));
    const answer = assessed[index];
    panel.replaceChildren(resultCard(answer, explained.find((e) => e.stream === answer.stream)));
  };
  assessed.forEach((answer, index) => {
    const tab = el("button", { type: "button", role: "tab", class: answer.eligible ? "pass" : "fail" },
      el("b", { "aria-hidden": "true" }, answer.eligible ? "✓" : "✕"),
      el("span", { class: "sr-only" }, answer.eligible ? "Met: " : "Not met: "),
      STREAMS[answer.stream] ?? answer.stream);
    tab.addEventListener("click", () => open(index));
    tabs.append(tab);
  });
  const met = assessed.filter((a) => a.eligible).length;
  const title = headline(`You meet ${met} of ${assessed.length} streams we checked.`);
  show(el("div", { class: "card intro" }, title, el("p", {}, "Pick a stream below to see why.")), el("div", { style: "height:.8rem" }), tabs, panel);
  open(Math.max(0, assessed.findIndex((a) => a.eligible)));
  title.focus({ preventScroll: true });
}

// ---------- the chat window ----------

const chat = document.getElementById("chat");
const chatLog = document.getElementById("chat-log");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatOpen = document.getElementById("chat-open");
let asked = [];  // your questions so far, so a follow-up makes sense
let talk = 0;    // ignore replies that arrive after "Clear"

function say(who, ...children) {
  const bubble = el("div", { class: "bubble " + who }, ...children);
  chatLog.append(bubble);
  chatLog.scrollTop = chatLog.scrollHeight;
  return bubble;
}

function greet() {
  say("guide", el("p", {}, "Ask me about the 485, 500 or 189 visa. I answer from the official pages and show you where."));
}

function openChat(open) {
  chat.hidden = !open;
  chatOpen.hidden = open;
  if (open && !chatLog.childElementCount) greet();
  (open ? chatInput : chatOpen).focus({ preventScroll: true });
}

chatOpen.addEventListener("click", () => openChat(true));
document.getElementById("chat-close").addEventListener("click", () => openChat(false));
chat.addEventListener("keydown", (event) => {
  event.stopPropagation();  // number keys here must not answer the question on the page
  if (event.key === "Escape") openChat(false);
});
document.getElementById("chat-clear").addEventListener("click", () => {
  talk++;
  asked = [];
  chatLog.replaceChildren();
  chatForm.querySelector("button").disabled = false;
  greet();
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  const send = chatForm.querySelector("button");
  if (text.length < 3 || send.disabled) return;
  const mine = talk;
  send.disabled = true;
  chatInput.value = "";
  say("you", el("p", {}, text));
  const waiting = say("guide", el("p", { class: "by" }, "Reading the official pages…"));
  try {
    const answer = await post("/ask", { question: text, earlier: asked.slice(-3) });
    if (mine !== talk) return;
    asked.push(text);
    const links = answer.sources.map((s) => el("li", {},
      el("a", { href: s.url, target: "_blank", rel: "noopener" }, `${s.visa}: ${s.title}`)));
    waiting.replaceChildren(el("p", {}, answer.text), ...(links.length ? [el("ul", { class: "by" }, ...links)] : []));
  } catch (error) {
    if (mine !== talk) return;
    waiting.replaceChildren(el("p", { class: "error", role: "alert" },
      error.message === "Failed to fetch" ? "I couldn't reach the app. Please try again." : error.message));
  }
  // Show the start of the answer, not its end.
  chatLog.scrollTop = waiting.offsetTop - chatLog.offsetTop - 8;
  send.disabled = false;
});

let run = 0;   // ignore replies that arrive after "Start again" or a changed answer

async function finish() {
  const mine = run;
  agent.classList.add("thinking");
  show(el("div", { class: "card" }, headline("Checking your answers against the rules…")));
  try {
    // The 189 result is a points sum, so it needs no written explanation.
    const [profile, assessPath, explainPath] = {
      "500": () => [buildStudentProfile(), "/assess/student", "/explain/student"],
      "189": () => [buildSkilledProfile(), "/assess/skilled", null],
    }[answers.visa]?.() ?? [buildProfile(), "/assess", "/explain"];
    const [assessed, explained, documents] = await Promise.all([
      post(assessPath, profile), explainPath ? post(explainPath, profile) : null,
      // The results still matter if the checklists cannot be loaded.
      fetch("/documents").then((r) => (r.ok ? r.json() : [])).catch(() => []),
    ]);
    if (mine !== run) return;
    agent.classList.remove("thinking");
    checklists = documents;
    if (answers.visa === "189") showSkilledResult(assessed);
    else if (answers.visa === "500") showStudentResult(assessed, explained);
    else showResults(assessed, explained);
  } catch (error) {
    if (mine !== run) return;
    agent.classList.remove("thinking");
    const retry = el("button", { type: "button", class: "big" }, "Try again");
    retry.addEventListener("click", render);
    show(el("div", { class: "card intro" },
      headline("I couldn't finish the check."),
      el("p", {}, error.message === "Failed to fetch" ? "I couldn't reach the checker. Check that the API is running." : error.message),
      retry));
  }
}

function restart() {
  ticked.clear();
  answers = {};
  history = [];
  started = false;
  trail.open = false;
  render();
  window.scrollTo(0, 0);
}

async function start() {
  try {
    const loaded = await Promise.all(["485", "500", "189"].map(async (visa) => {
      const response = await fetch("/rules?visa=" + visa);
      if (!response.ok) throw new Error(response.status);
      return response.json();
    }));
    rules = loaded.flat();
  } catch {
    show(el("div", { class: "card" }, el("p", {}, "I couldn't load the rules. Check that the API is running, then reload this page.")));
    return;
  }
  const newest = rules.map((r) => r.verified_on).filter(Boolean).sort().pop();
  document.getElementById("rules-note").textContent = `${rules.length} rules in use. The newest was approved on ${niceDate(newest)}.`;
  document.getElementById("restart").addEventListener("click", restart);
  render();
}

start();
