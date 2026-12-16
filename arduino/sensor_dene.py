"""Kartı Python'dan denemek için: ölçümleri yazar, alarmı açıp kapatır.

Çalıştırma (proje kökünde, seri monitör ve tarayıcı sekmesi kapalıyken):
    py arduino/sensor_dene.py            port otomatik bulunur
    py arduino/sensor_dene.py COM5       port elle verilir (macOS: /dev/cu.usbserial-...)

Ctrl+C ile çıkılır. Çıkarken alarm kapatılır.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medisense.sensor import ArduinoCikis, ArduinoSensor, SeriBaglanti, arduino_portu_bul  # noqa: E402

YATAK = "201/A"


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else arduino_portu_bul()
    if not port:
        print("Arduino bulunamadı. Portu elle verin: py arduino/sensor_dene.py COM5")
        return 1
    print("Port:", port)

    baglanti = SeriBaglanti(port)
    sensor = ArduinoSensor(YATAK, baglanti)
    cikis = ArduinoCikis(baglanti, YATAK)
    sensor.kart_hazir = lambda: (print("Kart hazır."), cikis.durumu_yeniden_gonder())
    sensor.baslat()

    baslangic = time.monotonic()
    try:
        while True:
            gecen = time.monotonic() - baslangic
            # 6. saniyede alarm açılır, 10. saniyede kapanır. Sonra yalnızca ölçüm yazılır.
            if 6 <= gecen < 10 and not cikis.alarm_acik:
                print(">> A1 gönderildi: kırmızı LED ve buzzer açılmalı")
                cikis.alarm_ac(YATAK)
            elif gecen >= 10 and cikis.alarm_acik:
                print(">> A0 gönderildi: kapanmalı")
                cikis.alarm_kapat(YATAK)

            olcum = sensor.oku()
            if olcum is None and not sensor.baglanti_var_mi():
                durum = "kart bekleniyor (port açılınca kart sıfırlanır)"
            elif not sensor.baglanti_var_mi():
                durum = "BAĞLANTI YOK"
            elif olcum is None:
                durum = "ölçüm bekleniyor"
            elif olcum.gecerli:
                durum = f"{olcum.mesafe_cm:6.1f} cm"
            else:
                durum = "geçersiz ölçüm (ARIZA adayı)"
            print(f"{gecen:5.1f} sn  {durum}")
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        cikis.alarm_kapat(YATAK)
        sensor.kapat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
