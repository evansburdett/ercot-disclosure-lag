# ERCOT data availability — measured, not assumed

**Measured 2026-11-08** against the public ERCOT MIS document service
(`https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=<RTID>`),
using `gridstatus==0.37.0`. Reproduce with `python -m src.data.check_availability`.

This file exists because **data availability turned out to be a binding constraint on the
study design, not a detail.** Per the project's standing rules, a hole in ERCOT's published
data is a finding to report, never something to interpolate over.

## Why this matters in one sentence

ERCOT's *real-time* public products (the ORDC price adder, system lambda, 5-minute LMPs,
system load, wind, solar, reserves) are published as **rolling CDR files that ERCOT deletes
after 5–31 days.** They are "public" in the sense of *currently* public, not *archivally*
public. Only two things we need are freely available with multi-year depth.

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

## Routes to historical data

1. **ERCOT Public API archive** (`api.ercot.com/api/public-reports/archive/{emil_id}`).
   Generic over EMIL id, so it reaches NP6-323-CD even though gridstatus's bundled OpenAPI
   spec contains no named ORDC endpoint (113 endpoints, 0 matching `ordc|adder|reserve`).
   Reached in gridstatus via `ErcotAPI.get_historical_data(endpoint=..., start_date=...)`.
   **Requires** `ERCOT_API_USERNAME`, `ERCOT_API_PASSWORD`,
   `ERCOT_PUBLIC_API_SUBSCRIPTION_KEY`. Registration is free at
   <https://developer.ercot.com>. Archive depth per product must be measured once
   credentials exist — it is not guaranteed to cover the full window.
2. **Free annual archives only.** Redefines the target away from the ORDC adder onto
   15-minute hub settlement point prices, which bundle scarcity with congestion. See
   `docs/decisions.md`.

## Rate limiting

No documented ERCOT rate limit was found in the library or the readable docs (the docs site
`docs.gridstatus.io` 301s to `opensource.gridstatus.io` and returns 403). `ErcotAPI`
defaults to `sleep_seconds=0.2`, `max_retries=3`, `batch_size=1000`. Treat as unmeasured;
be conservative on the first full-window pull.
