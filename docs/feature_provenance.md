# Feature provenance

Leakage discipline: **every feature must be knowable at prediction time `t`, accounting
for real publication latency — not merely timestamped before `t`.** Any feature that
cannot be defended in this table does not ship.

`t` is the start of a 5-minute interval. Labels look forward `h` intervals; features look
strictly backward.

## T0 — public baseline (available within seconds-to-minutes of `t`)

| Feature group | Source | Available at | Notes |
|---|---|---|---|
| `cal_*` | clock | arbitrarily early | hour, day-of-week, month, minute-of-day, weekend flag, daily/weekly sin-cos |
| `t0_system_lambda*` | RTID 13231, `System Lamda` | real time | marginal energy price; value, lags 1/2/3/6/12/36, backward diffs, rolling mean+std over 6/12/36 |
| `t0_rtorpa*` | RTID 13231, `RTORPA` | real time | **the target's own current and past values.** Public at `t`; including it is what keeps T0 from being a strawman |
| `t0_rtoffpa*` | RTID 13231, `RTOFFPA` | real time | off-line reserve price adder |
| `t0_rtordpa*` | RTID 13231, `RTORDPA` | real time | reliability deployment adder — a *different* quantity from RTORPA |

## T1 — T0 + public operational detail (same product, same latency)

| Feature group | Source | Available at | Notes |
|---|---|---|---|
| `t1_prc*` | `PRC` | real time | Physical Responsive Capability: the headline reserve metric. Autocorrelation 0.995 / 0.982 / 0.958 / 0.888 at 5/15/30/60 min |
| `t1_rtolcap*`, `t1_rtoffcap*` | `RTOLCAP`, `RTOFFCAP` | real time | on-line / off-line reserve capacity |
| `t1_rtolhsl*`, `t1_rtbp*` | `RTOLHSL`, `RTBP` | real time | total online capability; total dispatched MW |
| `t1_rtolnsrs*`, `t1_rtnclrrrs*`, `t1_rtclrcap*` | ERCOT | real time | non-spin, load-resource responsive reserve, controllable load capacity |
| `t1_rtollasl*`, `t1_rtolhasl*` | ERCOT | real time | online low/high ancillary service limits |
| `t1_rtcst30hsl*`, `t1_rtoffnshsl*` | ERCOT | real time | capacity startable in 30 min; offline non-spin |
| `t1_prc_over_hsl`, `t1_headroom_online`, `t1_ratio_bp_hsl` | derived | real time | reserve *margin* ratios — the ORDC curve is a function of reserve level, so ratios are the physically meaningful form |

All T1 groups carry value, lags 1/3/6/12, backward diffs 1/3/6/12, rolling mean+std 12/36.

## T2 — T1 + confidential disclosure, contemporaneous (NOT available in real time)

Source: 60-day SCED disclosure, `60d_SCED_Gen_Resource_Data`, reduced to system level.
**Upper bound only.** In reality these values are secret at `t`.

Alignment: block `floor_15(t − 2 min)`. The disclosure is published at 15-minute cadence
and each SCED run executes 15–35 s *after* its stamped boundary, so the block stamped `t`
is not usable at `t`. Max staleness 17 minutes; beyond that the row becomes `NaN`.
Enforced by `tests/test_alignment.py::test_disclosure_alignment_block_boundary_is_excluded`.

| Feature group | Meaning |
|---|---|
| `t2_disc_n_online`, `n_out`, `n_resources` | how many units are online / out / registered |
| `t2_disc_sum_hsl_online`, `sum_lsl_online`, `sum_hasl_online`, `sum_lasl_online`, `sum_hdl_online`, `sum_ldl_online` | summed operating limits of online units |
| `t2_disc_sum_basepoint`, `sum_telem_output` | total dispatched MW; total telemetered output |
| `t2_disc_headroom_mw`, `downroom_mw` | summed `HASL − BasePoint` and `BasePoint − LASL`: genuine up/down ramp room |
| `t2_disc_offer_mw_le_{0,25,50,100,250,500,1000,2000,4000}` | **the system supply stack**: MW offered at or below each price, from the hidden 35-point offer curves, capped at each unit's HASL |
| `t2_disc_offer_mw_gt_100`, `offer_mw_gt_1000` | capacity offered only at scarcity prices |
| `t2_disc_as_{regup,regdn,rrs,rrsffr,nsrs,ecrs}` | ancillary-service responsibilities held by online units |
| `t2_disc_{hsl,output,headroom}_{wind,pvgr,pwrstr,ccgt90,scgt90,scle90,cllig,hydro}` | the same, split by technology. Storage (`pwrstr`) and solar (`pvgr`) matter because they have become ERCOT's marginal scarcity resources |

## T3 — T1 + the same confidential features, lagged 60 days (available in real time)

Identical feature definitions, aligned to block `floor_15(t − 2 min) − (60 days + 12 h)`.
The 12-hour margin exists because ERCOT posts operating day D at roughly D+60,
05:20–11:20 CT, so a flat 60-day lag would not yet be published for early-morning `t`.
Enforced by `tests/test_alignment.py::test_t3_is_at_least_60_days_stale`.

## Deliberately excluded

| Not used | Why |
|---|---|
| System load, weather, wind/solar actuals | ERCOT deletes the historical public series after 5–31 days. Their absence narrows T0 — see deviation 1 in `decisions.md` |
| Nodal / settlement-point prices | Out of scope; they mix scarcity with transmission congestion |
| `RTORPA(t + k)` for any `k > 0` | That is the label |
| `HIST_RT_SCED_PRC_ADDR_*` files | Renamed product; contains no `RTORPA` |
