"""The reserved demo and flagged sample sites must never access real Meta accounts."""
from ..db import fetchone

SAMPLE_MESSAGE = "Bu örnek sitedir, gerçek hesabını kendi sitende bağla"


def is_sample(site: str) -> bool:
    if site == "demo":
        return True
    row = fetchone("SELECT s.is_sample OR EXISTS (SELECT 1 FROM meta_connections c WHERE c.site_id=s.id "
                   "AND c.source='sample') AS is_sample FROM sites s WHERE s.id=%(s)s", {"s": site})
    return bool(row and row["is_sample"])

