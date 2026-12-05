"""Turkish-aware lowercasing. Must stay identical to the SQL function tr_lower in schema.sql."""

_MAP = str.maketrans("IİŞĞÜÖÇ", "ıişğüöç")


def tr_lower(s: str | None) -> str | None:
    """Trim, map Turkish capitals explicitly (I→ı, İ→i, …), then lowercase. 'KIŞ 2026' → 'kış 2026'."""
    if s is None:
        return None
    return s.strip().translate(_MAP).lower()
