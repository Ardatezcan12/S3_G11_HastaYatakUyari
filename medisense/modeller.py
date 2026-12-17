"""Model sınıfları: Kisi (soyut taban), Hasta ve Hemsire.

Bu dosyada veritabanı kodu yoktur. Veritabanı erişimi kayit.py içindeki
Veritabani sınıfındadır.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


# Şemadaki CHECK kısıtlarıyla aynı olmalı
RISK_SEVIYELERI = ("dusuk", "orta", "yuksek")
# Müdahale sonrası "Ne oldu?" kodları (PLAN.md 4c)
UYARI_SONUCLARI = ("tuvalet", "su", "yuruyus", "huzursuz", "dusme", "yanlis", "diger")
YARALANMA_DERECELERI = ("yok", "hafif", "ciddi")
# Hemşire rolleri (PLAN.md 10). Yönetici hemşire kayıtlarını ve eşikleri değiştirebilir.
ROLLER = ("hemsire", "yonetici")
# Müdahale süresi eşikleri (PLAN.md 4b): varsayılanlar ve Ayarlar ekranındaki sınırlar.
VARSAYILAN_HIZLI_SN = 15
VARSAYILAN_KRITIK_SN = 45
HIZLI_SN_ARALIGI = (5, 120)
KRITIK_SN_ARALIGI = (10, 300)


def _bos_metin(deger):
    """None, metin olmayan değer, boş ya da yalnızca boşluktan oluşan metin ise True."""
    return not isinstance(deger, str) or deger.strip() == ""


@dataclass
class Kisi(ABC):
    """Hasta ve Hemsire'nin ortak taban sınıfı. Doğrudan nesnesi oluşturulamaz.

    Ortak alanlar: ad_soyad ve id. Ortak kural: ad soyad boş olamaz.
    Her alt sınıf kendine özgü kurallarını _ek_kurallar() metodunda yazar;
    dogrula() önce ortak kuralı, sonra alt sınıfın kurallarını denetler.
    Nesne oluşturulurken ve Veritabani kayıt yazmadan önce dogrula() çağrılır,
    böylece kurala uymayan kayıt veritabanına ulaşmaz.
    """
    ad_soyad: str
    # kw_only: id yalnızca adıyla verilir (id=5). Böylece alt sınıflardaki
    # zorunlu alanlar ad_soyad'dan hemen sonra sırayla yazılabilir.
    id: int | None = field(default=None, kw_only=True)  # veritabanına eklenince dolar

    def __post_init__(self):
        self.dogrula()

    def dogrula(self):
        """Kurala uymayan alan varsa Türkçe mesajlı ValueError verir."""
        if _bos_metin(self.ad_soyad):
            raise ValueError("Ad soyad boş olamaz.")
        self._ek_kurallar()

    @abstractmethod
    def _ek_kurallar(self):
        """Alt sınıfa özgü kurallar. Her alt sınıf bu metodu yazmak zorundadır."""


@dataclass
class Hemsire(Kisi):
    """Nöbetçi hemşire. Parola hash'i güvenlik için nesnede tutulmaz.

    rol "yonetici" ise hemşire kayıtlarını ve müdahale süresi eşiklerini değiştirebilir.
    """
    kullanici_adi: str
    dahili: str | None = None
    vardiya: str | None = None
    # id gibi yalnızca adıyla verilir: Hemsire("Selin Y.", "selin", rol="yonetici")
    rol: str = field(default="hemsire", kw_only=True)

    def _ek_kurallar(self):
        if _bos_metin(self.kullanici_adi):
            raise ValueError("Kullanıcı adı boş olamaz.")
        if self.rol not in ROLLER:
            raise ValueError("Rol hemsire ya da yonetici olmalı.")

    def yonetici_mi(self):
        return self.rol == "yonetici"


@dataclass
class Hasta(Kisi):
    """Yatan hasta. taburcu_tarihi boşsa hasta hâlâ yatıyordur."""
    yatak_id: int | None = None
    risk_seviyesi: str = "orta"
    yatis_tarihi: str | None = None  # boş bırakılırsa eklenirken şimdiki zaman yazılır
    taburcu_tarihi: str | None = None

    def _ek_kurallar(self):
        if self.risk_seviyesi not in RISK_SEVIYELERI:
            raise ValueError("Risk seviyesi dusuk, orta ya da yuksek olmalı.")

    def yatiyor_mu(self):
        """Hasta taburcu edilmemişse True."""
        return self.taburcu_tarihi is None
