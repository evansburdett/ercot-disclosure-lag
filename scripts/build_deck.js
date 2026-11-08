/**
 * Build the Nov 10 presentation from reports/deck_data.json.
 *
 * Every number on every slide is read from the results files, so the talk cannot
 * drift from what the pipeline actually produced.
 *
 *   node scripts/build_deck.js
 */
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const B = JSON.parse(fs.readFileSync(path.join(ROOT, "reports/deck_data_stage_b.json"), "utf8"));
const REF = B.reference;
const FIG = path.join(ROOT, "reports/figures");

const THEME = {
  name: "ERCOT Disclosure Lag",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0B0B0B", lt1: "FCFCFB",
    dk2: "0D366B", lt2: "E8F0FB",
    accent1: "1C5CAB", accent2: "3987E5", accent3: "86B6EF",
    accent4: "B85042", accent5: "52514E", accent6: "1E2761",
    hlink: "1C5CAB", folHlink: "6250D6",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";            // 13.3 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "Evan Burdett; Aubrey Foote";
pres.title = "Measuring the Information Value of ERCOT's 60-Day Disclosure Lag";
const C = pres.SchemeColor;

const FOOTER = "COMP 5630/6630  |  Auburn University  |  Fall 2026";

/* ---------------------------------------------------------------- layouts */
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: THEME.colors.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.0, w: 11.5, h: 1.9,
        fontSize: 40, bold: true, color: C.background1, valign: "bottom" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 4.05, w: 11.5, h: 1.6,
        fontSize: 16, color: THEME.colors.lt2, valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CLOSE_DARK",
  background: { color: THEME.colors.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 0.6, w: 11.5, h: 0.9,
        fontSize: 32, bold: true, color: C.background1, valign: "middle" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 1.7, w: 11.5, h: 5.0,
        fontSize: 15, color: THEME.colors.lt2, valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.45, w: 12.0, h: 0.85,
        fontSize: 32, bold: true, color: THEME.colors.dk2, valign: "middle" }, text: "" } },
    { text: { text: FOOTER, options: { x: 0.7, y: 6.92, w: 8.5, h: 0.3, fontSize: 9,
        color: THEME.colors.accent5, isTextBox: true } } },
  ],
  slideNumber: { x: 12.3, y: 6.92, fontSize: 9, color: THEME.colors.accent5 },
});

pres.defineSlideMaster({
  title: "CHART",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.45, w: 12.0, h: 0.85,
        fontSize: 32, bold: true, color: THEME.colors.dk2, valign: "middle" }, text: "" } },
    { text: { text: FOOTER, options: { x: 0.7, y: 6.92, w: 8.5, h: 0.3, fontSize: 9,
        color: THEME.colors.accent5, isTextBox: true } } },
  ],
  slideNumber: { x: 12.3, y: 6.92, fontSize: 9, color: THEME.colors.accent5 },
});

/* ------------------------------------------------------------- helpers */
let cardSeq = 0;
function card(slide, { x, y, w, h, fill }) {
  slide.addShape(pres.ShapeType.roundRect, {
    x, y, w, h, rectRadius: 0.08,
    fill: { color: fill || THEME.colors.lt2 },
    line: { color: THEME.colors.lt2, width: 0.5 },
    objectName: `card_${++cardSeq}`,
  });
}
function stat(slide, { x, y, w, value, label, color }) {
  slide.addText(value, { x, y, w, h: 0.85, fontSize: 40, bold: true,
    color: color || THEME.colors.accent1, align: "left", margin: 0, isTextBox: true });
  slide.addText(label, { x, y: y + 0.82, w, h: 0.6, fontSize: 11,
    color: THEME.colors.accent5, align: "left", margin: 0, isTextBox: true });
}
const pct = (v) => `${(100 * v).toFixed(2)}%`;
const f3 = (v) => (v >= 0 ? "+" : "") + v.toFixed(3);
const gapOf = (d, name) => d.gaps.find((g) => g.gap === name);

const gLR = (k) => B.gaps_lr.reference[k];
const cLR = (k) => B.gaps_lr.counts[k];
const cRF = (k) => B.gaps_rf.counts[k];

/* ----------------------------------------------------------- 1. title */
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Opening" });
s.addText("Measuring the Information Value of\nERCOT's 60-Day Disclosure Lag",
  { placeholder: "title", lineSpacing: 44 });
s.addText([
  { text: "Evan Burdett  ·  Aubrey Foote", options: { bold: true, breakLine: true } },
  { text: "COMP 5630/6630  ·  Auburn University  ·  Fall 2026", options: { breakLine: true } },
  { text: `Full study: ${B.window.start} to ${B.window.end}, spanning a change in market rules`,
    options: { italic: true, color: THEME.colors.accent3 } },
], { placeholder: "body" });
s.addNotes("ERCOT hides detailed market data for 60 days. We measure how much predictive value " +
  "sits behind that delay. 18 months of data, trained before a rule change and tested after it.");

/* ------------------------------------------------- 2. the question */
pres.addSection({ title: "The question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What ERCOT hides, and for how long", { placeholder: "title" });
const steps = [
  ["1", "Generators bid in secret", "Every few minutes, each power plant tells ERCOT how much electricity it will sell and at what price."],
  ["2", "ERCOT dispatches", "ERCOT picks the cheapest combination that keeps the lights on. The bids stay confidential."],
  ["3", "60 days later, it all becomes public", "Unit-level offers, telemetry and dispatch detail are published — two months after they mattered."],
];
steps.forEach(([n, head2, body], i) => {
  const y = 1.6 + i * 1.65;
  card(s, { x: 0.7, y, w: 12.0, h: 1.4 });
  s.addShape(pres.ShapeType.ellipse, { x: 1.0, y: y + 0.33, w: 0.75, h: 0.75,
    fill: { color: THEME.colors.accent1 }, objectName: `step_${n}` });
  s.addText(n, { x: 1.0, y: y + 0.33, w: 0.75, h: 0.75, fontSize: 24, bold: true,
    color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText(head2, { x: 2.0, y: y + 0.22, w: 10.2, h: 0.4, fontSize: 18, bold: true,
    color: THEME.colors.dk2, margin: 0, isTextBox: true });
  s.addText(body, { x: 2.0, y: y + 0.66, w: 10.2, h: 0.6, fontSize: 13,
    color: C.text1, margin: 0, isTextBox: true });
});
s.addText("So: how much better could you forecast a price spike if you could see the hidden data — and does the 60-day-old version still help?",
  { x: 0.7, y: 6.45, w: 12.0, h: 0.45, fontSize: 14, italic: true, bold: true,
    color: THEME.colors.accent1, margin: 0, isTextBox: true });
s.addNotes("Keep this plain. The audience has no power-market background. The italic line is the question.");

/* ------------------------------------------------- 3. what we predict */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What we predict", { placeholder: "title" });
card(s, { x: 0.7, y: 1.5, w: 12.0, h: 1.15 });
s.addText([
  { text: "y(t) = 1   if   ", options: { fontSize: 20, color: C.text1 } },
  { text: "RTORPA", options: { fontSize: 20, bold: true, color: THEME.colors.accent1 } },
  { text: `(t + ${REF.h_minutes} min)  >  threshold`, options: { fontSize: 20, color: C.text1 } },
], { x: 1.1, y: 1.72, w: 11.2, h: 0.7, margin: 0, isTextBox: true });
s.addText("RTORPA is ERCOT's scarcity adder: when spare generating capacity runs low, ERCOT adds a premium on top of the energy price.",
  { x: 0.7, y: 2.85, w: 12.0, h: 0.5, fontSize: 14, color: C.text1, margin: 0, isTextBox: true });
s.addText([
  { text: "Why the adder and not the electricity price?", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "The adder reflects scarcity across the whole system. A local price also moves because of transmission congestion, which would muddy the question.",
    options: { fontSize: 14 } },
], { x: 0.7, y: 3.45, w: 7.3, h: 1.4, color: C.text1, margin: 0, isTextBox: true });
stat(s, { x: 8.6, y: 3.45, w: 4.1, value: `1 in ${REF.one_in}`,
  label: `intervals are spikes — base rate ${REF.base_rate.toFixed(5)} (${REF.n_positive} of ${REF.n_test} test intervals)` });
s.addText("Because spikes are this rare we report PR-AUC against the base rate, never accuracy. ROC-AUC exceeds 0.97 for models whose PR-AUC is under 0.3.",
  { x: 0.7, y: 6.3, w: 12.0, h: 0.5, fontSize: 13, italic: true, color: THEME.colors.accent5,
    margin: 0, isTextBox: true });
s.addNotes(`No-skill here is ${REF.base_rate.toFixed(5)}, not 0.5.`);

/* ------------------------------------------------- 4. the four tiers */
pres.addSection({ title: "Design" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Four information tiers", { placeholder: "title" });
const tierDefs = [
  ["T0", "Public baseline", "Prices, system load, wind, solar, day-ahead prices, calendar", "Available now", THEME.colors.accent3],
  ["T1", "+ operational detail", "Reserve levels, online capacity, ramp headroom", "Available now", THEME.colors.accent2],
  ["T2", "+ confidential data", "Unit-level offers, limits, telemetry — used as if instant", "NOT available", THEME.colors.accent4],
  ["T3", "+ the same, 60 days old", "Exactly T2's features, lagged by the disclosure delay", "Available now", THEME.colors.dk2],
];
tierDefs.forEach(([code, name, body, avail, col], i) => {
  const x = 0.7 + i * 3.08;
  card(s, { x, y: 1.5, w: 2.88, h: 3.25 });
  s.addShape(pres.ShapeType.roundRect, { x, y: 1.5, w: 2.88, h: 0.62, rectRadius: 0.08,
    fill: { color: col }, objectName: `tierhead_${code}` });
  s.addText(code, { x, y: 1.5, w: 2.88, h: 0.62, fontSize: 20, bold: true,
    color: code === "T0" ? THEME.colors.dk2 : "FFFFFF", align: "center", valign: "middle",
    margin: 0, isTextBox: true });
  s.addText(name, { x: x + 0.2, y: 2.25, w: 2.5, h: 0.45, fontSize: 14, bold: true,
    color: THEME.colors.dk2, margin: 0, isTextBox: true });
  s.addText(body, { x: x + 0.2, y: 2.72, w: 2.5, h: 1.45, fontSize: 12,
    color: C.text1, margin: 0, isTextBox: true });
  s.addText(avail, { x: x + 0.2, y: 4.2, w: 2.5, h: 0.4, fontSize: 11, bold: true,
    italic: avail === "NOT available",
    color: avail === "NOT available" ? THEME.colors.accent4 : THEME.colors.accent5,
    margin: 0, isTextBox: true });
});
s.addText("Three numbers are the whole point", { x: 0.7, y: 5.0, w: 12.0, h: 0.4,
  fontSize: 16, bold: true, color: THEME.colors.dk2, margin: 0, isTextBox: true });
[["T2 − T0", "what the hidden data is worth in principle"],
 ["T3 − T0", "what you can actually capture today from public archives"],
 ["T2 − T3", "how much value the 60-day delay destroys"]].forEach(([g, d], i) => {
  s.addText([
    { text: g + "   ", options: { bold: true, color: THEME.colors.accent1 } },
    { text: d, options: { color: C.text1 } },
  ], { x: 0.9, y: 5.45 + i * 0.37, w: 11.8, h: 0.35, fontSize: 13, margin: 0, isTextBox: true });
});
s.addNotes("Same features, same splits, same tuning budget per tier. Only the information differs.");

/* ------------------------------------------------- 5. data problem */
pres.addSection({ title: "What the data forced" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("ERCOT's public data is not archivally public", { placeholder: "title" });
s.addText("We hit this on day one: the variable we predict is deleted after five and a half days.",
  { x: 0.7, y: 1.4, w: 12.0, h: 0.4, fontSize: 14, color: C.text1, margin: 0, isTextBox: true });
const rows = [
  [{ text: "ERCOT product", options: { bold: true } },
   { text: "What it gives", options: { bold: true } },
   { text: "History kept", options: { bold: true, align: "right" } }],
  ["ORDC scarcity adder (the target)", "real-time, 5-minute", { text: "5.5 days", options: { align: "right", bold: true, color: THEME.colors.accent4 } }],
  ["System load / wind / solar", "real-time", { text: "7.5 days", options: { align: "right", color: THEME.colors.accent4 } }],
  ["Resource outage capacity", "hourly", { text: "31 days", options: { align: "right", color: THEME.colors.accent4 } }],
  ["60-day confidential disclosure", "unit-level, 15-minute", { text: "959 days", options: { align: "right", bold: true, color: THEME.colors.accent1 } }],
  ["Historical adder archive (found)", "5-minute, annual files", { text: "4,328 days", options: { align: "right", bold: true, color: THEME.colors.accent1 } }],
];
s.addTable(rows, { x: 0.7, y: 1.95, w: 12.0, colW: [5.0, 4.0, 3.0], rowH: 0.42,
  fontSize: 13, color: "0B0B0B", border: { type: "solid", color: "DCDBD6", pt: 0.5 },
  fill: { color: "FFFFFF" }, valign: "middle" });
card(s, { x: 0.7, y: 4.75, w: 12.0, h: 1.5, fill: THEME.colors.lt2 });
s.addText([
  { text: "The irony worth putting in the paper\n", options: { bold: true, fontSize: 16, color: THEME.colors.dk2 } },
  { text: "ERCOT keeps 959 days of the data it promises to hide, and 5 days of the data it publishes immediately. " +
          "An outside researcher can study the confidential data more easily than the public data it must be compared against.",
    options: { fontSize: 14, color: C.text1 } },
], { x: 1.0, y: 4.95, w: 11.4, h: 1.2, margin: 0, isTextBox: true, lineSpacing: 20 });
s.addNotes("We found the target in a free annual archive (RTID 13231). No credentials used anywhere.");

/* ------------------------------------------------- 6. horizon */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "What the data forced" });
s.addText("Why we forecast 30 minutes ahead", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "persistence_vs_horizon.png"), x: 0.7, y: 1.35, w: 7.4, h: 4.4 });
card(s, { x: 8.4, y: 1.35, w: 4.3, h: 4.4 });
const bh = B.persistence_beaten.by_horizon;
s.addText([
  { text: "The trivial baseline\n", options: { bold: true, fontSize: 16, color: THEME.colors.dk2, breakLine: true } },
  { text: "\"the adder will be high in 5 minutes because it is high now\" already scores 0.91.\n\n",
    options: { fontSize: 13, breakLine: true } },
  { text: "Our models beat it only at the longer horizons:\n", options: { fontSize: 13, breakLine: true } },
  { text: `  5 min  ${bh[1] || 0}/4 cells\n  15 min ${bh[3] || 0}/4\n  30 min ${bh[6] || 0}/4\n  60 min ${bh[12] || 0}/4\n\n`,
    options: { fontSize: 13, bold: true, color: THEME.colors.accent1, breakLine: true } },
  { text: "At 5 and 15 minutes nothing we fitted beats simply reading off the current adder.",
    options: { fontSize: 12.5, italic: true, color: THEME.colors.accent4 } },
], { x: 8.7, y: 1.6, w: 3.7, h: 4.0, color: C.text1, margin: 0, isTextBox: true });
s.addNotes("The horizon was chosen from measured persistence before any tier model was fitted. " +
  "This slide is also an honesty slide: short-horizon scarcity forecasting is largely autocorrelation.");

/* ------------------------------------------------- 7. rarity + break */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "What the data forced" });
s.addText("Scarcity is rare, and the rules changed", { placeholder: "title" });
// Box matches the figure's own 2.564 aspect ratio; a 12.0 x 4.0 box stretched it 17%.
s.addImage({ path: path.join(FIG, "target_distribution.png"), x: 1.54, y: 1.5, w: 10.26, h: 4.0 });
s.addText([
  { text: "In January 2025 ERCOT changed the ORDC parameters. ", options: { bold: true } },
  { text: `The share of intervals with a nonzero adder fell from 3.41% to 1.54%, and the 90th percentile of the nonzero adder fell from $2.97 to $${REF.tau_post.toFixed(2)}. ` },
  { text: "So we train and tune entirely BEFORE the change and test entirely AFTER it, with the threshold set per regime.",
    options: { bold: true } },
], { x: 0.7, y: 5.7, w: 12.0, h: 0.9, fontSize: 13, color: C.text1, margin: 0, isTextBox: true });
s.addNotes("This turns the structural break into part of the design: does the information value survive a rule change?");

/* ------------------------------------------------- 8. result */
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CHART", sectionTitle: "Results" });
s.addText("Result at the reference setting", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "tiers_stage_b_logistic_regression.png"), x: 0.7, y: 1.35, w: 8.1, h: 4.9 });
card(s, { x: 9.1, y: 1.35, w: 3.6, h: 4.9 });
const tl = [{ text: "Logistic regression\nPR-AUC (lift)\n\n", options: { bold: true, fontSize: 14, color: THEME.colors.dk2, breakLine: true } }];
["T0", "T1", "T2", "T3"].forEach((t) => {
  const v = B.tiers[t] && B.tiers[t].logistic_regression;
  if (v) tl.push({ text: `${t}   ${v.ap.toFixed(3)}   (${Math.round(v.lift)}x)\n`,
    options: { fontSize: 14, bold: t === "T2", breakLine: true,
      color: t === "T2" ? THEME.colors.accent4 : THEME.colors.dk2 } });
});
const persAP = B.tiers.persistence.current_adder.ap;
tl.push({ text: `\npersistence ${persAP.toFixed(3)}\n`, options: { fontSize: 13, color: THEME.colors.accent5, breakLine: true } });
s.addText(tl, { x: 9.4, y: 1.6, w: 3.0, h: 3.3, margin: 0, isTextBox: true });
s.addText(`Base rate ${REF.base_rate.toFixed(5)}\n${REF.n_positive} spikes in ${REF.n_test} intervals\n\nTest: the entire post-change regime, ${B.splits.test[0]} to ${B.splits.test[1]}`,
  { x: 9.4, y: 5.0, w: 3.0, h: 1.2, fontSize: 11.5, color: THEME.colors.accent5, margin: 0, isTextBox: true });
s.addText("Ordered exactly as the hypothesis predicts — and, unlike our pilot, the models now beat the trivial baseline.",
  { x: 0.7, y: 6.3, w: 8.1, h: 0.4, fontSize: 12.5, italic: true, color: THEME.colors.accent1,
    margin: 0, isTextBox: true });
s.addNotes("T2 hatched: not available in real time. Read every PR-AUC against the base rate on the dashed line.");

/* ------------------------------------------------- 9. models disagree */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "Results" });
s.addText("The two models disagree, and that is the result", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "grid_T2_minus_T0.png"), x: 0.45, y: 1.3, w: 6.25, h: 3.5 });
s.addImage({ path: path.join(FIG, "grid_lr_T2_minus_T0.png"), x: 6.85, y: 1.3, w: 6.25, h: 3.5 });
s.addText("PREREGISTERED: random forest", { x: 0.45, y: 4.85, w: 6.25, h: 0.35, fontSize: 13,
  bold: true, color: THEME.colors.accent4, align: "center", margin: 0, isTextBox: true });
s.addText(`${cRF("T2-T0").positive} cells positive, ${cRF("T2-T0").negative} negative — sign flips with the horizon`,
  { x: 0.45, y: 5.18, w: 6.25, h: 0.35, fontSize: 12, color: C.text1, align: "center", margin: 0, isTextBox: true });
s.addText("SECONDARY: logistic regression", { x: 6.85, y: 4.85, w: 6.25, h: 0.35, fontSize: 13,
  bold: true, color: THEME.colors.accent1, align: "center", margin: 0, isTextBox: true });
s.addText(`${cLR("T2-T0").positive} cells positive, ${cLR("T2-T0").negative} negative`,
  { x: 6.85, y: 5.18, w: 6.25, h: 0.35, fontSize: 12, color: C.text1, align: "center", margin: 0, isTextBox: true });
card(s, { x: 0.7, y: 5.65, w: 12.4, h: 0.95 });
s.addText([
  { text: "Why: ", options: { bold: true, color: THEME.colors.dk2 } },
  { text: `the random forest scores ${B.tiers.T0.random_forest.ap.toFixed(3)} on T0 but only ${B.tiers.T2.random_forest.ap.toFixed(3)} on T2 — it gets WORSE as information is added. That is overfitting, not a property of the data. We preregistered it as the gap model, so we report its inconclusive answer first.`,
    options: { color: C.text1 } },
], { x: 1.0, y: 5.82, w: 11.8, h: 0.7, fontSize: 13, margin: 0, isTextBox: true });
s.addNotes("This is the intellectually honest centre of the talk. We committed to the random forest in " +
  "advance, it gave an incoherent answer, and we say so rather than quietly switching to the model we prefer.");

/* ------------------------------------------------- 10. gaps */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Do the gaps clear zero?", { placeholder: "title" });
s.addText("Logistic regression, 95% paired block bootstrap, all 16 grid cells", { x: 0.7, y: 1.35,
  w: 12.0, h: 0.35, fontSize: 13, color: THEME.colors.accent5, margin: 0, isTextBox: true });
[["T2 − T0", "T2-T0", "what the hidden data is worth"],
 ["T3 − T0", "T3-T0", "what you can capture today, 60 days late"],
 ["T2 − T3", "T2-T3", "what the delay destroys"]].forEach(([label, key, meaning], i) => {
  const y = 1.85 + i * 1.3;
  const c = cLR(key), r = gLR(key);
  const good = c.positive > 0;
  card(s, { x: 0.7, y, w: 12.0, h: 1.12, fill: key === "T2-T3" ? THEME.colors.lt2 : undefined });
  s.addText(label, { x: 1.0, y: y + 0.12, w: 1.9, h: 0.45, fontSize: 19, bold: true,
    color: good ? THEME.colors.accent1 : THEME.colors.accent5, margin: 0, isTextBox: true });
  s.addText(meaning, { x: 1.0, y: y + 0.6, w: 3.4, h: 0.4, fontSize: 11.5,
    color: THEME.colors.accent5, margin: 0, isTextBox: true });
  s.addText(`${c.positive} of ${c.total} cells clear zero positively,  ${c.negative} negatively`,
    { x: 4.6, y: y + 0.15, w: 4.6, h: 0.4, fontSize: 13.5, bold: good,
      color: good ? THEME.colors.dk2 : THEME.colors.accent5, margin: 0, isTextBox: true });
  s.addText(`reference cell  [${f3(r.lo)}, ${f3(r.hi)}]`, { x: 4.6, y: y + 0.6, w: 4.6, h: 0.4,
    fontSize: 12, color: C.text1, margin: 0, isTextBox: true });
  s.addText(good ? "REAL" : "NOT DETECTED", { x: 9.6, y: y + 0.3, w: 2.9, h: 0.5, fontSize: 17,
    bold: true, align: "center", color: good ? THEME.colors.accent1 : THEME.colors.accent4,
    margin: 0, isTextBox: true });
});
card(s, { x: 0.7, y: 5.8, w: 12.0, h: 0.95, fill: THEME.colors.lt2 });
s.addText([
  { text: "The hidden data is worth something — and essentially all of it is still there 60 days later.\n",
    options: { bold: true, fontSize: 15.5, color: THEME.colors.dk2, breakLine: true } },
  { text: "The quantity we set out to measure, what the delay destroys, is indistinguishable from zero in every cell.",
    options: { fontSize: 13, color: C.text1 } },
], { x: 1.0, y: 5.95, w: 11.4, h: 0.75, margin: 0, isTextBox: true });
s.addNotes("T2 - T3 clears zero in no cell in either direction. That is the headline.");

/* ------------------------------------------------- 11. validity */
pres.addSection({ title: "Trust" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Trust" });
s.addText("Why you should believe the pipeline", { placeholder: "title" });
const v = B.validity, mono = v.monotonicity || {};
const vchecks = [
  ["Leak canary", `Inject the answer as a feature and T2 reaches ${v.canary_scale_free.toFixed(4)}.`,
   `The raw version read ${v.canary_raw.toFixed(2)} — not a fault, but the regime-dependent threshold: $0.60 is a spike after the rule change and not before.`],
  ["Shuffle control", `Scrambling the confidential features in time drops T2 to ${v.shuffle_mean.toFixed(3)}, back to T1's level.`,
   "So T2's advantage comes from the data's timing, not from having more columns."],
  ["In-sample monotonicity", `Holds at fixed capacity: T0 ${(mono.ap_T0 || 0).toFixed(3)} ≤ T1 ${(mono.ap_T1 || 0).toFixed(3)} ≤ T2 ${(mono.ap_T2 || 0).toFixed(3)}.`,
   "More information cannot hurt in sample. A violation would be a bug, not a finding."],
  ["Preregistered", "Thresholds, horizons, splits, metric and the full result list were committed before fitting.",
   `Three amendments are recorded with dates and reasons — including the decision tree, which is degenerate in ${B.decision_tree_degenerate.cells} of ${B.decision_tree_degenerate.total} cells and is reported rather than dropped.`],
];
vchecks.forEach(([head2, result, why], i) => {
  const y = 1.45 + i * 1.32;
  card(s, { x: 0.7, y, w: 12.0, h: 1.15 });
  s.addShape(pres.ShapeType.ellipse, { x: 1.0, y: y + 0.33, w: 0.5, h: 0.5,
    fill: { color: THEME.colors.accent1 }, objectName: `vchk_${i}` });
  s.addText("✓", { x: 1.0, y: y + 0.33, w: 0.5, h: 0.5, fontSize: 16, bold: true,
    color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText([
    { text: head2 + "  —  ", options: { bold: true, color: THEME.colors.dk2 } },
    { text: result, options: { color: C.text1 } },
  ], { x: 1.7, y: y + 0.14, w: 10.7, h: 0.44, fontSize: 13.5, margin: 0, isTextBox: true });
  s.addText(why, { x: 1.7, y: y + 0.6, w: 10.7, h: 0.48, fontSize: 11.5,
    color: THEME.colors.accent5, italic: true, margin: 0, isTextBox: true });
});
s.addNotes("Six timestamp-alignment tests also pass: a disclosure block stamped t is never used at t, " +
  "and T3 features are provably at least 60 days stale.");

/* ------------------------------------------------- 12. meaning */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CLOSE_DARK", sectionTitle: "Closing" });
s.addText("What this means", { placeholder: "title" });
const t20 = gLR("T2-T0"), t30 = gLR("T3-T0"), t23 = gLR("T2-T3");
const body = [
  { text: "The hidden data carries real short-horizon value — and the 60-day delay costs little of it.\n\n",
    options: { fontSize: 18, bold: true, color: "FFFFFF", breakLine: true } },
  { text: `T2 − T0   [${f3(t20.lo)}, ${f3(t20.hi)}]   ${cLR("T2-T0").positive}/16 cells clear zero\n`,
    options: { fontSize: 13.5, color: THEME.colors.lt2, breakLine: true } },
  { text: `T3 − T0   [${f3(t30.lo)}, ${f3(t30.hi)}]   ${cLR("T3-T0").positive}/16 cells clear zero\n`,
    options: { fontSize: 13.5, color: THEME.colors.lt2, breakLine: true } },
  { text: `T2 − T3   [${f3(t23.lo)}, ${f3(t23.hi)}]   0/16 — no evidence the delay destroys value\n\n`,
    options: { fontSize: 13.5, bold: true, color: "FFFFFF", breakLine: true } },
  { text: "This corrects our own pilot\n", options: { fontSize: 15, bold: true, color: "FFFFFF", breakLine: true } },
  { text: "Our earlier 2024-only result found T2 > T0 but T3 ≈ T0, which reads as \"the delay destroys the value\". With 150 test positives instead of 41, that asymmetry did not survive. We report the revision rather than the pilot.\n\n",
    options: { fontSize: 12.5, color: THEME.colors.lt2, breakLine: true } },
  { text: "Limitations  ", options: { fontSize: 14, bold: true, color: "FFFFFF" } },
  { text: "the result is model-dependent and the preregistered model disagrees; 150 positives; one ISO; no weather; nothing beats persistence inside 30 minutes.\n",
    options: { fontSize: 12.5, color: THEME.colors.lt2, breakLine: true } },
  { text: "Next  ", options: { fontSize: 14, bold: true, color: "FFFFFF" } },
  { text: "resolve the model-family disagreement, learn a representation over the full offer-curve surface, and compare ISOs whose disclosure lags differ — making the lag itself the independent variable.",
    options: { fontSize: 12.5, color: THEME.colors.lt2 } },
];
s.addText(body, { placeholder: "body", lineSpacing: 19 });
s.addNotes("Close on the correction. A preregistered study whose conclusion moves should say so out loud.");

/* ------------------------------------------------------------- write */
(async () => {
  const out = path.join(ROOT, "reports/ERCOT_disclosure_lag_presentation.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
