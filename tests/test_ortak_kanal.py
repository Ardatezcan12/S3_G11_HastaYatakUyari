"""Ortak uyarı kanalının testleri. İnternete çıkmaz; sahte bağlantı kullanır.

Çalıştırmak için proje kökünde:  <venv python> -m unittest discover -s tests -v
"""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense import ortak_kanal  # noqa: E402
from medisense.ortak_kanal import OrtakUyariKanali, olay_coz  # noqa: E402


class SahteYanit:
    """urlopen'ın döndürdüğü yanıt gibi davranır: satır satır okunur, with ile kullanılır."""

    def __init__(self, satirlar=()):
        self.satirlar = [s.encode("utf-8") + b"\n" for s in satirlar]
        self.kapandi = False

    def __enter__(self):
        return self

    def __exit__(self, *hata):
        self.kapandi = True

    def __iter__(self):
        return iter(self.satirlar)

    def read(self):
        return b"{}"

    def close(self):
        self.kapandi = True


class SahteSunucu:
    """Gönderilen istekleri saklar, dinleme isteklerine sıradaki yanıtı verir."""

    def __init__(self, akislar=()):
        self.akislar = list(akislar)
        self.istekler = []
        self.hata_ver = False

    def __call__(self, istek, timeout):
        self.istekler.append(istek)
        if self.hata_ver:
            raise OSError("internet yok")
        if istek.get_method() == "POST":
            return SahteYanit()
        if self.akislar:
            return SahteYanit(self.akislar.pop(0))
        time.sleep(0.05)
        raise OSError("akış bitti")


def mesaj(veri, mesaj_id="m1"):
    """ntfy akışındaki bir "message" satırı."""
    return json.dumps({"id": mesaj_id, "event": "message", "message": json.dumps(veri)})


def olay(tur="ac", yatak="201A", kim="Emre D.", gonderen="baska"):
    return {"v": 1, "tur": tur, "yatak": yatak, "kim": kim, "gonderen": gonderen}


class OlayCozmeTesti(unittest.TestCase):

    def test_gecerli_olay(self):
        self.assertEqual(olay_coz(json.dumps(olay())),
                         {"tur": "ac", "yatak": "201A", "kim": "Emre D."})

    def test_kritik_olayi_gecerli(self):
        self.assertEqual(olay_coz(json.dumps(olay(tur="kritik")))["tur"], "kritik")

    def test_kendi_mesajimiz_yok_sayilir(self):
        self.assertIsNone(olay_coz(json.dumps(olay(gonderen="ben")), "ben"))

    def test_bozuk_mesajlar_yok_sayilir(self):
        for metin in ("", "merhaba", "[]", None,
                      json.dumps(olay(tur="sil")),
                      json.dumps(olay(yatak="201/A")),
                      json.dumps(olay(yatak="<script>")),
                      json.dumps(dict(olay(), v=2))):
            self.assertIsNone(olay_coz(metin), metin)

    def test_uzun_isim_kisaltilir(self):
        self.assertEqual(len(olay_coz(json.dumps(olay(kim="x" * 500)))["kim"]), 60)


class GondermeTesti(unittest.TestCase):

    def setUp(self):
        self.sunucu = SahteSunucu()
        self.kanal = OrtakUyariKanali(konu="deneme", sunucu="https://ornek.test/", ac=self.sunucu, kimlik="ben")

    def test_mesaj_konuya_post_edilir(self):
        self.assertTrue(self.kanal.gonder("ac", "201A", "Selin Y.", bekle=True))
        istek = self.sunucu.istekler[0]
        self.assertEqual(istek.get_method(), "POST")
        self.assertEqual(istek.full_url, "https://ornek.test/deneme")
        self.assertEqual(json.loads(istek.data.decode("utf-8")),
                         {"v": 1, "tur": "ac", "yatak": "201A", "kim": "Selin Y.", "gonderen": "ben"})

    def test_gecersiz_olay_gonderilmez(self):
        with self.assertRaises(ValueError):
            self.kanal.gonder("sil", "201A")
        with self.assertRaises(ValueError):
            self.kanal.gonder("ac", "201/A")
        self.assertEqual(self.sunucu.istekler, [])

    def test_internet_yoksa_hata_firlatmaz(self):
        self.sunucu.hata_ver = True
        self.assertFalse(self.kanal.gonder("kapat", "201A", bekle=True))


class DinlemeTesti(unittest.TestCase):

    def setUp(self):
        self.eski_bekleme = ortak_kanal.YENIDEN_DENEME_SN
        ortak_kanal.YENIDEN_DENEME_SN = 0.01

    def tearDown(self):
        ortak_kanal.YENIDEN_DENEME_SN = self.eski_bekleme

    def test_satir_isle_yalnizca_baskalarinin_mesajini_iletir(self):
        kanal = OrtakUyariKanali(konu="deneme", ac=SahteSunucu(), kimlik="ben")
        gelenler = []
        kanal.olay_geldi = gelenler.append
        kanal.satir_isle(json.dumps({"event": "open"}))
        kanal.satir_isle(json.dumps({"event": "keepalive"}))
        kanal.satir_isle(mesaj(olay(gonderen="ben"), "m1"))
        kanal.satir_isle(mesaj(olay(tur="kapat"), "m2"))
        kanal.satir_isle("bozuk satır")
        self.assertEqual(gelenler, [{"tur": "kapat", "yatak": "201A", "kim": "Emre D."}])

    def test_kopunca_kaldigi_yerden_devam_eder(self):
        sunucu = SahteSunucu([
            [json.dumps({"event": "open"}), mesaj(olay(), "a1")],
            [mesaj(olay(tur="kapat"), "a2")],
        ])
        kanal = OrtakUyariKanali(konu="deneme", sunucu="https://ornek.test", ac=sunucu, kimlik="ben")
        gelenler, durumlar = [], []
        kanal.olay_geldi = gelenler.append
        kanal.durum_degisti = durumlar.append
        kanal.baslat()
        bitis = time.monotonic() + 2
        while len(gelenler) < 2 and time.monotonic() < bitis:
            time.sleep(0.01)
        kanal.durdur()
        self.assertEqual([g["tur"] for g in gelenler], ["ac", "kapat"])
        adresler = [i.full_url for i in sunucu.istekler]
        self.assertEqual(adresler[0], "https://ornek.test/deneme/json")
        self.assertEqual(adresler[1], "https://ornek.test/deneme/json?since=a1")
        self.assertEqual(durumlar[0], True)
        self.assertFalse(kanal.bagli)


class OrtamTesti(unittest.TestCase):

    def test_kapali_ise_kanal_yok(self):
        eski = ortak_kanal.os.environ.get("MEDISENSE_KANAL")
        ortak_kanal.os.environ["MEDISENSE_KANAL"] = "kapali"
        try:
            self.assertIsNone(OrtakUyariKanali.ortamdan())
        finally:
            if eski is None:
                del ortak_kanal.os.environ["MEDISENSE_KANAL"]
            else:
                ortak_kanal.os.environ["MEDISENSE_KANAL"] = eski

    def test_varsayilan_konu(self):
        eski = ortak_kanal.os.environ.pop("MEDISENSE_KANAL", None)
        try:
            self.assertEqual(OrtakUyariKanali.ortamdan().konu, ortak_kanal.VARSAYILAN_KONU)
        finally:
            if eski is not None:
                ortak_kanal.os.environ["MEDISENSE_KANAL"] = eski


if __name__ == "__main__":
    unittest.main()
