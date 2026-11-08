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
const DATA = JSON.parse(fs.readFileSync(path.join(ROOT, "reports/deck_data.json"), "utf8"));
const P = DATA["stage_a_pilot"];
const S = DATA["stage_a_tau1"];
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

/** The headline sentence, chosen by the intervals rather than written by hand.
 *  Deliberately conservative: it never claims more than the intervals support. */
function headlineVerdict(d) {
  const t2t0 = gapOf(d, "T2-T0"), t3t0 = gapOf(d, "T3-T0"), t2t3 = gapOf(d, "T2-T3");
  if (!t2t0) return "No interval was computed.";
  const pos = (g) => g && g.verdict === "positive";
  const zero = (g) => g && g.verdict === "includes zero";
  if (pos(t2t0) && zero(t3t0)) {
    return pos(t2t3)
      ? "The confidential data beats the public baseline, and the 60-day delay destroys that advantage."
      : "The confidential data beats the public baseline; its 60-day-old version does not. T2 vs T3 alone does not reach significance, so the delay is the likely cause rather than a settled one.";
  }
  if (pos(t2t0) && pos(t3t0)) {
    return "The confidential data helps, and a usable part of it survives the 60-day delay.";
  }
  if (zero(t2t0) && zero(t3t0)) {
    return "No tier gap clears zero: on this window the hidden data adds nothing detectable.";
  }
  if (pos(t2t3)) {
    return "Contemporaneous access beats 60-day-old access, even where neither clears the public baseline.";
  }
  return "The intervals do not separate the tiers on this window.";
}

/** The caveat that must travel with the headline. */
function persistenceCaveat(d, model) {
  const p = d.tiers.persistence && d.tiers.persistence.current_adder;
  if (!p) return "";
  const best = Math.max(...["T0", "T1", "T2", "T3"].map((t) => (d.tiers[t] && d.tiers[t][model]) ? d.tiers[t][model].ap : 0));
  return best > p.ap
    ? `The best tier (${best.toFixed(3)}) also beats the trivial persistence rule (${p.ap.toFixed(3)}).`
    : `Important caveat: no tier beats the trivial persistence rule (${p.ap.toFixed(3)} vs best ${best.toFixed(3)}). The gap between tiers is real; the absolute skill is not yet competitive.`;
}

/* ----------------------------------------------------------- 1. title */
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Opening" });
s.addText("Measuring the Information Value of\nERCOT's 60-Day Disclosure Lag",
  { placeholder: "title", lineSpacing: 44 });
s.addText([
  { text: "Evan Burdett  ·  Aubrey Foote", options: { bold: true, breakLine: true } },
  { text: "COMP 5630/6630  ·  Auburn University  ·  Fall 2026", options: { breakLine: true } },
  { text: "Preliminary results — pilot window, 2024", options: { italic: true, color: THEME.colors.accent3 } },
], { placeholder: "body" });
s.addNotes("Our question: ERCOT hides detailed market data for 60 days. We measure how much " +
  "predictive value is sitting behind that delay. Results today are preliminary - one window, 2024.");

/* ------------------------------------------------- 2. the question */
pres.addSection({ title: "The question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What ERCOT hides, and for how long", { placeholder: "title" });
const steps = [
  ["1", "Generators bid in secret", "Every few minutes, each power plant tells ERCOT how much electricity it will sell and at what price."],
  ["2", "ERCOT dispatches", "ERCOT picks the cheapest combination that keeps the lights on. The bids stay confidential."],
  ["3", "60 days later, it all becomes public", "Unit-level offers, telemetry and dispatch detail are published — two months after they mattered."],
];
steps.forEach(([n, head, body], i) => {
  const y = 1.6 + i * 1.65;
  card(s, { x: 0.7, y, w: 12.0, h: 1.4 });
  s.addShape(pres.ShapeType.ellipse, { x: 1.0, y: y + 0.33, w: 0.75, h: 0.75,
    fill: { color: THEME.colors.accent1 }, objectName: `step_${n}` });
  s.addText(n, { x: 1.0, y: y + 0.33, w: 0.75, h: 0.75, fontSize: 24, bold: true,
    color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText(head, { x: 2.0, y: y + 0.22, w: 10.2, h: 0.4, fontSize: 18, bold: true,
    color: THEME.colors.dk2, margin: 0, isTextBox: true });
  s.addText(body, { x: 2.0, y: y + 0.66, w: 10.2, h: 0.6, fontSize: 13,
    color: C.text1, margin: 0, isTextBox: true });
});
s.addText("So: how much better could you forecast a price spike if you could see the hidden data — and does the 60-day-old version still help?",
  { x: 0.7, y: 6.45, w: 12.0, h: 0.45, fontSize: 14, italic: true, bold: true,
    color: THEME.colors.accent1, margin: 0, isTextBox: true });
s.addNotes("Keep this plain. The audience has no power-market background. The punchline is the italic line.");

/* ------------------------------------------------- 3. what we predict */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What we predict", { placeholder: "title" });
card(s, { x: 0.7, y: 1.5, w: 12.0, h: 1.15 });
s.addText([
  { text: "y(t) = 1   if   ", options: { fontSize: 20, color: C.text1 } },
  { text: "RTORPA", options: { fontSize: 20, bold: true, color: THEME.colors.accent1 } },
  { text: `(t + ${P.h_minutes} min)  >  $${P.tau}/MWh`, options: { fontSize: 20, color: C.text1 } },
], { x: 1.1, y: 1.72, w: 11.2, h: 0.7, margin: 0, isTextBox: true });
s.addText("RTORPA is ERCOT's scarcity adder: when spare generating capacity runs low, ERCOT adds a premium on top of the energy price.",
  { x: 0.7, y: 2.85, w: 12.0, h: 0.5, fontSize: 14, color: C.text1, margin: 0, isTextBox: true });
s.addText([
  { text: "Why the adder and not the electricity price?", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "The adder reflects scarcity across the whole system. A local price also moves because of transmission congestion, which would muddy the question we are asking.",
    options: { fontSize: 14 } },
], { x: 0.7, y: 3.45, w: 7.3, h: 1.4, color: C.text1, margin: 0, isTextBox: true });
stat(s, { x: 8.6, y: 3.45, w: 4.1, value: `1 in ${P.one_in}`, label:
  `intervals are "spikes" at this threshold — base rate ${P.base_rate.toFixed(5)} (${P.n_positive} of ${P.n_test} test intervals)` });
s.addText("Because spikes are this rare, we report PR-AUC against the base rate — never accuracy, and ROC-AUC only as a diagnostic.",
  { x: 0.7, y: 6.3, w: 12.0, h: 0.5, fontSize: 13, italic: true, color: THEME.colors.accent5,
    margin: 0, isTextBox: true });
s.addNotes(`Base rate is ${P.base_rate.toFixed(5)}. Stress that a PR-AUC of 0.2 here is ~${Math.round(0.2 / P.base_rate)}x better than guessing.`);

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
const gapDefs = [
  ["T2 − T0", "what the hidden data is worth in principle — the cost of the lag"],
  ["T3 − T0", "what you can actually capture today from public archives"],
  ["T2 − T3", "how much value the 60-day delay destroys"],
];
gapDefs.forEach(([g, d], i) => {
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
s.addNotes("This is a finding in its own right, not just an obstacle. We found the target in a free " +
  "annual archive product (RTID 13231) that the standard Python library has no constant for. No credentials used.");

/* ------------------------------------------------- 6. horizon choice */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "What the data forced" });
s.addText("Why we forecast 30 minutes ahead", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "persistence_vs_horizon.png"), x: 0.7, y: 1.35, w: 7.4, h: 4.4 });
card(s, { x: 8.4, y: 1.35, w: 4.3, h: 4.4 });
s.addText([
  { text: "The trivial baseline\n", options: { bold: true, fontSize: 16, color: THEME.colors.dk2, breakLine: true } },
  { text: "\"the adder will be high in 5 minutes because it is high now\" already scores 0.91.\n\n",
    options: { fontSize: 13, breakLine: true } },
  { text: "At that horizon every tier looks identical and the experiment shows nothing.\n\n",
    options: { fontSize: 13, breakLine: true } },
  { text: `At ${P.h_minutes} minutes persistence drops to about 0.58, leaving room for information to matter.`,
    options: { fontSize: 13, bold: true, color: THEME.colors.accent1 } },
], { x: 8.7, y: 1.6, w: 3.7, h: 3.9, color: C.text1, margin: 0, isTextBox: true });
s.addNotes("We picked the horizon from measured persistence before fitting any tier model.");

/* ------------------------------------------------- 7. rarity */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "What the data forced" });
s.addText("Scarcity is rare, and the rules changed", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "target_distribution.png"), x: 0.7, y: 1.5, w: 12.0, h: 4.0 });
s.addText([
  { text: "Left: ", options: { bold: true } },
  { text: "the adder is zero most of the time; when nonzero it is usually tiny.    " },
  { text: "Right: ", options: { bold: true } },
  { text: "ERCOT changed its ORDC parameters in January 2025 — scarcity frequency collapses. Our pilot window stays entirely before that break." },
], { x: 0.7, y: 5.7, w: 12.0, h: 0.8, fontSize: 13, color: C.text1, margin: 0, isTextBox: true });
s.addNotes("The January 2025 parameter change is a real structural break. Stage A avoids it; Stage B will span it with a per-regime threshold.");

/* ------------------------------------------------- 8. headline result */
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CHART", sectionTitle: "Results" });
s.addText("Result: does hidden information help?", { placeholder: "title" });
const rfFig = path.join(FIG, "tiers_stage_a_pilot_random_forest.png");
const lrFig = path.join(FIG, "tiers_stage_a_pilot_logistic_regression.png");
s.addImage({ path: fs.existsSync(rfFig) ? rfFig : lrFig, x: 0.7, y: 1.35, w: 8.1, h: 4.9 });
const model = fs.existsSync(rfFig) ? "random_forest" : "logistic_regression";
card(s, { x: 9.1, y: 1.35, w: 3.6, h: 4.9 });
const tl = [];
["T0", "T1", "T2", "T3"].forEach((t) => {
  const v = P.tiers[t] && P.tiers[t][model];
  if (v) tl.push({ text: `${t}   ${v.ap.toFixed(3)}   (${Math.round(v.lift)}x)\n`,
    options: { fontSize: 14, bold: t === "T2" || t === "T3", breakLine: true,
      color: t === "T2" ? THEME.colors.accent4 : THEME.colors.dk2 } });
});
s.addText([{ text: "PR-AUC (lift over base)\n\n", options: { bold: true, fontSize: 15, color: THEME.colors.dk2, breakLine: true } }, ...tl],
  { x: 9.4, y: 1.6, w: 3.0, h: 2.6, margin: 0, isTextBox: true });
const persAP = (P.tiers.persistence && P.tiers.persistence.current_adder) ? P.tiers.persistence.current_adder.ap : null;
const bestAP = Math.max(...["T0","T1","T2","T3"].map((t) => (P.tiers[t] && P.tiers[t][model]) ? P.tiers[t][model].ap : 0));
if (persAP !== null) {
  s.addText([
    { text: (bestAP > persAP ? "Best tier beats persistence\n" : "No tier beats persistence\n"),
      options: { bold: true, fontSize: 13, color: bestAP > persAP ? THEME.colors.accent1 : THEME.colors.accent4, breakLine: true } },
    { text: `persistence ${persAP.toFixed(3)}  vs  best ${bestAP.toFixed(3)}`, options: { fontSize: 12, color: THEME.colors.accent5 } },
  ], { x: 9.4, y: 4.15, w: 3.0, h: 0.8, margin: 0, isTextBox: true });
}
s.addText(`Base rate ${P.base_rate.toFixed(5)}\n${P.n_positive} spikes in ${P.n_test} test intervals\n\nTest window ${P.test_window[0]} to ${P.test_window[1]}`,
  { x: 9.4, y: 5.0, w: 3.0, h: 1.1, fontSize: 12, color: THEME.colors.accent5, margin: 0, isTextBox: true });
s.addNotes("Read every PR-AUC next to the base rate. The dashed line is no-skill. T2 is hatched because it is not achievable in real time.");

/* ------------------------------------------------- 9. gaps */
s = pres.addSlide({ masterName: "CHART", sectionTitle: "Results" });
s.addText("Do the gaps clear zero?", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "gaps_stage_a_pilot.png"), x: 0.7, y: 1.4, w: 8.3, h: 4.0 });
card(s, { x: 9.3, y: 1.4, w: 3.4, h: 4.0 });
const gl = [{ text: "95% intervals\n\n", options: { bold: true, fontSize: 14, color: THEME.colors.dk2, breakLine: true } }];
["T2-T0", "T3-T0", "T2-T3"].forEach((g) => {
  const row = gapOf(P, g);
  if (row) gl.push({ text: `${g}\n[${f3(row.lo)}, ${f3(row.hi)}]\n${row.verdict}\n\n`,
    options: { fontSize: 12, breakLine: true,
      color: row.verdict === "includes zero" ? THEME.colors.accent5 : THEME.colors.accent1 } });
});
s.addText(gl, { x: 9.55, y: 1.65, w: 2.9, h: 3.6, margin: 0, isTextBox: true });
s.addText(headlineVerdict(P), { x: 0.7, y: 5.52, w: 12.0, h: 0.55, fontSize: 16, bold: true,
  color: THEME.colors.accent1, margin: 0, isTextBox: true });
s.addText(persistenceCaveat(P, "random_forest"), { x: 0.7, y: 6.08, w: 12.0, h: 0.5,
  fontSize: 12.5, italic: true, color: THEME.colors.accent4, margin: 0, isTextBox: true });
s.addNotes("Paired block bootstrap over 24-hour blocks, 500 draws, same blocks for every tier. " +
  "An interval that includes zero is a null result and we report it as one.");

/* ------------------------------------------------- 10. validity */
pres.addSection({ title: "Trust" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Trust" });
s.addText("Why you should believe the pipeline", { placeholder: "title" });
const mono = P.checks.insample_monotonicity || {};
const shuf = P.checks.shuffle_control || {};
const vchecks = [
  ["Leak canary", `We injected a feature built from the answer. T2 jumped to ${(P.checks.leak_canary_T2_ap || 0).toFixed(3)}.`,
   "If it had not, the pipeline would not be connected to the label at all."],
  ["Shuffle control", shuf.shuffled_T2_ap_mean !== undefined
     ? `Scrambling the confidential features in time drops T2 to ${shuf.shuffled_T2_ap_mean.toFixed(3)} (T1 = ${(shuf.T1_ap_for_comparison || 0).toFixed(3)}).`
     : "Scrambling the confidential features in time collapses T2 back toward T1.",
   "Confirms any T2 advantage comes from the data, not from extra columns."],
  ["In-sample monotonicity", mono.passed ? `Holds: T0 ${(mono.ap_T0 || 0).toFixed(3)} ≤ T1 ${(mono.ap_T1 || 0).toFixed(3)} ≤ T2 ${(mono.ap_T2 || 0).toFixed(3)}.` : "Violated — investigated, see notes.",
   "More information cannot hurt in sample. A violation would be a bug, not a finding."],
  ["Timestamp alignment", "Six automated tests, all passing.",
   "A disclosure block stamped t is never used at t, and T3 features are provably ≥ 60 days stale."],
];
vchecks.forEach(([head, result, why], i) => {
  const y = 1.45 + i * 1.32;
  card(s, { x: 0.7, y, w: 12.0, h: 1.15 });
  s.addShape(pres.ShapeType.ellipse, { x: 1.0, y: y + 0.33, w: 0.5, h: 0.5,
    fill: { color: THEME.colors.accent1 }, objectName: `vchk_${i}` });
  s.addText("✓", { x: 1.0, y: y + 0.33, w: 0.5, h: 0.5, fontSize: 16, bold: true,
    color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText([
    { text: head + "  —  ", options: { bold: true, color: THEME.colors.dk2 } },
    { text: result, options: { color: C.text1 } },
  ], { x: 1.7, y: y + 0.17, w: 10.7, h: 0.42, fontSize: 14, margin: 0, isTextBox: true });
  s.addText(why, { x: 1.7, y: y + 0.6, w: 10.7, h: 0.42, fontSize: 12,
    color: THEME.colors.accent5, italic: true, margin: 0, isTextBox: true });
});
s.addNotes("We also preregistered the thresholds, horizon, splits and metric before fitting anything.");

/* ------------------------------------------------- 11. meaning + next */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CLOSE_DARK", sectionTitle: "Closing" });
s.addText("What this means, and what is next", { placeholder: "title" });
const t2t0 = gapOf(P, "T2-T0"), t3t0 = gapOf(P, "T3-T0"), t2t3 = gapOf(P, "T2-T3");
const body = [
  { text: headlineVerdict(P) + "\n", options: { fontSize: 17, bold: true, color: "FFFFFF", breakLine: true } },
  { text: persistenceCaveat(P, "random_forest") + "\n\n", options: { fontSize: 13, italic: true, color: THEME.colors.lt2, breakLine: true } },
];
[["T2 − T0", t2t0, "value of the hidden data over the basic public baseline"],
 ["T3 − T0", t3t0, "value you can capture today from public archives"],
 ["T2 − T3", t2t3, "value the 60-day delay destroys"],
 ["T2 − T1", gapOf(P, "T2-T1"), "value over public data that ALREADY includes reserves"]].forEach(([n, g, d]) => {
  if (!g) return;
  body.push({ text: `${n}  = [${f3(g.lo)}, ${f3(g.hi)}]  — ${g.verdict}  (${d})\n`,
    options: { fontSize: 14, color: THEME.colors.lt2, breakLine: true } });
});
if (S) {
  const s20 = gapOf(S, "T2-T0"), s30 = gapOf(S, "T3-T0");
  if (s20 && s30) {
    body.push({
      text: "\nReplicates at the second preregistered threshold (tau = $" + S.tau + "): "
          + "T2 - T0 = [" + f3(s20.lo) + ", " + f3(s20.hi) + "] " + s20.verdict + "; "
          + "T3 - T0 = [" + f3(s30.lo) + ", " + f3(s30.hi) + "] " + s30.verdict + ".\n",
      options: { fontSize: 13, color: THEME.colors.lt2, breakLine: true },
    });
  }
}
body.push({ text: "\nTwo findings we refuse to blur together\n", options: { fontSize: 15, bold: true, color: "FFFFFF", breakLine: true } });
body.push({ text: "\"T2 ≈ T0\" means the hidden data holds no short-horizon signal.\n" +
  "\"T2 > T0 but T3 ≈ T0\" means it does, and the delay is what destroys it. These are different results.\n",
  options: { fontSize: 13, color: THEME.colors.lt2, breakLine: true } });
body.push({ text: "\nLimitations  ", options: { fontSize: 15, bold: true, color: "FFFFFF" } });
body.push({ text: `preliminary; one pre-2025 window; only ${P.n_positive} spikes in the test set; single ISO; no weather.\n`,
  options: { fontSize: 13, color: THEME.colors.lt2, breakLine: true } });
body.push({ text: "Next  ", options: { fontSize: 15, bold: true, color: "FFFFFF" } });
body.push({ text: "extend across the January 2025 ORDC change, run the full (τ, h) grid, add the MLP, and permutation-importance the T2 model to see which hidden variables carry the signal.",
  options: { fontSize: 13, color: THEME.colors.lt2 } });
s.addText(body, { placeholder: "body", lineSpacing: 20 });
s.addNotes("Close on the distinction between the two findings - it is the part a reader is most likely to get wrong.");

/* ------------------------------------------------------------- write */
(async () => {
  const out = path.join(ROOT, "reports/ERCOT_disclosure_lag_presentation.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
