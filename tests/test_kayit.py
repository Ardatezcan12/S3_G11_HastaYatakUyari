"""Veritabani sınıfının testleri.

Çalıştırmak için proje kökünde:  py -m unittest discover -s tests -v
Her test geçici bir klasörde yeni bir veritabanı açar, asıl hastane.db'ye dokunmaz.
"""
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

# Testler tests/ klasöründen çalışırken medisense paketini bulabilsin diye.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.kayit import (  # noqa: E402
    Hasta, Hemsire, Kisi, Veritabani, sifre_dogru_mu, sifre_hashle, varsayilan_db_yolu,
)


class GeciciVeritabaniTesti(unittest.TestCase):
    """Her testten önce boş bir veritabanı açan ortak taban sınıf."""

    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.db_yolu = Path(self.klasor.name) / "test.db"
        self.db = Veritabani(self.db_yolu)

    def tearDown(self):
        self.klasor.cleanup()


class SemaVeBaglantiTestleri(GeciciVeritabaniTesti):

    def test_bes_tablo_olusur(self):
        with self.db._baglan() as baglanti:
            satirlar = baglanti.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        tablolar = {satir["name"] for satir in satirlar}
        self.assertEqual(tablolar, {"hemsire", "yatak", "hasta", "uyari", "ayar"})

    def test_foreign_key_her_baglantida_acik(self):
        # İki ayrı bağlantıda da açık olmalı.
        for _ in range(2):
            with self.db._baglan() as baglanti:
                deger = baglanti.execute("PRAGMA foreign_keys").fetchone()[0]
            self.assertEqual(deger, 1)

    def test_olmayan_yataga_hasta_eklenemez(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db._baglan() as baglanti:
                baglanti.execute(
                    "INSERT INTO hasta (ad_soyad, yatak_id, yatis_tarihi) VALUES (?, ?, ?)",
                    ("Deneme Hasta", 999, "2026-12-16T10:00:00"),
                )

    def test_hata_olunca_degisiklik_geri_alinir(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db._baglan() as baglanti:
                baglanti.execute(
                    "INSERT INTO yatak (oda_no, yatak_no) VALUES (?, ?)", ("201", "A")
                )
                # Aynı oda ve yatak ikinci kez eklenemez, tüm işlem geri alınmalı.
                baglanti.execute(
                    "INSERT INTO yatak (oda_no, yatak_no) VALUES (?, ?)", ("201", "A")
                )
        with self.db._baglan() as baglanti:
            sayi = baglanti.execute("SELECT COUNT(*) FROM yatak").fetchone()[0]
        self.assertEqual(sayi, 0)

    def test_wal_kullanilmaz(self):
        with self.db._baglan() as baglanti:
            mod = baglanti.execute("PRAGMA journal_mode").fetchone()[0]
        self.assertNotEqual(mod.lower(), "wal")

    def test_ikinci_acilista_veri_korunur(self):
        with self.db._baglan() as baglanti:
            baglanti.execute(
                "INSERT INTO yatak (oda_no, yatak_no) VALUES (?, ?)", ("201", "A")
            )
        yeni_db = Veritabani(self.db_yolu)  # şema tekrar çalışır
        with yeni_db._baglan() as baglanti:
            sayi = baglanti.execute("SELECT COUNT(*) FROM yatak").fetchone()[0]
        self.assertEqual(sayi, 1)


class VeritabaniYoluTestleri(unittest.TestCase):

    def test_ortam_degiskeni_yolu_belirler(self):
        with tempfile.TemporaryDirectory() as klasor:
            hedef = Path(klasor) / "alt" / "ozel.db"
            with mock.patch.dict(os.environ, {"MEDISENSE_DB": str(hedef)}):
                self.assertEqual(varsayilan_db_yolu(), hedef)
            self.assertTrue(hedef.parent.is_dir())  # klasör oluşturulmuş olmalı

    def test_varsayilan_yol_localappdata_altinda(self):
        with tempfile.TemporaryDirectory() as klasor:
            ortam = {"LOCALAPPDATA": klasor}
            with mock.patch.dict(os.environ, ortam):
                os.environ.pop("MEDISENSE_DB", None)
                yol = varsayilan_db_yolu()
            self.assertEqual(yol, Path(klasor) / "MediSense" / "hastane.db")


class SifreTestleri(unittest.TestCase):

    def test_hash_duz_metin_icermez(self):
        kayitli = sifre_hashle("gizli123")
        self.assertNotIn("gizli123", kayitli)
        self.assertEqual(kayitli.count("$"), 1)

    def test_ayni_sifre_farkli_tuzla_farkli_hash(self):
        self.assertNotEqual(sifre_hashle("gizli123"), sifre_hashle("gizli123"))

    def test_dogrulama(self):
        kayitli = sifre_hashle("gizli123")
        self.assertTrue(sifre_dogru_mu("gizli123", kayitli))
        self.assertFalse(sifre_dogru_mu("gizli124", kayitli))

    def test_bozuk_kayit_giris_vermez(self):
        self.assertFalse(sifre_dogru_mu("gizli123", "bozuk-deger"))


class KisiTestleri(GeciciVeritabaniTesti):
    """Kisi taban sınıfı, kalıtım ve nesnelerdeki kurallar."""

    def test_kisi_dogrudan_olusturulamaz(self):
        # Kisi soyut sınıftır: _ek_kurallar() yazılmadığı için nesnesi olmaz.
        with self.assertRaises(TypeError):
            Kisi("Selin Y.")

    def test_hasta_ve_hemsire_kisiden_turer(self):
        self.assertIsInstance(Hasta("Deniz A."), Kisi)
        self.assertIsInstance(Hemsire("Selin Y.", "selin"), Kisi)

    def test_ortak_kural_iki_alt_sinifta_da_gecerli(self):
        for olustur in (lambda: Hasta("  "), lambda: Hemsire("", "selin"), lambda: Hasta(None)):
            with self.assertRaisesRegex(ValueError, "Ad soyad boş olamaz."):
                olustur()

    def test_alt_sinif_kurallari(self):
        with self.assertRaisesRegex(ValueError, "Kullanıcı adı boş olamaz."):
            Hemsire("Selin Y.", " ")
        with self.assertRaisesRegex(ValueError, "Risk seviyesi"):
            Hasta("Deniz A.", risk_seviyesi="cok")

    def test_id_yalnizca_adiyla_verilir(self):
        self.assertEqual(Hemsire("Selin Y.", "selin", id=3).id, 3)
        with self.assertRaises(TypeError):
            Hemsire("Selin Y.", "selin", "152", "Gündüz", 3)

    def test_sonradan_bozulan_nesne_kaydedilmez(self):
        # Alan nesne oluşturulduktan sonra değiştirilse de Veritabani yazmadan önce denetler.
        yatak_id = self.db.yatak_ekle("201", "A")
        hasta = Hasta("Deniz A.", yatak_id=yatak_id)
        self.db.hasta_ekle(hasta)
        hasta.risk_seviyesi = "cok"
        with self.assertRaisesRegex(ValueError, "Risk seviyesi"):
            self.db.hasta_guncelle(hasta)
        self.assertEqual(self.db.hasta_getir(hasta.id).risk_seviyesi, "orta")

        hemsire = Hemsire("Selin Y.", "selin")
        self.db.hemsire_ekle(hemsire, "a")
        hemsire.kullanici_adi = ""
        with self.assertRaisesRegex(ValueError, "Kullanıcı adı boş olamaz."):
            self.db.hemsire_guncelle(hemsire)
        self.assertEqual(self.db.hemsire_getir(hemsire.id).kullanici_adi, "selin")


class HemsireTestleri(GeciciVeritabaniTesti):

    def ornek_hemsire(self, kullanici_adi="selin"):
        return Hemsire("Selin Y.", kullanici_adi, dahili="152", vardiya="Gündüz")

    def test_ekle_ve_getir(self):
        hemsire = self.ornek_hemsire()
        yeni_id = self.db.hemsire_ekle(hemsire, "gizli123")
        self.assertEqual(hemsire.id, yeni_id)
        self.assertEqual(self.db.hemsire_getir(yeni_id), hemsire)

    def test_olmayan_hemsire_none(self):
        self.assertIsNone(self.db.hemsire_getir(999))

    def test_veritabaninda_sifre_hashli(self):
        yeni_id = self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        with self.db._baglan() as baglanti:
            kayitli = baglanti.execute(
                "SELECT sifre_hash FROM hemsire WHERE id = ?", (yeni_id,)
            ).fetchone()[0]
        self.assertNotIn("gizli123", kayitli)

    def test_ayni_kullanici_adi_eklenemez(self):
        self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        with self.assertRaises(ValueError):
            self.db.hemsire_ekle(Hemsire("Başka Kişi", "selin"), "baska")

    def test_listele_ada_gore_sirali(self):
        self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "b")
        adlar = [h.ad_soyad for h in self.db.hemsireleri_listele()]
        self.assertEqual(adlar, ["Emre D.", "Selin Y."])

    def test_guncelle(self):
        hemsire = self.ornek_hemsire()
        self.db.hemsire_ekle(hemsire, "gizli123")
        hemsire.vardiya = "Gece"
        self.assertTrue(self.db.hemsire_guncelle(hemsire))
        self.assertEqual(self.db.hemsire_getir(hemsire.id).vardiya, "Gece")
        # güncelleme parolayı bozmamalı
        self.assertIsNotNone(self.db.giris_dogrula("selin", "gizli123"))

    def test_guncellemede_kullanici_adi_cakismasi(self):
        self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "a")
        selin = self.ornek_hemsire()
        self.db.hemsire_ekle(selin, "b")
        selin.kullanici_adi = "emre"
        with self.assertRaises(ValueError):
            self.db.hemsire_guncelle(selin)

    def test_olmayan_hemsireyi_guncelleme_false(self):
        self.assertFalse(self.db.hemsire_guncelle(Hemsire("Yok", "yok", id=999)))

    def test_sil(self):
        yeni_id = self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        self.assertTrue(self.db.hemsire_sil(yeni_id))
        self.assertIsNone(self.db.hemsire_getir(yeni_id))
        self.assertFalse(self.db.hemsire_sil(yeni_id))  # ikinci kez silinemez

    def test_yataga_atanmis_hemsire_silinemez(self):
        yeni_id = self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        with self.db._baglan() as baglanti:
            baglanti.execute(
                "INSERT INTO yatak (oda_no, yatak_no, hemsire_id) VALUES (?, ?, ?)",
                ("201", "A", yeni_id),
            )
        with self.assertRaises(ValueError):
            self.db.hemsire_sil(yeni_id)
        self.assertIsNotNone(self.db.hemsire_getir(yeni_id))

    def test_giris_dogru_bilgiyle(self):
        self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        giren = self.db.giris_dogrula("selin", "gizli123")
        self.assertIsNotNone(giren)
        self.assertEqual(giren.ad_soyad, "Selin Y.")

    def test_giris_yanlis_bilgiyle(self):
        self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        self.assertIsNone(self.db.giris_dogrula("selin", "yanlis"))
        self.assertIsNone(self.db.giris_dogrula("olmayan", "gizli123"))
        self.assertIsNone(self.db.giris_dogrula("", ""))

    def test_giris_sql_enjeksiyonuna_dayanikli(self):
        self.db.hemsire_ekle(self.ornek_hemsire(), "gizli123")
        self.assertIsNone(self.db.giris_dogrula("' OR '1'='1", "' OR '1'='1"))

    def test_sifre_degistir(self):
        yeni_id = self.db.hemsire_ekle(self.ornek_hemsire(), "eski")
        self.assertTrue(self.db.sifre_degistir(yeni_id, "yeni"))
        self.assertIsNone(self.db.giris_dogrula("selin", "eski"))
        self.assertIsNotNone(self.db.giris_dogrula("selin", "yeni"))


class YatakTestleri(GeciciVeritabaniTesti):

    def test_ekle_getir_bul(self):
        yatak_id = self.db.yatak_ekle("201", "A", sensor_id="arduino-1")
        yatak = self.db.yatak_getir(yatak_id)
        self.assertEqual((yatak["oda_no"], yatak["yatak_no"], yatak["sensor_id"]),
                         ("201", "A", "arduino-1"))
        self.assertEqual(self.db.yatak_bul("201", "A")["id"], yatak_id)
        self.assertIsNone(self.db.yatak_bul("999", "Z"))
        self.assertIsNone(self.db.yatak_getir(999))

    def test_ayni_oda_ve_yatak_eklenemez(self):
        self.db.yatak_ekle("201", "A")
        with self.assertRaises(ValueError):
            self.db.yatak_ekle("201", "A")

    def test_olmayan_hemsire_atanamaz(self):
        with self.assertRaises(ValueError):
            self.db.yatak_ekle("201", "A", hemsire_id=999)

    def test_listele_hasta_ve_hemsire_adiyla(self):
        hemsire_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        dolu = self.db.yatak_ekle("201", "B", hemsire_id=hemsire_id)
        self.db.yatak_ekle("201", "A")
        self.db.hasta_ekle(Hasta("Ege K.", yatak_id=dolu, risk_seviyesi="yuksek"))
        yataklar = self.db.yataklari_listele()
        self.assertEqual([y["yatak_no"] for y in yataklar], ["A", "B"])  # sıralı
        bos, dolu_satir = yataklar
        self.assertIsNone(bos["hasta_ad"])
        self.assertIsNone(bos["hemsire_ad"])
        self.assertEqual(dolu_satir["hasta_ad"], "Ege K.")
        self.assertEqual(dolu_satir["risk_seviyesi"], "yuksek")
        self.assertEqual(dolu_satir["hemsire_ad"], "Selin Y.")

    def test_guncelle(self):
        yatak_id = self.db.yatak_ekle("201", "A")
        self.assertTrue(self.db.yatak_guncelle(yatak_id, "201", "A", sensor_id="sim-1"))
        self.assertEqual(self.db.yatak_getir(yatak_id)["sensor_id"], "sim-1")
        self.assertFalse(self.db.yatak_guncelle(999, "1", "A"))

    def test_sil(self):
        yatak_id = self.db.yatak_ekle("201", "A")
        self.assertTrue(self.db.yatak_sil(yatak_id))
        self.assertIsNone(self.db.yatak_getir(yatak_id))

    def test_hastasi_olan_yatak_silinemez(self):
        yatak_id = self.db.yatak_ekle("201", "A")
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=yatak_id))
        with self.assertRaises(ValueError):
            self.db.yatak_sil(yatak_id)


class HastaTestleri(GeciciVeritabaniTesti):

    def setUp(self):
        super().setUp()
        self.yatak_a = self.db.yatak_ekle("201", "A")
        self.yatak_b = self.db.yatak_ekle("201", "B")

    def bekleyen_uyari_ekle(self, hasta_id, yatak_id):
        """Uyarı metotları 4. adımda yazılacağı için burada doğrudan SQL ile eklenir."""
        with self.db._baglan() as baglanti:
            baglanti.execute(
                "INSERT INTO uyari (hasta_id, yatak_id, olusma_zamani) VALUES (?, ?, ?)",
                (hasta_id, yatak_id, "2026-12-16T10:00:00"),
            )

    def test_bekleyen_uyarisi_olan_hastanin_yatagi_degismez(self):
        hasta = Hasta("Deniz A.", yatak_id=self.yatak_a)
        self.db.hasta_ekle(hasta)
        self.bekleyen_uyari_ekle(hasta.id, self.yatak_a)
        hasta.yatak_id = self.yatak_b
        with self.assertRaises(ValueError):
            self.db.hasta_guncelle(hasta)
        hasta.yatak_id = self.yatak_a
        hasta.risk_seviyesi = "yuksek"  # yatak aynı kaldıkça diğer bilgiler güncellenir
        self.assertTrue(self.db.hasta_guncelle(hasta))
        hasta.taburcu_tarihi = "2026-12-16T12:00:00"
        with self.assertRaises(ValueError):
            self.db.hasta_guncelle(hasta)

    def test_ekle_ve_getir(self):
        hasta = Hasta("Deniz A.", yatak_id=self.yatak_a, risk_seviyesi="yuksek")
        hasta_id = self.db.hasta_ekle(hasta)
        self.assertIsNotNone(hasta.yatis_tarihi)  # otomatik dolduruldu
        self.assertEqual(self.db.hasta_getir(hasta_id), hasta)
        self.assertTrue(hasta.yatiyor_mu())

    def test_gecersiz_risk_seviyesi(self):
        with self.assertRaises(ValueError):
            self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a, risk_seviyesi="cok"))

    def test_olmayan_yataga_eklenemez(self):
        with self.assertRaises(ValueError):
            self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=999))

    def test_bir_yatakta_tek_hasta(self):
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        with self.assertRaises(ValueError):
            self.db.hasta_ekle(Hasta("Ege K.", yatak_id=self.yatak_a))

    def test_guncelleme_ile_dolu_yataga_tasinamaz(self):
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        ege = Hasta("Ege K.", yatak_id=self.yatak_b)
        self.db.hasta_ekle(ege)
        ege.yatak_id = self.yatak_a
        with self.assertRaises(ValueError):
            self.db.hasta_guncelle(ege)

    def test_guncelleme_kalici(self):
        # Sunum sorusu: güncellemenin kalıcı olduğu, yeni bir bağlantıyla okunarak gösterilir.
        hasta = Hasta("Deniz A.", yatak_id=self.yatak_a, risk_seviyesi="dusuk")
        self.db.hasta_ekle(hasta)
        hasta.risk_seviyesi = "yuksek"
        self.assertTrue(self.db.hasta_guncelle(hasta))
        yeni_db = Veritabani(self.db_yolu)
        self.assertEqual(yeni_db.hasta_getir(hasta.id).risk_seviyesi, "yuksek")

    def test_yataktaki_hasta(self):
        hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.assertEqual(self.db.yataktaki_hasta(self.yatak_a).id, hasta_id)
        self.assertIsNone(self.db.yataktaki_hasta(self.yatak_b))

    def test_taburcu_yatagi_bosaltir(self):
        hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.assertTrue(self.db.taburcu_et(hasta_id))
        self.assertFalse(self.db.taburcu_et(hasta_id))  # ikinci kez taburcu edilmez
        self.assertFalse(self.db.hasta_getir(hasta_id).yatiyor_mu())
        self.assertIsNone(self.db.yataktaki_hasta(self.yatak_a))
        # Yatak boşaldığı için yeni hasta yatabilir.
        self.db.hasta_ekle(Hasta("Ege K.", yatak_id=self.yatak_a))

    def test_listele_taburcu_olanlari_gizler(self):
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        ege_id = self.db.hasta_ekle(Hasta("Ege K.", yatak_id=self.yatak_b))
        self.db.taburcu_et(ege_id)
        self.assertEqual([h.ad_soyad for h in self.db.hastalari_listele()], ["Deniz A."])
        self.assertEqual(len(self.db.hastalari_listele(sadece_yatanlar=False)), 2)

    def test_bekleyen_uyarisi_olan_taburcu_edilemez(self):
        hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.bekleyen_uyari_ekle(hasta_id, self.yatak_a)
        with self.assertRaises(ValueError):
            self.db.taburcu_et(hasta_id)
        self.assertTrue(self.db.hasta_getir(hasta_id).yatiyor_mu())

    def test_sil(self):
        hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.assertTrue(self.db.hasta_sil(hasta_id))
        self.assertIsNone(self.db.hasta_getir(hasta_id))
        self.assertFalse(self.db.hasta_sil(hasta_id))

    def test_uyarisi_olan_hasta_silinemez(self):
        hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.yatak_a))
        self.bekleyen_uyari_ekle(hasta_id, self.yatak_a)
        with self.assertRaises(ValueError):
            self.db.hasta_sil(hasta_id)
        self.assertIsNotNone(self.db.hasta_getir(hasta_id))


class UyariTestleri(GeciciVeritabaniTesti):

    def setUp(self):
        super().setUp()
        self.hemsire_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        self.dolu_yatak = self.db.yatak_ekle("201", "A")
        self.bos_yatak = self.db.yatak_ekle("203", "A")
        self.hasta_id = self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=self.dolu_yatak))

    def uyari_sayisi(self):
        with self.db._baglan() as baglanti:
            return baglanti.execute("SELECT COUNT(*) FROM uyari").fetchone()[0]

    def kapali_uyari(self):
        """Müdahale edilmiş bir uyarı oluşturup id'sini döndürür."""
        uyari_id = self.db.uyari_olustur(self.dolu_yatak, zaman="2026-12-16T10:00:00")
        self.db.mudahale_edildi(uyari_id, self.hemsire_id, zaman="2026-12-16T10:00:34")
        return uyari_id

    def test_olustur(self):
        uyari_id = self.db.uyari_olustur(self.dolu_yatak)
        uyari = self.db.uyari_getir(uyari_id)
        self.assertEqual(uyari["durum"], "bekliyor")
        self.assertEqual(uyari["hasta_id"], self.hasta_id)
        self.assertEqual((uyari["oda_no"], uyari["yatak_no"]), ("201", "A"))
        self.assertIsNone(uyari["hemsire_id"])
        self.assertIsNone(uyari["sure_sn"])

    def test_bos_yatakta_kayit_acilmaz_none_doner(self):
        self.assertIsNone(self.db.uyari_olustur(self.bos_yatak))
        self.assertEqual(self.uyari_sayisi(), 0)

    def test_olmayan_yatakta_none_doner(self):
        self.assertIsNone(self.db.uyari_olustur(999))
        self.assertEqual(self.uyari_sayisi(), 0)

    def test_taburcu_sonrasi_yatak_bos_sayilir(self):
        self.db.taburcu_et(self.hasta_id)
        self.assertIsNone(self.db.uyari_olustur(self.dolu_yatak))
        self.assertEqual(self.uyari_sayisi(), 0)

    def test_ayni_olay_icin_ikinci_kayit_acilmaz(self):
        ilk = self.db.uyari_olustur(self.dolu_yatak)
        ikinci = self.db.uyari_olustur(self.dolu_yatak)
        self.assertEqual(ilk, ikinci)
        self.assertEqual(self.uyari_sayisi(), 1)

    def test_mudahaleden_sonra_yeni_uyari_acilir(self):
        ilk = self.kapali_uyari()
        yeni = self.db.uyari_olustur(self.dolu_yatak)
        self.assertNotEqual(ilk, yeni)
        self.assertEqual(self.uyari_sayisi(), 2)

    def test_bekleyenler_en_eski_ustte(self):
        ikinci_yatak = self.db.yatak_ekle("201", "B")
        self.db.hasta_ekle(Hasta("Ege K.", yatak_id=ikinci_yatak))
        yeni = self.db.uyari_olustur(self.dolu_yatak, zaman="2026-12-16T10:05:00")
        eski = self.db.uyari_olustur(ikinci_yatak, zaman="2026-12-16T10:01:00")
        bekleyenler = self.db.bekleyen_uyarilar()
        self.assertEqual([u["id"] for u in bekleyenler], [eski, yeni])
        self.assertEqual(bekleyenler[0]["hasta_ad"], "Ege K.")

    def test_mudahale_edildi(self):
        uyari_id = self.kapali_uyari()
        uyari = self.db.uyari_getir(uyari_id)
        self.assertEqual(uyari["durum"], "mudahale_edildi")
        self.assertEqual(uyari["hemsire_ad"], "Selin Y.")
        self.assertEqual(uyari["mudahale_zamani"], "2026-12-16T10:00:34")
        self.assertEqual(uyari["sure_sn"], 34)
        self.assertEqual(self.db.bekleyen_uyarilar(), [])

    def test_kapali_uyari_tekrar_kapatilmaz(self):
        uyari_id = self.kapali_uyari()
        self.assertFalse(self.db.mudahale_edildi(uyari_id, self.hemsire_id))
        # ilk müdahale zamanı korunmalı
        self.assertEqual(self.db.uyari_getir(uyari_id)["sure_sn"], 34)

    def test_olmayan_hemsire_ile_mudahale_edilemez(self):
        uyari_id = self.db.uyari_olustur(self.dolu_yatak)
        with self.assertRaises(ValueError):
            self.db.mudahale_edildi(uyari_id, 999)
        self.assertEqual(self.db.uyari_getir(uyari_id)["durum"], "bekliyor")

    def test_yeniden_acilista_bekleyen_uyari_geri_gelir(self):
        uyari_id = self.db.uyari_olustur(self.dolu_yatak)
        yeni_db = Veritabani(self.db_yolu)  # uygulama yeniden açıldı
        self.assertEqual([u["id"] for u in yeni_db.bekleyen_uyarilar()], [uyari_id])

    def test_sonuc_kaydet(self):
        uyari_id = self.kapali_uyari()
        self.assertTrue(self.db.sonuc_kaydet(uyari_id, "dusme", yaralanma="hafif",
                                             hekime_bildirildi=True, not_metni="Kontrol edildi"))
        uyari = self.db.uyari_getir(uyari_id)
        self.assertEqual((uyari["sonuc"], uyari["yaralanma"], uyari["hekime_bildirildi"]),
                         ("dusme", "hafif", 1))
        self.assertEqual(uyari["sure_sn"], 34)  # form süreyi değiştirmez

    def test_bekleyen_uyariya_sonuc_yazilmaz(self):
        uyari_id = self.db.uyari_olustur(self.dolu_yatak)
        self.assertFalse(self.db.sonuc_kaydet(uyari_id, "tuvalet"))

    def test_gecersiz_sonuc_bilgileri(self):
        uyari_id = self.kapali_uyari()
        with self.assertRaises(ValueError):
            self.db.sonuc_kaydet(uyari_id, "bilinmeyen")
        with self.assertRaises(ValueError):
            self.db.sonuc_kaydet(uyari_id, "tuvalet", yaralanma="hafif")
        with self.assertRaises(ValueError):
            self.db.sonuc_kaydet(uyari_id, "dusme", yaralanma="orta")
        with self.assertRaises(ValueError):
            self.db.sonuc_kaydet(uyari_id, "diger", not_metni="x" * 201)

    def test_diger_secilince_not_zorunlu(self):
        uyari_id = self.kapali_uyari()
        for not_metni in (None, "", "   "):
            with self.assertRaises(ValueError):
                self.db.sonuc_kaydet(uyari_id, "diger", not_metni=not_metni)
        self.assertTrue(self.db.sonuc_kaydet(uyari_id, "diger", not_metni="Pencereyi açmak istedi"))
        self.assertTrue(self.db.sonuc_kaydet(uyari_id, "tuvalet"))  # diğer sonuçlarda not isteğe bağlı

    def test_gecmis_en_yeni_ustte(self):
        ilk = self.kapali_uyari()
        ikinci = self.db.uyari_olustur(self.dolu_yatak, zaman="2026-12-16T11:00:00")
        self.db.mudahale_edildi(ikinci, self.hemsire_id, zaman="2026-12-16T11:00:10")
        self.db.uyari_olustur(self.dolu_yatak)  # bekleyen, geçmişte görünmez
        self.assertEqual([u["id"] for u in self.db.uyari_gecmisi()], [ikinci, ilk])
        self.assertEqual(len(self.db.uyari_gecmisi(limit=1)), 1)


class RolTestleri(GeciciVeritabaniTesti):
    """Hemşire / yönetici rolü (PLAN.md 10)."""

    def test_ilk_hemsire_yonetici_sonrakiler_hemsire(self):
        selin = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        emre = self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "b")
        self.assertEqual(self.db.hemsire_getir(selin).rol, "yonetici")
        self.assertEqual(self.db.hemsire_getir(emre).rol, "hemsire")
        self.assertTrue(self.db.hemsire_getir(selin).yonetici_mi())
        self.assertEqual(self.db.giris_dogrula("emre", "b").rol, "hemsire")

    def test_gecersiz_rol(self):
        with self.assertRaises(ValueError):
            Hemsire("Ali V.", "ali", rol="sef")

    def test_rol_degistirilebilir(self):
        self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        emre_id = self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "b")
        emre = self.db.hemsire_getir(emre_id)
        emre.rol = "yonetici"
        self.assertTrue(self.db.hemsire_guncelle(emre))
        self.assertEqual(self.db.hemsire_getir(emre_id).rol, "yonetici")

    def test_son_yonetici_hemsireye_dusurulemez(self):
        selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "b")
        selin = self.db.hemsire_getir(selin_id)
        selin.rol = "hemsire"
        with self.assertRaises(ValueError):
            self.db.hemsire_guncelle(selin)
        self.assertEqual(self.db.hemsire_getir(selin_id).rol, "yonetici")  # geri alındı

    def test_son_yonetici_silinemez_ama_tek_kalan_silinebilir(self):
        selin_id = self.db.hemsire_ekle(Hemsire("Selin Y.", "selin"), "a")
        emre_id = self.db.hemsire_ekle(Hemsire("Emre D.", "emre"), "b")
        with self.assertRaises(ValueError):
            self.db.hemsire_sil(selin_id)
        self.assertIsNotNone(self.db.hemsire_getir(selin_id))
        self.assertTrue(self.db.hemsire_sil(emre_id))
        self.assertTrue(self.db.hemsire_sil(selin_id))  # başka hemşire kalmadı

    def test_rol_sutunu_olmayan_eski_veritabani_guncellenir(self):
        eski = Path(self.klasor.name) / "eski.db"
        baglanti = sqlite3.connect(eski)
        with baglanti:
            baglanti.execute(
                "CREATE TABLE hemsire (id INTEGER PRIMARY KEY, ad_soyad TEXT NOT NULL, "
                "kullanici_adi TEXT NOT NULL UNIQUE, sifre_hash TEXT NOT NULL, dahili TEXT, vardiya TEXT)")
            baglanti.execute("INSERT INTO hemsire VALUES (1, 'Selin Y.', 'selin', ?, NULL, NULL)",
                             (sifre_hashle("a"),))
            baglanti.execute("INSERT INTO hemsire VALUES (2, 'Emre D.', 'emre', ?, NULL, NULL)",
                             (sifre_hashle("b"),))
        baglanti.close()
        db = Veritabani(eski)
        self.assertEqual([h.rol for h in db.hemsireleri_listele()], ["hemsire", "yonetici"])  # Emre, Selin
        self.assertIsNotNone(db.giris_dogrula("selin", "a"))  # veriler korunur
        Veritabani(eski)  # ikinci açılış sorunsuz


class AyarTestleri(GeciciVeritabaniTesti):
    """Müdahale süresi eşiklerinin kalıcı tutulması (PLAN.md 4b)."""

    def test_varsayilan_esikler(self):
        self.assertEqual(self.db.esikleri_getir(), (15, 45))

    def test_esikler_kalici(self):
        self.db.esikleri_kaydet(20, 60)
        self.assertEqual(Veritabani(self.db_yolu).esikleri_getir(), (20, 60))
        self.db.esikleri_kaydet(10, 30)  # güncelleme yeni satır açmaz
        self.assertEqual(self.db.esikleri_getir(), (10, 30))

    def test_gecersiz_esikler(self):
        for hizli, kritik in [(45, 45), (50, 40), (4, 45), (15, 301), ("15", 45), (15.5, 45)]:
            with self.assertRaises(ValueError, msg=(hizli, kritik)):
                self.db.esikleri_kaydet(hizli, kritik)
        self.assertEqual(self.db.esikleri_getir(), (15, 45))

    def test_bozuk_kayitta_varsayilan(self):
        self.db.ayar_kaydet("hizli_sn", "abc")
        self.assertEqual(self.db.esikleri_getir(), (15, 45))

    def test_genel_ayar(self):
        self.assertIsNone(self.db.ayar_getir("yok"))
        self.db.ayar_kaydet("tema", "acik")
        self.assertEqual(self.db.ayar_getir("tema"), "acik")


class ThreadTestleri(GeciciVeritabaniTesti):
    """Seri port ayrı thread'de okunacağı için eşzamanlı kullanım test edilir."""

    THREAD_SAYISI = 8

    def eszamanli_calistir(self, is_fonksiyonu):
        """Verilen fonksiyonu THREAD_SAYISI thread'de aynı anda çalıştırır, sonuçları döndürür."""
        baslat = threading.Barrier(self.THREAD_SAYISI)
        sonuclar, hatalar = [], []

        def calis(sira):
            try:
                baslat.wait()  # hepsi aynı anda başlasın
                sonuclar.append(is_fonksiyonu(sira))
            except Exception as hata:  # noqa: BLE001
                hatalar.append(hata)

        threadler = [threading.Thread(target=calis, args=(i,)) for i in range(self.THREAD_SAYISI)]
        for t in threadler:
            t.start()
        for t in threadler:
            t.join()
        self.assertEqual(hatalar, [])
        return sonuclar

    def test_ayni_yatak_icin_eszamanli_tek_uyari(self):
        yatak_id = self.db.yatak_ekle("201", "A")
        self.db.hasta_ekle(Hasta("Deniz A.", yatak_id=yatak_id))
        # Her thread kendi Veritabani nesnesini açar.
        sonuclar = self.eszamanli_calistir(
            lambda _: Veritabani(self.db_yolu).uyari_olustur(yatak_id)
        )
        self.assertEqual(len(set(sonuclar)), 1)  # hepsi aynı uyarı id'sini aldı
        self.assertEqual(len(self.db.bekleyen_uyarilar()), 1)

    def test_farkli_yataklar_icin_eszamanli_yazma(self):
        yataklar = []
        for i in range(self.THREAD_SAYISI):
            yatak_id = self.db.yatak_ekle("30" + str(i), "A")
            self.db.hasta_ekle(Hasta("Hasta " + str(i), yatak_id=yatak_id))
            yataklar.append(yatak_id)
        # Bu sefer tüm thread'ler aynı Veritabani nesnesini paylaşır.
        sonuclar = self.eszamanli_calistir(lambda sira: self.db.uyari_olustur(yataklar[sira]))
        self.assertNotIn(None, sonuclar)
        self.assertEqual(len(set(sonuclar)), self.THREAD_SAYISI)
        self.assertEqual(len(self.db.bekleyen_uyarilar()), self.THREAD_SAYISI)


if __name__ == "__main__":
    unittest.main()
