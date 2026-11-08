# ERCOT data availability — measured, not assumed

**Measured 2026-11-08** against the public ERCOT MIS document service
(`https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=<RTID>`),
using `gridstatus==0.37.0`. Reproduce with `python -m src.data.check_availability`.

This file exists because **data availability turned out to be a binding constraint on the
study design, not a detail.** Per the project's standing rules, a hole in ERCOT's published
data is a finding to report, never something to interpolate over.

> **Resolved.** The blocker below was real but is not binding: free annual archive
> products supply the target and the public baseline at full depth. See
> "The resolution" near the end of this file. No credentials are used.

## Why this matters in one sentence

ERCOT's *real-time* public products (the ORDC price adder, system lambda, 5-minute LMPs,
system load, wind, solar, reserves) are published as **rolling CDR files that ERCOT deletes
after 5–31 days.** They are "public" in the sense of *currently* public, not *archivally*
public.

Multi-year depth exists only in a separate set of **annual archive** products, which
are easy to miss because they sit under different report type IDs and the gridstatus
library has no constants for them. Finding them is what made this study buildable.

## The measurement

| Product | RTID | Files listed | Window on 2026-11-08 | Span | Verdict |
|---|---|---|---|---|---|
| **NP6-323 RT ORDC price adders & reserves** — *the target variable* | 13221 | 3184 | 2026-11-03 → 2026-11-08 | **5.5 d** | ❌ |
| SCED system lambda (NP6-322) | 13114 | 3184 | 2026-11-03 → 2026-11-08 | 5.5 d | ❌ |
| LMPs by settlement point, 5-min (NP6-788) | 12300 | 3184 | 2026-11-03 → 2026-11-08 | 5.5 d | ❌ |
| Settlement point prices, nodes/hubs/zones (NP6-905) | 12301 | 1450 | 2026-11-01 → 2026-11-08 | 7.5 d | ❌ |
| System-wide actual load (NP6-235) | 12340 | 364 | 2026-11-01 → 2026-11-08 | 7.5 d | ❌ |
| Wind production actual + forecast | 13028 | 362 | 2026-11-01 → 2026-11-08 | 7.5 d | ❌ |
| Solar production actual + forecast | 13483 | 362 | 2026-11-01 → 2026-11-08 | 7.5 d | ❌ |
| RT clearing prices for capacity by SCED interval | 24891 | 4368 | 2026-11-01 → 2026-11-08 | 7.5 d | ❌ |
| Hourly resource outage capacity | 13103 | 1516 | 2026-10-08 → 2026-11-08 | 31.5 d | ❌ |
| 2-day ancillary services reports | 13057 | 32 | 2026-10-08 → 2026-11-08 | 31 d | ❌ |
| Temperature forecast by weather zone | 12325 | 64 | 2026-10-08 → 2026-11-08 | 31 d | ❌ |
| Unplanned resource outages | 22912 | 32 | 2026-10-08 → 2026-11-08 | 31 d | ❌ |
| **60-day SCED disclosure** (T2/T3 core) | 13052 | 967 | 2024-03-24 → 2026-11-08 | **959 d** | ✅ |
| **60-day DAM disclosure** (T2/T3 core) | 13051 | 960 | 2024-03-24 → 2026-11-08 | **959 d** | ✅ |
| **Historical RTM load-zone & hub SPP** (annual zips, NP6-785-ER) | 13061 | 17 | 2013-06-14 → 2026-11-08 | **4895 d** | ✅ |
| **Historical DAM load-zone & hub SPP** (annual zips) | 13060 | 17 | 2013-03-01 → 2026-11-08 | **4999 d** | ✅ |

Direct confirmation of the blocker:

```
>>> Ercot().get_real_time_adders_and_reserves("2025-08-15")
NoDataFoundException: No documents found with the given parameters:
  {'report_type_id': 13221, 'published_after': Timestamp('2025-08-15 00:00:00-0500'), ...}
```

## The irony worth one line in the report

The *confidential* 60-day disclosure data (T2/T3) has **959 days** of free archive depth.
The *public* real-time data it is meant to be compared against (T0/T1) has **5 to 31 days**.
ERCOT archives what it reveals late and discards what it reveals immediately. Any outside
researcher without a credentialed API account can study the hidden data more easily than
the public data — which is itself a finding about disclosure policy.

## Known gridstatus 0.37.0 defect

`get_real_time_adders_and_reserves()` fails on *recent* dates too, independently of
retention:

```
>>> Ercot().get_real_time_adders_and_reserves("2026-11-05")
ValueError: list.remove(x): x not in list
```

`get_as_reports()` additionally raises for any date on/after 2025-12-06, directing callers to
a `get_reports_as_dam` method that does not exist on the class (the real names are
`get_as_reports_dam` / `get_as_reports_sced`). Do not trust this library's ERCOT surface
without testing each method against a real date first.

## The resolution: free annual archive products

The rolling CDR products above are a dead end, but ERCOT *also* publishes permanent
**annual archive** products that the library has no constants for and that a retention
check of the CDR IDs never surfaces. A sweep of report type IDs 10000-27000 found **29
products with more than a year of depth**. These four carry the whole study:

| Product | RTID | Depth | What it gives |
|---|---|---|---|
| `RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_<year>` | 13231 | 2015 → 2025-12-04 | **`RTORPA` (the target) at 5-minute SCED resolution**, plus `PRC`, `RTOLCAP`, `RTOFFCAP`, system lambda and the rest of the reserve state — 33 columns, ~15 MB/year |
| `ERCOT_<year>_Hourly_WindSolar_Output` | 13424 | 2023 → 2025 | hourly system load (`ERCOT.LOAD`), wind generation, solar generation |
| `DAMASMCPC_<year>` | 13091 | 2010 → 2026 | day-ahead ancillary service clearing prices (REGUP/REGDN/RRS/NSPIN/ECRS) |
| `DAMLZHBSPP_<year>` | 13060 | 2010 → 2026 | day-ahead hub and load-zone prices |

**No credentials are used anywhere in this repository.** The ERCOT Public API archive
(`api.ercot.com/api/public-reports/archive/{emil_id}`) does exist and does cover
NP6-323-CD — an unauthenticated request returns `401`, not `404` — but it turned out to
be unnecessary.

### A trap inside RTID 13231

Two different products share that ID:

* `RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_<year>` (through 2025) — 33 columns, **has `RTORPA`**
  and the reserve quantities.
* `HIST_RT_SCED_PRC_ADDR_<year>` (2025, 2026) — 19 columns, only the *reliability
  deployment* adders (`RTRDPA*`), **no `RTORPA`, no `PRC`** — and the 2025 file is empty.

ERCOT split adders from reserves on **2025-12-05**, which is exactly why gridstatus's
source carries the two contradictory comments "Adders and reserves stopped being
published on December 5" and "Adders only started being published on December 5". The
ingest pins the filename prefix so a future rename fails loudly instead of silently
loading the wrong quantity.

## Data defects found and how they are handled

* **One corrupt interval.** 2024-06-25 16:30:13 carries `PRC = -675,037,184` MW against a
  median of 9,031. That single value drags PRC's autocorrelation from 0.995 to -0.000.
  Set to missing, excluded, documented. Not interpolated.
* **24 of 105,408 intervals (0.02%)** are absent from the 2024 adder archive. Left as
  explicit `NaN`.
* **The 60-day disclosure is 15-minute, not 5-minute.** 96 intervals/day, 1,125 resources
  each, not the ~288 SCED runs a day actually contains.
* **283 of 283 operating days** ingested for 2024-03-24 → 2024-12-31 with zero failures.

## Rate limiting

No documented ERCOT rate limit was found in the library or the readable docs (the docs
site `docs.gridstatus.io` 301s to `opensource.gridstatus.io` and returns 403). The full
ingest ran at roughly one 10 MB file per second across two parallel streams with no
throttling, retries or errors observed.
