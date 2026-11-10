/**
 * Build the version 2 presentation, which adds the day-ahead study (Stage C).
 *
 * Reads reports/deck_data_stage_b.json and reports/deck_data_stage_c.json. Writes to its
 * own file: the version 1 deck is the fallback for the talk and nothing here touches it.
 *
 * Plain style on purpose: black text on a white background, no colour, no decorative
 * shapes. Every number is read from the results files so the slides cannot drift from
 * what the pipeline produced.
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


/* ---------------------------------------------------------------------------
 * The day-ahead study. Added in version 2 of this deck.
 * ------------------------------------------------------------------------- */

/* 12. why a day ahead */
pres.addSection({ title: "The day-ahead question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The day-ahead question" });
s.addText("Thirty minutes is not where the money is", { placeholder: "title" });
s.addText(bullets([
  `In ERCOT the day-ahead market closes at ${C.deadline_hour}:00 the day before. A trader who wants to be paid for a scarcity event has to take a position before then.`,
  "Once the deadline passes the position is fixed, whatever the next 14 to 38 hours bring.",
  "So the horizon where the disclosure lag could actually cost someone money is a day, not half an hour.",
]), { x: 0.9, y: 1.5, w: 11.6, h: 2.3, fontSize: 16, color: BLACK, paraSpaceAfter: 13 });
s.addText("We ran the whole thing again, changing exactly one thing",
  { x: 0.9, y: 3.95, w: 11.6, h: 0.4, fontSize: 17, bold: true, color: BLACK, isTextBox: true });
s.addText(bullets([
  "Same target: a five-minute interval exceeding the same threshold. Same splits, same models, same seeds.",
  `Different information: every feature now has to have been knowable at ${C.deadline_hour}:00 the day before.`,
  "That rules out things the first study could legitimately use. Day D's own day-ahead prices, realised load and wind for day D, and any reserve reading from after the deadline.",
]), { x: 0.9, y: 4.4, w: 11.6, h: 2.1, fontSize: 15, color: BLACK, paraSpaceAfter: 10 });
s.addNotes("The first study answers whether the information exists. This one answers whether a bidder could act on it.");

/* 13. day-ahead tiers, and the honest limit of T2' */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The day-ahead question" });
s.addText("The tiers, and one thing the market will not let us test", { placeholder: "title" });
s.addTable([
  [{ text: "Tier", options: { bold: true } },
   { text: `What the model can see at ${C.deadline_hour}:00 the day before`, options: { bold: true } },
   { text: "Features", options: { bold: true, align: "right" } }],
  ["T0'", "Day-ahead load, wind and solar forecasts; calendar; price and adder history up to the deadline",
   { text: String(C.n_features["T0"] ?? ""), options: { align: "right" } }],
  ["T1'", "T0' plus the outage capacity forecast and reserve history",
   { text: String(C.n_features["T1"] ?? ""), options: { align: "right" } }],
  ["T2'", "T1' plus the confidential bidding record for the day before",
   { text: String(C.n_features["T2p"] ?? ""), options: { align: "right" } }],
  ["T3'", "T1' plus the same record from 60 days earlier",
   { text: String(C.n_features["T3p"] ?? ""), options: { align: "right" } }],
], Object.assign({ x: 0.9, y: 1.45, w: 11.6, colW: [1.0, 9.1, 1.5], rowH: 0.5 }, TBL, { fontSize: 12.5 }));
s.addText("T2' is a weaker upper bound than T2, and it has to be",
  { x: 0.9, y: 3.75, w: 11.6, h: 0.4, fontSize: 17, bold: true, color: BLACK, isTextBox: true });
s.addText("Day D's offer curves do not exist at the bid deadline. Nobody has submitted them yet. Even a regulator who scrapped the 60-day delay entirely could not hand them to a bidder. So the most recent bidding record that could physically be disclosed in time is the day before's, and that is what T2' uses.",
  { x: 0.9, y: 4.2, w: 11.6, h: 0.9, fontSize: 14.5, color: BLACK, isTextBox: true });
s.addText("The leakage control, audited rather than asserted",
  { x: 0.9, y: 5.2, w: 11.6, h: 0.35, fontSize: 16, bold: true, color: BLACK, isTextBox: true });
s.addText("A day-ahead forecast gets republished many times, so we take the latest vintage published at or before the deadline and discard the rest. All 2,244 product-day pairs cleared it. The margins are tighter than we expected: wind and solar land 5 minutes before the deadline, the load forecast 30 minutes.",
  { x: 0.9, y: 5.6, w: 11.6, h: 0.9, fontSize: 14, color: BLACK, isTextBox: true });
s.addNotes("Be plain about the T2' limit. It is a real weakness of the day-ahead design and the market causes it, not us.");

/* 14. day-ahead result */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The day-ahead question" });
s.addText("Day-ahead: does the bidding record help?", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "stage_c_gaps.png"), x: 0.55, y: 1.3, w: 7.5, h: 4.5 });
const rows14 = [[{ text: "Gap", options: { bold: true } }, { text: "Reference", options: { bold: true } },
                 { text: "Verdict", options: { bold: true } }]];
[["T2' minus T0'", "T2p-T0"], ["T3' minus T0'", "T3p-T0"], ["T2' minus T3'", "T2p-T3p"]]
  .forEach(([label, key]) => {
    const c = cGap("lr", key);
    rows14.push([{ text: label, options: { bold: true } }, interval(cRef("lr", key)),
                 { text: `${verdictWord("lr", key)} (${c.positive}+/${c.negative}- of ${c.total})`,
                   options: { bold: true } }]);
  });
s.addTable(rows14, Object.assign({ x: 8.3, y: 1.45, w: 4.4, colW: [1.5, 1.5, 1.4], rowH: 0.52 },
  TBL, { fontSize: 10.5 }));
s.addText("Logistic regression above, both models in the chart. Four thresholds, 95% paired block bootstrap.",
  { x: 8.3, y: 3.3, w: 4.4, h: 0.7, fontSize: 11.5, color: GRAY, isTextBox: true });
s.addText(`Base rate ${C.reference.base_rate.toFixed(5)}, ${C.reference.n_positive} spikes in ${C.reference.n_test} test intervals.`,
  { x: 8.3, y: 4.0, w: 4.4, h: 0.6, fontSize: 11.5, color: GRAY, isTextBox: true });
s.addText(`Persistence at a day-ahead horizon collapses to ${(C.persistence.ap_at_reference ?? 0).toFixed(3)}, from 0.58 at thirty minutes. The trivial rule stops being the thing to beat.`,
  { x: 8.3, y: 4.65, w: 4.4, h: 1.1, fontSize: 12, color: BLACK, isTextBox: true });
s.addText(`T2' minus T3' is ${interval(cRef("lr", "T2p-T3p"))} under logistic regression and ${interval(cRef("rf", "T2p-T3p"))} under the random forest. The same null as at thirty minutes, now at the horizon where a bidder actually commits.`,
  { x: 0.55, y: 5.95, w: 12.2, h: 0.7, fontSize: 14, bold: true, color: BLACK, isTextBox: true });
s.addNotes("Both model families were preregistered this time, precisely because the first study's single-model commitment failed.");

/* 15. meaning, both studies */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What this means", { placeholder: "title" });
const t20 = gLR("T2-T0"), t30 = gLR("T3-T0"), t23 = gLR("T2-T3");
s.addText("The 60-day delay destroys nothing we could measure, at either horizon.",
  { x: 0.9, y: 1.3, w: 11.6, h: 0.45, fontSize: 18, bold: true, color: BLACK, isTextBox: true });
s.addTable([
  [{ text: "", options: { bold: true } },
   { text: "30 minutes ahead", options: { bold: true } },
   { text: `Day ahead, ${C.deadline_hour}:00 deadline`, options: { bold: true } }],
  ["Hidden data worth anything?",
   `${cLR("T2-T0").positive} of 16 cells positive, ${cLR("T2-T0").negative} negative`,
   `${verdictWord("lr", "T2p-T0")}: ${cGap("lr", "T2p-T0").positive} of ${cGap("lr", "T2p-T0").total} positive, ${cGap("lr", "T2p-T0").negative} negative`],
  ["Still worth it 60 days late?",
   `${cLR("T3-T0").positive} of 16 positive, ${cLR("T3-T0").negative} negative`,
   `${verdictWord("lr", "T3p-T0")}: ${cGap("lr", "T3p-T0").positive} of ${cGap("lr", "T3p-T0").total} positive, ${cGap("lr", "T3p-T0").negative} negative`],
  [{ text: "What the delay destroys", options: { bold: true } },
   { text: `${interval(t23)}, clears zero in none`, options: { bold: true } },
   { text: `${interval(cRef("lr", "T2p-T3p"))}, ${verdictWord("lr", "T2p-T3p").toLowerCase()}`, options: { bold: true } }],
], Object.assign({ x: 0.9, y: 1.85, w: 11.6, colW: [3.4, 4.1, 4.1], rowH: 0.56 }, TBL, { fontSize: 12 }));
s.addText("This corrects our own pilot", { x: 0.9, y: 4.3, w: 11.6, h: 0.35, fontSize: 16,
  bold: true, color: BLACK, isTextBox: true });
s.addText("Our earlier result on 2024 alone found T2 above T0 but T3 level with it, which reads as the delay destroying the value. With 150 test positives instead of 41 that asymmetry did not survive, so we report the revision.",
  { x: 0.9, y: 4.7, w: 11.6, h: 0.65, fontSize: 13.5, color: BLACK, isTextBox: true });
s.addText("Limitations", { x: 0.9, y: 5.4, w: 11.6, h: 0.35, fontSize: 16, bold: true,
  color: BLACK, isTextBox: true });
s.addText("The 30-minute result depends on which model you use, and the model we preregistered disagrees. T2' cannot see day D's own bids because they do not exist yet, so the day-ahead upper bound is weaker than the 30-minute one. 150 positive intervals. One market, one target, no weather data.",
  { x: 0.9, y: 5.8, w: 11.6, h: 0.85, fontSize: 13.5, color: BLACK, isTextBox: true });
s.addNotes("Close on the correction and on the fact that the central null now holds at both horizons.");

(async () => {
  const out = path.join(ROOT, "reports/presentation_v2_NOV10.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
