"""Redaction before the model (contracts/agent.md, "Privacy: what reaches the model"). Pure functions, no database."""
import pytest

from app.agent import redact as R

AD_ID = "120210000000000001"
SESSION = "3f2b8c1e-9a4d-4e2b-8f1a-2c3d4e5f6a7b"


@pytest.mark.parametrize("raw, placeholder", [
    ("iletişim: ayse.yilmaz+test@example.com.tr", R.EMAIL),
    ("tel +90 532 123 45 67", R.PHONE),
    ("tel 0532 123 45 67", R.PHONE),
    ("tel 05321234567", R.PHONE),
    ("tel (532) 123 45 67", R.PHONE),
    ("tel +44 20 7946 0958", R.PHONE),
    ("kart 4111 1111 1111 1111", R.CARD),
    ("kart 4111111111111111", R.CARD),
    ("tc 10000000146", R.TCKN),
    ("iban TR33 0006 1005 1978 6457 8413 26", R.IBAN),
    ("iban tr330006100519786457841326", R.IBAN),
    ("ip 192.168.1.20", R.IP),
    ("token eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4", R.TOKEN),
])
def test_masks_personal_data(raw, placeholder):
    label, value = raw.split(" ", 1)
    assert R.redact_text(raw) == f"{label} {placeholder}"


@pytest.mark.parametrize("raw", [
    "kart 4111 1111 1111 1112",          # fails Luhn
    "tc 12345678901",                    # fails the checksum
    "günde yaklaşık ₺6.548 kayıp",
    "dönüşüm %12,5 (önceki %9,1)",
    "dönem 2026-12-05 – 2026-12-18",
    "00:04 'Sepete ekle' tıklandı",
    f"reklam {AD_ID} en çok kaybettiren",  # 18-digit Meta ad id in free text
    "sürüm 1.234.567 satır",
    "p=0.0312, n=1250",
])
def test_leaves_other_text_alone(raw):
    assert R.redact_text(raw) == raw


@pytest.mark.parametrize("raw, want", [
    ("/siparis/123456", "/siparis/:id"),
    ("/hesap/ayse@example.com/adres", "/hesap/[e-posta]/adres"),
    ("/urun/kazak-2026", "/urun/kazak-2026"),
    ("/kategori/42", "/kategori/42"),
    ("/urun/kazak-p-1234567", "/urun/kazak-p-:id"),
    (f"/takip/{SESSION}", "/takip/:id"),
    ("/odeme/a1b2c3d4e5f6a7b8c9d0", "/odeme/:id"),
    ("/", "/"),
])
def test_paths(raw, want):
    assert R.redact_path(raw) == want
    assert R.redact_text(raw) == want


def test_paths_inside_text_and_urls():
    line = "00:12 /siparis/987654 açıldı\n00:20 JS hatası: user ayse@x.com not found at /hesap/55512345"
    out = R.redact_text(line)
    assert "/siparis/:id açıldı" in out and "/hesap/:id" in out and R.EMAIL in out
    assert "987654" not in out and "ayse@x.com" not in out
    url = R.redact_text("href https://shop.example.com/siparis/123456?utm_source=facebook")
    assert url == "href https://shop.example.com/siparis/:id?utm_source=facebook"
    assert R.redact_text("tarih 05/12/2026") == "tarih 05/12/2026"


def test_obj_skips_id_keys_and_masks_the_rest():
    obj = {"session_id": SESSION, "ad": AD_ID, "ad_id": AD_ID, "rule": {"cohort": {"ad_id": AD_ID}},
           "evidence_sessions": [SESSION], "name": "Kış 2026 - 4111111111111111",
           "timeline": "00:03 /hesap/ayse@x.com açıldı\n00:09 '0532 123 45 67' tıklandı",
           "rows": [{"labels": ["/siparis/123456"], "sessions": 12}], "rate_pct": 12.5}
    out = R.redact_obj(obj)
    for k in ("session_id", "ad", "ad_id", "rule", "evidence_sessions", "name"):
        assert out[k] == obj[k]
    assert out["timeline"] == "00:03 /hesap/[e-posta] açıldı\n00:09 '[telefon]' tıklandı"
    assert out["rows"] == [{"labels": ["/siparis/:id"], "sessions": 12}] and out["rate_pct"] == 12.5


def test_unmask_prefix():
    assert R.unmask_prefix("/siparis/:id") == "/siparis/"
    assert R.unmask_prefix("/urun/kazak-p-:id/yorum") == "/urun/kazak-p-"
    assert R.unmask_prefix("/hesap/[e-posta]") == "/hesap/"
    assert R.unmask_prefix("/sepet") == "/sepet"
    assert R.is_masked("/siparis/:id") and not R.is_masked("/sepet")
