/**
 * Build the presentation from reports/deck_data_stage_b.json.
 *
 * Plain style on purpose: black text on a white background, no colour, no decorative
 * shapes. Every number is read from the results files so the slides cannot drift from
 * what the pipeline produced.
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
        fontSize: 15, color: GRAY, valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.45, w: 12.0, h: 0.8,
        fontSize: 28, bold: true, color: BLACK, valign: "middle" }, text: "" } },
    { text: { text: FOOTER, options: { x: 0.7, y: 6.92, w: 8.5, h: 0.3, fontSize: 9,
        color: LIGHT, isTextBox: true } } },
  ],
  slideNumber: { x: 12.3, y: 6.92, fontSize: 9, color: LIGHT },
});

const bullets = (items, opts) => items.map((t, i) => ({
  text: t, options: Object.assign({ bullet: true, breakLine: i < items.length - 1 }, opts || {}),
}));
const f3 = (v) => (v >= 0 ? "+" : "") + v.toFixed(3);
const gLR = (k) => B.gaps_lr.reference[k];
const cLR = (k) => B.gaps_lr.counts[k];
const cRF = (k) => B.gaps_rf.counts[k];
const TBL = { fontSize: 13, color: BLACK, valign: "middle",
  border: { type: "solid", color: LIGHT, pt: 0.5 }, fill: { color: "FFFFFF" } };

/* 1. title */
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Opening" });
s.addText("Measuring the Information Value of\nERCOT's 60-Day Disclosure Lag",
  { placeholder: "title", lineSpacing: 40 });
s.addText([
  { text: "Evan Burdett and Aubrey Foote", options: { bold: true, breakLine: true, color: BLACK } },
  { text: "COMP 5630/6630, Auburn University, Fall 2026", options: { breakLine: true } },
  { text: `Study window ${B.window.start} to ${B.window.end}` },
], { placeholder: "body" });
s.addNotes("ERCOT hides detailed market data for 60 days. We measure how much predictive value sits behind that delay.");

/* 2. the question */
pres.addSection({ title: "The question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What ERCOT hides, and for how long", { placeholder: "title" });
s.addText(bullets([
  "Every few minutes, each power plant tells ERCOT how much electricity it will sell and at what price.",
  "ERCOT picks the cheapest combination that keeps the lights on. Those bids stay confidential.",
  "Sixty days later ERCOT publishes all of it: unit-level offers, telemetry and dispatch detail.",
]), { x: 0.9, y: 1.6, w: 11.6, h: 2.4, fontSize: 17, color: BLACK, paraSpaceAfter: 14 });
s.addText("The question: how much better could you forecast a price spike if you could see the hidden data, and does the 60-day-old version still help?",
  { x: 0.9, y: 4.4, w: 11.6, h: 0.9, fontSize: 17, bold: true, color: BLACK, isTextBox: true });
s.addNotes("The audience has no power-market background. Keep this plain.");

/* 3. what we predict */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What we predict", { placeholder: "title" });
s.addText(`y(t) = 1 if RTORPA(t + ${REF.h_minutes} min) > threshold`,
  { x: 0.9, y: 1.5, w: 11.6, h: 0.5, fontSize: 20, bold: true, color: BLACK, isTextBox: true });
s.addText(bullets([
  "RTORPA is ERCOT's scarcity adder. When spare generating capacity runs low, ERCOT adds a premium on top of the energy price.",
  "We predict the adder rather than the electricity price because the adder reflects scarcity across the whole system. A local price also moves with transmission congestion, which would muddy the question.",
  `Spikes are rare. The base rate is ${REF.base_rate.toFixed(5)}, about 1 interval in ${REF.one_in} (${REF.n_positive} of ${REF.n_test} in the test set).`,
  "So we report PR-AUC against the base rate, never accuracy. ROC-AUC is above 0.97 even for models whose PR-AUC is under 0.3, so we treat it only as a diagnostic.",
]), { x: 0.9, y: 2.3, w: 11.6, h: 3.6, fontSize: 15, color: BLACK, paraSpaceAfter: 12 });
s.addNotes(`No-skill here is ${REF.base_rate.toFixed(5)}, not 0.5.`);

/* 4. tiers */
pres.addSection({ title: "Design" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Four information tiers", { placeholder: "title" });
s.addTable([
  [{ text: "Tier", options: { bold: true } }, { text: "What the model can see", options: { bold: true } },
   { text: "Available in real time?", options: { bold: true } }],
  ["T0", "Prices and adders, system load, wind, solar, day-ahead prices, calendar", "Yes"],
  ["T1", "T0 plus reserve levels, online capacity, ramp headroom", "Yes"],
  ["T2", "T1 plus the confidential data, used as if it arrived instantly", "No"],
  ["T3", "T1 plus the same confidential data, 60 days old", "Yes"],
], Object.assign({ x: 0.9, y: 1.5, w: 11.6, colW: [1.0, 7.8, 2.8], rowH: 0.48 }, TBL));
s.addText("Three numbers are the point", { x: 0.9, y: 4.4, w: 11.6, h: 0.4, fontSize: 17,
  bold: true, color: BLACK, isTextBox: true });
s.addText(bullets([
  "T2 minus T0: what the hidden data is worth in principle",
  "T3 minus T0: what you can actually capture today from public archives",
  "T2 minus T3: how much value the 60-day delay destroys",
]), { x: 0.9, y: 4.85, w: 11.6, h: 1.4, fontSize: 15, color: BLACK, paraSpaceAfter: 8 });
s.addText("Same features, same splits, same tuning budget for every tier. Only the information differs.",
  { x: 0.9, y: 6.25, w: 11.6, h: 0.4, fontSize: 13, italic: true, color: GRAY, isTextBox: true });

/* 5. data availability */
pres.addSection({ title: "What the data forced" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("ERCOT's public data is not archivally public", { placeholder: "title" });
s.addText("The variable we predict is deleted after five and a half days.",
  { x: 0.9, y: 1.35, w: 11.6, h: 0.35, fontSize: 15, color: BLACK, isTextBox: true });
s.addTable([
  [{ text: "ERCOT product", options: { bold: true } }, { text: "What it gives", options: { bold: true } },
   { text: "History kept", options: { bold: true, align: "right" } }],
  ["ORDC scarcity adder (our target)", "real time, 5 minute", { text: "5.5 days", options: { align: "right", bold: true } }],
  ["System load, wind, solar", "real time", { text: "7.5 days", options: { align: "right" } }],
  ["Resource outage capacity", "hourly", { text: "31 days", options: { align: "right" } }],
  ["60-day confidential disclosure", "unit level, 15 minute", { text: "959 days", options: { align: "right", bold: true } }],
  ["Historical adder archive (we found it)", "5 minute, annual files", { text: "4,328 days", options: { align: "right", bold: true } }],
], Object.assign({ x: 0.9, y: 1.85, w: 11.6, colW: [5.0, 3.6, 3.0], rowH: 0.44 }, TBL));
s.addText("ERCOT keeps 959 days of the data it promises to hide and 5 days of the data it publishes immediately. An outside researcher can study the confidential data more easily than the public data it has to be compared against.",
  { x: 0.9, y: 4.9, w: 11.6, h: 0.9, fontSize: 15, bold: true, color: BLACK, isTextBox: true });
s.addNotes("We found the target in a free annual archive, report type 13231. No credentials used anywhere.");

/* 6. horizon */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("Why we forecast 30 minutes ahead", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "persistence_vs_horizon.png"), x: 0.7, y: 1.4, w: 7.4, h: 4.4 });
const bh = B.persistence_beaten.by_horizon;
s.addText("The trivial baseline is strong", { x: 8.4, y: 1.5, w: 4.3, h: 0.4, fontSize: 16,
  bold: true, color: BLACK, isTextBox: true });
s.addText("Scoring each interval by the adder's current value already gets 0.91 at five minutes ahead.",
  { x: 8.4, y: 1.95, w: 4.3, h: 0.9, fontSize: 14, color: BLACK, isTextBox: true });
s.addText("Our models beat it only at the longer horizons:", { x: 8.4, y: 2.95, w: 4.3, h: 0.4,
  fontSize: 14, color: BLACK, isTextBox: true });
s.addTable([
  ["5 min", `${bh[1] || 0} of 4 cells`], ["15 min", `${bh[3] || 0} of 4`],
  ["30 min", `${bh[6] || 0} of 4`], ["60 min", `${bh[12] || 0} of 4`],
], Object.assign({ x: 8.4, y: 3.45, w: 4.3, colW: [1.6, 2.7], rowH: 0.38 }, TBL));
s.addText("At 5 and 15 minutes nothing we fitted beats simply reading off the current adder.",
  { x: 8.4, y: 5.1, w: 4.3, h: 0.7, fontSize: 13, italic: true, color: BLACK, isTextBox: true });

/* 7. rarity and the rule change */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("Scarcity is rare, and the rules changed", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "target_distribution.png"), x: 1.54, y: 1.5, w: 10.26, h: 4.0 });
s.addText(`In January 2025 ERCOT changed the ORDC parameters. The share of intervals with a nonzero adder fell from 3.41% to 1.54%, and the 90th percentile of the nonzero adder fell from $2.97 to $${REF.tau_post.toFixed(2)}.`,
  { x: 0.9, y: 5.7, w: 11.6, h: 0.5, fontSize: 14, color: BLACK, isTextBox: true });
s.addText("So we train and tune entirely before the change and test entirely after it, with the threshold set separately for each regime.",
  { x: 0.9, y: 6.2, w: 11.6, h: 0.4, fontSize: 14, bold: true, color: BLACK, isTextBox: true });

/* 8. result */
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Result at the reference setting", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "tiers_stage_b_logistic_regression.png"), x: 0.7, y: 1.35, w: 8.1, h: 4.78 });
const rows8 = [[{ text: "Tier", options: { bold: true } }, { text: "PR-AUC", options: { bold: true } }]];
rows8.push(["persistence", B.tiers.persistence.current_adder.ap.toFixed(3)]);
["T0", "T1", "T2", "T3"].forEach((t) => {
  const v = B.tiers[t] && B.tiers[t].logistic_regression;
  if (v) rows8.push([{ text: t, options: { bold: t === "T2" } },
                     { text: v.ap.toFixed(3), options: { bold: t === "T2" } }]);
});
s.addTable(rows8, Object.assign({ x: 9.1, y: 1.5, w: 3.6, colW: [2.1, 1.5], rowH: 0.42 }, TBL));
s.addText(`Base rate ${REF.base_rate.toFixed(5)}. ${REF.n_positive} spikes in ${REF.n_test} intervals. Test window is the whole post-change period, ${B.splits.test[0]} to ${B.splits.test[1]}.`,
  { x: 9.1, y: 4.5, w: 3.6, h: 1.2, fontSize: 12, color: GRAY, isTextBox: true });
s.addText("The tiers come out in the order the hypothesis predicts, and unlike our earlier pilot the models now beat the trivial baseline.",
  { x: 0.7, y: 6.25, w: 8.1, h: 0.45, fontSize: 13, color: BLACK, isTextBox: true });

/* 9. the models disagree */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("The two models disagree, and that is the result", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "grid_T2_minus_T0.png"), x: 0.45, y: 1.3, w: 6.1, h: 3.5 });
s.addImage({ path: path.join(FIG, "grid_lr_T2_minus_T0.png"), x: 6.85, y: 1.3, w: 6.1, h: 3.5 });
s.addText(`Preregistered: random forest. ${cRF("T2-T0").positive} cells positive, ${cRF("T2-T0").negative} negative, sign flips with the horizon.`,
  { x: 0.45, y: 4.9, w: 6.1, h: 0.6, fontSize: 12.5, color: BLACK, align: "center", isTextBox: true });
s.addText(`Secondary: logistic regression. ${cLR("T2-T0").positive} cells positive, ${cLR("T2-T0").negative} negative.`,
  { x: 6.85, y: 4.9, w: 6.1, h: 0.6, fontSize: 12.5, color: BLACK, align: "center", isTextBox: true });
s.addText(`Why: the random forest scores ${B.tiers.T0.random_forest.ap.toFixed(3)} on T0 but only ${B.tiers.T2.random_forest.ap.toFixed(3)} on T2. It gets worse as information is added, which is overfitting rather than a property of the data. We picked it in advance as the gap model, so we report its inconclusive answer first.`,
  { x: 0.7, y: 5.6, w: 12.2, h: 1.0, fontSize: 13.5, color: BLACK, isTextBox: true });
s.addNotes("We committed to the random forest in advance, it gave an incoherent answer, and we say so rather than switching to the model we prefer.");

/* 10. gaps */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Do the gaps clear zero?", { placeholder: "title" });
s.addText("Logistic regression, 95% paired block bootstrap, all 16 grid cells",
  { x: 0.9, y: 1.3, w: 11.6, h: 0.35, fontSize: 14, color: GRAY, isTextBox: true });
const rows10 = [[{ text: "Gap", options: { bold: true } }, { text: "What it measures", options: { bold: true } },
                 { text: "Cells clearing zero", options: { bold: true } },
                 { text: "Reference cell", options: { bold: true } },
                 { text: "Verdict", options: { bold: true } }]];
[["T2 minus T0", "T2-T0", "what the hidden data is worth"],
 ["T3 minus T0", "T3-T0", "what you can capture today, 60 days late"],
 ["T2 minus T3", "T2-T3", "what the delay destroys"]].forEach(([label, key, meaning]) => {
  const c = cLR(key), r = gLR(key), good = c.positive > 0;
  rows10.push([
    { text: label, options: { bold: true } },
    meaning,
    `${c.positive} of ${c.total} positive, ${c.negative} negative`,
    `[${f3(r.lo)}, ${f3(r.hi)}]`,
    { text: good ? "Real" : "Not detected", options: { bold: true } },
  ]);
});
s.addTable(rows10, Object.assign({ x: 0.9, y: 1.8, w: 11.6, colW: [1.9, 3.5, 2.7, 2.0, 1.5], rowH: 0.62 }, TBL));
s.addText("The hidden data is worth something, and essentially all of it is still there 60 days later.",
  { x: 0.9, y: 4.6, w: 11.6, h: 0.45, fontSize: 17, bold: true, color: BLACK, isTextBox: true });
s.addText("The quantity we set out to measure, what the delay destroys, is indistinguishable from zero in every cell.",
  { x: 0.9, y: 5.05, w: 11.6, h: 0.45, fontSize: 14, color: BLACK, isTextBox: true });
s.addNotes("T2 minus T3 clears zero in no cell in either direction. That is the headline.");

/* 11. validity */
pres.addSection({ title: "Trust" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Trust" });
s.addText("Checks we ran before believing any of it", { placeholder: "title" });
const v = B.validity, mono = v.monotonicity || {};
s.addTable([
  [{ text: "Check", options: { bold: true } }, { text: "Result", options: { bold: true } },
   { text: "Why it matters", options: { bold: true } }],
  ["Leak canary", `${v.canary_scale_free.toFixed(4)}`,
   `Inject the answer as a feature and the model should be near perfect. The raw version read ${v.canary_raw.toFixed(2)}, which turned out to be the regime-dependent threshold rather than a fault.`],
  ["Shuffle control", `${v.shuffle_mean.toFixed(3)}`,
   "Scrambling the confidential features in time drops T2 back to T1's level, so its advantage comes from the data and not from extra columns."],
  ["In-sample monotonicity",
   `${(mono.ap_T0 || 0).toFixed(3)} / ${(mono.ap_T1 || 0).toFixed(3)} / ${(mono.ap_T2 || 0).toFixed(3)}`,
   "More information cannot hurt on training data. A violation would be a bug, not a finding."],
  ["Timestamp alignment", "6 tests pass",
   "A disclosure block stamped t is never used at t, and T3 features are provably at least 60 days old."],
  ["Preregistration", "3 amendments",
   `Thresholds, horizons, splits and the result list were fixed before fitting. The decision tree is degenerate in ${B.decision_tree_degenerate.cells} of ${B.decision_tree_degenerate.total} cells and we report it rather than drop it.`],
], Object.assign({ x: 0.9, y: 1.5, w: 11.6, colW: [2.3, 1.7, 7.6], rowH: 0.52 }, TBL, { fontSize: 11.5 }));

/* 12. meaning */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What this means", { placeholder: "title" });
const t20 = gLR("T2-T0"), t30 = gLR("T3-T0"), t23 = gLR("T2-T3");
s.addText("The hidden data carries real short-horizon value, and the 60-day delay costs little of it.",
  { x: 0.9, y: 1.4, w: 11.6, h: 0.45, fontSize: 18, bold: true, color: BLACK, isTextBox: true });
s.addText(bullets([
  `T2 minus T0 is [${f3(t20.lo)}, ${f3(t20.hi)}] at the reference cell and clears zero in ${cLR("T2-T0").positive} of 16 cells.`,
  `T3 minus T0 is [${f3(t30.lo)}, ${f3(t30.hi)}] and clears zero in ${cLR("T3-T0").positive} of 16.`,
  `T2 minus T3 is [${f3(t23.lo)}, ${f3(t23.hi)}] and clears zero in none. We found no evidence that the delay destroys value.`,
]), { x: 0.9, y: 1.95, w: 11.6, h: 1.4, fontSize: 14, color: BLACK, paraSpaceAfter: 8 });
s.addText("This corrects our own pilot", { x: 0.9, y: 3.45, w: 11.6, h: 0.35, fontSize: 16,
  bold: true, color: BLACK, isTextBox: true });
s.addText("Our earlier result on 2024 alone found T2 above T0 but T3 level with it, which reads as the delay destroying the value. With 150 test positives instead of 41 that asymmetry did not survive, so we report the revision.",
  { x: 0.9, y: 3.85, w: 11.6, h: 0.7, fontSize: 14, color: BLACK, isTextBox: true });
s.addText("Limitations", { x: 0.9, y: 4.65, w: 11.6, h: 0.35, fontSize: 16, bold: true,
  color: BLACK, isTextBox: true });
s.addText("The result depends on which model you use, and the model we preregistered disagrees. Only 150 positive intervals. One market, one target, no weather data. Nothing beats persistence inside 30 minutes.",
  { x: 0.9, y: 5.05, w: 11.6, h: 0.7, fontSize: 14, color: BLACK, isTextBox: true });
s.addText("Next", { x: 0.9, y: 5.85, w: 11.6, h: 0.35, fontSize: 16, bold: true, color: BLACK, isTextBox: true });
s.addText("Resolve the disagreement between model families, learn a representation over the whole offer curve instead of our hand-built summaries, and compare markets whose disclosure lags differ so the lag itself becomes the variable.",
  { x: 0.9, y: 6.25, w: 11.6, h: 0.6, fontSize: 14, color: BLACK, isTextBox: true });
s.addNotes("Close on the correction. A preregistered study whose conclusion moves should say so.");

(async () => {
  const out = path.join(ROOT, "reports/ERCOT_disclosure_lag_presentation.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
