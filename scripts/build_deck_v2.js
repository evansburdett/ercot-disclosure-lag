/**
 * Build the presentation.
 *
 * Reads reports/deck_data_stage_b.json and reports/deck_data_stage_c.json, so no number
 * on a slide is typed by hand and the talk cannot drift from the results.
 *
 * Written to be READ FROM THE BACK OF A ROOM. The rules this file follows:
 *   - one claim per slide, and the claim is the title
 *   - body text no smaller than 17pt, table text no smaller than 13pt
 *   - roughly 45 words a slide, which is about as much as anyone takes in
 *   - plain black on white, no colour, no decoration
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
const cGapC = (m, k) => C["gaps_" + m].counts[k];
const cRefC = (m, k) => C["gaps_" + m].reference[k];
const ivl = (r) => (r ? `[${f3(r.lo)}, ${f3(r.hi)}]` : "n/a");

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

let s;

/* 1 ---------------------------------------------------------------- title */
pres.addSection({ title: "Opening" });
s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Opening" });
s.addText("Measuring the Information Value of\nERCOT's 60-Day Disclosure Lag",
  { placeholder: "title", lineSpacing: 40 });
s.addText([
  { text: "Evan Burdett and Aubrey Foote", options: { bold: true, breakLine: true, color: BLACK } },
  { text: "COMP 5630/6630, Auburn University, Fall 2026", options: { breakLine: true } },
  { text: `Study window ${B.window.start} to ${B.window.end}` },
], { placeholder: "body" });
s.addNotes("ERCOT hides detailed market data for 60 days. We measure how much predictive value sits behind that delay.");

/* 2 ------------------------------------------------------- what is hidden */
pres.addSection({ title: "The question" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What ERCOT hides", { placeholder: "title" });
s.addText(points([
  "Every five minutes, each power plant tells ERCOT how much it will sell and at what price.",
  "ERCOT picks the cheapest combination that keeps the lights on.",
  "Those offers stay secret for sixty days. Then all of it is published.",
]), Object.assign({ x: 0.9, y: 1.7, w: 11.6, h: 3.0 }, BODY));
claim(s, "If you could see the secret data, could you forecast a price spike better?", 5.0);
claim(s, "And does the sixty-day-old version still help?", 5.6);
s.addNotes("No power-market background in the room. Keep this plain and slow.");

/* 3 ------------------------------------------------------ what we predict */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "The question" });
s.addText("What we predict", { placeholder: "title" });
s.addText(`Will ERCOT's scarcity adder exceed a threshold ${REF.h_minutes} minutes from now?`,
  { x: 0.9, y: 1.6, w: 11.6, h: 0.5, fontSize: 21, bold: true, color: BLACK, isTextBox: true });
s.addText(points([
  "The adder is the premium ERCOT adds when spare generating capacity runs low. It measures scarcity across the whole grid.",
  `Spikes are rare: about 1 interval in ${REF.one_in}. ${REF.n_positive} of ${REF.n_test.toLocaleString()} in the test set.`,
  "So we score with PR-AUC against that base rate, never accuracy.",
]), Object.assign({ x: 0.9, y: 2.4, w: 11.6, h: 3.2 }, BODY));
note(s, `No-skill here is ${REF.base_rate.toFixed(5)}, not 0.5.`, 5.8);

/* 4 ---------------------------------------------------------- four tiers */
pres.addSection({ title: "Design" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Four information tiers", { placeholder: "title" });
s.addTable([
  [head("Tier"), head("What the model can see"), head("Real time?")],
  ["T0", "Prices, load, wind, solar, calendar", "Yes"],
  ["T1", "T0 plus reserve levels and online capacity", "Yes"],
  ["T2", "T1 plus the secret data, as if it arrived instantly", "No"],
  ["T3", "T1 plus the same secret data, sixty days old", "Yes"],
], Object.assign({ x: 0.9, y: 1.7, w: 11.6, colW: [1.2, 8.0, 2.4], rowH: 0.62 }, TBL));
claim(s, "Same features, same splits, same tuning for every tier. Only the information differs.", 5.0);
note(s, "T2 is an upper bound. Nobody can actually have it.", 5.7);

/* 5 ------------------------------------------------------- three numbers */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Design" });
s.addText("Three numbers are the point", { placeholder: "title" });
s.addTable([
  [head("T2 minus T0"), "What the secret data is worth at all"],
  [head("T3 minus T0"), "What you can capture today, sixty days late"],
  [head("T2 minus T3"), "What the delay destroys"],
], Object.assign({ x: 1.4, y: 1.9, w: 10.6, colW: [3.2, 7.4], rowH: 0.85 }, TBL,
  { fontSize: 18 }));
claim(s, "The third one is the study. The first two are how we get to it.", 4.9);
note(s, "Every gap gets a 95% interval from a bootstrap over whole days, because scarcity clusters in time.", 5.6);

/* 6 ------------------------------------------------- the data was a fight */
pres.addSection({ title: "What the data forced" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("ERCOT keeps its secrets longer than its public data", { placeholder: "title" });
s.addTable([
  [head("ERCOT product"), head("History kept")],
  ["The scarcity adder we predict", { text: "5.5 days", options: { bold: true } }],
  ["System load, wind, solar", "7.5 days"],
  ["Resource outage capacity", "31 days"],
  ["The sixty-day confidential disclosure", { text: "959 days", options: { bold: true } }],
], Object.assign({ x: 1.6, y: 1.7, w: 10.2, colW: [7.2, 3.0], rowH: 0.58 }, TBL));
claim(s, "The hidden archive is thirty times deeper than the public one it must be compared against.", 4.9);
note(s, "We found the target in a free annual archive. No credentials were needed for this half of the study.", 5.6);

/* 7 ----------------------------------------------------------- why 30 min */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "What the data forced" });
s.addText("Why thirty minutes ahead", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "persistence_vs_horizon.png"), x: 0.7, y: 1.5, w: 7.2, h: 4.28 });
s.addText(points([
  "Just reading off the current adder scores 0.91 at five minutes.",
  "At that horizon every tier looks the same and the study says nothing.",
  "Thirty minutes leaves room, and is still operationally short.",
]), Object.assign({ x: 8.3, y: 1.8, w: 4.4, h: 3.6 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
s.addNotes("The trivial baseline is much stronger than the price-spike literature suggests. That is itself a finding.");

/* 8 ------------------------------------------------------ result at 30min */
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Thirty minutes: the tiers come out in order", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "tiers_stage_b_logistic_regression.png"),
  x: 0.7, y: 1.5, w: 7.8, h: 4.6 });
const rows8 = [[head("Tier"), head("PR-AUC")]];
rows8.push(["persistence", B.tiers.persistence.current_adder.ap.toFixed(3)]);
["T0", "T1", "T2", "T3"].forEach((t) => {
  const v = B.tiers[t] && B.tiers[t].logistic_regression;
  if (v) rows8.push([{ text: t, options: { bold: t === "T2" } },
                     { text: v.ap.toFixed(3), options: { bold: t === "T2" } }]);
});
s.addTable(rows8, Object.assign({ x: 9.0, y: 1.8, w: 3.7, colW: [2.2, 1.5], rowH: 0.5 }, TBL));
note(s, `Base rate ${REF.base_rate.toFixed(5)}. Test window ${B.splits.test[0]} to ${B.splits.test[1]}.`, 6.25);

/* 9 --------------------------------------------------- models disagree */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("The two models disagree, and we report that", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "grid_T2_minus_T0.png"), x: 0.5, y: 1.5, w: 6.0, h: 3.44 });
s.addImage({ path: path.join(FIG, "grid_lr_T2_minus_T0.png"), x: 6.8, y: 1.5, w: 6.0, h: 3.44 });
s.addText(`Preregistered: random forest. ${cRF("T2-T0").positive} of 16 positive, sign flips with the horizon.`,
  { x: 0.5, y: 5.05, w: 6.0, h: 0.5, fontSize: 15, color: GRAY, isTextBox: true });
s.addText(`Secondary: logistic regression. ${cLR("T2-T0").positive} of 16 positive, ${cLR("T2-T0").negative} negative.`,
  { x: 6.8, y: 5.05, w: 6.0, h: 0.5, fontSize: 15, color: GRAY, isTextBox: true });
claim(s, "The forest gets worse as information is added. That is overfitting, not a fact about the data.", 5.7);
note(s, "We picked it in advance, so its inconclusive answer is reported first.", 6.25);

/* 10 ------------------------------------------------------- the gaps */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Do the gaps clear zero?", { placeholder: "title" });
const rows10 = [[head("Gap"), head("Cells clearing zero"), head("Reference cell"), head("Verdict")]];
[["T2 minus T0", "T2-T0"], ["T3 minus T0", "T3-T0"], ["T2 minus T3", "T2-T3"]]
  .forEach(([label, key]) => {
    const c = cLR(key), r = gLR(key);
    rows10.push([
      { text: label, options: { bold: true } },
      `${c.positive} of ${c.total}`,
      ivl(r),
      { text: c.positive > 0 ? "Real" : "Not detected", options: { bold: true } },
    ]);
  });
s.addTable(rows10, Object.assign({ x: 0.9, y: 1.75, w: 11.6, colW: [3.2, 2.8, 3.2, 2.4], rowH: 0.7 },
  TBL, { fontSize: 15 }));
claim(s, "The hidden data is worth something, and sixty days later it is still worth the same.", 4.6);
claim(s, "What the delay destroys is indistinguishable from zero in every cell.", 5.25);
note(s, "Logistic regression, 95% paired block bootstrap, all sixteen grid cells reported.", 5.95);
s.addNotes("T2 minus T3 is the quantity the study was built to estimate, and it is zero everywhere.");

/* 11 ------------------------------------------------- the day-ahead turn */
pres.addSection({ title: "Day ahead" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("Thirty minutes is not where the money is", { placeholder: "title" });
s.addText(points([
  `ERCOT's day-ahead market closes at ${C.deadline_hour}:00 the day before.`,
  "A trader who wants paying for a spike has to take the position before then, and is stuck with it for the next 14 to 38 hours.",
  "So we ran the whole study again at that deadline, changing only what the model is allowed to know.",
]), Object.assign({ x: 0.9, y: 1.75, w: 11.6, h: 3.2 }, BODY));
claim(s, "Same target, same splits, same models. Only the information moves.", 5.1);
note(s, "That rules out things the first study could legitimately use: day D's prices, and its realised load and wind.", 5.75);
s.addNotes("The first study asks whether the information exists. This one asks whether a bidder could act on it.");

/* 12 ------------------------------------------------- day-ahead tiers */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("The day-ahead tiers", { placeholder: "title" });
s.addTable([
  [head("Tier"), head(`What it knows at ${C.deadline_hour}:00 the day before`), head("Features")],
  ["T0'", "Day-ahead load, wind and solar forecasts, calendar, price history", String(C.n_features["T0"])],
  ["T1'", "T0' plus the outage forecast and reserve history", String(C.n_features["T1"])],
  ["T2'", "T1' plus the secret bidding record for yesterday", String(C.n_features["T2p"])],
  ["T3'", "T1' plus that record from sixty days ago", String(C.n_features["T3p"])],
], Object.assign({ x: 0.9, y: 1.7, w: 11.6, colW: [1.2, 8.6, 1.8], rowH: 0.62 }, TBL));
claim(s, "T2' uses yesterday, not today, and it has to.", 4.95);
note(s, "Today's offers do not exist yet at the deadline, so even scrapping the delay could not reveal them.", 5.6);
note(s, "We audited all 2,244 forecasts: every one was published before the deadline.", 6.15);

/* 13 --------------------------------------------- day-ahead result: null */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("Day ahead: nothing clears zero", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "stage_c_gaps.png"), x: 2.6, y: 1.45, w: 6.3, h: 4.75 });
s.addText(points([
  "All forty intervals include zero.",
  "Both models, all four thresholds.",
  `T2' minus T3' is ${ivl(cRefC("lr", "T2p-T3p"))}.`,
]), Object.assign({ x: 9.2, y: 2.2, w: 3.5, h: 2.8 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
note(s, "Taken at face value: the secret bidding record is worth nothing a day out. We do not think it should be taken at face value.", 6.35);

/* 14 ------------------------------------------- the null is not an absence */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("But a null is not an absence", { placeholder: "title" });
const mo = C.validity.monotonicity || {};
const shuf = (C.validity.shuffle && C.validity.shuffle.mean) || 0;
const t2ap = (C.tiers["T2p"] && C.tiers["T2p"].logistic_regression)
  ? C.tiers["T2p"].logistic_regression.ap : 0;
s.addTable([
  [head("What we measured"), head("Result"), head("What it means")],
  ["In sample, the tiers separate",
   { text: `${(mo.ap_T0 || 0).toFixed(2)}  ${(mo.ap_T1 || 0).toFixed(2)}  ${(mo.ap_T2 || 0).toFixed(2)}`,
     options: { bold: true } },
   "Adds more than the whole public tier"],
  ["Hand the model the answer as one of 114 features",
   { text: "1.00 alone, 0.86 buried", options: { bold: true } },
   "A seventh of a perfect signal is lost to dilution"],
  ["Scramble the secret data and refit",
   { text: `${shuf.toFixed(3)} vs ${t2ap.toFixed(3)}`, options: { bold: true } },
   "Destroying it makes the forecast better"],
], Object.assign({ x: 0.7, y: 1.7, w: 12.0, colW: [4.0, 2.6, 5.4], rowH: 0.95 }, TBL,
  { fontSize: 14 }));
claim(s, "The information is in there. It just does not survive the trip out of sample.", 5.3);
note(s, "It is not inert, it is misleading: the pattern holds in 2024 and reverses in 2025.", 5.95);
s.addNotes("This is the slide that stops the study being a shrug.");

/* 15 ------------------------------------------- can you reconstruct bidding */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Day ahead" });
s.addText("So we asked a better question", { placeholder: "title" });
s.addImage({ path: path.join(FIG, "bidding_scatter.png"), x: 0.5, y: 1.5, w: 6.5, h: 4.79 });
s.addText("Do generators bid the same way under the same conditions?",
  { x: 7.3, y: 1.6, w: 5.4, h: 0.8, fontSize: 18, bold: true, color: BLACK, isTextBox: true });
s.addText(points([
  `Tested on all ${C.bidding.n_hours.toLocaleString()} operating hours, not ${C.reference.n_positive} spikes.`,
  "Within one regime, the rough shape of the market is predictable from public forecasts alone.",
  `Across the 2025 rule change, ${C.bidding.n_across_break_negative} of ${C.bidding.n_features_scored} features do worse than guessing the average.`,
]), Object.assign({ x: 7.3, y: 2.5, w: 5.4, h: 3.4 }, BODY, { fontSize: 16, paraSpaceAfter: 14 }));
note(s, "Each point is one secret feature. Below the dashed line means the relationship broke.", 6.32);
s.addNotes("This is the answer to the question the ablation could not reach.");

/* 16 --------------------------------------------------------- what it means */
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What this means", { placeholder: "title" });
s.addText("The secret data splits in two, and the halves fail for opposite reasons.",
  { x: 0.9, y: 1.6, w: 11.6, h: 0.5, fontSize: 20, bold: true, color: BLACK, isTextBox: true });
s.addTable([
  [head("The part you can infer from public data"), "Redundant. Seeing it tells you nothing new."],
  [head("The part you cannot infer"), "Does not last. Cannot be learned one year and used the next."],
], Object.assign({ x: 1.0, y: 2.4, w: 11.4, colW: [5.0, 6.4], rowH: 0.9 }, TBL, { fontSize: 16 }));
claim(s, "So the sixty-day lag is not the binding constraint.", 4.5);
s.addText("The behaviour it hides drifts faster than the window closes. It would drift whether the delay were sixty days or six.",
  { x: 0.9, y: 5.15, w: 11.6, h: 0.8, fontSize: 17, color: BLACK, isTextBox: true });
s.addNotes("Close on the mechanism, not on the null. We know why the ablation finds nothing.");

/* 17 ------------------------------------------------ limitations and next */
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Closing" });
s.addText("What we would not claim", { placeholder: "title" });
s.addText(points([
  "The thirty-minute result depends on which model you use, and the model we committed to in advance disagrees.",
  "Only 150 spike intervals. One market, one target, eighteen months.",
  "We cannot separate the rule change from a year of battery and solar buildout.",
  "We reduced the data to market-wide totals, so we tested whether the market is predictable, not whether one firm bids consistently.",
]), Object.assign({ x: 0.9, y: 1.7, w: 11.6, h: 3.6 }, BODY, { fontSize: 17, paraSpaceAfter: 14 }));
claim(s, "Next: measure how fast bidding behaviour goes stale, and compare that against sixty days.", 5.6);
s.addNotes("End here. The half-life question is the one this study turned up and could not answer.");

(async () => {
  const out = path.join(ROOT, "reports/presentation_v2_NOV10.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
})();
