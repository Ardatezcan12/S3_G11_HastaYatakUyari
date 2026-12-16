"""Ortak uyarı kanalı: bir bilgisayarda açılan ya da kapanan uyarıyı ekipteki herkese iletir.

Ekip farklı yerlerde olduğu için yerel ağ yerine internet üzerinden ücretsiz ntfy.sh
servisi kullanılır. Hesap gerekmez; aynı konu (kanal) adını kullanan herkes birbirinin
mesajını alır. Kanal adı depoda olduğu için yalnızca örnek veriler gönderilir:
mesajda hasta adı yoktur, yalnızca yatak anahtarı ("201A") ve hemşire adı bulunur.

Mesaj (düz metin olarak JSON):
    {"v": 1, "tur": "ac" | "kapat" | "kritik", "yatak": "201A", "kim": "Selin Y.", "gonderen": "<id>"}

Her uygulama açılışta rastgele bir gönderen kimliği alır ve kendi mesajlarını yok sayar.
Kanal kapatılmak istenirse MEDISENSE_KANAL=kapali ortam değişkeni verilir.
"""
import json
import os
import re
import ssl
import threading
import time
import urllib.request
import uuid

VARSAYILAN_SUNUCU = "https://ntfy.sh"
VARSAYILAN_KONU = "medisense-s3g11-771bf1ebaaac"
KAPALI = "kapali"

MESAJ_SURUMU = 1
# ac: uyarı açıldı, kapat: müdahale edildi,
# kritik: uyarı kritik süreyi aştı ve hâlâ müdahale yok (PLAN.md 4b, diğer hemşirelere çağrı).
TURLER = ("ac", "kapat", "kritik")

# Dinleme bağlantısı koparsa bu aralıkla yeniden denenir.
YENIDEN_DENEME_SN = 3.0
# ntfy 45 sn'de bir "keepalive" gönderir; bu süre içinde hiçbir şey gelmezse bağlantı ölü sayılır.
OKUMA_ZAMAN_ASIMI_SN = 90.0
GONDERME_ZAMAN_ASIMI_SN = 10.0

_YATAK_KALIBI = re.compile(r"^\d{1,4}[A-Z]$")


def _ssl_baglami():
    """HTTPS sertifikalarını certifi'den alır.

    python.org'un macOS kurulumu sistem sertifikalarını kullanmadığı için certifi olmadan
    HTTPS bağlantısı "CERTIFICATE_VERIFY_FAILED" hatası verir. Windows'ta da aynı şekilde çalışır.
    """
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def _https_ac(istek, timeout):
    return urllib.request.urlopen(istek, timeout=timeout, context=_ssl_baglami())


def olay_coz(metin, kendi_kimligim=None):
    """Kanaldan gelen mesaj metnini doğrular.

    Geçerliyse {"tur", "yatak", "kim"} sözlüğü, değilse ya da kendi mesajımızsa None döner.
    Kanal herkese açık olduğu için tanınmayan her mesaj sessizce atlanır.
    """
    try:
        veri = json.loads(metin)
    except (TypeError, ValueError):
        return None
    if not isinstance(veri, dict) or veri.get("v") != MESAJ_SURUMU:
        return None
    if kendi_kimligim is not None and veri.get("gonderen") == kendi_kimligim:
        return None
    tur, yatak, kim = veri.get("tur"), veri.get("yatak"), veri.get("kim") or ""
    if tur not in TURLER or not isinstance(yatak, str) or not _YATAK_KALIBI.match(yatak):
        return None
    if not isinstance(kim, str):
        return None
    return {"tur": tur, "yatak": yatak, "kim": kim[:60]}


class OrtakUyariKanali:
    """ntfy.sh konusuna uyarı olaylarını gönderir ve oradan gelenleri dinler.

    olay_geldi:    başka bir bilgisayardan geçerli olay gelince çağrılır, fonksiyon(dict)
    durum_degisti: dinleme bağlantısı kurulunca (True) ya da kopunca (False) çağrılır

    ac parametresi testlerde sahte bağlantı vermek içindir: fonksiyon(istek, timeout).
    Verilmezse urllib ile gerçek HTTPS bağlantısı açılır.
    """

    def __init__(self, konu=VARSAYILAN_KONU, sunucu=VARSAYILAN_SUNUCU, ac=None, kimlik=None):
        self.konu = konu
        self.sunucu = sunucu.rstrip("/")
        self.kimlik = kimlik or uuid.uuid4().hex
        self._ac = ac or _https_ac
        self.olay_geldi = None
        self.durum_degisti = None
        self.bagli = False
        self._calisiyor = False
        self._thread = None
        self._yanit = None
        self._son_mesaj_id = None

    @classmethod
    def ortamdan(cls):
        """MEDISENSE_KANAL ortam değişkenine göre kanalı kurar. "kapali" ise None döner."""
        konu = os.environ.get("MEDISENSE_KANAL", "").strip() or VARSAYILAN_KONU
        if konu.lower() == KAPALI:
            return None
        sunucu = os.environ.get("MEDISENSE_KANAL_SUNUCU", "").strip() or VARSAYILAN_SUNUCU
        return cls(konu=konu, sunucu=sunucu)

    # --- gönderme ---

    def mesaj_olustur(self, tur, yatak, kim=""):
        """Gönderilecek mesaj metnini hazırlar. Geçersiz tür ya da yatakta ValueError verir."""
        if tur not in TURLER:
            raise ValueError("Bilinmeyen uyarı türü.")
        if not isinstance(yatak, str) or not _YATAK_KALIBI.match(yatak):
            raise ValueError("Geçersiz yatak.")
        return json.dumps({"v": MESAJ_SURUMU, "tur": tur, "yatak": yatak,
                           "kim": (kim or "")[:60], "gonderen": self.kimlik}, ensure_ascii=False)

    def gonder(self, tur, yatak, kim="", bekle=False):
        """Olayı kanala gönderir. Arayüz donmasın diye varsayılan olarak ayrı thread'de çalışır.

        bekle=True verilirse gönderim bitene kadar bekler ve başarılıysa True döner.
        """
        metin = self.mesaj_olustur(tur, yatak, kim)
        if bekle:
            return self._gonder_simdi(metin)
        threading.Thread(target=self._gonder_simdi, args=(metin,), name="KanalGonder", daemon=True).start()
        return True

    def _gonder_simdi(self, metin):
        istek = urllib.request.Request(
            f"{self.sunucu}/{self.konu}", data=metin.encode("utf-8"), method="POST",
            headers={"Content-Type": "text/plain; charset=utf-8"})
        try:
            with self._ac(istek, GONDERME_ZAMAN_ASIMI_SN) as yanit:
                yanit.read()
            return True
        except Exception:  # internet yoksa uyarı yine de yerelde çalışır
            return False

    # --- dinleme ---

    def baslat(self):
        """Dinleme thread'ini başlatır. Bağlantı koparsa kendisi yeniden bağlanır."""
        self._calisiyor = True
        self._thread = threading.Thread(target=self._dongu, name="KanalDinle", daemon=True)
        self._thread.start()

    def durdur(self):
        self._calisiyor = False
        yanit, self._yanit = self._yanit, None
        if yanit is not None:
            try:
                yanit.close()
            except Exception:
                pass
        self._durum(False)

    def _durum(self, bagli):
        if self.bagli != bagli:
            self.bagli = bagli
            if self.durum_degisti:
                self.durum_degisti(bagli)

    def dinleme_adresi(self):
        """Akış adresi. Kopma sonrası son alınan mesajdan sonrakiler de istenir (kaçan olmasın)."""
        adres = f"{self.sunucu}/{self.konu}/json"
        if self._son_mesaj_id:
            adres += f"?since={self._son_mesaj_id}"
        return adres

    def satir_isle(self, satir):
        """Akıştan gelen tek bir JSON satırını işler. Okuma döngüsü çağırır; testler de çağırabilir."""
        try:
            kayit = json.loads(satir)
        except (TypeError, ValueError):
            return
        if not isinstance(kayit, dict) or kayit.get("event") != "message":
            return  # open, keepalive
        if kayit.get("id"):
            self._son_mesaj_id = kayit["id"]
        olay = olay_coz(kayit.get("message"), self.kimlik)
        if olay and self.olay_geldi:
            self.olay_geldi(olay)

    def _dongu(self):
        while self._calisiyor:
            try:
                istek = urllib.request.Request(self.dinleme_adresi(), method="GET")
                with self._ac(istek, OKUMA_ZAMAN_ASIMI_SN) as yanit:
                    self._yanit = yanit
                    self._durum(True)
                    for satir in yanit:
                        if not self._calisiyor:
                            break
                        self.satir_isle(satir.decode("utf-8", errors="replace"))
            except Exception:
                pass
            self._yanit = None
            self._durum(False)
            if self._calisiyor:
                time.sleep(YENIDEN_DENEME_SN)
