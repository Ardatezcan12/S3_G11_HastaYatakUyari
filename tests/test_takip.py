"""takip.py birim testleri."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.sensor import Olcum  # noqa: E402
from medisense.takip import Sonuc, TakipYoneticisi, Uyari, Yatak, YatakDurumu  # noqa: E402

BASLANGIC = datetime(2026, 12, 17, 10, 0, 0)


class UyariTestleri(unittest.TestCase):

    def kapali_uyari(self, saniye):
        """Verilen saniye sonra müdahale edilmiş bir uyarı hazırlar."""
        uyari = Uyari(yatak_id=1, baslangic=BASLANGIC)
        uyari.mudahale_et(hemsire_id=1, zaman=BASLANGIC + timedelta(seconds=saniye))
        return uyari

    def test_sinir_degerleri(self):
        beklenenler = {15: "hizli", 16: "gec", 45: "gec", 46: "kritik"}
        for saniye, beklenen in beklenenler.items():
            with self.subTest(saniye=saniye):
                self.assertEqual(self.kapali_uyari(saniye).degerlendirme(), beklenen)

    def test_acik_uyarinin_suresi_yok(self):
        uyari = Uyari(yatak_id=1, baslangic=BASLANGIC)
        self.assertTrue(uyari.acik_mi())
        self.assertIsNone(uyari.sure_sn())
        self.assertIsNone(uyari.degerlendirme())

    def test_ikinci_mudahale_ilkini_degistirmez(self):
        uyari = self.kapali_uyari(10)
        sonuc = uyari.mudahale_et(hemsire_id=2, zaman=BASLANGIC + timedelta(seconds=60))
        self.assertFalse(sonuc)
        self.assertEqual(uyari.sure_sn(), 10)
        self.assertEqual(uyari.hemsire_id, 1)

class YatakTestleri(unittest.TestCase):

    def setUp(self):
        self.yatak = Yatak(yatak_id=1, oda_no="201", yatak_no="A", hasta_id=7)

    def test_durumlar(self):
        self.assertEqual(self.yatak.etiket(), "201 / A")
        self.assertEqual(self.yatak.durum(), YatakDurumu.IZLENIYOR)
        self.yatak.arizali = True
        self.assertEqual(self.yatak.durum(), YatakDurumu.ARIZA)
        self.yatak.baglanti_var = False
        self.assertEqual(self.yatak.durum(), YatakDurumu.BAGLANTI_YOK)

    def test_bos_yatak_alarm_vermez(self):
        bos = Yatak(yatak_id=2, oda_no="203", yatak_no="A")
        self.assertEqual(bos.durum(), YatakDurumu.BOS)
        self.assertIsNone(bos.alarm_baslat(BASLANGIC))

    def test_ikinci_uyari_acilmaz(self):
        ilk = self.yatak.alarm_baslat(BASLANGIC)
        ikinci = self.yatak.alarm_baslat(BASLANGIC + timedelta(seconds=5))
        self.assertIs(ikinci, ilk)
        self.assertEqual(ilk.baslangic, BASLANGIC)

    def test_alarm_mudahaleye_kadar_acik_kalir(self):
        self.yatak.alarm_baslat(BASLANGIC)
        self.yatak.baglanti_var = False
        self.assertEqual(self.yatak.durum(), YatakDurumu.ALARM)
        self.yatak.baglanti_var = True
        uyari = self.yatak.mudahale_et(hemsire_id=1, zaman=BASLANGIC + timedelta(seconds=20))
        self.assertEqual(uyari.degerlendirme(), "gec")
        self.assertEqual(self.yatak.durum(), YatakDurumu.IZLENIYOR)
        self.assertIsNone(self.yatak.mudahale_et(hemsire_id=1, zaman=BASLANGIC))


class TakipYoneticisiTestleri(unittest.TestCase):

    def setUp(self):
        self.takip = TakipYoneticisi([
            Yatak(yatak_id=1, oda_no="201", yatak_no="A", hasta_id=7),
            Yatak(yatak_id=2, oda_no="201", yatak_no="B", hasta_id=8),
            Yatak(yatak_id=3, oda_no="203", yatak_no="A"),
        ])
        self.zaman = BASLANGIC

    def olc(self, cm, saniye, yatak_id=1):
        """Verilen süre boyunca 0,1 saniyede bir ölçüm gönderir. Açılan uyarıları döndürür."""
        acilanlar = []
        for _ in range(saniye * 10 + 1):
            uyari = self.takip.olcum_geldi(yatak_id, Olcum(cm, self.zaman))
            if uyari is not None:
                acilanlar.append(uyari)
            self.zaman += timedelta(seconds=0.1)
        return acilanlar

    def test_hasta_kalkinca_tek_uyari_acilir(self):
        self.olc(12, 2)
        self.assertEqual(len(self.olc(80, 10)), 1)
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.ALARM)

    def test_kisa_hareket_alarm_vermez(self):
        self.olc(12, 2)
        self.assertEqual(self.olc(80, 2), [])
        self.assertEqual(self.olc(12, 2), [])
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.IZLENIYOR)

    def test_hasta_hic_gorulmediyse_alarm_yok(self):
        self.assertEqual(self.olc(80, 10), [])

    def test_hasta_donse_de_alarm_acik_kalir(self):
        self.olc(12, 2)
        self.olc(80, 4)
        self.olc(12, 5)
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.ALARM)
        self.assertIsNotNone(self.takip.mudahale_edildi(1, hemsire_id=1, zaman=self.zaman))
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.IZLENIYOR)
        self.assertEqual(self.takip.aktif_uyarilar(), [])

    def test_mudahaleden_sonra_yeniden_alarm_verir(self):
        self.olc(12, 2)
        self.olc(80, 4)
        self.takip.mudahale_edildi(1, hemsire_id=1, zaman=self.zaman)
        self.assertEqual(self.olc(80, 10), [])  # hasta henüz yatağa dönmedi
        self.olc(12, 2)
        self.assertEqual(len(self.olc(80, 4)), 1)

    def test_gecersiz_olcum_alarm_degil_arizadir(self):
        self.olc(12, 2)
        self.assertEqual(self.olc(None, 10), [])
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.ARIZA)
        self.olc(12, 1)
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.IZLENIYOR)

    def test_baglanti_kopmasi_ayri_gorunur(self):
        self.olc(12, 2)
        self.takip.baglanti_koptu(1)
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.BAGLANTI_YOK)
        self.olc(12, 1)
        self.assertEqual(self.takip.yatak(1).durum(), YatakDurumu.IZLENIYOR)

    def test_bos_yatak_alarm_vermez(self):
        self.olc(12, 2, yatak_id=3)
        self.assertEqual(self.olc(80, 10, yatak_id=3), [])

    def test_iki_alarmda_en_eski_ustte(self):
        for yatak_id in (2, 1):  # önce 201/B, sonra 201/A kalkar
            self.olc(12, 2, yatak_id)
            self.olc(80, 4, yatak_id)
        self.assertEqual([u.yatak_id for u in self.takip.aktif_uyarilar()], [2, 1])

class SonucTestleri(unittest.TestCase):

    def setUp(self):
        self.uyari = Uyari(yatak_id=1, baslangic=BASLANGIC)

    def kapat(self):
        self.uyari.mudahale_et(hemsire_id=1, zaman=BASLANGIC + timedelta(seconds=20))

    def test_sonuc_sureyi_degistirmez(self):
        self.kapat()
        self.uyari.sonuc_kaydet("dusme", yaralanma="hafif", hekime_bildirildi=True)
        self.assertEqual(self.uyari.sonuc, Sonuc.DUSME)
        self.assertEqual(self.uyari.yaralanma, "hafif")
        self.assertEqual(self.uyari.sure_sn(), 20)

    def test_acik_uyariya_sonuc_yazilmaz(self):
        with self.assertRaises(ValueError):
            self.uyari.sonuc_kaydet("su")

    def test_kurallara_uymayan_sonuc_reddedilir(self):
        self.kapat()
        with self.assertRaises(ValueError):
            self.uyari.sonuc_kaydet("bilinmeyen")
        with self.assertRaises(ValueError):
            self.uyari.sonuc_kaydet("su", yaralanma="hafif")
        with self.assertRaises(ValueError):
            self.uyari.sonuc_kaydet("diger")
        self.assertIsNone(self.uyari.sonuc)

if __name__ == "__main__":
    unittest.main()


