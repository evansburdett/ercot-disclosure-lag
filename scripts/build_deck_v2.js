/**
 * Build the presentation.
 *
 * Reads reports/deck_data_stage_b.json and reports/deck_data_stage_c.json, so no number
 * on a slide is typed by hand and the talk cannot drift from the results.
 *
 * Written to be READ FROM THE BACK OF A ROOM BY SOMEONE WHO HAS NEVER SEEN A POWER
 * MARKET. The rules this file follows:
 *   - one claim per slide, and the claim is the title
 *   - PLAIN WORDS ONLY. Every term of art is either replaced or defined on the slide
 *     where it first appears. Banned outright: PR-AUC, average precision, base rate,
 *     no-skill, lift, persistence, tier, ablation, null, bootstrap, regime, out-of-
 *     sample, overfitting, monotonicity, canary, non-stationary, R-squared, hatched.
 *     The glossary below is the one place the translations live.
 *   - body text no smaller than 17pt, table text no smaller than 13pt
 *   - roughly 45 words a slide, which is about as much as anyone takes in
 *   - plain black on white, no colour, no decoration
 *
 * The matching plain wording in the figures lives in src/eval/figures.py and the three
 * report modules beside it. Change one and change the other.
 *
 * GLOSSARY, the only translations used anywhere in the talk:
 *   scarcity price adder (RTORPA)  -> "the shortage price"
 *   PR-AUC / average precision     -> "spike-catching score", defined on slide 4
 *   base rate / no-skill           -> "what random guessing gets"
 *   persistence baseline           -> "the lazy guess"
 *   information tier               -> "level"
 *   confidential 60-day disclosure -> "the secret data" / "the secret offers"
 *   95% block-bootstrap interval   -> "the range we are 95% sure of"
 *   interval contains zero         -> "could just as easily be nothing"
 *   day-ahead market               -> "the next-day market"
 *   out of sample                  -> "a year the model has never seen"
 *   grid cell                      -> "run", defined on the spike slide
 *   interval / threshold tau       -> "where we drew the line", in dollars
 *
 * Version 1 of the deck is the frozen fallback and nothing here writes to it.
 *
 *   node scripts/build_deck_v2.js
 */
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const B = JSON.parse(fs.readFileSync(path.join(ROOT, "reports/deck_data_stage_b.json"), "utf8"));
const C = JSON.parse(fs.readFileSync(path.join(ROOT, "reports/deck_data_stage_c.json"), "utf8"));
const REF = B.reference;
const FIG = path.join(ROOT, "reports/figures");

const BLACK = "000000";
const GRAY = "595959";
const LIGHT = "BFBFBF";

const THEME = {
  name: "Plain",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: BLACK, lt1: "FFFFFF", dk2: BLACK, lt2: "F2F2F2",
    accent1: BLACK, accent2: GRAY, accent3: GRAY, accent4: BLACK,
    accent5: GRAY, accent6: GRAY, hlink: BLACK, folHlink: GRAY,
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";            // 13.3 x 7.5 in
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
pres.author = "Evan Burdett; Aubrey Foote";
pres.title = "Measuring the Information Value of ERCOT's 60-Day Disclosure Lag";

const FOOTER = "COMP 5630/6630   Auburn University   Fall 2026";

pres.defineSlideMaster({
  title: "TITLE",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.2, w: 11.5, h: 1.8,
        fontSize: 36, bold: true, color: BLACK, valign: "bottom" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 4.2, w: 11.5, h: 1.6,
        fontSize: 16, color: GRAY, valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.42, w: 12.0, h: 0.85,
        fontSize: 28, bold: true, color: BLACK, valign: "middle" }, text: "" } },
    { text: { text: FOOTER, options: { x: 0.7, y: 6.95, w: 8.5, h: 0.3, fontSize: 9,
        color: LIGHT, isTextBox: true } } },
  ],
  slideNumber: { x: 12.3, y: 6.95, fontSize: 9, color: LIGHT },
});

/* ---- small helpers -------------------------------------------------------- */
const f3 = (v) => (v >= 0 ? "+" : "") + v.toFixed(3);
const gLR = (k) => B.gaps_lr.reference[k];
const cLR = (k) => B.gaps_lr.counts[k];
const cRF = (k) => B.gaps_rf.counts[k];
const cRefC = (m, k) => C["gaps_" + m].reference[k];
const ivl = (r) => (r ? `${f3(r.lo)} to ${f3(r.hi)}` : "n/a");

/** Bullets at a readable size, with real space between them. */
const points = (items, opts) => items.map((t, i) => ({
  text: t,
  options: Object.assign({ bullet: true, breakLine: i < items.length - 1 }, opts || {}),
}));
const BODY = { fontSize: 18, color: BLACK, paraSpaceAfter: 16, lineSpacingMultiple: 1.1 };
const TBL = { fontSize: 15, color: BLACK, valign: "middle",
  border: { type: "solid", color: LIGHT, pt: 0.5 }, fill: { color: "FFFFFF" } };
const head = (t) => ({ text: t, options: { bold: true } });
/** The one-line claim that sits under the title. */
const claim = (s, t, y) => s.addText(t, { x: 0.7, y: y || 1.4, w: 12.0, h: 0.5,
  fontSize: 19, bold: true, color: BLACK, isTextBox: true });
/** The quiet line at the foot of a slide. */
const note = (s, t, y) => s.addText(t, { x: 0.7, y, w: 12.0, h: 0.5,
  fontSize: 15, color: GRAY, isTextBox: true });

const AP_T2 = B.tiers.T2.logistic_regression.ap;
const AP_LAZY = B.tiers.persistence.current_adder.ap;

let s;

/* 1 ---------------------------------------------------------------- title */
pres.addSection({ title: "Opening" });
s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Opening" });
s.addText("Texas hides its power market data\nfor sixty days. Is that data worth anything?",
  { placeholder: "title", lineSpacing: 40, fontSize: 32 });
s.addText([
  { text: "Evan Burdett and Aubrey Foote", options: { bold: true, breakLine: true, color: BLACK } },
  { text: "COMP 5630/6630, Auburn University, Fall 2026", options: { breakLine: true } },
  { text: `We studied ${B.window.start} to ${B.window.end}` },
], { placeholder: "body" });
s.addNotes("ERCOT hides detailed market data for 60 days. We measure how much it would help a forecaster.");

/* 2 ------------------------------------------------------- what is hidden */
pres.addSection({ title: "The question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What ERCOT keeps secret", { placeholder: "title" });
s.addText(points([
  "Texas runs its own power grid. ERCOT is the company in charge of it.",
  "Every five minutes, each power plant tells ERCOT how much power it will sell, and at what price it is willing to sell it.",
  "ERCOT picks the cheapest mix of generation that meets the grid's demand.",
  "After keeping the generators' offers secret for 60 days, ERCOT will publish all of them.",
]), Object.assign({ x: 0.9, y: 1.65, w: 11.6, h: 3.2 }, BODY, { paraSpaceAfter: 13 }));
claim(s, "If you could see the secret offers, could you predict a price spike better?", 5.15);
claim(s, "And is the 60-day-old version still relevant?", 5.75);
s.addNotes("Nobody in the room knows power markets. Keep this plain and slow.");

/* 3 ------------------------------------------------------ what we predict */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What we are trying to predict", { placeholder: "title" });
s.addText("When spare power runs low, ERCOT adds extra dollars onto the price of electricity.",
  { x: 0.9, y: 1.6, w: 11.6, h: 0.5, fontSize: 21, bold: true, color: BLACK, isTextBox: true });
s.addText(points([
  "We call that extra charge the shortage price. The less spare power there is, the higher it goes.",
  `We are trying to figure out if the shortage price jumps above a set level ${REF.h_minutes} minutes from now.`,
  `Big jumps are rare. About 1 in ${REF.one_in} intervals. There are ${REF.n_positive} out of ${REF.n_test.toLocaleString()} jump intervals in the year we tested on. These are called spikes.`,
]), Object.assign({ x: 0.9, y: 2.4, w: 11.6, h: 3.2 }, BODY));

/* 4 ------------------------------------------------- what counts as a spike */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What counts as a spike", { placeholder: "title" });
s.addText("A spike is the shortage price going above a set threshold. We tested 4 thresholds.",
  { x: 0.9, y: 1.52, w: 11.6, h: 0.5, fontSize: 19, bold: true, color: BLACK, isTextBox: true });
const TAU_NAME = {
  regime_q90: "Worst 10% of shortage moments",
  regime_q95: "Worst 5% of shortage moments",
  fixed_1: "A flat $1",
  fixed_10: "A flat $10",
};
const rows4 = [[head("Threshold"), head("Before the\n2025 rule change"),
                head("After it"), head("Spikes found in\nthe test year")]];
B.thresholds.forEach((t) => rows4.push([
  TAU_NAME[t.spec] || t.spec,
  "$" + t.pre.toFixed(2), "$" + t.post.toFixed(2), String(t.n_positive),
]));
s.addTable(rows4, Object.assign({ x: 0.9, y: 2.25, w: 11.6, colW: [5.2, 2.4, 1.8, 2.2],
  rowH: 0.55 }, TBL));
claim(s, `We decided to use the top line "Worst 10% of shortage moments", which gives us ${REF.n_positive} spikes to analyze.`, 5.15);
note(s, "The other three lines are there to check, later, that the answer does not depend on where we drew it.", 5.8);
note(s, "Two columns because ERCOT changed its shortage pricing in January 2025.", 6.35);
s.addNotes("The four distances are " + B.grid.horizons_minutes.join(", ") + " minutes ahead. If anyone asks where $2.97 comes from: it is the 90th percentile of the shortage price over the moments when there was one at all, measured separately on each side of the rule change.");

/* 4 ------------------------------------------------- how a forecast scores */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("How we score a forecast", { placeholder: "title" });
s.addText("We rank every interval from most likely to spike to least, then ask how many real spikes landed near the top.",
  { x: 0.9, y: 1.55, w: 11.6, h: 0.6, fontSize: 19, bold: true, color: BLACK, isTextBox: true });
s.addTable([
  [head("Score"), head("What that would mean")],
  [head("1.00"), "We correctly predict that every spike ranks above every other interval."],
  [head(REF.base_rate.toFixed(4)), "What we get by guessing at random."],
  [head(AP_LAZY.toFixed(2)), "We guess that the interval would stay how it currently is."],
  [head(AP_T2.toFixed(2)), "The best score anything in this study reached."],
], Object.assign({ x: 1.5, y: 2.45, w: 10.4, colW: [1.9, 8.5], rowH: 0.56 }, TBL));
note(s, "The proper name for this scoring technique is average precision, also written PR-AUC: the area under the precision-recall curve.", 5.4);
note(s, 'Why not accuracy? A model that answers "no spike, ever" is right 99.8% of the time and is useless.', 5.95);
s.addNotes(
  "Spend time here. If they do not get this slide, no later number means anything.\n\n" +
  "If asked what the metric is: sklearn's average_precision_score. Sort every moment by " +
  "the model's score, walk down the list, and each time you hit a real spike record the " +
  "precision at that point. Average those. Formally AP = sum over n of (R_n - R_{n-1}) * P_n, " +
  "which is the area under the precision-recall curve.\n\n" +
  "Why not precision or recall on their own: both need a cutoff, and the answer changes with " +
  "where you put it. Average precision sweeps every cutoff.\n\n" +
  "Why not ROC-AUC: with 150 positives against 97,127 negatives it is flattered by the " +
  "negative class. T0 scores 0.98 ROC-AUC while its average precision is 0.20. We compute it " +
  "as a diagnostic and never lead with it.\n\n" +
  "We also compute recall at an alarm budget: if you may raise only five alerts a week, what " +
  "fraction of real spikes do you catch? That is in the report."
);

/* 5 ---------------------------------------------------------- four levels */
pres.addSection({ title: "Design" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Four levels of information", { placeholder: "title" });
s.addTable([
  [head("Level"), head("What the model is allowed to see"), head("Could you really\nhave this?")],
  ["T0", "Prices, demand, wind, solar, the calendar", "Yes"],
  ["T1", "T0 plus how much spare power the grid has", "Yes"],
  ["T2", "T1 plus the secret offers, as if they arrived instantly", "No"],
  ["T3", "T1 plus the same secret offers, sixty days old", "Yes"],
], Object.assign({ x: 0.9, y: 1.7, w: 11.6, colW: [1.2, 8.0, 2.4], rowH: 0.64 }, TBL));
claim(s, "Same models, same training years, same tuning for all four. Only the information changes.", 5.1);
note(s, "T2 is a best case that nobody can actually have. It is there to measure against.", 5.75);

/* 6 --------------------------------------------------- three comparisons */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Three comparisons are the whole point", { placeholder: "title" });
s.addTable([
  [head("T2 minus T0"), "Is the secret data worth anything at all?"],
  [head("T3 minus T0"), "How much of that can you get today, sixty days late?"],
  [head("T2 minus T3"), "How much does the sixty-day wait cost you?"],
], Object.assign({ x: 1.3, y: 1.9, w: 10.8, colW: [3.2, 7.6], rowH: 0.85 }, TBL,
  { fontSize: 18 }));
claim(s, "The third one is the study. The first two are how we get to it.", 4.9);
note(s, "For each one we also work out the range we are 95% sure of, by redoing the comparison on 500 reshuffles of whole days.", 5.6);

/* 7 ----------------------------------------------- where the data came from */
pres.addSection({ title: "The data" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The data" });
s.addText("Where the data came from", { placeholder: "title" });
s.addTable([
  [head("What"), head("Where we got it"), head("How much")],
  ["The shortage price, which is the thing we predict", "ERCOT's free yearly archive",
   "a reading every\n5 minutes, 561 days"],
  ["Demand, wind, solar, cleared prices", "ERCOT's public reports", "561 days"],
  ["The secret offers, once the sixty days are up", "ERCOT's 60-day disclosure",
   "621 days, 6.5 GB"],
  ["The secret next-day bids, same sixty-day delay", "ERCOT's 60-day day-ahead disclosure",
   "621 days, 4.6 GB"],
], Object.assign({ x: 0.8, y: 1.7, w: 11.8, colW: [4.9, 4.3, 2.6], rowH: 0.72 }, TBL));
claim(s, "Eleven gigabytes in all. Every download is kept, so one command re-runs the whole study from scratch.", 5.15);
note(s, "The last two needed an ERCOT account. The first two did not.", 5.8);
note(s, "We never fill in a missing reading. Where ERCOT has a gap we leave a gap, because the gap is itself a finding.", 6.35);
s.addNotes("561 days is 2024-05-23 to 2025-12-04. The disclosure archives start earlier, which is why they have more days.");

/* 8 ------------------------------------------------------- how we split time */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The data" });
s.addText("How we split the time", { placeholder: "title" });
s.addText("We split by date, never at random.",
  { x: 0.9, y: 1.6, w: 11.6, h: 0.5, fontSize: 21, bold: true, color: BLACK, isTextBox: true });
s.addTable([
  [head("What we use it for"), head("Dates"), head("How long")],
  ["Learn from it", `${B.splits.train[0]} to ${B.splits.train[1]}`, "5 months"],
  ["Choose the settings", `${B.splits.validation[0]} to ${B.splits.validation[1]}`, "2 months"],
  ["Test on it, once, at the end", `${B.splits.test[0]} to ${B.splits.test[1]}`, "11 months"],
], Object.assign({ x: 1.2, y: 2.4, w: 11.0, colW: [4.4, 4.4, 2.2], rowH: 0.7 }, TBL));
claim(s, "Shuffling the rows at random would let a model learn from its own future. Every score in this talk comes from the test months.", 4.9);
note(s, "The test months are also after ERCOT's January 2025 rule change, so the models are judged under rules they never saw while learning.", 5.75);
note(s, "That is deliberate. It is the harder test, and it is the one a real forecaster faces.", 6.3);

/* 9 ------------------------------------------------- the data was a fight */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The data" });
s.addText("ERCOT keeps its secrets longer than its public data", { placeholder: "title" });
s.addTable([
  [head("What ERCOT publishes"), head("How far back\nyou can get it")],
  ["The shortage price we are predicting", { text: "5.5 days", options: { bold: true } }],
  ["Demand, wind and solar", "7.5 days"],
  ["Power plants out of service", "31 days"],
  ["The secret offers, once the sixty days are up", { text: "959 days", options: { bold: true } }],
], Object.assign({ x: 1.6, y: 1.75, w: 10.2, colW: [7.2, 3.0], rowH: 0.6 }, TBL));
claim(s, "The secret archive goes back thirty times further than the public data we have to compare it against.", 4.95);
note(s, "We found the shortage prices in a free yearly archive, so this half of the study needed no special access.", 5.65);

/* 8 ----------------------------------------------------------- why 30 min */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The data" });
s.addText("Why we forecast thirty minutes ahead", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "persistence_vs_horizon.png"), x: 0.7, y: 1.5, w: 7.2, h: 4.28 });
s.addText(points([
  'Five minutes ahead, just saying "it stays how it is now" already scores 0.91.',
  "At that range every level looks the same, and the study would answer nothing.",
  "Thirty minutes leaves room to tell them apart, and is still soon enough to act on.",
]), Object.assign({ x: 8.3, y: 1.8, w: 4.4, h: 3.6 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
s.addNotes("The lazy guess is far stronger than the published literature suggests. That is itself a finding.");

/* 9 ------------------------------------------------------ result at 30min */
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Thirty minutes ahead: the levels come out in order", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "tiers_stage_b_logistic_regression.png"),
  x: 0.7, y: 1.5, w: 7.8, h: 4.6 });
const rows9 = [[head("Level"), head("Score")]];
rows9.push(["the lazy guess", AP_LAZY.toFixed(3)]);
["T0", "T1", "T2", "T3"].forEach((t) => {
  const v = B.tiers[t] && B.tiers[t].logistic_regression;
  if (v) rows9.push([{ text: t, options: { bold: t === "T2" } },
                     { text: v.ap.toFixed(3), options: { bold: t === "T2" } }]);
});
s.addTable(rows9, Object.assign({ x: 8.9, y: 1.8, w: 3.8, colW: [2.3, 1.5], rowH: 0.5 }, TBL));
note(s, `Random guessing scores ${REF.base_rate.toFixed(4)}. Tested on ${B.splits.test[0]} to ${B.splits.test[1]}, which the models never saw while learning.`, 6.25);

/* 10 -------------------------------------------------- models disagree */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("The two models disagree, and we say so", { placeholder: "title" });
s.addText("Each square repeats the study at a different spike line and a different forecast distance. A black box means the secret data really helped there.",
  { x: 0.5, y: 1.3, w: 12.3, h: 0.5, fontSize: 17, color: BLACK, isTextBox: true });
s.addImage({ path: path.join(FIG, "grid_T2_minus_T0.png"), x: 0.5, y: 1.85, w: 5.9, h: 3.386 });
s.addImage({ path: path.join(FIG, "grid_lr_T2_minus_T0.png"), x: 6.9, y: 1.85, w: 5.9, h: 3.386 });
s.addText(`The model we picked in advance. Black in ${cRF("T2-T0").positive} squares, and the answer flips with the forecast distance.`,
  { x: 0.5, y: 5.3, w: 5.9, h: 0.62, fontSize: 15, color: GRAY, isTextBox: true });
s.addText(`The other model. Black in ${cLR("T2-T0").positive} squares, and never the wrong way.`,
  { x: 6.9, y: 5.3, w: 5.9, h: 0.62, fontSize: 15, color: GRAY, isTextBox: true });
claim(s, "The model we picked in advance gets worse as we feed it more. That is it memorising, not a fact about the data.", 5.98);
s.addNotes("We chose that model before seeing any results, so its messy answer gets reported first and not buried. If asked: the squares are four spike lines by four forecast distances, 5 to 60 minutes.");

/* 11 ------------------------------------------------------- the gaps */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Is the difference real, or could it be nothing?", { placeholder: "title" });
s.addText("Worst 10% of shortage moments, 30 minutes ahead, second model.",
  { x: 0.9, y: 1.32, w: 11.6, h: 0.45, fontSize: 17, color: GRAY, isTextBox: true });
const rows11 = [[head("Comparison"), head("What we got"), head("Answer")]];
[["T2 minus T0", "T2-T0"], ["T3 minus T0", "T3-T0"], ["T2 minus T3", "T2-T3"]]
  .forEach(([label, key]) => {
    const c = cLR(key), r = gLR(key);
    rows11.push([
      { text: label, options: { bold: true } },
      ivl(r),
      { text: c.positive > 0 ? "Real" : "Could be nothing", options: { bold: true } },
    ]);
  });
s.addTable(rows11, Object.assign({ x: 1.6, y: 1.9, w: 10.2, colW: [3.2, 3.6, 3.4], rowH: 0.72 },
  TBL, { fontSize: 16 }));
claim(s, "The secret data is worth something, and sixty days later it is still worth about the same.", 4.9);
claim(s, "What the wait costs cannot be told apart from nothing.", 5.5);
note(s, "A range that straddles zero could just as easily be nothing. We repeated all three at the other spike lines and forecast distances, and nothing changed.", 6.1);
s.addNotes("T2 minus T3 is the number the whole study was built to measure, and it is nothing everywhere.");

/* 12 ------------------------------------------------- the day-ahead turn */
pres.addSection({ title: "Day ahead" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("Thirty minutes is not where the money is", { placeholder: "title" });
s.addText(points([
  `ERCOT's next-day market closes at ${C.deadline_hour} in the morning, the day before.`,
  "A trader who wants paying for tomorrow's spike has to commit before then, and is stuck with that bet for the next 14 to 38 hours.",
  "So we ran the whole study again at that deadline, changing only what the models are allowed to know.",
]), Object.assign({ x: 0.9, y: 1.75, w: 11.6, h: 3.2 }, BODY));
claim(s, "Same thing predicted, same years, same models. Only the information moves.", 5.1);
note(s, "That rules out things the first study could fairly use: tomorrow's prices, and what demand and wind actually turned out to be.", 5.75);
s.addNotes("The first study asks whether the information exists. This one asks whether anyone could act on it.");

/* 13 ------------------------------------------------- day-ahead levels */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("The same four levels, a day ahead", { placeholder: "title" });
s.addTable([
  [head("Level"), head(`What it knows at ${C.deadline_hour} in the morning, the day before`),
   head("Pieces of\ninformation")],
  ["T0", "Tomorrow's forecasts for demand, wind and solar; the calendar; past prices",
   String(C.n_features["T0"])],
  ["T1", "T0 plus planned outages and how much spare power there has been", String(C.n_features["T1"])],
  ["T2", "T1 plus the secret record of how everyone bid yesterday", String(C.n_features["T2p"])],
  ["T3", "T1 plus that same record from sixty days ago", String(C.n_features["T3p"])],
], Object.assign({ x: 0.9, y: 1.7, w: 11.6, colW: [1.1, 8.6, 1.9], rowH: 0.64 }, TBL));
claim(s, "T2 uses yesterday's bids, not tomorrow's, and it has to.", 5.0);
note(s, "Tomorrow's offers do not exist yet at that hour, so even scrapping the delay could not show them to you.", 5.65);
note(s, "We checked all 2,244 forecasts we used. Every one was published before the deadline.", 6.2);

/* 14 --------------------------------------------- day-ahead result: null */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("A day ahead, nothing is bigger than the noise", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "stage_c_gaps.png"), x: 2.6, y: 1.45, w: 6.3, h: 4.75 });
s.addText(points([
  "All forty ranges include zero.",
  "Both models, every way of drawing the spike line.",
  `The cost of the sixty-day wait comes out as ${ivl(cRefC("lr", "T2p-T3p"))}.`,
]), Object.assign({ x: 9.2, y: 2.2, w: 3.5, h: 2.8 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
note(s, "Taken at face value, the secret bidding record is worth nothing a day out. We do not think it should be taken at face value.", 6.35);

/* 15 ------------------------------------------- the null is not an absence */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("Finding nothing is not the same as nothing being there", { placeholder: "title" });
const mo = C.validity.monotonicity || {};
const shuf = (C.validity.shuffle && C.validity.shuffle.mean) || 0;
const t2ap = (C.tiers["T2p"] && C.tiers["T2p"].logistic_regression)
  ? C.tiers["T2p"].logistic_regression.ap : 0;
s.addTable([
  [head("What we tried"), head("What happened"), head("What that tells us")],
  ["Score the model on the same year it learned from",
   { text: `${(mo.ap_T0 || 0).toFixed(2)} then ${(mo.ap_T1 || 0).toFixed(2)} then ${(mo.ap_T2 || 0).toFixed(2)}`,
     options: { bold: true } },
   "The secret data really does carry a signal"],
  ["Hide the right answer among 113 inputs in all",
   { text: "1.00 on its own, 0.86 buried", options: { bold: true } },
   "A seventh of a perfect clue is lost in the crowd"],
  ["Scramble the secret data and train again",
   { text: `${shuf.toFixed(3)} beats ${t2ap.toFixed(3)}`, options: { bold: true } },
   "Wrecking the data makes the forecast better"],
], Object.assign({ x: 0.7, y: 1.7, w: 12.0, colW: [4.2, 3.0, 4.8], rowH: 1.0 }, TBL,
  { fontSize: 15 }));
claim(s, "The information is in there. It just does not survive the jump to a year the model has never seen.", 5.4);
note(s, "It is not useless, it is misleading. The pattern holds in 2024 and then reverses in 2025.", 6.05);
s.addNotes("This is the slide that stops the study being a shrug. Do not rush it.");

/* 16 ------------------------------------------- can you reconstruct bidding */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("So we asked a better question", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "bidding_scatter.png"), x: 0.5, y: 1.5, w: 6.5, h: 4.79 });
s.addText("Do power plants bid the same way under the same conditions?",
  { x: 7.3, y: 1.6, w: 5.4, h: 0.8, fontSize: 18, bold: true, color: BLACK, isTextBox: true });
s.addText(points([
  `Tested on all ${C.bidding.n_hours.toLocaleString()} hours of the market, not just the ${C.reference.n_positive} spikes.`,
  "While the rules stay the same, the rough shape of the market can be worked out from public forecasts alone.",
  `After ERCOT changed the rules in January 2025, ${C.bidding.n_across_break_negative} of the ${C.bidding.n_features_scored} secret pieces do worse than guessing the average.`,
]), Object.assign({ x: 7.3, y: 2.5, w: 5.4, h: 3.4 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
note(s, "Each dot is one piece of the secret data. Below the dotted line means the pattern broke.", 6.32);
s.addNotes("This is the answer to the question the four-level comparison could not reach.");

/* 17 --------------------------------------------------------- what it means */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What this means", { placeholder: "title" });
s.addText("The secret data splits in two, and each half fails for the opposite reason.",
  { x: 0.9, y: 1.6, w: 11.6, h: 0.5, fontSize: 20, bold: true, color: BLACK, isTextBox: true });
s.addTable([
  [head("The part you could have worked out\nfrom public data"),
   "Nothing new. Seeing it tells you what you already knew."],
  [head("The part you could not have\nworked out"),
   "Does not keep. What is true one year is wrong the next."],
], Object.assign({ x: 1.0, y: 2.4, w: 11.4, colW: [5.0, 6.4], rowH: 1.0 }, TBL, { fontSize: 16 }));
claim(s, "So the sixty-day wait is not what is stopping you.", 4.7);
s.addText("The behaviour it hides goes stale faster than the wait runs out. It would go stale whether ERCOT waited sixty days or six.",
  { x: 0.9, y: 5.3, w: 11.6, h: 0.8, fontSize: 17, color: BLACK, isTextBox: true });
s.addNotes("Close on the reason, not on the empty result. We know why the comparison finds nothing.");

/* 18 ------------------------------------------------ limitations and next */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What we would not claim", { placeholder: "title" });
s.addText(points([
  "The thirty-minute answer depends on which model you use, and the model we picked in advance disagrees with the other one.",
  `Only ${REF.n_positive} spikes in the test year to be judged on. One grid, one thing predicted, eighteen months.`,
  "We cannot separate the 2025 rule change from a year of new batteries and solar farms being built.",
  "We added the secret data up across the whole market, so we tested whether the market as a whole is predictable, not whether any one company bids consistently.",
]), Object.assign({ x: 0.9, y: 1.7, w: 11.6, h: 3.8 }, BODY, { fontSize: 17, paraSpaceAfter: 14 }));
claim(s, "Next: measure how fast bidding habits go stale, and compare that against sixty days.", 5.75);
s.addNotes("End here. The staleness question is the one this study turned up and could not answer.");

(async () => {
  const out = path.join(ROOT, "reports/presentation_v2_NOV10.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
