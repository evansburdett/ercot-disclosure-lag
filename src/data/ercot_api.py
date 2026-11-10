"""Authenticated client for ERCOT's public API archives.

WHY THIS EXISTS
---------------
The free MIS archives give us the target and the realised public series, but they do not
give us *forecast vintages*: what ERCOT's load, wind and solar forecasts actually said at
a moment in the past. For a day-ahead study we need exactly that, because a trader
bidding at 10am on D-1 sees forecasts, not outcomes. Using realised values instead would
be leakage.

Those vintages live behind ERCOT's credentialed API, which needs a subscription key and
an OAuth token obtained from a username and password. Credentials are read from .env and
never logged. The rest of this project needs no credentials at all; this module is the
only part that does.
"""
from __future__ import annotations

import io
import logging
import os
import time
import zipfile

import pandas as pd
import requests

logger = logging.getLogger(__name__)

TOKEN_URL = ("https://ercotb2c.b2clogin.com/ercotb2c.onmicrosoft.com/"
             "B2C_1_PUBAPI-ROPC-FLOW/oauth2/v2.0/token")
CLIENT_ID = "fec253ea-0d06-4272-a5e6-b478baeecd70"
BASE = "https://api.ercot.com/api/public-reports"
TOKEN_TTL = 3300          # refresh a little before the hour is up


def load_env(path: str = ".env") -> dict:
    out = {}
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                out[k] = v
    for k in ("ERCOT_API_KEY", "ERCOT_USER", "ERCOT_PASSWORD"):
        out.setdefault(k, os.environ.get(k, ""))
    return out


class ErcotApi:
    """Minimal client: authenticate, list an archive, download a document."""

    # Measured 2026-11-09: roughly 30 requests per minute. Thirteen back-to-back calls
    # drew an HTTP 429 with "Retry-After: 3", so a sustained pause of about two seconds
    # stays inside the budget. Going faster is slower overall, because the backoff costs
    # more than the pause would have.
    def __init__(self, env: dict | None = None, sleep_seconds: float = 2.1):
        self.env = env or load_env()
        missing = [k for k in ("ERCOT_API_KEY", "ERCOT_USER", "ERCOT_PASSWORD") if not self.env.get(k)]
        if missing:
            raise RuntimeError(f"missing credentials in .env: {missing}")
        self.sleep_seconds = sleep_seconds
        self._token = None
        self._token_at = 0.0

    @property
    def token(self) -> str:
        if self._token and (time.time() - self._token_at) < TOKEN_TTL:
            return self._token
        r = requests.post(TOKEN_URL, timeout=45, data={
            "grant_type": "password", "username": self.env["ERCOT_USER"],
            "password": self.env["ERCOT_PASSWORD"],
            "scope": f"openid {CLIENT_ID} offline_access",
            "client_id": CLIENT_ID, "response_type": "id_token"})
        r.raise_for_status()
        tok = r.json().get("id_token")
        if not tok:
            raise RuntimeError("ERCOT returned no id_token (check username and password)")
        self._token, self._token_at = tok, time.time()
        logger.info("obtained ERCOT API token")
        return tok

    @property
    def headers(self) -> dict:
        return {"Ocp-Apim-Subscription-Key": self.env["ERCOT_API_KEY"],
                "Authorization": f"Bearer {self.token}"}

    def _get(self, url: str, params: dict | None = None, timeout: int = 180,
             max_retries: int = 5) -> requests.Response:
        """GET with backoff on throttling and transient server errors."""
        delay = 2.0
        for attempt in range(max_retries + 1):
            resp = requests.get(url, headers=self.headers, params=params, timeout=timeout)
            if resp.status_code < 400:
                time.sleep(self.sleep_seconds)
                return resp
            if resp.status_code == 401 and attempt == 0:
                self._token = None          # force a refresh once, then retry
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                wait = float(resp.headers.get("Retry-After", delay))
                logger.warning("HTTP %s, retrying in %.0fs", resp.status_code, wait)
                time.sleep(min(wait, 60))
                delay = min(delay * 2, 60)
                continue
            return resp
        return resp

    def list_archives(self, emil_id: str, start: str, end: str, size: int = 1000) -> list[dict]:
        """Archive records posted in [start, end), newest first.

        ``size`` is deliberately large. ERCOT throttles aggressively, and a month of a
        roughly-hourly product is about 720 records, so paging at 100 meant eight calls
        per month per product and a stream of HTTP 429s. One call per month is enough.
        """
        out, page = [], 1
        while True:
            r = self._get(f"{BASE}/archive/{emil_id}", params={
                "postDatetimeFrom": start, "postDatetimeTo": end, "size": size, "page": page})
            if r.status_code != 200:
                raise RuntimeError(f"{emil_id}: HTTP {r.status_code} {r.text[:160]}")
            j = r.json()
            out.extend(j.get("archives", []))
            meta = j.get("_meta", {})
            if page >= int(meta.get("totalPages", 1)) or not j.get("archives"):
                return out
            page += 1

    def download_csv(self, emil_id: str, doc_id: int) -> pd.DataFrame:
        """Download one archived document and parse it as CSV (they arrive zipped)."""
        r = self._get(f"{BASE}/archive/{emil_id}", params={"download": doc_id})
        if r.status_code != 200:
            raise RuntimeError(f"{emil_id} doc {doc_id}: HTTP {r.status_code} {r.text[:160]}")
        blob = r.content
        if blob[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
                return pd.read_csv(z.open(name), low_memory=False)
        return pd.read_csv(io.BytesIO(blob), low_memory=False)
