"""Ağa çıkmadan, örnek yanıtlarla ayrıştırıcıları test eder:  pytest -q"""
import json
from datetime import date
from pathlib import Path

import db
from scrapers.base import parse_tr_price
from scrapers.bim import find_period_links, parse_bim_html, parse_tr_date
from scrapers.migros import parse_migros_payload

FIX = Path(__file__).parent / "fixtures"


def test_parse_tr_price():
    assert parse_tr_price("1.299,90 ₺") == 1299.9
    assert parse_tr_price("49,50") == 49.5
    assert parse_tr_price("7.999,00 ₺") == 7999.0
    assert parse_tr_price("1.299") == 1299.0
    assert parse_tr_price("abc") is None


def test_migros_parser():
    offers = parse_migros_payload(json.loads((FIX / "migros_sample.json").read_text(encoding="utf-8")))
    assert [o.name for o in offers] == ["Pınar Süt Tam Yağlı 1 L", "Sütaş Süt 1 L"]
    pinar, sutas = offers
    assert pinar.price == 44.95 and pinar.regular_price == 54.95
    assert pinar.discount_pct == 18.2 and pinar.is_discounted
    assert sutas.regular_price is None and not sutas.is_discounted
    assert parse_migros_payload({}) == []


def test_marketfiyati_parser():
    from scrapers.marketfiyati import en_yakin_sube, parse_urunler
    veri = json.loads((FIX / "marketfiyati_sample.json").read_text(encoding="utf-8"))
    assert en_yakin_sube(veri["yakin"], "bim") == "bim-U645"
    assert en_yakin_sube(veri["yakin"], "hakmar") is None
    offers = {o.name: o for o in parse_urunler(veri["arama"], "bim")}
    assert len(offers) == 5 and all(o.market == "bim" and o.market_product_id.startswith("mf-") for o in offers.values())
    becel = offers["Becel Klasik Tereyağı Keyfi Margarin 250 Gr"]
    assert becel.price == 43.0 and becel.regular_price == 86.0 and becel.discount_pct == 50.0
    labne = offers["İçim Labne 400 Gr"]
    assert labne.regular_price is None and not labne.is_discounted and labne.category
    assert parse_urunler(veri["arama"], "a101") == []          # başka marketin fiyatı alınmaz
    assert parse_urunler({}) == []


def test_marketfiyati_sube_secimi():
    from scrapers.marketfiyati import ornek_kategoriler, sube_sec
    # 27.11.2026 Tarım Kredi: en yakın şube hiç ürün göstermiyordu
    adaylar = ["tarim_kredi-5373", "tarim_kredi-5372", "tarim_kredi-5500"]
    assert sube_sec(adaylar, {"tarim_kredi-5373": 0, "tarim_kredi-5372": 569, "tarim_kredi-5500": 487}) == "tarim_kredi-5372"
    assert sube_sec(adaylar, {s: 10 for s in adaylar}) == "tarim_kredi-5373"          # eşitse en yakın
    kat = ["Meyve ve Sebze", "Temel Gıda", "İçecek", "Atıştırmalık ve Tatlı"]
    assert ornek_kategoriler(kat) == ["Temel Gıda", "Atıştırmalık ve Tatlı"]
    assert ornek_kategoriler(["A", "B", "C"]) == ["A", "B"]                            # adlar değişirse


def test_tarimkredi_kampanya():
    from scrapers.tarimkredi import baslangic_tarihi, kampanya_linkleri, parse_kampanya
    html = (FIX / "tarimkredi_kampanya.html").read_text(encoding="utf-8")
    assert kampanya_linkleri(html) == ["https://www.tkkoop.com.tr/haftalik-kampanyalar/yildonumu-kampanyasi"]
    urunler, baslangic = parse_kampanya(html, date(2026, 11, 28))
    assert baslangic == "2026-11-24"
    assert [(o.name, o.price) for o in urunler] == [
        ("ASPEROX ULTRA YAĞ ÇÖZÜCÜ SPREY", 99.0), ("MOLPED PURE&SOFT NORMAL 24 S.EKO", 252.5),
        ("TK YAĞLI SADE SÜT", 12.9)]
    sut = urunler[2]
    assert sut.market == "tarim_kredi" and sut.market_product_id == "tk-tk-yagli-sade-sut-200-ml"
    assert sut.is_campaign and sut.is_discounted and sut.valid_from == "2026-11-24"
    assert sut.url.endswith("/urun/tk-yagli-sade-sut-200-ml") and sut.image_url.startswith("https://")
    assert baslangic_tarihi("28 Kasım - 3 Aralık", date(2026, 11, 28)) == "2026-11-28"
    assert baslangic_tarihi("29 Aralık - 4 Ocak", date(2027, 1, 2)) == "2026-12-29"
    assert baslangic_tarihi("KOOP MARKET") is None


def test_bim_parser():
    html = (FIX / "bim_sample.html").read_text(encoding="utf-8")
    offers = parse_bim_html(html, "2026-10-31")
    assert [(o.name, o.price) for o in offers] == [
        ("Robot Süpürge", 7999.0), ("Filtre Kahve Makinesi", 1299.5)]
    assert all(o.is_campaign and o.valid_from == "2026-10-31" for o in offers)
    assert offers[0].url.endswith("/aktuel-urunler/robot-supurge/aktuel.aspx")
    links = find_period_links(html)
    assert len(links) == 2 and links[0][1] is not None


def test_bim_resim_xsrc():
    # 06.12.2026: BİM resim adresini çoğu üründe "xsrc"ye koyuyor; eskiden ana sayfa adresi yazılıyordu
    offers = parse_bim_html((FIX / "bim_aktuel_xsrc.html").read_text(encoding="utf-8"))
    assert [o.name for o in offers] == ["Az Yağlı Yoğurt", "%0,5 YAĞLI SÜT"]
    assert all(o.image_url.startswith("https://cdn1.bim.com.tr/uploads/aktuel-urunler/") for o in offers)
    assert parse_bim_html('<div class="product"><h2 class="title">X</h2><div class="priceArea">5,00</div>'
                          '<img class="img-fluid"></div>')[0].image_url is None


def test_parse_tr_date():
    assert parse_tr_date("31 Ekim Cuma", date(2026, 10, 28)) == "2026-10-31"
    assert parse_tr_date("2 Ocak", date(2026, 12, 30)) == "2027-01-02"


def test_a101_kapida_indirimleri_katalogda_cift_olmaz(tmp_path, monkeypatch):
    import run
    from models import Offer
    bugun = date.today().isoformat()
    imp = tmp_path / "imports"
    imp.mkdir()
    kapida = [Offer("a101", "kapida-1", "Süt 1 L", 30.0, scraped_on=bugun).__dict__]
    (imp / "a101.json").write_text(json.dumps(kapida, ensure_ascii=False), encoding="utf-8")
    yol = tmp_path / "t.db"
    conn = db.connect(yol)
    db.save_offers(conn, [Offer("a101", f"mf-{i}", f"Ürün {i}", 10.0, scraped_on=bugun) for i in range(3)])
    assert db.fresh_count(conn, "a101", "mf-") == 3
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()                               # run.py çıktıları buraya yazar
    kapida[0].update(regular_price=40.0)                      # Kapıda'da indirimli
    (imp / "a101.json").write_text(json.dumps(kapida, ensure_ascii=False), encoding="utf-8")
    oku = lambda ad: json.loads((tmp_path / "data" / ad).read_text(encoding="utf-8"))  # noqa: E731
    monkeypatch.setattr("sys.argv", ["run.py", "--no-scrape", "--import-dir", str(imp), "--db", str(yol)])
    # marketfiyati verisi güncel: Kapıda ürünü katalogda çift görünmez ama indirimi listede kalır
    monkeypatch.setattr(run, "A101_YEDEK_ESIGI", 3)
    run.main()
    assert [p["name"] for p in oku("katalog.json")] == ["Ürün 0", "Ürün 1", "Ürün 2"]
    assert [p["name"] for p in oku("discounts_today.json")] == ["Süt 1 L"]
    # marketfiyati çalışmadıysa Kapıda ürünleri katalogda da görünür (yedek)
    monkeypatch.setattr(run, "A101_YEDEK_ESIGI", 500)
    run.main()
    assert "Süt 1 L" in [p["name"] for p in oku("katalog.json")]
    # Tarım Kredi kampanya ürünleri de marketfiyati kataloğu varken sadece İndirimler'de
    db.save_offers(conn, [Offer("tarim_kredi", f"mf-{i}", f"TK {i}", 5.0, scraped_on=bugun) for i in range(2)]
                   + [Offer("tarim_kredi", "tk-sut", "TK SÜT", 4.0, is_campaign=True, scraped_on=bugun)])
    monkeypatch.setattr(run, "TK_KATALOG_ESIGI", 2)
    run.main()
    assert "TK SÜT" not in [p["name"] for p in oku("katalog.json")]
    assert "TK SÜT" in [p["name"] for p in oku("discounts_today.json")]


def test_resim_tamamlama():
    import resimler
    assert resimler.anahtar("Heinz Mayonez 505 Gr") == resimler.anahtar("heinz mayonez 505g")
    assert resimler.anahtar("Haribo Ekşi Miami 120 Gr") == resimler.anahtar("Haribo Miami Ekşi 120 g")
    assert resimler.anahtar("Ovadan Pirinç 2,5 Kg") == resimler.anahtar("Ovadan Pirinç 2.5 KG")
    assert resimler.anahtar("Kağıt Havlu 6'lı") == resimler.anahtar("Kağıt Havlu 6 Lı")
    assert resimler.anahtar("Pastacı Kreması 156 Gr") != resimler.anahtar("Kakaolu Pastacı Kreması 144 Gr")
    assert resimler.anahtar("İçim Süt 1 L") == resimler.anahtar("içim süt 1 lt")
    kaynak = [
        {"market": "migros", "name": "Heinz Mayonez 505 G", "image_url": "https://m/heinz.jpg"},
        {"market": "a101", "name": "Heinz Mayonez 505 Gr", "image_url": "https://a101/heinz.jpg"},
        {"market": "sok", "name": "Domates", "image_url": "https://s/domates.jpg"},
    ]
    urunler = [
        {"market": "a101", "name": "Heinz Mayonez 505 Gr", "image_url": None},       # aynı market önce
        {"market": "bim", "name": "Heinz Mayonez 505 gr", "image_url": "https://www.bim.com.tr"},  # bozuk adres
        {"market": "bim", "name": "Domates", "image_url": None},                      # tek kelime: eşleşmez
        {"market": "bim", "name": "Dost Süt 1 L", "image_url": None},                 # kaynakta yok
        {"market": "sok", "name": "Heinz Mayonez 505 G", "image_url": "https://s/kendi.jpg"},  # dokunulmaz
    ]
    assert resimler.tamamla(urunler, kaynak) == 2
    assert [u["image_url"] for u in urunler] == [
        "https://a101/heinz.jpg", "https://m/heinz.jpg", None, None, "https://s/kendi.jpg"]


def test_db_roundtrip(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    offers = parse_migros_payload(json.loads((FIX / "migros_sample.json").read_text(encoding="utf-8")))
    offers += parse_bim_html((FIX / "bim_sample.html").read_text(encoding="utf-8"))
    db.save_offers(conn, offers)
    db.save_offers(conn, offers)          # aynı gün ikinci çalıştırma tekrar kayıt üretmemeli
    rows = db.todays_discounts(conn)
    names = {r["name"] for r in rows}
    assert names == {"Pınar Süt Tam Yağlı 1 L", "Robot Süpürge", "Filtre Kahve Makinesi"}
    assert conn.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0] == 4


def test_old_campaigns_hidden_and_upcoming_marked(tmp_path):
    from models import Offer
    conn = db.connect(tmp_path / "t.db")
    mk = lambda pid, vf: Offer(market="bim", market_product_id=pid, name=pid, price=10,
                               is_campaign=True, valid_from=vf, scraped_on="2026-10-28")
    db.save_offers(conn, [mk("eski", "2026-10-13"), mk("guncel", "2026-10-27"),
                          mk("gelecek", "2026-11-03")])
    rows = {r["name"]: r["durum"] for r in db.todays_discounts(conn, today="2026-10-28")}
    assert rows == {"guncel": "geçerli", "gelecek": "yakında"}


def test_export_import_roundtrip_and_stale(tmp_path):
    import dataclasses
    from models import Offer
    from run import load_offers
    offers = [Offer(market="a101", market_product_id="1", name="Kahve", price=229.0,
                    regular_price=459.0, is_campaign=True, scraped_on="2026-11-13")]
    f = tmp_path / "a101.json"
    f.write_text(json.dumps([dataclasses.asdict(offers[0]) | {"discount_pct": 50.1}], ensure_ascii=False),
                 encoding="utf-8")
    back = load_offers(f)
    assert back == offers
    conn = db.connect(tmp_path / "t.db")
    db.save_offers(conn, back)
    assert len(db.todays_discounts(conn, today="2026-11-14")) == 1      # 1 günlük: gösterilir
    assert db.todays_discounts(conn, today="2026-11-20") == []          # bayat: gizlenir
