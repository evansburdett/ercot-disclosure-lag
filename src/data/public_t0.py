"""Free public archives that make T0 a fair baseline.

WHY THIS FILE EXISTS
--------------------
ERCOT deletes its rolling real-time public products after 5-31 days, so an early version
of this study had T0 = price + calendar only. That is a strawman: it would have inflated
every tier gap. These three ANNUAL archive products are free, go back years, and restore
system load, wind, solar and day-ahead prices to the public baseline.

| Product | RTID | Gives |
|---|---|---|
| ERCOT_<year>_Hourly_WindSolar_Output | 13424 | hourly system load, wind generation, solar generation |
| DAMASMCPC_<year>                     | 13091 | day-ahead ancillary service clearing prices |
| DAMLZHBSPP_<year>                    | 13060 | day-ahead hub and load-zone prices |

AVAILABILITY - the part that matters for leakage
------------------------------------------------
* **Day-ahead values are known the day before.** ERCOT clears the day-ahead market around
  13:30 on D-1 and publishes prices for all 24 hours of day D. So at any time t on day D
  the model may legitimately see the day-ahead price for the *current* hour and for
  *later* hours. This is real information a participant has, not leakage.
* **Hourly actuals are hour-ENDING.** The row stamped 01:00 describes 00:00-01:00 and only
  exists once that hour is over. We therefore forward-fill from the last row whose
  hour-ending stamp is <= t. Maximum staleness one hour.
* These are hourly, whereas a real participant sees load/wind/solar every few minutes.
  T0 is therefore slightly *weaker* than reality, which keeps T2 - T0 an upper bound.
"""
from __future__ import annotations

import io
import logging
import zipfile

import pandas as pd

logger = logging.getLogger(__name__)

RTID_HOURLY_WIND_SOLAR = 13424
RTID_DAM_AS_MCPC = 13091
RTID_DAM_HUB_SPP = 13060

# Trading hubs kept from the day-ahead price file. HB_HUBAVG is the ERCOT-wide hub
# average - the closest thing to a single system-wide day-ahead price.
KEEP_SETTLEMENT_POINTS = ("HB_HUBAVG", "HB_BUSAVG", "HB_NORTH", "HB_SOUTH", "HB_WEST", "HB_HOUSTON")


def _hour_ending_to_timestamp(date: pd.Series, hour_ending: pd.Series) -> pd.Series:
    """ERCOT writes hours as 01:00..24:00. Hour 24:00 is midnight of the NEXT day."""
    d = pd.to_datetime(date, format="%m/%d/%Y", errors="coerce")
    he = hour_ending.astype(str).str.strip().str.slice(0, 2).astype(int)
    return d + pd.to_timedelta(he, unit="h")


def _read_single_member(path: str) -> tuple[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        name = zf.namelist()[0]
        return name, zf.read(name)


def parse_dam_as_mcpc(path: str) -> pd.DataFrame:
    """Day-ahead ancillary service clearing prices, hourly, indexed by hour ending."""
    name, data = _read_single_member(path)
    df = pd.read_csv(io.BytesIO(data)) if name.lower().endswith(".csv") else pd.read_excel(io.BytesIO(data))
    df.columns = [str(c).strip() for c in df.columns]
    ts = _hour_ending_to_timestamp(df["Delivery Date"], df["Hour Ending"])
    out = pd.DataFrame(index=ts)
    for col in ("REGDN", "REGUP", "RRS", "NSPIN", "ECRS"):
        if col in df.columns:
            out[f"dam_as_{col.lower()}"] = pd.to_numeric(df[col], errors="coerce").to_numpy()
    out.index.name = "hour_ending"
    return out[~out.index.duplicated(keep="last")].sort_index()


def parse_dam_hub_spp(path: str) -> pd.DataFrame:
    """Day-ahead settlement point prices, hourly, pivoted to one column per hub."""
    _name, data = _read_single_member(path)
    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    frames = []
    for df in sheets.values():
        df.columns = [str(c).strip() for c in df.columns]
        if "Settlement Point" not in df.columns:
            continue
        df = df[df["Settlement Point"].isin(KEEP_SETTLEMENT_POINTS)].copy()
        df["ts"] = _hour_ending_to_timestamp(df["Delivery Date"], df["Hour Ending"])
        df["Settlement Point Price"] = pd.to_numeric(df["Settlement Point Price"], errors="coerce")
        frames.append(df[["ts", "Settlement Point", "Settlement Point Price"]])
    if not frames:
        raise ValueError(f"{path}: no sheet contained settlement point prices")
    long = pd.concat(frames, ignore_index=True)
    wide = long.pivot_table(index="ts", columns="Settlement Point",
                            values="Settlement Point Price", aggfunc="last")
    wide.columns = [f"dam_spp_{c.lower()}" for c in wide.columns]
    wide.index.name = "hour_ending"
    return wide.sort_index()


def parse_hourly_wind_solar(path: str) -> pd.DataFrame:
    """Hourly system load, wind generation and solar generation.

    The downloaded file is itself an .xlsx (not a zip containing one). Sheets 'Wind Data'
    and 'Solar Data' both carry ERCOT.LOAD; we take load from the wind sheet.
    """
    data = open(path, "rb").read()
    xl = pd.ExcelFile(io.BytesIO(data))

    def sheet(name: str) -> pd.DataFrame:
        raw = xl.parse(name, header=None)
        hdr = None
        for r in range(min(10, len(raw))):
            if any("Hour-Ending" in str(v) for v in raw.iloc[r].tolist()):
                hdr = r
                break
        if hdr is None:
            raise ValueError(f"{path}: no header row in sheet {name!r}")
        df = raw.iloc[hdr + 1:].copy()
        df.columns = [str(c).strip() for c in raw.iloc[hdr].tolist()]
        df["ts"] = pd.to_datetime(df["Time (Hour-Ending)"], errors="coerce")
        return df.dropna(subset=["ts"]).set_index("ts")

    wind = sheet("Wind Data")
    solar = sheet("Solar Data")

    out = pd.DataFrame(index=wind.index)
    out["load_mw"] = pd.to_numeric(wind["ERCOT.LOAD"], errors="coerce")
    out["wind_gen_mw"] = pd.to_numeric(wind["ERCOT.WIND.GEN"], errors="coerce")
    if "Wind 1-hr MW change" in wind.columns:
        out["wind_1hr_change_mw"] = pd.to_numeric(wind["Wind 1-hr MW change"], errors="coerce")
    if "Wind Output, % of Load" in wind.columns:
        out["wind_pct_of_load"] = pd.to_numeric(wind["Wind Output, % of Load"], errors="coerce")

    s = pd.DataFrame(index=solar.index)
    s["solar_gen_mw"] = pd.to_numeric(solar["ERCOT.PVGR.GEN"], errors="coerce")
    if "Solar 1-hr MW change" in solar.columns:
        s["solar_1hr_change_mw"] = pd.to_numeric(solar["Solar 1-hr MW change"], errors="coerce")

    out = out.join(s, how="outer")
    out["net_load_mw"] = out["load_mw"] - out["wind_gen_mw"].fillna(0) - out["solar_gen_mw"].fillna(0)
    out.index.name = "hour_ending"
    return out[~out.index.duplicated(keep="last")].sort_index()


def align_actuals_to_grid(hourly: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Hour-ENDING actuals: at t use the last hour that has finished (stamp <= t)."""
    aligned = hourly.reindex(hourly.index.union(index)).sort_index().ffill().reindex(index)
    return aligned


def align_day_ahead_to_grid(hourly: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Day-ahead values are known the previous afternoon.

    Returns the day-ahead value for the hour CONTAINING t, and for the NEXT hour - both
    legitimately known at t.
    """
    covering = index.floor("h") + pd.Timedelta(hours=1)   # hour-ending label covering t
    now = hourly.reindex(covering)
    now.index = index
    nxt = hourly.reindex(covering + pd.Timedelta(hours=1))
    nxt.index = index
    nxt.columns = [f"{c}_next_hour" for c in nxt.columns]
    return pd.concat([now, nxt], axis=1)
