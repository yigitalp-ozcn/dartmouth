"""Presentation labels only: attribution keys stay unchanged in filters and storage."""
NO_AD = "Reklamsız / bilinmiyor"
NO_CAMPAIGN = "Kampanyasız / bilinmiyor"
UNKNOWN = "Bilinmiyor"
SOURCE_LABELS = {
    "direct": "Doğrudan", "meta": "Meta", "google": "Google",
    "organic_social": "Sosyal medya", "referral": "Yönlendirme", "email": "E-posta",
}


def attribution_label(dimension: str, value: str | None) -> str:
    if not value:
        if dimension in ("ad", "ad_id", "adset", "campaign"):
            return NO_AD
        if dimension == "utm_campaign":
            return NO_CAMPAIGN
        return UNKNOWN
    if dimension == "source":
        return SOURCE_LABELS.get(value, value)
    return value
