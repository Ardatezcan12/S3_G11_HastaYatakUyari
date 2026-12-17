"""Kopru sınıfının testleri (arayüz açılmadan, doğrudan metot çağrılarak).

PySide6 gerekir; kurulu değilse bu testler atlanır.
Çalıştırmak için proje kökünde:  <venv python> -m unittest discover -s tests -v
"""
import importlib.util
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.kayit import Hasta, Hemsire, Veritabani  # noqa: E402
from medisense.sensor import Olcum  # noqa: E402

PYSIDE_VAR = importlib.util.find_spec("PySide6") is not None
if PYSIDE_VAR:
    from medisense.kopru import (  # noqa: E402
        ARDUINO_ACILAMADI, ARDUINO_BAGLI_DEGIL, GIRIS_GEREKLI, HATALI_GIRIS, YONETICI_GEREKLI, Kopru,
    )


def cevap(metin):
    """Köprünün döndürdüğü JSON metnini sözlüğe çevirir."""
    return json.loads(metin)


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruTestleri(unittest.TestCase):

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin", dahili="152"), "demo1234")
        self.emre_id = self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "demo1234")
        self.yatak_a = self.db.yatak_ekle("201", "A")
        self.yatak_b = self.db.yatak_ekle("201", "B")
        self.hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.kopru = Kopru(self.db)

    def tearDown(self):
        self.klasor.cleanup()

    def giris_yap(self):
        self.assertTrue(cevap(self.kopru.giris("selin", "demo1234"))["ok"])

    # --- açılış ---

    def test_baslangic_verisi(self):
        self.db.uyari_olustur(self.yatak_a)
        veri = cevap(self.kopru.baslangic_verisi())["veri"]
        self.assertEqual([h["ad_soyad"] for h in veri["hastalar"]], ["Deniz A."])
        self.assertEqual(len(veri["hemsireler"]), 2)
        self.assertEqual(veri["yataklar"][0]["hasta_ad"], "Deniz A.")
        self.assertEqual(veri["bekleyen_uyarilar"][0]["oda_no"], "201")
        self.assertIsNone(veri["aktif_hemsire"])
        # Parola hash'i arayüze hiç gitmemeli.
        self.assertNotIn("sifre", self.kopru.baslangic_verisi())

    # --- giriş ---

    def test_dogru_giris(self):
        sonuc = cevap(self.kopru.giris("selin", "demo1234"))
        self.assertTrue(sonuc["ok"])
        self.assertEqual(sonuc["veri"]["ad_soyad"], "Selin Y.")
        self.assertEqual(self.kopru.aktif_hemsire.id, self.selin_id)

    def test_kullanici_adi_bosluklari_yok_sayilir(self):
        self.assertTrue(cevap(self.kopru.giris("  selin ", "demo1234"))["ok"])

    def test_yanlis_giris(self):
        for kullanici, sifre in [("selin", "yanlis"), ("olmayan", "demo1234"), ("", "")]:
            sonuc = cevap(self.kopru.giris(kullanici, sifre))
            self.assertFalse(sonuc["ok"])
            self.assertEqual(sonuc["mesaj"], HATALI_GIRIS)
        self.assertIsNone(self.kopru.aktif_hemsire)

    def test_cikis(self):
        self.giris_yap()
        self.kopru.cikis()
        self.assertIsNone(self.kopru.aktif_hemsire)

    # --- giriş yapılmadan değişiklik yapılamaz ---

    def test_giris_yapmadan_degisiklik_yapilamaz(self):
        denemeler = [
            self.kopru.hasta_kaydet(json.dumps({"ad_soyad": "Yeni"})),
            self.kopru.hasta_sil(self.hasta_id),
            self.kopru.hemsire_kaydet(json.dumps({"ad_soyad": "A", "kullanici_adi": "a", "sifre": "x"})),
            self.kopru.hemsire_sil(self.emre_id),
            self.kopru.mudahale_edildi(1),
        ]
        for metin in denemeler:
            self.assertEqual(cevap(metin)["mesaj"], GIRIS_GEREKLI)
        self.assertEqual(len(self.db.hastalari_listele()), 1)

    # --- hastalar ---

    def test_hasta_ekle(self):
        self.giris_yap()
        sonuc = cevap(self.kopru.hasta_kaydet(json.dumps(
            {"ad_soyad": " Ege K. ", "yatak_id": str(self.yatak_b), "risk_seviyesi": "yuksek"})))
        self.assertTrue(sonuc["ok"])
        hasta = self.db.hasta_getir(sonuc["veri"]["id"])
        self.assertEqual((hasta.ad_soyad, hasta.yatak_id, hasta.risk_seviyesi),
                         ("Ege K.", self.yatak_b, "yuksek"))

    def test_hasta_guncelle_tarihleri_korur(self):
        self.giris_yap()
        eski = self.db.hasta_getir(self.hasta_id)
        sonuc = cevap(self.kopru.hasta_kaydet(json.dumps(
            {"id": self.hasta_id, "ad_soyad": "Deniz A.", "yatak_id": self.yatak_b,
             "risk_seviyesi": "dusuk"})))
        self.assertTrue(sonuc["ok"])
        yeni = self.db.hasta_getir(self.hasta_id)
        self.assertEqual((yeni.yatak_id, yeni.risk_seviyesi), (self.yatak_b, "dusuk"))
        self.assertEqual(yeni.yatis_tarihi, eski.yatis_tarihi)

    def test_hasta_hatalari_turkce_mesajla_doner(self):
        self.giris_yap()
        dolu = cevap(self.kopru.hasta_kaydet(json.dumps({"ad_soyad": "Ege K.", "yatak_id": self.yatak_a})))
        self.assertEqual(dolu["mesaj"], "Bu yatakta zaten yatan bir hasta var.")
        bos_ad = cevap(self.kopru.hasta_kaydet(json.dumps({"ad_soyad": "  "})))
        self.assertEqual(bos_ad["mesaj"], "Hasta adı boş olamaz.")
        olmayan = cevap(self.kopru.hasta_kaydet(json.dumps({"id": 999, "ad_soyad": "X"})))
        self.assertEqual(olmayan["mesaj"], "Hasta bulunamadı.")
        bozuk = cevap(self.kopru.hasta_kaydet("bu json değil"))
        self.assertFalse(bozuk["ok"])

    def test_yataksiz_hasta_eklenebilir(self):
        self.giris_yap()
        sonuc = cevap(self.kopru.hasta_kaydet(json.dumps({"ad_soyad": "Can E.", "yatak_id": ""})))
        self.assertTrue(sonuc["ok"])
        self.assertIsNone(sonuc["veri"]["yatak_id"])

    def test_hasta_sil(self):
        self.giris_yap()
        self.assertTrue(cevap(self.kopru.hasta_sil(self.hasta_id))["ok"])
        self.assertIsNone(self.db.hasta_getir(self.hasta_id))
        self.assertEqual(cevap(self.kopru.hasta_sil(self.hasta_id))["mesaj"], "Hasta bulunamadı.")

    def test_uyarisi_olan_hasta_silinemez(self):
        self.giris_yap()
        self.db.uyari_olustur(self.yatak_a)
        sonuc = cevap(self.kopru.hasta_sil(self.hasta_id))
        self.assertFalse(sonuc["ok"])
        self.assertIn("silinemez", sonuc["mesaj"])

    # --- taburcu ---

    def test_taburcu_giris_gerektirir(self):
        self.assertEqual(cevap(self.kopru.hasta_taburcu_et(self.hasta_id))["mesaj"], GIRIS_GEREKLI)
        self.assertTrue(self.db.hasta_getir(self.hasta_id).yatiyor_mu())

    def test_uyarisi_olan_hasta_taburcu_edilir_gecmis_korunur(self):
        # Silinemeyen hastanın yolu: müdahale edilmiş uyarısı var, taburcu edilir.
        self.giris_yap()
        uyari_id = self.db.uyari_olustur(self.yatak_a)
        self.db.mudahale_edildi(uyari_id, self.selin_id)
        sonuc = cevap(self.kopru.hasta_taburcu_et(self.hasta_id))
        self.assertTrue(sonuc["ok"])
        self.assertIsNotNone(sonuc["veri"]["taburcu_tarihi"])
        # Hasta yatanlar listesinden çıkar, yatak boşalır, uyarı geçmişi durur.
        veri = cevap(self.kopru.baslangic_verisi())["veri"]
        self.assertEqual(veri["hastalar"], [])
        self.assertIsNone(veri["yataklar"][0]["hasta_ad"])
        self.assertIsNotNone(self.db.uyari_getir(uyari_id))
        # Boşalan yatağa yeni hasta yatırılabilir.
        yeni = cevap(self.kopru.hasta_kaydet(json.dumps({"ad_soyad": "Ece N.", "yatak_id": self.yatak_a})))
        self.assertTrue(yeni["ok"])

    def test_bekleyen_uyarisi_olan_hasta_taburcu_edilemez(self):
        self.giris_yap()
        self.db.uyari_olustur(self.yatak_a)
        sonuc = cevap(self.kopru.hasta_taburcu_et(self.hasta_id))
        self.assertFalse(sonuc["ok"])
        self.assertIn("bekleyen uyarısı", sonuc["mesaj"])
        self.assertTrue(self.db.hasta_getir(self.hasta_id).yatiyor_mu())

    def test_taburcu_iki_kez_yapilmaz(self):
        self.giris_yap()
        self.assertTrue(cevap(self.kopru.hasta_taburcu_et(self.hasta_id))["ok"])
        self.assertFalse(cevap(self.kopru.hasta_taburcu_et(self.hasta_id))["ok"])
        self.assertFalse(cevap(self.kopru.hasta_taburcu_et(9999))["ok"])

    # --- hemşireler ---

    def test_hemsire_ekle_parola_zorunlu(self):
        self.giris_yap()
        parolasiz = cevap(self.kopru.hemsire_kaydet(json.dumps({"ad_soyad": "Ali V.", "kullanici_adi": "ali"})))
        self.assertEqual(parolasiz["mesaj"], "Yeni hemşire için parola girilmeli.")
        sonuc = cevap(self.kopru.hemsire_kaydet(json.dumps(
            {"ad_soyad": "Ali V.", "kullanici_adi": "ali", "dahili": "154", "vardiya": "Gece", "sifre": "gizli"})))
        self.assertTrue(sonuc["ok"])
        self.assertIsNotNone(self.db.giris_dogrula("ali", "gizli"))

    def test_hemsire_guncelle_parola_bos_ise_degismez(self):
        self.giris_yap()
        sonuc = cevap(self.kopru.hemsire_kaydet(json.dumps(
            {"id": self.emre_id, "ad_soyad": "Emre D.", "kullanici_adi": "emre", "vardiya": "Gece", "sifre": ""})))
        self.assertTrue(sonuc["ok"])
        self.assertEqual(self.db.hemsire_getir(self.emre_id).vardiya, "Gece")
        self.assertIsNotNone(self.db.giris_dogrula("emre", "demo1234"))

    def test_hemsire_guncelle_parola_degisir(self):
        self.giris_yap()
        self.kopru.hemsire_kaydet(json.dumps(
            {"id": self.emre_id, "ad_soyad": "Emre D.", "kullanici_adi": "emre", "sifre": "yeni"}))
        self.assertIsNone(self.db.giris_dogrula("emre", "demo1234"))
        self.assertIsNotNone(self.db.giris_dogrula("emre", "yeni"))

    def test_kendi_bilgisini_duzenleyince_oturum_guncellenir(self):
        self.giris_yap()
        self.kopru.hemsire_kaydet(json.dumps(
            {"id": self.selin_id, "ad_soyad": "Selin Yılmaz", "kullanici_adi": "selin"}))
        self.assertEqual(self.kopru.aktif_hemsire.ad_soyad, "Selin Yılmaz")

    def test_ayni_kullanici_adi_hatasi(self):
        self.giris_yap()
        sonuc = cevap(self.kopru.hemsire_kaydet(json.dumps(
            {"ad_soyad": "Başka", "kullanici_adi": "emre", "sifre": "x"})))
        self.assertEqual(sonuc["mesaj"], "Bu kullanıcı adı zaten kayıtlı.")

    def test_hemsire_sil(self):
        self.giris_yap()
        self.assertTrue(cevap(self.kopru.hemsire_sil(self.emre_id))["ok"])
        self.assertIsNone(self.db.hemsire_getir(self.emre_id))

    def test_kendini_silemez(self):
        self.giris_yap()
        sonuc = cevap(self.kopru.hemsire_sil(self.selin_id))
        self.assertEqual(sonuc["mesaj"], "Oturumu açık olan hemşire kendini silemez.")

    # --- uyarılar (Oğuz için hazır metotlar) ---

    def test_uyari_ac_ve_kapat(self):
        self.giris_yap()
        uyari_id = cevap(self.kopru.uyari_olustur(self.yatak_a))["veri"]
        self.assertIsNotNone(uyari_id)
        self.assertIsNone(cevap(self.kopru.uyari_olustur(self.yatak_b))["veri"])  # boş yatak
        self.assertTrue(cevap(self.kopru.mudahale_edildi(uyari_id))["ok"])
        self.assertEqual(self.db.uyari_getir(uyari_id)["hemsire_id"], self.selin_id)
        self.assertFalse(cevap(self.kopru.mudahale_edildi(uyari_id))["ok"])  # ikinci kez kapanmaz
        self.assertEqual(cevap(self.kopru.aktif_hemsire_id())["veri"], self.selin_id)


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruUzakMudahaleTestleri(unittest.TestCase):
    """Uyarıyı başka bilgisayardaki hemşire kapatınca kayıt bu oturumun hemşiresine yazılmamalı."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "demo1234")
        self.emre_id = self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "demo1234")
        yatak = self.db.yatak_ekle("201", "A")
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=yatak))
        self.uyari_id = self.db.uyari_olustur(yatak)
        self.kopru = Kopru(self.db)
        self.kopru.giris("selin", "demo1234")

    def tearDown(self):
        self.klasor.cleanup()

    def kaydedilen(self, kim):
        self.assertTrue(cevap(self.kopru.uzak_mudahale_edildi(self.uyari_id, kim))["ok"])
        satir = self.db.uyari_getir(self.uyari_id)
        self.assertEqual(satir["durum"], "mudahale_edildi")
        return satir["hemsire_id"]

    def test_mudahale_eden_hemsire_yazilir(self):
        self.assertEqual(self.kaydedilen("Emre D."), self.emre_id)

    def test_taninmayan_isim_bos_kalir(self):
        self.assertIsNone(self.kaydedilen("Ayşe K."))

    def test_bos_isim_bos_kalir(self):
        self.assertIsNone(self.kaydedilen(""))

    def test_ayni_isimde_iki_hemsire_varsa_bos_kalir(self):
        self.db.hemsire_ekle(Hemsire("Emre D.", "emre2"), "demo1234")
        self.assertIsNone(self.kaydedilen("Emre D."))

    def test_bu_bilgisayarda_oturum_kapaliyken_de_kaydedilir(self):
        self.kopru.cikis()
        self.assertEqual(self.kaydedilen("Emre D."), self.emre_id)

    def test_kapali_uyari_tekrar_kapanmaz(self):
        self.kopru.mudahale_edildi(self.uyari_id)
        self.assertFalse(cevap(self.kopru.uzak_mudahale_edildi(self.uyari_id, "Emre D."))["ok"])
        self.assertEqual(self.db.uyari_getir(self.uyari_id)["hemsire_id"], self.selin_id)


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruYetkiVeAyarTestleri(unittest.TestCase):
    """Rol yetkileri (PLAN.md 10), kalıcı eşikler (4b) ve "Diğer" notu (4c)."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "demo1234")  # ilk: yönetici
        self.emre_id = self.db.hemsire_ekle(Hemsire("Emre D.", "emre", vardiya="Gündüz"), "demo1234")
        self.kopru = Kopru(self.db)

    def tearDown(self):
        self.klasor.cleanup()

    def kaydet(self, **bilgi):
        return cevap(self.kopru.hemsire_kaydet(json.dumps(bilgi)))

    def test_giris_rolu_dondurur(self):
        self.assertEqual(cevap(self.kopru.giris("selin", "demo1234"))["veri"]["rol"], "yonetici")
        self.assertEqual(cevap(self.kopru.giris("emre", "demo1234"))["veri"]["rol"], "hemsire")

    def test_hemsire_baskasini_ekleyemez_silemez_duzenleyemez(self):
        self.kopru.giris("emre", "demo1234")
        for sonuc in (self.kaydet(ad_soyad="Ali V.", kullanici_adi="ali", sifre="x"),
                      self.kaydet(id=self.selin_id, ad_soyad="Selin", kullanici_adi="selin"),
                      cevap(self.kopru.hemsire_sil(self.selin_id))):
            self.assertEqual(sonuc, {"ok": False, "mesaj": YONETICI_GEREKLI})
        self.assertEqual(len(self.db.hemsireleri_listele()), 2)

    def test_hemsire_kendini_duzenler_ama_rolunu_degistiremez(self):
        self.kopru.giris("emre", "demo1234")
        sonuc = self.kaydet(id=self.emre_id, ad_soyad="Emre Demir", kullanici_adi="emre",
                            vardiya="Gece", rol="yonetici", sifre="yeni123")
        self.assertTrue(sonuc["ok"])
        emre = self.db.hemsire_getir(self.emre_id)
        self.assertEqual((emre.ad_soyad, emre.vardiya, emre.rol), ("Emre Demir", "Gece", "hemsire"))
        self.assertIsNotNone(self.db.giris_dogrula("emre", "yeni123"))

    def test_yonetici_ekler_ve_rol_verir(self):
        self.kopru.giris("selin", "demo1234")
        self.assertEqual(self.kaydet(ad_soyad="Ali V.", kullanici_adi="ali", sifre="x")["veri"]["rol"],
                         "hemsire")
        self.assertTrue(self.kaydet(id=self.emre_id, ad_soyad="Emre D.", kullanici_adi="emre",
                                    rol="yonetici")["ok"])
        self.assertEqual(self.db.hemsire_getir(self.emre_id).rol, "yonetici")
        # rol gönderilmezse mevcut rol korunur
        self.assertTrue(self.kaydet(id=self.emre_id, ad_soyad="Emre D.", kullanici_adi="emre")["ok"])
        self.assertEqual(self.db.hemsire_getir(self.emre_id).rol, "yonetici")
        self.assertFalse(self.kaydet(ad_soyad="Can", kullanici_adi="can", sifre="x", rol="sef")["ok"])

    def test_son_yonetici_kendini_hemsire_yapamaz(self):
        self.kopru.giris("selin", "demo1234")
        sonuc = self.kaydet(id=self.selin_id, ad_soyad="Selin Y.", kullanici_adi="selin", rol="hemsire")
        self.assertFalse(sonuc["ok"])
        self.assertEqual(self.kopru.aktif_hemsire.rol, "yonetici")

    def test_esikler_baslangic_verisinde(self):
        self.assertEqual(cevap(self.kopru.baslangic_verisi())["veri"]["esikler"],
                         {"hizli_sn": 15, "kritik_sn": 45})

    def test_esikleri_yalnizca_yonetici_kaydeder(self):
        self.assertEqual(cevap(self.kopru.esikleri_kaydet(20, 60))["mesaj"], GIRIS_GEREKLI)
        self.kopru.giris("emre", "demo1234")
        self.assertEqual(cevap(self.kopru.esikleri_kaydet(20, 60))["mesaj"], YONETICI_GEREKLI)
        self.kopru.giris("selin", "demo1234")
        self.assertEqual(cevap(self.kopru.esikleri_kaydet(20, 60))["veri"], {"hizli_sn": 20, "kritik_sn": 60})
        self.assertFalse(cevap(self.kopru.esikleri_kaydet(60, 20))["ok"])
        self.assertEqual(cevap(self.kopru.esikler())["veri"], {"hizli_sn": 20, "kritik_sn": 60})

    def test_diger_sonucunda_not_zorunlu(self):
        yatak = self.db.yatak_ekle("201", "A")
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=yatak))
        uyari_id = self.db.uyari_olustur(yatak)
        self.kopru.giris("emre", "demo1234")
        self.kopru.mudahale_edildi(uyari_id)
        self.assertFalse(cevap(self.kopru.sonuc_kaydet(uyari_id, json.dumps({"sonuc": "diger"})))["ok"])
        self.assertTrue(cevap(self.kopru.sonuc_kaydet(
            uyari_id, json.dumps({"sonuc": "diger", "not_metni": "Pencereyi açtı"})))["ok"])


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruUyariZinciriTestleri(unittest.TestCase):
    """Sensör alarmı -> müdahale -> sonuç zincirinin köprü tarafı."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "demo1234")
        self.yatak_a = self.db.yatak_ekle("201", "A")
        self.db.yatak_ekle("203", "A")  # boş yatak
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.kopru = Kopru(self.db)

    def tearDown(self):
        self.klasor.cleanup()

    def test_oda_yatak_ile_uyari_acilir_giris_gerekmez(self):
        uyari_id = cevap(self.kopru.yatak_icin_uyari_olustur("201", "A"))["veri"]
        self.assertEqual(self.db.uyari_getir(uyari_id)["durum"], "bekliyor")
        # aynı olay için ikinci kayıt yok
        self.assertEqual(cevap(self.kopru.yatak_icin_uyari_olustur("201", "A"))["veri"], uyari_id)

    def test_bos_ve_olmayan_yatakta_kayit_acilmaz(self):
        self.assertIsNone(cevap(self.kopru.yatak_icin_uyari_olustur("203", "A"))["veri"])
        self.assertIsNone(cevap(self.kopru.yatak_icin_uyari_olustur("999", "Z"))["veri"])
        self.assertEqual(self.db.bekleyen_uyarilar(), [])

    def test_gecmis_suresi_ve_seviyesi(self):
        for saat, saniye in ((10, 15), (11, 16), (12, 46)):
            baslangic = datetime(2026, 12, 17, saat, 0, 0)
            uyari_id = self.db.uyari_olustur(self.yatak_a, zaman=baslangic.isoformat())
            bitis = baslangic + timedelta(seconds=saniye)
            self.db.mudahale_edildi(uyari_id, self.selin_id, zaman=bitis.isoformat())
        gecmis = cevap(self.kopru.baslangic_verisi())["veri"]["gecmis"]
        self.assertEqual([(u["sure_sn"], u["seviye"]) for u in gecmis],
                         [(46, "kritik"), (16, "gec"), (15, "hizli")])  # en yeni üstte
        self.assertEqual((gecmis[0]["hasta_ad"], gecmis[0]["hemsire_ad"]), ("Deniz A.", "Selin Y."))

    def test_sonuc_kaydet(self):
        self.kopru.giris("selin", "demo1234")
        uyari_id = cevap(self.kopru.yatak_icin_uyari_olustur("201", "A"))["veri"]
        self.kopru.mudahale_edildi(uyari_id)
        sonuc = cevap(self.kopru.sonuc_kaydet(uyari_id, json.dumps(
            {"sonuc": "dusme", "yaralanma": "hafif", "hekime_bildirildi": True, "not_metni": "Kontrol edildi"})))
        self.assertTrue(sonuc["ok"], sonuc)
        uyari = self.db.uyari_getir(uyari_id)
        self.assertEqual((uyari["sonuc"], uyari["yaralanma"], uyari["hekime_bildirildi"], uyari["not_metni"]),
                         ("dusme", "hafif", 1, "Kontrol edildi"))

    def test_sonuc_kaydet_hatalari(self):
        uyari_id = cevap(self.kopru.yatak_icin_uyari_olustur("201", "A"))["veri"]
        self.assertEqual(cevap(self.kopru.sonuc_kaydet(uyari_id, "{}"))["mesaj"], GIRIS_GEREKLI)
        self.kopru.giris("selin", "demo1234")
        # henüz müdahale edilmedi
        self.assertFalse(cevap(self.kopru.sonuc_kaydet(uyari_id, json.dumps({"sonuc": "su"})))["ok"])
        self.kopru.mudahale_edildi(uyari_id)
        gecersiz = cevap(self.kopru.sonuc_kaydet(uyari_id, json.dumps({"sonuc": "bilinmeyen"})))
        self.assertIn("Geçersiz sonuç", gecersiz["mesaj"])
        # boş yaralanma ve not None sayılır (düşme dışı sonuçta hata vermez)
        self.assertTrue(cevap(self.kopru.sonuc_kaydet(uyari_id, json.dumps(
            {"sonuc": "su", "yaralanma": "", "hekime_bildirildi": False, "not_metni": ""})))["ok"])


class SahteSeriPort:
    """pyserial.Serial yerine geçer: okunacak satırlar listeden gelir, yazılanlar saklanır."""

    def __init__(self, satirlar=()):
        self.satirlar = list(satirlar)
        self.yazilanlar = []
        self.kapandi = False

    def readline(self):
        if self.satirlar:
            return (self.satirlar.pop(0) + "\n").encode("ascii")
        time.sleep(0.01)
        return b""

    def write(self, veri):
        self.yazilanlar.append(veri.decode("ascii").strip())

    def flush(self):
        pass

    def close(self):
        self.kapandi = True


def bekle(kosul, sure=2.0):
    """Okuma thread'i işini bitirene kadar en fazla `sure` saniye bekler.

    Sinyal okuma thread'inden yayınlandığı için Qt onu ana thread'in olay
    döngüsüyle iletir; bu yüzden beklerken olaylar işlenir.
    """
    from PySide6.QtCore import QCoreApplication
    uygulama = QCoreApplication.instance() or QCoreApplication([])
    bitis = time.monotonic() + sure
    while time.monotonic() < bitis:
        uygulama.processEvents()
        if kosul():
            return True
        time.sleep(0.01)
    return kosul()


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruArduinoTestleri(unittest.TestCase):
    """Arduino'nun köprü üzerinden bağlanması (sahte seri portla)."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.port = SahteSeriPort(["H", "D,12.5", "D,-1", "D,80"])
        self.kopru = Kopru(self.db, seri_ac=lambda ad, hiz: self.port)
        self.olcumler = []
        self.kopru.arduino_olcum.connect(self.olcumler.append)

    def tearDown(self):
        self.kopru.arduino_kes()
        self.klasor.cleanup()

    def test_olcumler_sinyalle_gelir(self):
        c = cevap(self.kopru.arduino_bagla("TEST"))
        self.assertTrue(c["ok"])
        self.assertEqual(c["veri"], {"port": "TEST"})
        self.assertTrue(bekle(lambda: len(self.olcumler) == 3))
        # Geçersiz ölçüm -1 olarak iletilir, kalp atışı (H) iletilmez.
        self.assertEqual(self.olcumler, [12.5, -1.0, 80.0])

    def test_ikinci_bagla_ayni_baglantiyi_kullanir(self):
        self.kopru.arduino_bagla("TEST")
        c = cevap(self.kopru.arduino_bagla("BASKA"))
        self.assertEqual(c["veri"], {"port": "TEST"})

    def test_port_acilamazsa_hata(self):
        def ac(ad, hiz):
            raise OSError("meşgul")
        kopru = Kopru(self.db, seri_ac=ac)
        self.assertEqual(cevap(kopru.arduino_bagla("TEST")),
                         {"ok": False, "mesaj": ARDUINO_ACILAMADI})

    def test_alarm_komutlari_karta_gider(self):
        self.kopru.arduino_bagla("TEST")
        self.assertTrue(cevap(self.kopru.arduino_alarm(True))["ok"])
        self.assertTrue(cevap(self.kopru.arduino_alarm(False))["ok"])
        self.assertEqual(self.port.yazilanlar[-2:], ["A1", "A0"])

    def test_bagli_degilken_alarm_hata(self):
        self.assertEqual(cevap(self.kopru.arduino_alarm(True)),
                         {"ok": False, "mesaj": ARDUINO_BAGLI_DEGIL})

    def test_kart_yeniden_baslayinca_acik_alarm_tekrar_gonderilir(self):
        self.port.satirlar = []  # kart henüz satır göndermedi
        self.kopru.arduino_bagla("TEST")
        self.kopru.arduino_alarm(True)
        self.port.satirlar.append("H")  # kartın ilk satırı
        self.assertTrue(bekle(lambda: self.port.yazilanlar.count("A1") == 2))

    def test_kes_alarmi_kapatir_ve_portu_birakir(self):
        self.kopru.arduino_bagla("TEST")
        self.kopru.arduino_alarm(True)
        self.assertTrue(cevap(self.kopru.arduino_kes())["ok"])
        self.assertEqual(self.port.yazilanlar[-1], "A0")
        self.assertTrue(self.port.kapandi)
        self.assertEqual(cevap(self.kopru.arduino_alarm(True))["mesaj"], ARDUINO_BAGLI_DEGIL)

    # --- TakipYoneticisi (yataktan çıkış kararı) ---

    def takibi_kur(self, hasta_var=True):
        """201/A yatağını hazırlar, kartı bağlar ve alarm sinyalini dinler."""
        self.port.satirlar = []
        self.yatak_id = self.db.yatak_ekle("201", "A")
        if hasta_var:
            self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_id))
        self.alarmlar = []
        self.kopru.sensor_alarmi.connect(self.alarmlar.append)
        self.zaman = datetime(2026, 12, 17, 10, 0, 0)
        self.kopru.arduino_bagla("TEST")

    def olc(self, cm, saniye):
        """Karttan verilen süre boyunca 0,1 saniyede bir ölçüm gelmiş gibi yapar."""
        for _ in range(saniye * 10 + 1):
            self.kopru._olcum_ilet(Olcum(cm, self.zaman))
            self.zaman += timedelta(seconds=0.1)

    def sensor_durumu(self):
        return cevap(self.kopru.sensor_durumu())["veri"]

    def test_hasta_kalkinca_alarm_sinyali_bir_kez_gelir(self):
        self.takibi_kur()
        self.olc(12, 2)
        self.olc(80, 10)
        self.olc(12, 2)  # hasta dönse de alarm kilitli
        self.assertEqual(self.alarmlar, ["201A"])
        self.assertEqual(self.kopru._yatak.durum().value, "alarm")

    def test_alarm_kapaninca_yeniden_alarm_verebilir(self):
        self.takibi_kur()
        for _ in range(2):
            self.olc(12, 2)
            self.olc(80, 4)
            self.assertTrue(cevap(self.kopru.sensor_uyarisini_kapat())["ok"])
        self.assertEqual(self.alarmlar, ["201A", "201A"])

    def test_bos_yatakta_sensor_alarm_vermez_hasta_yatinca_verir(self):
        self.takibi_kur(hasta_var=False)
        self.olc(12, 2)
        self.olc(80, 4)
        self.assertEqual(self.alarmlar, [])
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_id))
        self.kopru.baslangic_verisi()  # arayüz her kayıt değişikliğinde çağırır
        self.olc(12, 2)
        self.olc(80, 4)
        self.assertEqual(self.alarmlar, ["201A"])

    def test_sensor_durumu_ariza_ve_baglanti_yok(self):
        self.assertIsNone(self.sensor_durumu())  # Arduino bağlı değil
        self.takibi_kur()
        self.assertEqual(self.sensor_durumu(), {"durum": "baglanti_yok", "hazir": False})
        self.port.satirlar.append("H")
        self.assertTrue(bekle(lambda: self.kopru._sensor.baglanti_var_mi()))
        self.olc(12, 2)
        self.assertEqual(self.sensor_durumu(), {"durum": "izleniyor", "hazir": True})
        self.olc(None, 2)
        self.assertEqual(self.sensor_durumu()["durum"], "ariza")
        self.assertEqual(self.alarmlar, [])


class SahteKanal:
    """OrtakUyariKanali yerine geçer: gönderilenleri saklar, internete çıkmaz."""

    def __init__(self):
        self.gonderilenler = []
        self.olay_geldi = None
        self.durum_degisti = None
        self.bagli = False

    def gonder(self, tur, yatak, kim=""):
        if tur not in ("ac", "kapat", "kritik"):
            raise ValueError("Bilinmeyen uyarı türü.")
        self.gonderilenler.append((tur, yatak, kim))
        return True


@unittest.skipUnless(PYSIDE_VAR, "PySide6 kurulu değil")
class KopruOrtakKanalTestleri(unittest.TestCase):
    """Uyarıların ekipteki diğer bilgisayarlara iletilmesi (sahte kanalla)."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db = Veritabani(Path(self.klasor.name) / "test.db")
        self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "demo1234")
        self.kanal = SahteKanal()
        self.kopru = Kopru(self.db, kanal=self.kanal)

    def tearDown(self):
        self.klasor.cleanup()

    def test_paylasilan_uyari_kanala_gider_ve_hemsire_adini_tasir(self):
        self.kopru.giris("selin", "demo1234")
        self.assertEqual(cevap(self.kopru.uyari_paylas("ac", "201A")), {"ok": True, "veri": True})
        self.kopru.uyari_paylas("kapat", "201A")
        self.assertEqual(self.kanal.gonderilenler,
                         [("ac", "201A", "Selin Y."), ("kapat", "201A", "Selin Y.")])

    def test_kritik_cagrisi_paylasilir(self):
        self.kopru.giris("selin", "demo1234")
        self.assertTrue(cevap(self.kopru.uyari_paylas("kritik", "201A"))["ok"])
        self.assertEqual(self.kanal.gonderilenler, [("kritik", "201A", "Selin Y.")])

    def test_giris_yokken_de_paylasilir(self):
        self.assertTrue(cevap(self.kopru.uyari_paylas("ac", "201A"))["ok"])
        self.assertEqual(self.kanal.gonderilenler, [("ac", "201A", "")])

    def test_gecersiz_tur_hata(self):
        self.assertFalse(cevap(self.kopru.uyari_paylas("sil", "201A"))["ok"])

    def test_kanal_yoksa_bir_sey_gonderilmez(self):
        kopru = Kopru(self.db)
        self.assertEqual(cevap(kopru.uyari_paylas("ac", "201A")), {"ok": True, "veri": False})

    def test_gelen_olay_sinyalle_arayuze_gider(self):
        gelenler, durumlar = [], []
        self.kopru.uzak_uyari.connect(gelenler.append)
        self.kopru.kanal_durumu.connect(durumlar.append)
        self.kanal.olay_geldi({"tur": "ac", "yatak": "201B", "kim": "Emre D."})
        self.kanal.durum_degisti(True)
        self.assertTrue(bekle(lambda: gelenler and durumlar))
        self.assertEqual(json.loads(gelenler[0]), {"tur": "ac", "yatak": "201B", "kim": "Emre D."})
        self.assertEqual(durumlar, [True])


if __name__ == "__main__":
    unittest.main()
