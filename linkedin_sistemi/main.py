#!/usr/bin/env python3
"""
LinkedIn İçerik Üretim Sistemi — 4 Ajanlı Pipeline
Niş: Finansal Raporlama / Eğitim Sektörü

Pipeline:
  Ajan 1 (Araştırmacı) → Ajan 2 (Hukuk) → Ajan 3 (Yazar) → Ajan 4 (Editör & Planlayıcı)

Kurulum:
  pip install -r requirements.txt
  .env dosyasına ANTHROPIC_API_KEY ekle
  python main.py
"""

import sys
import anthropic
import json
import os
import re
from datetime import datetime, timedelta

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv kurulu değilse sistem env var'ından okur

# ─── Konfigürasyon ────────────────────────────────────────────────────────────

MODEL = "claude-sonnet-4-6"
NICHE = "Finansal Raporlama / Eğitim Sektörü"
TONE = "Profesyonel ama samimi — bilgi paylaşan uzman dostu"
POSTS_PER_WEEK = 3

# Tüm ajanlarda paylaşılan bağlam (prompt caching için cache_control ile gönderilir)
SHARED_CONTEXT = f"""
Hedef LinkedIn profili:
- Konu: {NICHE}
- Takipçi sayısı: 2.500
- Dil: Türkçe (teknik terimler İngilizce kalabilir)
- Ton: {TONE}
- Hedef kitle: Muhasebe uzmanları, finans yöneticileri, eğitim sektörü profesyonelleri

Bu haftanın hedefi: {POSTS_PER_WEEK} özgün, değer katan LinkedIn gönderisi üretmek.
"""

# ─── Yardımcı Fonksiyonlar ────────────────────────────────────────────────────

def extract_json(text: str) -> str:
    """Claude yanıtından JSON bloğunu ayıklar; parantez derinliği izleyerek tam bloğu bulur."""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return match.group(1).strip()
    # Hangisi metinde daha önce geliyorsa onu kullan
    obj_idx = text.find('{')
    arr_idx = text.find('[')
    if obj_idx == -1 and arr_idx == -1:
        return text
    if obj_idx == -1 or (arr_idx != -1 and arr_idx < obj_idx):
        pairs = [('[', ']'), ('{', '}')]
    else:
        pairs = [('{', '}'), ('[', ']')]
    for start_char, end_char in pairs:
        start_idx = text.find(start_char)
        if start_idx == -1:
            continue
        depth, in_string, escape_next = 0, False, False
        for i, ch in enumerate(text[start_idx:], start_idx):
            if escape_next:
                escape_next = False
                continue
            if ch == '\\' and in_string:
                escape_next = True
                continue
            if ch == '"':
                in_string = not in_string
            if not in_string:
                if ch == start_char:
                    depth += 1
                elif ch == end_char:
                    depth -= 1
                    if depth == 0:
                        return text[start_idx:i + 1]
    return text


def fix_newlines_in_strings(text: str) -> str:
    """JSON string içindeki gerçek newline karakterlerini \\n ile değiştirir."""
    result, in_string, escape_next = [], False, False
    for ch in text:
        if escape_next:
            escape_next = False
            result.append(ch)
            continue
        if ch == '\\' and in_string:
            escape_next = True
            result.append(ch)
            continue
        if ch == '"':
            in_string = not in_string
            result.append(ch)
            continue
        if in_string and ch == '\n':
            result.append('\\n')
            continue
        if in_string and ch == '\r':
            continue
        result.append(ch)
    return ''.join(result)


def parse_response(response: anthropic.types.Message):
    """API yanıtından metin çıkarır ve JSON olarak parse eder."""
    text = next((b.text for b in response.content if b.type == "text"), "")
    clean = extract_json(text)
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        fixed = fix_newlines_in_strings(clean)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError as e:
            print(f"\n  [DEBUG] JSON parse hatası: {e}")
            print(f"  [DEBUG] stop_reason: {response.stop_reason}")
            print(f"  [DEBUG] Yanıt sonu (son 200 karakter):\n  ...{fixed[-200:]}\n")
            raise


def get_posting_schedule() -> list:
    """Önümüzdeki en iyi 3 LinkedIn yayın gününü döndürür.

    LinkedIn için optimal günler:
      Salı   09:00 — profesyoneller sabah okur
      Perşembe 12:00 — öğle saati yüksek etkileşim
      Pazar   19:00 — hafta sonu rahat okuma zamanı
    """
    optimal = {1: ("Salı", "09:00"), 3: ("Perşembe", "12:00"), 6: ("Pazar", "19:00")}
    schedule, current = [], datetime.now() + timedelta(days=1)
    while len(schedule) < POSTS_PER_WEEK:
        if current.weekday() in optimal:
            gun, saat = optimal[current.weekday()]
            schedule.append({
                "sira": len(schedule) + 1,
                "gun": gun,
                "tarih": current.strftime("%d.%m.%Y"),
                "saat": saat,
            })
        current += timedelta(days=1)
    return schedule


# ─── Ajan 1: Araştırmacı ──────────────────────────────────────────────────────

def run_agent_1(client: anthropic.Anthropic) -> list:
    """Türkiye gündeminden yüksek potansiyelli konu önerileri üretir."""
    print("  Türkiye gündemi ve LinkedIn trendleri taranıyor...")

    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=[{
            "type": "text",
            "text": SHARED_CONTEXT + """
Görevin: Bu hafta için 5 güncel LinkedIn konu önerisi sunmak.
Türkiye iş gündemi, BDDK/SPK/MEB haberleri ve LinkedIn algoritmik trendleri hakkında bilgilisin.
Çıktı: Yalnızca JSON array — başka metin ekleme.
""",
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"""
'{NICHE}' nişi için bu hafta LinkedIn'de gündem olabilecek 5 konu öner.

JSON formatı:
[
  {{
    "baslik": "Konu başlığı",
    "neden_guncel": "Neden şu an günceldir (1 cümle)",
    "icerik_acisi": "Nasıl ele alınmalı: hikaye|veri|liste|deneyim|analiz",
    "hedef_duygu": "Okuyucuda uyandırılması gereken duygu veya tepki",
    "etkilesim_potansiyeli": "dusuk|orta|yuksek"
  }}
]
""",
        }],
    )

    topics = parse_response(response)
    print(f"  ✓ {len(topics)} konu bulundu")
    return topics


# ─── Ajan 2: Hukuk Kontrolcüsü ───────────────────────────────────────────────

def run_agent_2(client: anthropic.Anthropic, topics: list) -> list:
    """Konuları Türk hukuku açısından değerlendirip onaylananları döndürür."""
    print("  KVKK, SPK ve eğitim mevzuatı kontrol ediliyor...")

    response = client.messages.create(
        model=MODEL,
        max_tokens=3000,
        system=[{
            "type": "text",
            "text": SHARED_CONTEXT + """
Görevin: LinkedIn içerik konularını Türk hukuku açısından denetlemek.
Kontrol kriterleri:
  • KVKK: Kişisel veri içermemeli
  • SPK/BDDK: Yatırım tavsiyesi niteliği taşımamalı (sorumluluk reddi ifadesi ile paylaşılabilir)
  • MEB: Eğitim kurumlarına yönelik yanıltıcı bilgi içermemeli
  • Haksız rekabet: Belirli rakipleri/kurumları karalamamalı
  • Telif: Kaynak gösterme zorunluluğu varsa belirtilmeli
Çıktı: Yalnızca JSON array.
""",
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"""
Şu konuları yasal açıdan değerlendir:

{json.dumps(topics, ensure_ascii=False, indent=2)}

JSON formatı:
[
  {{
    "baslik": "Konunun başlığı (aynen koru)",
    "durum": "UYGUN|DİKKAT|RİSKLİ",
    "notlar": ["uyarı 1", "uyarı 2"],
    "onay": true
  }}
]
Kural: UYGUN ve DİKKAT → onay:true | RİSKLİ → onay:false
""",
        }],
    )

    legal_results = parse_response(response)

    # Orijinal konularla birleştir, onaylananları filtrele
    approved = []
    for topic in topics:
        legal = next(
            (l for l in legal_results if l.get("baslik") == topic["baslik"]),
            {"durum": "UYGUN", "notlar": [], "onay": True},
        )
        if legal.get("onay", True):
            approved.append({
                **topic,
                "hukuki_durum": legal.get("durum", "UYGUN"),
                "hukuki_notlar": legal.get("notlar", []),
            })

    # Haftada POSTS_PER_WEEK gönderi hedefi
    approved = approved[:POSTS_PER_WEEK]
    print(f"  ✓ {len(approved)}/{len(topics)} konu onaylandı")
    return approved


# ─── Ajan 3: Yazar ────────────────────────────────────────────────────────────

def run_agent_3(client: anthropic.Anthropic, approved_topics: list) -> list:
    """Her onaylı konu için LinkedIn gönderisi yazar."""
    print(f"  {len(approved_topics)} LinkedIn gönderisi yazılıyor...")

    response = client.messages.create(
        model=MODEL,
        max_tokens=5000,
        system=[{
            "type": "text",
            "text": SHARED_CONTEXT + f"""
Görevin: Onaylı konular için etkileyici LinkedIn gönderileri yazmak.
Ton: {TONE}

GÖNDERI YAPISI (bu sırayla):
1. HOOK (1-2 cümle) — "Daha fazla gör" öncesi görünür; scroll'u durdurmalı.
   Güçlü açıcılar: Şaşırtıcı istatistik | Karşı sezgisel bir önerme | Keskin bir soru
2. GELİŞME (3-5 paragraf) — Her paragraf max 3 satır. Nefes alacak boşluk bırak.
3. ÇIKARIM — "Benim öğrendiğim şu:" tarzı 1-2 cümle pratik özet
4. CTA — Yoruma çeken spesifik bir soru (örn: "Siz nasıl yaklaşıyorsunuz?")
5. HASHTAGLER — Son satır, ayrı, 5-7 adet (#FinansalRaporlama #Muhasebe vs.)

Kural: Emoji ölçülü kullan (toplam max 5). Madde listesi yerine düz yazı tercih et.
Çıktı: Yalnızca JSON array.
""",
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"""
Bu onaylı konular için LinkedIn gönderileri yaz:

{json.dumps(approved_topics, ensure_ascii=False, indent=2)}

JSON formatı:
[
  {{
    "baslik": "Konunun başlığı",
    "gonderi_metni": "Tam gönderi (boş satırlarla ayrılmış paragraflar)",
    "hook_preview": "İlk 150 karakter (LinkedIn önizlemesi için)",
    "hashtagler": ["#tag1", "#tag2"]
  }}
]
""",
        }],
    )

    posts = parse_response(response)
    print(f"  ✓ {len(posts)} gönderi yazıldı")
    return posts


# ─── Ajan 4: Editör & Planlayıcı ─────────────────────────────────────────────

def run_agent_4(client: anthropic.Anthropic, posts: list) -> dict:
    """Gönderileri son düzenlemeyle güçlendirir ve haftalık takvimi oluşturur."""
    print("  Gönderiler düzenleniyor, takvim hazırlanıyor...")

    schedule = get_posting_schedule()

    response = client.messages.create(
        model=MODEL,
        max_tokens=10000,
        system=[{
            "type": "text",
            "text": SHARED_CONTEXT + """
Görevin: Gönderileri son kez düzenleyip yayın takvimi oluşturmak.

DÜZENLEME KRİTERLERİ:
  • Hook güçlendirme: İlk cümle daha keskin yapılabilir mi?
  • Akıcılık: Tekrar eden kelime, kaba geçiş var mı?
  • CTA netliği: Okuyucuya ne yapması gerektiği açık mı?
  • Yazım/noktalama düzeltmeleri
  • Paragraf uzunluğu: 4+ satır varsa böl

Çıktı: {"gonderiler": [...], "haftalik_ozet": "..."}
""",
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"""
Gönderileri düzenle ve takvim tarihlerini ata:

GÖNDERILER:
{json.dumps(posts, ensure_ascii=False, indent=2)}

YAYIM TAKVİMİ SEÇENEKLERI:
{json.dumps(schedule, ensure_ascii=False, indent=2)}

JSON formatı:
{{
  "gonderiler": [
    {{
      "baslik": "...",
      "orijinal_metin": "...",
      "duzenlenmis_metin": "...",
      "degisiklikler": ["yapılan düzenleme 1", "yapılan düzenleme 2"],
      "yayim_gunu": "Salı/Perşembe/Pazar",
      "yayim_tarihi": "GG.AA.YYYY",
      "yayim_saati": "SS:DD",
      "strateji_notu": "Bu gönderinin neden etkili olacağı (1-2 cümle)"
    }}
  ],
  "haftalik_ozet": "Bu haftaki içerik stratejisinin 2-3 cümle özeti"
}}
""",
        }],
    )

    result = parse_response(response)
    print(f"  ✓ {len(result.get('gonderiler', []))} gönderi düzenlendi ve planlandı")
    return result


# ─── Çıktı Kaydetme ───────────────────────────────────────────────────────────

def save_outputs(full_data: dict, final: dict) -> tuple[str, str]:
    """Hem JSON (arşiv) hem de kopyala-yapıştır için .txt dosyası oluşturur."""
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    json_file = f"linkedin_icerikleri_{ts}.json"
    txt_file = f"linkedin_icerikleri_{ts}.txt"

    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(full_data, f, ensure_ascii=False, indent=2)

    with open(txt_file, "w", encoding="utf-8") as f:
        f.write(f"LinkedIn İçerik Planı — {datetime.now().strftime('%d.%m.%Y')}\n")
        f.write("=" * 60 + "\n\n")

        for post in final.get("gonderiler", []):
            f.write(f"📅 {post.get('yayim_gunu','')}  {post.get('yayim_tarihi','')}  saat {post.get('yayim_saati','')}\n")
            f.write(f"Konu: {post.get('baslik','')}\n")
            f.write("-" * 40 + "\n")
            metin = post.get("duzenlenmis_metin") or post.get("gonderi_metni", "")
            f.write(metin + "\n\n")
            if post.get("strateji_notu"):
                f.write(f"[Strateji notu: {post['strateji_notu']}]\n")
            if post.get("degisiklikler"):
                f.write(f"[Düzenlemeler: {', '.join(post['degisiklikler'])}]\n")
            f.write("\n" + "=" * 60 + "\n\n")

        if final.get("haftalik_ozet"):
            f.write(f"Haftalık Strateji Özeti:\n{final['haftalik_ozet']}\n")

    return txt_file, json_file


# ─── Ana Pipeline ─────────────────────────────────────────────────────────────

def main():
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("""
ANTHROPIC_API_KEY bulunamadı!

API anahtarı almak için:
  1. https://console.anthropic.com adresine gidin
  2. "API Keys" > "Create Key" butonuna tıklayın
  3. Bu klasörde .env dosyası oluşturun:
       ANTHROPIC_API_KEY=sk-ant-...buraya-anahtarınızı-yapıştırın...
  4. Tekrar çalıştırın: python main.py

Tahmini maliyet: Her çalıştırmada ~0.50-1.50 USD (claude-opus-4-7)
""")
        return

    client = anthropic.Anthropic(api_key=api_key)

    print(f"""
╔══════════════════════════════════════════════════╗
║     LinkedIn İçerik Üretim Sistemi — 4 Ajan     ║
║     Niş : {NICHE:<38} ║
║     Hedef: Haftada {POSTS_PER_WEEK} gönderi                       ║
╚══════════════════════════════════════════════════╝
""")

    try:
        print("🔍 AJAN 1: Araştırmacı")
        topics = run_agent_1(client)

        print("\n⚖️  AJAN 2: Hukuk Kontrolcüsü")
        approved_topics = run_agent_2(client, topics)

        if not approved_topics:
            print("❌ Onaylanan konu bulunamadı. Lütfen konuları elle gözden geçirin.")
            return

        print("\n✍️  AJAN 3: Yazar")
        posts = run_agent_3(client, approved_topics)

        print("\n📅 AJAN 4: Editör & Planlayıcı")
        final = run_agent_4(client, posts)

        # Tüm pipeline verisini birleştir
        full_data = {
            "meta": {
                "nish": NICHE,
                "model": MODEL,
                "tarih": datetime.now().isoformat(),
                "haftalik_hedef": POSTS_PER_WEEK,
            },
            "ajan1_arastirma": topics,
            "ajan2_hukuk": approved_topics,
            "ajan3_yazilar": posts,
            "ajan4_final": final,
        }

        txt_file, json_file = save_outputs(full_data, final)

        print(f"""
{'═'*52}
✅  TAMAMLANDI!

📄 Dosyalar:
   {txt_file}  ← LinkedIn'e kopyala-yapıştır
   {json_file}   ← Tam arşiv

📋 BU HAFTANIN YAYIM PLANI:""")

        for p in final.get("gonderiler", []):
            print(f"   {p.get('yayim_gunu','?'):<10} {p.get('yayim_tarihi','')}  {p.get('yayim_saati','')}")
            print(f"   → {p.get('baslik','')}\n")

        if final.get("haftalik_ozet"):
            print(f"💡 Strateji: {final['haftalik_ozet']}")

        print(f"{'═'*52}\n")

    except json.JSONDecodeError as e:
        print(f"\n❌ JSON parse hatası: {e}\n   Lütfen tekrar çalıştırın.")
    except anthropic.APIError as e:
        print(f"\n❌ API hatası: {e}")
    except KeyboardInterrupt:
        print("\n\n⚠️  Kullanıcı tarafından durduruldu.")


if __name__ == "__main__":
    main()
