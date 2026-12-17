"""Yatak takibi, uyarılar ve müdahale süresi."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

class Sonuc(Enum):
    """Müdahaleden sonra seçilen yataktan kalkma nedeni ("Ne oldu?" formu)."""
    TUVALET = "tuvalet"
    SU = "su"
    YURUYUS = "yuruyus"
    HUZURSUZ = "huzursuz"
    DUSME = "dusme"
    YANLIS = "yanlis"
    DIGER = "diger"

@dataclass
class Uyari:
    """Bir yataktan kalkma olayı. mudahale boşsa uyarı hâlâ açıktır."""
    yatak_id: int
    baslangic: datetime
    mudahale: datetime | None = None
    hemsire_id: int | None = None
    uyari_id: int | None = None
    sonuc: Sonuc | None = None
    yaralanma: str | None = None
    hekime_bildirildi: bool = False
    not_metni: str | None = None

    def acik_mi(self):
        """Henüz müdahale edilmediyse True."""
        return self.mudahale is None

    def mudahale_et(self, hemsire_id, zaman):
        """Uyarıyı kapatır. Zaten kapalıysa ilk kayıt korunur ve False döner."""
        if not self.acik_mi():
            return False
        self.mudahale = zaman
        self.hemsire_id = hemsire_id
        return True

    def sure_sn(self):
        """Başlangıçtan müdahaleye kadar geçen saniye. Uyarı açıksa None."""
        if self.acik_mi():
            return None
        return int((self.mudahale - self.baslangic).total_seconds())

    def degerlendirme(self, hizli_sn=15, kritik_sn=45):
        """Süreye göre "hizli", "gec" ya da "kritik" döndürür. Uyarı açıksa None."""
        sure = self.sure_sn()
        if sure is None:
            return None
        if sure <= hizli_sn:
            return "hizli"
        if sure <= kritik_sn:
            return "gec"
        return "kritik"

    def sonuc_kaydet(self, sonuc, yaralanma=None, hekime_bildirildi=False, not_metni=None):
        """Hastanın neden kalktığını yazar. Müdahale süresini değiştirmez."""
        if self.acik_mi():
            raise ValueError("Önce uyarıya müdahale edilmeli.")
        try:
            secilen = Sonuc(sonuc)
        except ValueError:
            raise ValueError(f"Geçersiz sonuç: {sonuc}") from None
        if yaralanma is not None and secilen != Sonuc.DUSME:
            raise ValueError("Yaralanma bilgisi yalnızca düşme sonucunda girilir.")
        if secilen == Sonuc.DIGER and not (not_metni or "").strip():
            raise ValueError("'Diğer' seçildiğinde kısa bir not yazılmalı.")
        self.sonuc = secilen
        self.yaralanma = yaralanma
        self.hekime_bildirildi = hekime_bildirildi
        self.not_metni = not_metni

class YatakDurumu(Enum):
    """Bir yatağın ekranda görünen durumu."""
    BOS = "bos"
    IZLENIYOR = "izleniyor"
    ALARM = "alarm"
    ARIZA = "ariza"
    BAGLANTI_YOK = "baglanti_yok"

@dataclass
class Yatak:
    """Takip edilen yatak. Aynı anda en fazla bir açık uyarısı olur."""
    yatak_id: int
    oda_no: str
    yatak_no: str
    hasta_id: int | None = None
    hemsire_id: int | None = None
    acik_uyari: Uyari | None = None
    arizali: bool = False
    baglanti_var: bool = True

    def etiket(self):
        """Ekranda görünen ad: "201 / A"."""
        return f"{self.oda_no} / {self.yatak_no}"

    def durum(self):
        """Yatağın şu anki durumu. Açık uyarı her şeyden önce gelir."""
        if self.acik_uyari is not None:
            return YatakDurumu.ALARM
        if self.hasta_id is None:
            return YatakDurumu.BOS
        if not self.baglanti_var:
            return YatakDurumu.BAGLANTI_YOK
        if self.arizali:
            return YatakDurumu.ARIZA
        return YatakDurumu.IZLENIYOR

    def alarm_baslat(self, zaman):
        """Yeni uyarı açar. Açık uyarı varsa onu, yatak boşsa None döndürür."""
        if self.acik_uyari is not None:
            return self.acik_uyari
        if self.hasta_id is None:
            return None
        self.acik_uyari = Uyari(yatak_id=self.yatak_id, baslangic=zaman)
        return self.acik_uyari

    def mudahale_et(self, hemsire_id, zaman):
        """Açık uyarıyı kapatır ve döndürür. Açık uyarı yoksa None."""
        if self.acik_uyari is None:
            return None
        uyari = self.acik_uyari
        uyari.mudahale_et(hemsire_id, zaman)
        self.acik_uyari = None
        return uyari

# 201/A masa deneyinde kullanılan değerler (arduino/README.md)
YAKIN_CM = 20    # bu mesafe ve altı: hasta yatakta
UZAK_CM = 25     # bu mesafe ve üstü: hasta yataktan kalkmış
YATAKTA_SN = 1   # alarm için önce bu kadar süre yatakta görülmeli
KALKTI_SN = 3    # bu kadar süre uzakta kalırsa alarm açılır
ARIZA_SN = 1     # bu kadar süre geçersiz ölçüm gelirse arıza sayılır
ARA_SN = 1       # ölçümlerin arası bundan uzunsa süre baştan sayılır


@dataclass
class Izleme:
    """Bir yatağın son ölçümlerinden tutulan bilgiler."""
    hazir: bool = False                 # hasta yatakta görüldü mü
    bolge: str | None = None            # "yakin", "ara", "uzak" ya da "gecersiz"
    bolge_basi: datetime | None = None  # bu bölgeye girilen zaman
    son_zaman: datetime | None = None   # son ölçümün zamanı

    def isle(self, bolge, zaman):
        """Ölçümü işler, hastanın kaç saniyedir aynı bölgede olduğunu döndürür."""
        ara_uzun = (self.son_zaman is not None
                    and (zaman - self.son_zaman).total_seconds() > ARA_SN)
        if bolge != self.bolge or ara_uzun:
            self.bolge = bolge
            self.bolge_basi = zaman
        self.son_zaman = zaman
        return (zaman - self.bolge_basi).total_seconds()


class TakipYoneticisi:
    """Ölçümlere bakar, hastanın yataktan kalktığına karar verir ve uyarı açar."""

    def __init__(self, yataklar):
        self._yataklar = {yatak.yatak_id: yatak for yatak in yataklar}
        self._izlemeler = {yatak.yatak_id: Izleme() for yatak in yataklar}

    def yatak(self, yatak_id):
        return self._yataklar[yatak_id]

    def hazir_mi(self, yatak_id):
        """Hasta yatakta görüldüyse True. Alarm ancak bundan sonra açılabilir."""
        return self._izlemeler[yatak_id].hazir

    @staticmethod
    def _bolge_bul(olcum):
        """Ölçümün hangi bölgeye girdiğini söyler."""
        if not olcum.gecerli:
            return "gecersiz"
        if olcum.mesafe_cm <= YAKIN_CM:
            return "yakin"
        if olcum.mesafe_cm >= UZAK_CM:
            return "uzak"
        return "ara"

    def olcum_geldi(self, yatak_id, olcum):
        """Yeni ölçümü işler. Bu ölçümle uyarı açıldıysa onu, yoksa None döndürür."""
        yatak = self._yataklar[yatak_id]
        izleme = self._izlemeler[yatak_id]
        bolge = self._bolge_bul(olcum)
        sure = izleme.isle(bolge, olcum.zaman)

        yatak.baglanti_var = True
        if bolge != "gecersiz":
            yatak.arizali = False
        elif sure >= ARIZA_SN:
            yatak.arizali = True

        if yatak.durum() == YatakDurumu.BOS:
            izleme.hazir = False
            return None
        if yatak.durum() == YatakDurumu.ALARM:
            return None  # kilitli: hasta dönse de alarm açık kalır

        if bolge == "yakin" and sure >= YATAKTA_SN:
            izleme.hazir = True
        elif bolge == "uzak" and sure >= KALKTI_SN and izleme.hazir:
            izleme.hazir = False
            return yatak.alarm_baslat(olcum.zaman)
        return None

    def baglanti_koptu(self, yatak_id):
        """Sensörden veri gelmiyorsa çağrılır. Yeni ölçüm gelince kendiliğinden düzelir."""
        self._yataklar[yatak_id].baglanti_var = False

    def mudahale_edildi(self, yatak_id, hemsire_id, zaman):
        """Yatağın açık uyarısını kapatır ve döndürür. Açık uyarı yoksa None."""
        return self._yataklar[yatak_id].mudahale_et(hemsire_id, zaman)

    def aktif_uyarilar(self):
        """Açık uyarılar, en eskisi üstte."""
        acik = [y.acik_uyari for y in self._yataklar.values() if y.acik_uyari is not None]
        return sorted(acik, key=lambda uyari: uyari.baslangic)
