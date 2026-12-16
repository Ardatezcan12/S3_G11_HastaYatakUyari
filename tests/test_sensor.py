"""Sensör katmanının testleri. Arduino gerekmez; sahte bir seri port kullanılır.

Çalıştırmak için proje kökünde:  py -m unittest tests.test_sensor -v
"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.sensor import (  # noqa: E402
    BAGLANTI_ZAMAN_ASIMI_SN, ArduinoCikis, ArduinoSensor, Olcum, SensorKaynagi,
    SeriBaglanti, SimuleSensor, satir_coz,
)


class SahtePort:
    """pyserial.Serial gibi davranır. Okunacak satırlar listeden gelir, yazılanlar saklanır."""

    def __init__(self, satirlar=()):
        self.satirlar = list(satirlar)
        self.yazilanlar = []
        self.kopuk = False
        self.kapandi = False

    def readline(self):
        if self.kopuk:
            raise OSError("USB çekildi")
        if self.satirlar:
            return (self.satirlar.pop(0) + "\n").encode("ascii")
        time.sleep(0.01)
        return b""

    def write(self, veri):
        if self.kopuk:
            raise OSError("USB çekildi")
        self.yazilanlar.append(veri.decode("ascii").strip())

    def flush(self):
        pass

    def close(self):
        self.kapandi = True


class SahteSaat:
    def __init__(self):
        self.simdi = 100.0

    def __call__(self):
        return self.simdi


def sahte_baglanti(port):
    baglanti = SeriBaglanti("TEST", seri_ac=lambda ad, hiz: port)
    baglanti.ac()
    return baglanti


class SatirCozmeTesti(unittest.TestCase):
    def test_gecerli_olcum(self):
        self.assertEqual(satir_coz("D,12.7"), ("olcum", 12.7))
        self.assertEqual(satir_coz("D,175.9\r\n"), ("olcum", 175.9))

    def test_gecersiz_olcum(self):
        self.assertEqual(satir_coz("D,-1"), ("olcum", None))

    def test_aralik_disi_gecersiz(self):
        self.assertEqual(satir_coz("D,1.5"), ("olcum", None))
        self.assertEqual(satir_coz("D,401"), ("olcum", None))
        self.assertEqual(satir_coz("D,nan"), ("olcum", None))

    def test_aralik_sinirlari_gecerli(self):
        self.assertEqual(satir_coz("D,2"), ("olcum", 2.0))
        self.assertEqual(satir_coz("D,400"), ("olcum", 400.0))

    def test_kalp_atisi(self):
        self.assertEqual(satir_coz("H"), ("kalp", None))

    def test_bozuk_satirlar(self):
        for satir in ("", "D,", "D,abc", "X", "1234 01", "HH", "A1"):
            with self.subTest(satir=satir):
                self.assertIsNone(satir_coz(satir))


class ArduinoSensorTesti(unittest.TestCase):
    def setUp(self):
        self.saat = SahteSaat()
        self.port = SahtePort()
        self.sensor = ArduinoSensor("201/A", sahte_baglanti(self.port), saat=self.saat)

    def test_sensor_kaynagi_alt_sinifi(self):
        self.assertIsInstance(self.sensor, SensorKaynagi)

    def test_baslangicta_olcum_ve_baglanti_yok(self):
        self.assertIsNone(self.sensor.oku())
        self.assertFalse(self.sensor.baglanti_var_mi())

    def test_olcum_okunuyor(self):
        self.sensor.satir_isle("D,45.2")
        olcum = self.sensor.oku()
        self.assertEqual(olcum.mesafe_cm, 45.2)
        self.assertTrue(olcum.gecerli)
        self.assertTrue(self.sensor.baglanti_var_mi())

    def test_gecersiz_olcum_hasta_yok_sayilmaz(self):
        self.sensor.satir_isle("D,-1")
        self.assertFalse(self.sensor.oku().gecerli)
        self.assertIsNone(self.sensor.oku().mesafe_cm)

    def test_kalp_atisi_baglantiyi_canli_tutar_olcumu_degistirmez(self):
        self.sensor.satir_isle("D,30")
        self.saat.simdi += 2.5
        self.sensor.satir_isle("H")
        self.saat.simdi += 2.5
        self.assertTrue(self.sensor.baglanti_var_mi())
        self.assertEqual(self.sensor.oku().mesafe_cm, 30)

    def test_zaman_asiminda_baglanti_yok(self):
        self.sensor.satir_isle("H")
        self.saat.simdi += BAGLANTI_ZAMAN_ASIMI_SN
        self.assertTrue(self.sensor.baglanti_var_mi())
        self.saat.simdi += 0.1
        self.assertFalse(self.sensor.baglanti_var_mi())

    def test_bozuk_satir_baglanti_saymaz(self):
        self.sensor.satir_isle("ÇÖP")
        self.assertFalse(self.sensor.baglanti_var_mi())

    def test_olcum_geldi_cagrilir(self):
        gelenler = []
        self.sensor.olcum_geldi = gelenler.append
        self.sensor.satir_isle("D,20")
        self.sensor.satir_isle("H")
        self.sensor.satir_isle("D,-1")
        self.assertEqual([o.mesafe_cm for o in gelenler], [20, None])
        self.assertIsInstance(gelenler[0], Olcum)

    def test_kart_hazir_ilk_satirda_bir_kez(self):
        sayac = []
        self.sensor.kart_hazir = lambda: sayac.append(1)
        self.sensor.satir_isle("H")
        self.sensor.satir_isle("D,20")
        self.assertEqual(len(sayac), 1)


class OkumaThreadTesti(unittest.TestCase):
    def bekle(self, kosul, sure=2.0):
        bitis = time.monotonic() + sure
        while time.monotonic() < bitis:
            if kosul():
                return True
            time.sleep(0.01)
        return False

    def test_thread_satirlari_okur(self):
        port = SahtePort(["H", "D,12.5", "D,13.0"])
        sensor = ArduinoSensor("201/A", SeriBaglanti("TEST", seri_ac=lambda a, h: port))
        sensor.baslat()
        try:
            self.assertTrue(self.bekle(lambda: sensor.oku() and sensor.oku().mesafe_cm == 13.0))
            self.assertTrue(sensor.baglanti_var_mi())
        finally:
            sensor.kapat()
        self.assertTrue(port.kapandi)

    def test_usb_cekilip_takilinca_yeniden_baglanir_ve_alarmi_yollar(self):
        portlar = [SahtePort(["H"]), SahtePort(["H", "D,50"])]
        acilan = []

        def ac(ad, hiz):
            acilan.append(portlar[len(acilan)])
            return acilan[-1]

        baglanti = SeriBaglanti("TEST", seri_ac=ac)
        sensor = ArduinoSensor("201/A", baglanti)
        cikis = ArduinoCikis(baglanti, "201/A")
        sensor.kart_hazir = cikis.durumu_yeniden_gonder
        sensor.baslat()
        try:
            self.assertTrue(self.bekle(lambda: len(acilan) == 1 and not portlar[0].satirlar))
            cikis.alarm_ac("201/A")
            self.assertEqual(portlar[0].yazilanlar, ["A1"])
            portlar[0].kopuk = True  # USB çekildi
            self.assertTrue(self.bekle(lambda: len(acilan) == 2, sure=4))
            # Yeni bağlantıda kart sıfırlandı; ilk satır gelince A1 tekrar gitmeli.
            self.assertTrue(self.bekle(lambda: portlar[1].yazilanlar == ["A1"]))
            self.assertTrue(self.bekle(lambda: sensor.oku() and sensor.oku().mesafe_cm == 50))
        finally:
            sensor.kapat()


class ArduinoCikisTesti(unittest.TestCase):
    def setUp(self):
        self.port = SahtePort()
        self.cikis = ArduinoCikis(sahte_baglanti(self.port), "201/A")

    def test_alarm_ac_kapat(self):
        self.assertTrue(self.cikis.alarm_ac("201/A"))
        self.assertTrue(self.cikis.alarm_kapat("201/A"))
        self.assertEqual(self.port.yazilanlar, ["A1", "A0"])

    def test_baska_yatak_yok_sayilir(self):
        self.assertFalse(self.cikis.alarm_ac("202/B"))
        self.assertEqual(self.port.yazilanlar, [])

    def test_yeniden_gonder_yalnizca_alarm_aciksa(self):
        self.cikis.durumu_yeniden_gonder()
        self.assertEqual(self.port.yazilanlar, [])
        self.cikis.alarm_ac("201/A")
        self.cikis.durumu_yeniden_gonder()
        self.assertEqual(self.port.yazilanlar, ["A1", "A1"])
        self.cikis.alarm_kapat("201/A")
        self.cikis.durumu_yeniden_gonder()
        self.assertEqual(self.port.yazilanlar, ["A1", "A1", "A0"])

    def test_kopuk_portta_hata_firlatmaz(self):
        self.port.kopuk = True
        self.assertFalse(self.cikis.alarm_ac("201/A"))
        self.assertTrue(self.cikis.alarm_acik)  # yeniden bağlanınca gönderilecek

    def test_port_kapaliyken_yazma_false(self):
        baglanti = SeriBaglanti("TEST", seri_ac=lambda a, h: SahtePort())
        self.assertFalse(ArduinoCikis(baglanti, "201/A").alarm_ac("201/A"))


class SimuleSensorTesti(unittest.TestCase):
    def setUp(self):
        self.sensor = SimuleSensor("202/B")

    def test_sensor_kaynagi_alt_sinifi(self):
        self.assertIsInstance(self.sensor, SensorKaynagi)

    def test_hasta_yatakta_yakin_olcum(self):
        self.assertEqual(self.sensor.oku().mesafe_cm, 12.0)

    def test_hasta_kalkinca_uzak_olcum_donunce_yakin(self):
        self.sensor.hasta_kalkti()
        self.assertEqual(self.sensor.oku().mesafe_cm, 80.0)
        self.sensor.hasta_dondu()
        self.assertEqual(self.sensor.oku().mesafe_cm, 12.0)

    def test_ariza_gecersiz_olcum(self):
        self.sensor.ariza_ver()
        self.assertFalse(self.sensor.oku().gecerli)
        self.assertTrue(self.sensor.baglanti_var_mi())

    def test_baglanti_kesik(self):
        self.sensor.baglantiyi_kes()
        self.assertIsNone(self.sensor.oku())
        self.assertFalse(self.sensor.baglanti_var_mi())


if __name__ == "__main__":
    unittest.main()
