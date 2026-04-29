#!/usr/bin/env python3
"""
En son üretilen linkedin_icerikleri_*.json dosyasını okur,
ajan4_final gönderilerini posts.json'a ekler (tekrar yok).
GitHub Actions ve ilk kurulum için kullanılır.
"""

import json
import os
import glob
import re
from datetime import datetime

def slugify(text: str) -> str:
    replacements = {'ğ':'g','ş':'s','ı':'i','ü':'u','ö':'o','ç':'c',
                    'Ğ':'g','Ş':'s','İ':'i','Ü':'u','Ö':'o','Ç':'c'}
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s-]', '', text)
    text = re.sub(r'\s+', '-', text.strip())
    return text[:50].rstrip('-')

script_dir  = os.path.dirname(os.path.abspath(__file__))
repo_root   = os.path.dirname(script_dir)
posts_file  = os.path.join(repo_root, 'posts.json')

# En son JSON dosyasını bul
json_files = sorted(glob.glob(os.path.join(script_dir, 'linkedin_icerikleri_*.json')))
if not json_files:
    print("Hata: linkedin_icerikleri_*.json bulunamadı.")
    exit(1)

latest = json_files[-1]
print(f"İşleniyor: {latest}")

with open(latest, encoding='utf-8') as f:
    data = json.load(f)

# Mevcut posts.json'u yükle
try:
    with open(posts_file, encoding='utf-8') as f:
        existing = json.load(f)
except FileNotFoundError:
    existing = []

existing_titles = {p['baslik'] for p in existing}

# ajan3'ten hashtag eşlemesi
hashtag_map = {p['baslik']: p.get('hashtagler', [])
               for p in data.get('ajan3_yazilar', [])}

new_posts = []
for post in data.get('ajan4_final', {}).get('gonderiler', []):
    if post['baslik'] in existing_titles:
        print(f"  Atlandı (zaten var): {post['baslik'][:60]}")
        continue

    tarih_str = post.get('yayim_tarihi', '')
    try:
        tarih = datetime.strptime(tarih_str, '%d.%m.%Y').strftime('%Y-%m-%d')
    except ValueError:
        tarih = datetime.now().strftime('%Y-%m-%d')

    icerik = post.get('duzenlenmis_metin') or post.get('orijinal_metin', '')

    new_posts.append({
        'id':           f"{tarih}-{slugify(post['baslik'])}",
        'baslik':       post['baslik'],
        'yayim_tarihi': tarih,
        'yayim_saati':  post.get('yayim_saati', ''),
        'yayim_gunu':   post.get('yayim_gunu', ''),
        'icerik':       icerik,
        'hashtagler':   hashtag_map.get(post['baslik'], []),
        'strateji_notu': post.get('strateji_notu', ''),
    })
    print(f"  Eklendi: {post['baslik'][:60]}")

all_posts = new_posts + existing   # yeniler önce

with open(posts_file, 'w', encoding='utf-8') as f:
    json.dump(all_posts, f, ensure_ascii=False, indent=2)

print(f"\nTamamlandı. Toplam: {len(all_posts)} yazı ({len(new_posts)} yeni)")
