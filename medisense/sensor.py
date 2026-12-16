"""Sensör katmanı: HC-SR04 ölçümlerini okur, karta alarm komutu gönderir.

Bu dosyadaki sınıflar yalnızca ölçüm toplar ve donanıma komut iletir.
"Hasta yataktan kalktı mı?" kararını vermez; o karar takip katmanındadır (PLAN.md madde 2 ve 4).

Arduino ile protokol (PLAN.md madde 6, arduino/medisense/medisense.ino):
    Kart -> PC   D,<cm>   ölçüm, geçersizse D,-1   (yaklaşık 100 ms'de bir)
                 H        kalp atışı                (saniyede bir)
    PC -> Kart   A1       kırmızı LED ve buzzer açık
                 A0       kırmızı LED ve buzzer kapalı
"""
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

# HC-SR04'ün güvenilir ölçtüğü aralık. Dışındaki değerler geçersiz sayılır.
EN_KISA_CM = 2.0
EN_UZUN_CM = 400.0

# Bu kadar süre karttan hiç satır gelmezse bağlantı kopmuş sayılır.
BAGLANTI_ZAMAN_ASIMI_SN = 3.0

# Port kapanırsa (USB çekildi) bu aralıkla yeniden açılmaya çalışılır.
YENIDEN_DENEME_SN = 2.0

SERI_HIZ = 9600


@dataclass(frozen=True)
class Olcum:
    """Tek bir mesafe ölçümü. Geçersiz ölçümde mesafe_cm None olur."""
    mesafe_cm: float | None
    zaman: datetime

    @property
    def gecerli(self):
        return self.mesafe_cm is not None


def satir_coz(satir):
    """Karttan gelen bir satırı çözer.

    Dönüş:
        ("olcum", cm)    geçerli ölçüm
        ("olcum", None)  geçersiz ölçüm (D,-1 ya da aralık dışı)
        ("kalp", None)   kalp atışı (H)
        None             tanınmayan ya da bozuk satır
    """
    satir = satir.strip()
    if satir == "H":
        return ("kalp", None)
    if not satir.startswith("D,"):
        return None
    try:
        cm = float(satir[2:])
    except ValueError:
        return None
    if cm != cm or not EN_KISA_CM <= cm <= EN_UZUN_CM:  # cm != cm: NaN kontrolü
        return ("olcum", None)
    return ("olcum", cm)


class SensorKaynagi(ABC):
    """Bütün sensörlerin ortak arayüzü. Takip katmanı yalnızca bunu bilir.

    Gerçek kart da simülasyon da aynı iki soruya cevap verir:
    son ölçüm ne, bağlantı var mı?
    """

    def __init__(self, yatak_id):
        self.yatak_id = yatak_id

    @abstractmethod
    def oku(self):
        """Son ölçümü (Olcum) döndürür. Henüz ölçüm yoksa None."""

    @abstractmethod
    def baglanti_var_mi(self):
        """Sensörden güncel veri geliyorsa True."""

    def kapat(self):
        """Kaynakları bırakır. Alt sınıflar gerekirse ezer."""


class SeriBaglanti:
    """Tek bir seri port. Sensör okur, çıkış yazar; ikisi aynı portu paylaşır.

    seri_ac parametresi testlerde sahte port vermek içindir.
    Verilmezse pyserial kullanılır.
    """

    def __init__(self, port, hiz=SERI_HIZ, seri_ac=None):
        self.port = port
        self.hiz = hiz
        self._seri_ac = seri_ac
        self._seri = None
        self._yazma_kilidi = threading.Lock()

    def acik_mi(self):
        return self._seri is not None

    def ac(self):
        """Portu açar. Açılamazsa OSError ya da serial.SerialException fırlatır."""
        if self._seri_ac is None:
            import serial  # pyserial; yalnızca gerçek kartta gerekir
            self._seri = serial.Serial(self.port, self.hiz, timeout=0.2)
        else:
            self._seri = self._seri_ac(self.port, self.hiz)

    def kapat(self):
        seri, self._seri = self._seri, None
        if seri is not None:
            try:
                seri.close()
            except OSError:
                pass

    def satir_oku(self):
        """Bir satır okur. Zaman aşımında boş metin döner. Port koparsa hata fırlatır."""
        if self._seri is None:
            raise OSError("Port açık değil")
        return self._seri.readline().decode("ascii", errors="replace")

    def yaz(self, komut):
        """Karta bir komut satırı yollar. Başarılıysa True."""
        with self._yazma_kilidi:
            if self._seri is None:
                return False
            try:
                self._seri.write((komut + "\n").encode("ascii"))
                self._seri.flush()
                return True
            except Exception:  # port koptuysa okuma thread'i yeniden bağlanır
                return False


class ArduinoSensor(SensorKaynagi):
    """Gerçek HC-SR04. Karttan gelen satırları ayrı bir thread'de okur.

    olcum_geldi:   her ölçümde çağrılır, fonksiyon(Olcum)
    kart_hazir:    port açıldıktan sonra karttan ilk satır gelince çağrılır.
                   Kart her bağlantıda sıfırlanıp alarmı kapalı başlattığı için
                   açık alarm burada yeniden gönderilir (ArduinoCikis.durumu_yeniden_gonder).
    """

    def __init__(self, yatak_id, baglanti, saat=time.monotonic):
        super().__init__(yatak_id)
        self.baglanti = baglanti
        self._saat = saat
        self._son_olcum = None
        self._son_satir_zamani = None
        self._ilk_satir_bekleniyor = True
        self._calisiyor = False
        self._thread = None
        self.olcum_geldi = None
        self.kart_hazir = None

    # --- SensorKaynagi ---

    def oku(self):
        return self._son_olcum

    def baglanti_var_mi(self):
        if self._son_satir_zamani is None:
            return False
        return self._saat() - self._son_satir_zamani <= BAGLANTI_ZAMAN_ASIMI_SN

    def kapat(self):
        self._calisiyor = False
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        self.baglanti.kapat()

    # --- okuma ---

    def baslat(self):
        """Okuma thread'ini başlatır. Port açılamazsa thread yeniden dener."""
        self._calisiyor = True
        self._thread = threading.Thread(target=self._dongu, name="ArduinoSensor", daemon=True)
        self._thread.start()

    def satir_isle(self, satir):
        """Tek bir satırı işler. Okuma döngüsü bunu çağırır; testler de doğrudan çağırabilir."""
        cozum = satir_coz(satir)
        if cozum is None:
            return
        self._son_satir_zamani = self._saat()
        if self._ilk_satir_bekleniyor:
            self._ilk_satir_bekleniyor = False
            if self.kart_hazir:
                self.kart_hazir()
        tur, cm = cozum
        if tur == "olcum":
            self._son_olcum = Olcum(cm, datetime.now())
            if self.olcum_geldi:
                self.olcum_geldi(self._son_olcum)

    def _dongu(self):
        while self._calisiyor:
            if not self.baglanti.acik_mi():
                try:
                    self.baglanti.ac()
                    self._ilk_satir_bekleniyor = True
                except Exception:
                    time.sleep(YENIDEN_DENEME_SN)
                    continue
            try:
                satir = self.baglanti.satir_oku()
            except Exception:  # USB çekildi: portu kapat, döngü yeniden açmayı dener
                self.baglanti.kapat()
                continue
            if satir:
                self.satir_isle(satir)


class ArduinoCikis:
    """Karttaki kırmızı LED ve buzzer. Kart tek bir yatağa takılıdır.

    Başka yataklar için gelen çağrılar yok sayılır; onlar simülasyondadır.
    """

    def __init__(self, baglanti, yatak_id):
        self.baglanti = baglanti
        self.yatak_id = yatak_id
        self.alarm_acik = False

    def alarm_ac(self, yatak_id):
        if yatak_id != self.yatak_id:
            return False
        self.alarm_acik = True
        return self.baglanti.yaz("A1")

    def alarm_kapat(self, yatak_id):
        if yatak_id != self.yatak_id:
            return False
        self.alarm_acik = False
        return self.baglanti.yaz("A0")

    def durumu_yeniden_gonder(self):
        """Kart yeniden başladıysa açık alarmı tekrar yollar."""
        if self.alarm_acik:
            self.baglanti.yaz("A1")


class SimuleSensor(SensorKaynagi):
    """Kartı olmayan yataklar için elle yönetilen sensör (PLAN.md madde 8).

    Sunumda rastgele alarm istenmediği için durum yalnızca metotlarla değişir.
    """

    def __init__(self, yatak_id, yataktayken_cm=12.0, bosken_cm=80.0):
        super().__init__(yatak_id)
        self.yataktayken_cm = yataktayken_cm
        self.bosken_cm = bosken_cm
        self.hasta_yatakta = True
        self.arizali = False
        self.bagli = True

    def hasta_kalkti(self):
        self.hasta_yatakta = False

    def hasta_dondu(self):
        self.hasta_yatakta = True

    def ariza_ver(self, arizali=True):
        """Geçersiz ölçüm üretmeye başlar (ARIZA durumunu denemek için)."""
        self.arizali = arizali

    def baglantiyi_kes(self, kesik=True):
        """BAĞLANTI YOK durumunu denemek için."""
        self.bagli = not kesik

    def oku(self):
        if not self.bagli:
            return None
        if self.arizali:
            return Olcum(None, datetime.now())
        cm = self.yataktayken_cm if self.hasta_yatakta else self.bosken_cm
        return Olcum(cm, datetime.now())

    def baglanti_var_mi(self):
        return self.bagli


def arduino_portu_bul():
    """Takılı Arduino UNO'nun portunu bulmaya çalışır. Bulamazsa None.

    Orijinal UNO "Arduino", klonlar genelde CH340 (usbserial / wchusbserial) olarak görünür.
    """
    from serial.tools import list_ports
    for port in list_ports.comports():
        metin = " ".join(str(x) for x in (port.device, port.description, port.manufacturer) if x).lower()
        if any(iz in metin for iz in ("arduino", "ch340", "usbserial", "usbmodem", "wchusb")):
            return port.device
    return None
