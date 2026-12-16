"""takip.py birim testleri."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.takip import Uyari  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()