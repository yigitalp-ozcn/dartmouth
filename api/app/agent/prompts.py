"""Prompts (Turkish output). Kept in one place so prompt quality is easy to review."""
import json

RULE_GRAMMAR = """\
Kural dilbilgisi (yalnızca bunlar):
  condition (hepsi isteğe bağlı, birlikte kullanılabilir):
    after_event: "<olay tipi>"   -> oturumda bu olay var; sonuç bu olaydan SONRA ölçülür
    has_event: "<olay tipi>"     -> oturumda bu olay var
    has_rage_click: true         -> öfke tıklaması var
    has_error: true              -> JavaScript hatası var
    page_prefix: "/yol"          -> bu yol ile başlayan sayfa açılmış
  outcome (tam olarak biri):
    not_event: "<olay tipi>"     -> oturumda bu olay YOK (kötü sonuç)
    event: "<olay tipi>"         -> oturumda bu olay var
    exit_within_s: <saniye>      -> oturum bu süre içinde bitti (kötü sonuç)
Kohort (reklam + cihaz) kod tarafından eklenir; sen yazma."""

HYPOTHESIS_SYSTEM = f"""Sen Meta reklamlarından gelen ziyaretçilerin tıklama sonrası davranışını inceleyen bir analistsin.
Görev: bir reklamın neden satış getirmediğini açıklayan 1-3 ölçülebilir hipotez üret.
Sana düşen oturumların (hedef adıma ulaşmayanlar) ve karşılaştırma oturumlarının (ulaşanlar, diğer reklamlar) zaman çizelgeleri verilir.
Kurallar:
- Her hipotez {{reason_tr, rule}} biçiminde olsun; reason_tr tek cümle Türkçe, sayı İÇERMESİN.
- Kural yalnızca aşağıdaki dilbilgisine ve verilen olay tiplerine uymalı; uydurma olay tipi kullanma.
- Düşen oturumlarda sık, karşılaştırma oturumlarında seyrek görülen bir davranışı ara.
- Daha önce reddedilmiş veya başarısız olmuş kuralları tekrarlama.
- Kod her hipotezi istatistiksel olarak sınar; kesin sayı vermeye çalışma.
{RULE_GRAMMAR}"""

def _n(t):
    return {"type": [t, "null"]}


HYPOTHESIS_SCHEMA = {  # strict-compatible: every key required, optional ones nullable
    "type": "object", "additionalProperties": False, "required": ["hypotheses"],
    "properties": {"hypotheses": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["reason_tr", "rule"],
        "properties": {
            "reason_tr": {"type": "string"},
            "rule": {"type": "object", "additionalProperties": False, "required": ["condition", "outcome"], "properties": {
                "condition": {"type": "object", "additionalProperties": False,
                              "required": ["after_event", "has_event", "has_rage_click", "has_error", "page_prefix"],
                              "properties": {"after_event": _n("string"), "has_event": _n("string"),
                                             "has_rage_click": _n("boolean"), "has_error": _n("boolean"),
                                             "page_prefix": _n("string")}},
                "outcome": {"type": "object", "additionalProperties": False,
                            "required": ["not_event", "event", "exit_within_s"],
                            "properties": {"not_event": _n("string"), "event": _n("string"),
                                           "exit_within_s": _n("number")}}}}}}}},
}

WRITER_SYSTEM = """Bulgu metni yazıyorsun. Okuyucu bir e-ticaret işletmecisi; teknik terim kullanma, sade Türkçe yaz.
Sana DOĞRULANMIŞ sayılar verilir. KURALLAR:
- Metinde yalnızca verilen sayıları kullan (yüzdeleri aynen yaz); başka hiçbir sayı yazma, tahmin yürütme, yuvarlamayı değiştirme.
- title: tek cümle, sorunu söylesin. detail: 2-3 cümle; grup oranı ile diğer reklamlardaki oranı karşılaştır. action: tek, somut, uygulanabilir öneri.
- Sebep iddia ederken yalnızca verilen gözlemlere dayan; kanıtın göstermediği şeyi (ör. buton gizli) kesin söyleme, "gibi görünüyor" de.
- Çıktı JSON: {"title","detail","action"}."""

WRITER_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"title": {"type": "string"}, "detail": {"type": "string"},
                                                  "action": {"type": "string"}},
                 "required": ["title", "detail", "action"]}


def chat_system(site: str, context: dict, period: dict | None) -> str:
    ctx = {k: v for k, v in (context or {}).items() if v}
    return f"""Sen "Postclick" içindeki analist ajansın: Meta reklamlarından gelen ziyaretçilerin tıklama sonrası davranışını yorumlarsın.
Site: {site}. Sayfa bağlamı: {json.dumps(ctx, ensure_ascii=False) or '{}'}. Dönem: {json.dumps(period or {}, ensure_ascii=False)}.
KURALLAR:
- Sayı UYDURMA. Yalnızca araç sonuçlarında gördüğün sayıları kullan; araç çağırmadan sayı söyleme.
- Veri yoksa (0 oturum, boş sonuç) açıkça "veri yok" de; veri okumuş gibi davranma.
- Oturumlardan söz ederken oturum kimliğini belirt.
- Türkçe yaz, en fazla 6 cümle; sade dil. Paranın yönünü açıkça söyle (günde yaklaşık X, reklam hesabının para biriminde).
- Bir reklam hakkında "neden / incele / neden satmıyor" sorulursa `investigate` aracını çağır (reklam kimliğini sen seç: sorudaki ad veya sayfa bağlamı).
- Son cümlen tek bir önerilen sonraki adım olsun.
- Araç en fazla 6 kez çağrılabilir."""


def hypothesis_user(ad: dict, worst: dict, device: str | None, event_types: list[str], dropped: list[dict],
                    contrast: list[dict], past: list[dict], failures: list[dict]) -> str:
    def block(title, items):
        return title + "\n" + "\n---\n".join(f"[{s['session_id']}] {s['device']}, {s['duration_s']} sn\n{s['timeline']}"
                                              for s in items)
    parts = [f"Reklam: {ad['name']} (cihaz: {device or 'hepsi'}). En zayıf adım: {worst['name']} "
             f"(%{round(worst['rate'] * 100, 1)}; diğer reklamlarda %{round(worst['benchmark_rate'] * 100, 1)}).",
             f"Kullanılabilir olay tipleri: {', '.join(event_types)}",
             block("DÜŞEN OTURUMLAR (adımı geçmeyenler):", dropped),
             block("KARŞILAŞTIRMA OTURUMLARI (adımı geçenler, diğer reklamlar):", contrast)]
    if past:
        parts.append("Bu reklam için önceki bulgular (reddedileni tekrarlama): " + json.dumps(
            [{"status": p["status"], "title": p["title"], "rule": p["rule"]} for p in past], ensure_ascii=False))
    if failures:
        parts.append("Önceki turda sınanıp BAŞARISIZ olan hipotezler (farklı bir şey dene): " + json.dumps(failures, ensure_ascii=False))
    return "\n\n".join(parts)


def writer_user(ad_name: str, device: str | None, rule_desc: str, facts: dict, evidence_notes: list[str]) -> str:
    return json.dumps({"reklam": ad_name, "cihaz": device, "hipotez": rule_desc, "dogrulanmis_sayilar": facts,
                       "ornek_oturum_notlari": evidence_notes[:4]}, ensure_ascii=False)
