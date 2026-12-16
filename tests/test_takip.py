"""takip.py birim testleri."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.takip import Uyari, Yatak, YatakDurumu  # noqa: E402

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

if __name__ == "__main__":
    unittest.main()


