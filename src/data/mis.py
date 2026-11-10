"""Access to ERCOT's public Market Information System (MIS) document service.

DOMAIN BACKGROUND (for readers new to power markets)
----------------------------------------------------
ERCOT runs the Texas electricity market. It publishes operational data as files on a
public document service. Each *product* has a numeric ``report_type_id`` (RTID). Asking
the service for an RTID returns a list of every file ERCOT is *currently* holding for
that product.

The crucial and non-obvious fact, measured in ``docs/data_availability.md``: for
real-time products ERCOT deletes files after a rolling 5-31 day window. "Public" means
*currently* public, not *archivally* public. A few products instead get permanent
annual archive files - those are the ones this study can use.

Nothing here needs credentials.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Optional

import requests

logger = logging.getLogger(__name__)

DOC_LIST_URL = "https://www.ercot.com/misapp/servlets/IceDocListJsonWS"
DOWNLOAD_URL = "https://www.ercot.com/misdownload/servlets/mirDownload"
USER_AGENT = "auburn-comp6630-academic-research"

# Report type IDs this study uses. See docs/data_availability.md for measured depth.
RTID_HIST_SCED_PRICE_ADDERS = 13231   # annual archives, 2015-2026 (5-min; see note)
RTID_SIXTY_DAY_SCED = 13052           # one zip per operating day, 2024-03-24 onward
RTID_HIST_RTM_HUB_SPP = 13061         # annual archives, 2013 onward (15-min)


@dataclass(frozen=True)
class MisDocument:
    """One file ERCOT is currently holding for a product."""

    doc_id: str
    friendly_name: str
    publish_date: str
    content_size: Optional[int]

    @property
    def url(self) -> str:
        return f"{DOWNLOAD_URL}?doclookupId={self.doc_id}"


def list_documents(report_type_id: int, timeout: int = 60) -> list[MisDocument]:
    """Return every file ERCOT currently holds for ``report_type_id``."""
    url = f"{DOC_LIST_URL}?reportTypeId={report_type_id}&_{int(time.time())}"
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    docs = resp.json()["ListDocsByRptTypeRes"]["DocumentList"]
    out = []
    for item in docs:
        d = item["Document"]
        size = d.get("ContentSize")
        out.append(
            MisDocument(
                doc_id=str(d.get("DocID")),
                friendly_name=str(d.get("FriendlyName", "")),
                publish_date=str(d.get("PublishDate", "")),
                content_size=int(size) if size not in (None, "") else None,
            )
        )
    return out


def download_cached(
    doc: MisDocument,
    dest_dir: str,
    filename: Optional[str] = None,
    timeout: int = 900,
    max_retries: int = 4,
) -> str:
    """Download ``doc`` into ``dest_dir``, reusing the file if already present.

    Caching is what makes the ingest *resumable and idempotent* (a project requirement):
    re-running never re-downloads. Raw bytes are kept on disk and never held in a
    dataframe.
    """
    os.makedirs(dest_dir, exist_ok=True)
    name = filename or f"{doc.doc_id}.zip"
    path = os.path.join(dest_dir, name)

    if os.path.exists(path) and os.path.getsize(path) > 0:
        if doc.content_size and os.path.getsize(path) != doc.content_size:
            logger.warning("size mismatch for %s, re-downloading", name)
        else:
            return path

    last_err: Optional[Exception] = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(doc.url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            tmp = path + ".part"
            with open(tmp, "wb") as fh:
                fh.write(resp.content)
            os.replace(tmp, path)
            return path
        except Exception as exc:  # pragma: no cover - network
            last_err = exc
            sleep_s = min(2 ** attempt + 1, 30)
            logger.warning("download failed (%s), retry in %ss", exc, sleep_s)
            time.sleep(sleep_s)

    raise RuntimeError(f"could not download {doc.friendly_name} ({doc.doc_id})") from last_err
