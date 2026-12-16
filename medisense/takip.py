"""Yatak takibi, uyarılar ve müdahale süresi."""
from dataclasses import dataclass
from datetime import datetime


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