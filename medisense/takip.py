"""Yatak takibi, uyarılar ve müdahale süresi."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


@dataclass
class Uyari:
    """Bir yataktan kalkma olayı. mudahale boşsa uyarı hâlâ açıktır."""
    yatak_id: int
    baslangic: datetime
    mudahale: datetime | None = None
    hemsire_id: int | None = None
    uyari_id: int | None = None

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