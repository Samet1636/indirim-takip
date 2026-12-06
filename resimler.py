"""
Resmi olmayan ürünlere, birebir aynı ürünün başka kaynaktaki resmini verir.

marketfiyati.org.tr'den gelen ~1.500 üründe (çoğu marketin kendi markası) resim yok. Aynı ürün
başka bir kaynakta resimliyse onun resmi kullanılır. Önce aynı marketin diğer kaynağına bakılır
(A101 Kapıda, BİM aktüel), sonra diğer marketlere.

"Birebir aynı" = ad normalleştirilince (küçük harf, noktalama yok, birimler tek yazım, kelime sırası
önemsiz) kelimeleri tıpatıp aynı. Benzerlik puanı kullanılmaz: "Pastacı Kreması 156 Gr" ile
"Kakaolu Pastacı Kreması 144 Gr" gibi yanlış eşleşmeler olmasın.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

_TR = str.maketrans({"İ": "i", "I": "ı", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u"})
_BIRIM = {"gr": "g", "gram": "g", "grm": "g", "lt": "l", "litre": "l", "ltr": "l", "cl": "cl",
          "kilo": "kg", "kgr": "kg", "mlt": "ml", "adt": "adet", "ad": "adet", "li": "adet", "lu": "adet",
          "lı": "adet", "lü": "adet"}
BOZUK = {"https://www.bim.com.tr", "https://www.bim.com.tr/"}     # eski BİM aktüel hatası (xsrc)


def gecerli(adres: Optional[str]) -> bool:
    return bool(adres) and adres.startswith("http") and adres not in BOZUK


def anahtar(ad: str) -> Tuple[str, ...]:
    """'Heinz Mayonez 505 Gr' ve 'Heinz Mayonez 505 G' -> aynı anahtar."""
    t = ad.translate(_TR).lower()
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)                       # 2,5 -> 2.5
    t = re.sub(r"(\d)([a-zçğıöşü])", r"\1 \2", t)              # 500g -> 500 g
    t = re.sub(r"(\d)\s*x\s*(\d)", r"\1 x \2", t)               # 6x200 -> 6 x 200
    t = re.sub(r"['’`]", " ", t)                                # 15'li -> 15 li
    kelimeler = re.findall(r"[a-zçğıöşü]+|\d+(?:\.\d+)?", t)
    out = []
    for k in kelimeler:
        k = _BIRIM.get(k, k)
        if re.fullmatch(r"\d+\.0+", k):
            k = k.split(".")[0]                                 # 1.0 -> 1
        out.append(k)
    return tuple(sorted(out))


def kaynaklar(conn: sqlite3.Connection, gun: int = 30, today: Optional[str] = None) -> List[dict]:
    """Son `gun` günde görülmüş, resmi geçerli bütün ürünler (katalogdan çıkarılanlar dahil)."""
    bugun = date.fromisoformat(today) if today else date.today()
    rows = conn.execute("SELECT market, name, image_url FROM products WHERE last_seen >= ? AND image_url LIKE 'http%'",
                        ((bugun - timedelta(days=gun)).isoformat(),)).fetchall()
    return [{"market": r[0], "name": r[1], "image_url": r[2]} for r in rows if gecerli(r[2])]


def tamamla(urunler: Iterable[dict], kaynak: Iterable[dict]) -> int:
    """Resmi olmayan ürünlerin image_url'ini doldurur (yerinde). Doldurulan sayısını döner."""
    ayni_market: Dict[Tuple[str, Tuple[str, ...]], str] = {}
    herhangi: Dict[Tuple[str, ...], str] = {}
    for k in kaynak:
        a = anahtar(k["name"])
        if len(a) < 2:                                          # tek kelimelik adlar ("Domates") çok genel
            continue
        ayni_market.setdefault((k["market"], a), k["image_url"])
        herhangi.setdefault(a, k["image_url"])
    sayi = 0
    for u in urunler:
        if gecerli(u.get("image_url")):
            continue
        a = anahtar(u["name"])
        resim = ayni_market.get((u["market"], a)) or herhangi.get(a)
        u["image_url"] = resim                                  # bozuk BİM adresi de temizlenir
        sayi += bool(resim)
    return sayi
