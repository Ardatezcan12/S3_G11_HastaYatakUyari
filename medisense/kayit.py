"""Hasta ve hemşire kayıtları, SQLite veritabanı erişimi.

Projedeki bütün SQL sorguları bu dosyadadır. Sorgular parametrelidir (?).
Tablo tanımları sql/sema.sql dosyasındadır.
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# Şema dosyasının yeri: proje_koku/sql/sema.sql
SEMA_DOSYASI = Path(__file__).resolve().parent.parent / "sql" / "sema.sql"

# Parola hash ayarları. Tekrar sayısı arttıkça kaba kuvvetle denemek zorlaşır.
HASH_ALGORITMASI = "sha256"
HASH_TEKRAR = 200_000


def sifre_hashle(sifre):
    """Parolayı rastgele bir tuzla hash'ler. Sonuç: "tuz$hash" (ikisi de hex)."""
    tuz = secrets.token_bytes(16)
    ozet = hashlib.pbkdf2_hmac(HASH_ALGORITMASI, sifre.encode("utf-8"), tuz, HASH_TEKRAR)
    return tuz.hex() + "$" + ozet.hex()


def sifre_dogru_mu(sifre, kayitli_hash):
    """Girilen parolanın, kayıtlı "tuz$hash" değeriyle eşleşip eşleşmediğine bakar."""
    try:
        tuz_hex, ozet_hex = kayitli_hash.split("$")
        tuz = bytes.fromhex(tuz_hex)
    except ValueError:
        return False  # bozuk kayıt: giriş verilmez
    ozet = hashlib.pbkdf2_hmac(HASH_ALGORITMASI, sifre.encode("utf-8"), tuz, HASH_TEKRAR)
    # compare_digest, karşılaştırma süresinden bilgi sızmasını önler.
    return hmac.compare_digest(ozet.hex(), ozet_hex)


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


def simdi():
    """Şimdiki zamanı ISO 8601 metin olarak verir: '2026-12-18T10:24:11'."""
    return datetime.now().isoformat(timespec="seconds")


def varsayilan_db_yolu():
    """Veritabanı dosyasının yolunu tek yerden belirler.

    Proje OneDrive içinde olduğu için veritabanı orada tutulmaz.
    MEDISENSE_DB ortam değişkeni verilmişse o yol kullanılır.
    Verilmemişse %LOCALAPPDATA%\\MediSense\\hastane.db kullanılır.
    """
    ozel_yol = os.environ.get("MEDISENSE_DB")
    if ozel_yol:
        yol = Path(ozel_yol)
    else:
        # LOCALAPPDATA yoksa (Windows dışı) kullanıcı klasörü kullanılır.
        temel = os.environ.get("LOCALAPPDATA") or Path.home()
        yol = Path(temel) / "MediSense" / "hastane.db"
    yol.parent.mkdir(parents=True, exist_ok=True)
    return yol


class Veritabani:
    """SQLite veritabanına tek noktadan erişim sağlar.

    Nesne yalnızca dosya yolunu tutar. Her metot kendi bağlantısını açar
    ve işi bitince kapatır. Bu yüzden seri port okuyan thread de aynı
    nesneyi ya da kendi Veritabani nesnesini güvenle kullanabilir.
    """

    def __init__(self, yol=None):
        # Yol verilmezse varsayılan yer kullanılır.
        self.yol = Path(yol) if yol else varsayilan_db_yolu()
        self._tablolari_olustur()

    @contextmanager
    def _baglan(self):
        """Yeni bir bağlantı açar. İş bitince kaydeder ve kapatır.

        Hata olursa yapılan değişiklikler geri alınır.
        """
        baglanti = sqlite3.connect(self.yol, timeout=5)
        try:
            # Foreign key kontrolü SQLite'ta varsayılan olarak kapalıdır,
            # her bağlantıda yeniden açılması gerekir.
            baglanti.execute("PRAGMA foreign_keys = ON")
            # Sonuçlara sütun adıyla erişebilmek için (satir["ad_soyad"]).
            baglanti.row_factory = sqlite3.Row
            yield baglanti
            baglanti.commit()
        except Exception:
            baglanti.rollback()
            raise
        finally:
            baglanti.close()

    def _tablolari_olustur(self):
        """sql/sema.sql dosyasını çalıştırır. Var olan tablolara dokunmaz.

        Rol sütunu eklenmeden önce oluşturulmuş veritabanlarına sütunu ekler
        (veriler korunur) ve sistemde en az bir yönetici olmasını sağlar.
        """
        sema = SEMA_DOSYASI.read_text(encoding="utf-8")
        with self._baglan() as baglanti:
            baglanti.executescript(sema)
            sutunlar = {satir["name"] for satir in baglanti.execute("PRAGMA table_info(hemsire)")}
            if "rol" not in sutunlar:
                baglanti.execute(
                    "ALTER TABLE hemsire ADD COLUMN rol TEXT NOT NULL DEFAULT 'hemsire' "
                    "CHECK (rol IN ('hemsire', 'yonetici'))"
                )
            self._yonetici_yoksa_ata(baglanti)

    @staticmethod
    def _yonetici_yoksa_ata(baglanti):
        """Hiç yönetici yoksa ilk eklenen hemşireyi yönetici yapar (sistem kilitli kalmasın)."""
        yonetici_var = baglanti.execute(
            "SELECT 1 FROM hemsire WHERE rol = 'yonetici' LIMIT 1").fetchone()
        if not yonetici_var:
            baglanti.execute(
                "UPDATE hemsire SET rol = 'yonetici' WHERE id = (SELECT MIN(id) FROM hemsire)")

    @staticmethod
    def _yonetici_sayisi(baglanti):
        return baglanti.execute("SELECT COUNT(*) FROM hemsire WHERE rol = 'yonetici'").fetchone()[0]

    # ------------------------------------------------------------------
    # Hemşireler
    # ------------------------------------------------------------------

    @staticmethod
    def _satirdan_hemsire(satir):
        """Veritabanı satırını Hemsire nesnesine çevirir."""
        if satir is None:
            return None
        return Hemsire(
            ad_soyad=satir["ad_soyad"],
            kullanici_adi=satir["kullanici_adi"],
            dahili=satir["dahili"],
            vardiya=satir["vardiya"],
            rol=satir["rol"],
            id=satir["id"],
        )

    def hemsire_ekle(self, hemsire, sifre):
        """Yeni hemşire ekler, oluşan id'yi nesneye yazar ve döndürür.

        Sistemde henüz yönetici yoksa eklenen hemşire yönetici olur.
        """
        hemsire.dogrula()
        try:
            with self._baglan() as baglanti:
                if self._yonetici_sayisi(baglanti) == 0:
                    hemsire.rol = "yonetici"
                imlec = baglanti.execute(
                    "INSERT INTO hemsire (ad_soyad, kullanici_adi, sifre_hash, dahili, vardiya, rol) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (hemsire.ad_soyad, hemsire.kullanici_adi, sifre_hashle(sifre),
                     hemsire.dahili, hemsire.vardiya, hemsire.rol),
                )
        except sqlite3.IntegrityError as hata:
            if "UNIQUE" in str(hata):
                raise ValueError("Bu kullanıcı adı zaten kayıtlı.") from hata
            raise
        hemsire.id = imlec.lastrowid
        return hemsire.id

    def hemsire_getir(self, hemsire_id):
        """id'si verilen hemşireyi döndürür, yoksa None."""
        with self._baglan() as baglanti:
            satir = baglanti.execute(
                "SELECT * FROM hemsire WHERE id = ?", (hemsire_id,)
            ).fetchone()
        return self._satirdan_hemsire(satir)

    def hemsireleri_listele(self):
        """Tüm hemşireleri ada göre sıralı döndürür."""
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(
                "SELECT * FROM hemsire ORDER BY ad_soyad"
            ).fetchall()
        return [self._satirdan_hemsire(satir) for satir in satirlar]

    def hemsire_guncelle(self, hemsire):
        """Hemşirenin bilgilerini ve rolünü günceller (parola hariç). Kayıt bulunursa True döner.

        Son yöneticinin rolü hemşireye düşürülemez.
        """
        hemsire.dogrula()
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute(
                    "UPDATE hemsire SET ad_soyad = ?, kullanici_adi = ?, dahili = ?, vardiya = ?, "
                    "rol = ? WHERE id = ?",
                    (hemsire.ad_soyad, hemsire.kullanici_adi, hemsire.dahili,
                     hemsire.vardiya, hemsire.rol, hemsire.id),
                )
                # Son yönetici hemşireye düşürülürse işlem geri alınır.
                if imlec.rowcount and self._yonetici_sayisi(baglanti) == 0:
                    raise ValueError("Sistemde en az bir yönetici kalmalı.")
        except sqlite3.IntegrityError as hata:
            if "UNIQUE" in str(hata):
                raise ValueError("Bu kullanıcı adı zaten kayıtlı.") from hata
            raise
        return imlec.rowcount == 1

    def sifre_degistir(self, hemsire_id, yeni_sifre):
        """Hemşirenin parolasını değiştirir. Kayıt bulunursa True döner."""
        with self._baglan() as baglanti:
            imlec = baglanti.execute(
                "UPDATE hemsire SET sifre_hash = ? WHERE id = ?",
                (sifre_hashle(yeni_sifre), hemsire_id),
            )
        return imlec.rowcount == 1

    def hemsire_sil(self, hemsire_id):
        """Hemşireyi siler. Kayıt bulunursa True döner.

        Bir yatağa atanmış ya da bir uyarıya müdahale etmiş hemşire silinemez.
        Son yönetici silinemez.
        """
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute("DELETE FROM hemsire WHERE id = ?", (hemsire_id,))
                # Başka hemşire kaldıysa aralarında en az bir yönetici olmalı.
                kalan = baglanti.execute("SELECT COUNT(*) FROM hemsire").fetchone()[0]
                if imlec.rowcount and kalan and self._yonetici_sayisi(baglanti) == 0:
                    raise ValueError("Son yönetici silinemez. Önce başka bir hemşireyi yönetici yapın.")
        except sqlite3.IntegrityError as hata:
            raise ValueError(
                "Bu hemşire bir yatağa atanmış ya da uyarı kayıtlarında geçiyor, silinemez."
            ) from hata
        return imlec.rowcount == 1

    def giris_dogrula(self, kullanici_adi, sifre):
        """Kullanıcı adı ve parola doğruysa Hemsire nesnesini, değilse None döndürür.

        Kullanıcı adının mı parolanın mı yanlış olduğu söylenmez; arayüz
        her iki durumda da "Kullanıcı adı veya parola hatalı" göstermelidir.
        """
        if not kullanici_adi or not sifre:
            return None
        with self._baglan() as baglanti:
            satir = baglanti.execute(
                "SELECT * FROM hemsire WHERE kullanici_adi = ?", (kullanici_adi,)
            ).fetchone()
        if satir is None or not sifre_dogru_mu(sifre, satir["sifre_hash"]):
            return None
        return self._satirdan_hemsire(satir)

    # ------------------------------------------------------------------
    # Yataklar
    # Yatak nesne sınıfı takip.py'de (Oğuz) olduğu için burada sqlite3.Row döner.
    # Satırın alanlarına satir["oda_no"] gibi erişilir.
    # ------------------------------------------------------------------

    @staticmethod
    def _yatak_hatasi(hata):
        """Yatak işlemlerindeki veritabanı hatasını anlaşılır bir mesaja çevirir."""
        mesaj = str(hata)
        if "UNIQUE" in mesaj:
            return ValueError("Bu oda ve yatak numarası zaten kayıtlı.")
        if "FOREIGN KEY" in mesaj:
            return ValueError("Seçilen hemşire bulunamadı.")
        return hata

    def yatak_ekle(self, oda_no, yatak_no, sensor_id=None, hemsire_id=None):
        """Yeni yatak ekler ve id'sini döndürür."""
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute(
                    "INSERT INTO yatak (oda_no, yatak_no, sensor_id, hemsire_id) "
                    "VALUES (?, ?, ?, ?)",
                    (oda_no, yatak_no, sensor_id, hemsire_id),
                )
        except sqlite3.IntegrityError as hata:
            raise self._yatak_hatasi(hata) from hata
        return imlec.lastrowid

    def yatak_getir(self, yatak_id):
        """id'si verilen yatağı döndürür, yoksa None."""
        with self._baglan() as baglanti:
            return baglanti.execute(
                "SELECT * FROM yatak WHERE id = ?", (yatak_id,)
            ).fetchone()

    def yatak_bul(self, oda_no, yatak_no):
        """Oda ve yatak numarasıyla yatağı bulur (arayüzdeki "201 / A"). Yoksa None."""
        with self._baglan() as baglanti:
            return baglanti.execute(
                "SELECT * FROM yatak WHERE oda_no = ? AND yatak_no = ?", (oda_no, yatak_no)
            ).fetchone()

    def yataklari_listele(self):
        """Tüm yatakları oda ve yatak sırasıyla döndürür.

        Her satırda yatağın sorumlu hemşiresinin adı (hemsire_ad) ile
        yatan hastanın id'si, adı ve risk seviyesi (hasta_id, hasta_ad,
        risk_seviyesi) de bulunur. Boş yatakta bu alanlar None'dır.
        """
        with self._baglan() as baglanti:
            return baglanti.execute(
                "SELECT y.*, hm.ad_soyad AS hemsire_ad, "
                "       h.id AS hasta_id, h.ad_soyad AS hasta_ad, h.risk_seviyesi "
                "FROM yatak y "
                "LEFT JOIN hemsire hm ON hm.id = y.hemsire_id "
                "LEFT JOIN hasta h ON h.yatak_id = y.id AND h.taburcu_tarihi IS NULL "
                "ORDER BY y.oda_no, y.yatak_no"
            ).fetchall()

    def yatak_guncelle(self, yatak_id, oda_no, yatak_no, sensor_id=None, hemsire_id=None):
        """Yatağın bilgilerini günceller. Kayıt bulunursa True döner."""
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute(
                    "UPDATE yatak SET oda_no = ?, yatak_no = ?, sensor_id = ?, hemsire_id = ? "
                    "WHERE id = ?",
                    (oda_no, yatak_no, sensor_id, hemsire_id, yatak_id),
                )
        except sqlite3.IntegrityError as hata:
            raise self._yatak_hatasi(hata) from hata
        return imlec.rowcount == 1

    def yatak_sil(self, yatak_id):
        """Yatağı siler. Kayıt bulunursa True döner.

        Hasta ya da uyarı kaydında geçen yatak silinemez.
        """
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute("DELETE FROM yatak WHERE id = ?", (yatak_id,))
        except sqlite3.IntegrityError as hata:
            raise ValueError(
                "Bu yatak hasta ya da uyarı kayıtlarında geçiyor, silinemez."
            ) from hata
        return imlec.rowcount == 1

    # ------------------------------------------------------------------
    # Hastalar
    # ------------------------------------------------------------------

    @staticmethod
    def _satirdan_hasta(satir):
        """Veritabanı satırını Hasta nesnesine çevirir."""
        if satir is None:
            return None
        return Hasta(
            ad_soyad=satir["ad_soyad"],
            yatak_id=satir["yatak_id"],
            risk_seviyesi=satir["risk_seviyesi"],
            yatis_tarihi=satir["yatis_tarihi"],
            taburcu_tarihi=satir["taburcu_tarihi"],
            id=satir["id"],
        )

    @staticmethod
    def _hasta_hatasi(hata):
        """Hasta işlemlerindeki veritabanı hatasını anlaşılır bir mesaja çevirir."""
        mesaj = str(hata)
        if "UNIQUE" in mesaj:
            return ValueError("Bu yatakta zaten yatan bir hasta var.")
        if "FOREIGN KEY" in mesaj:
            return ValueError("Seçilen yatak bulunamadı.")
        if "CHECK" in mesaj:
            return ValueError("Risk seviyesi dusuk, orta ya da yuksek olmalı.")
        return hata

    def hasta_ekle(self, hasta):
        """Yeni hasta ekler, oluşan id'yi nesneye yazar ve döndürür."""
        hasta.dogrula()
        if hasta.yatis_tarihi is None:
            hasta.yatis_tarihi = simdi()
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute(
                    "INSERT INTO hasta (ad_soyad, yatak_id, risk_seviyesi, yatis_tarihi, "
                    "taburcu_tarihi) VALUES (?, ?, ?, ?, ?)",
                    (hasta.ad_soyad, hasta.yatak_id, hasta.risk_seviyesi,
                     hasta.yatis_tarihi, hasta.taburcu_tarihi),
                )
        except sqlite3.IntegrityError as hata:
            raise self._hasta_hatasi(hata) from hata
        hasta.id = imlec.lastrowid
        return hasta.id

    def hasta_getir(self, hasta_id):
        """id'si verilen hastayı döndürür, yoksa None."""
        with self._baglan() as baglanti:
            satir = baglanti.execute(
                "SELECT * FROM hasta WHERE id = ?", (hasta_id,)
            ).fetchone()
        return self._satirdan_hasta(satir)

    def hastalari_listele(self, sadece_yatanlar=True):
        """Hastaları ada göre sıralı döndürür. sadece_yatanlar=False ise taburcu olanlar da gelir."""
        sorgu = "SELECT * FROM hasta"
        if sadece_yatanlar:
            sorgu += " WHERE taburcu_tarihi IS NULL"
        sorgu += " ORDER BY ad_soyad"
        with self._baglan() as baglanti:
            satirlar = baglanti.execute(sorgu).fetchall()
        return [self._satirdan_hasta(satir) for satir in satirlar]

    def yataktaki_hasta(self, yatak_id):
        """Yatakta şu an yatan hastayı döndürür. Yatak boşsa None."""
        with self._baglan() as baglanti:
            satir = baglanti.execute(
                "SELECT * FROM hasta WHERE yatak_id = ? AND taburcu_tarihi IS NULL",
                (yatak_id,),
            ).fetchone()
        return self._satirdan_hasta(satir)

    def hasta_guncelle(self, hasta):
        """Hastanın bilgilerini günceller. Kayıt bulunursa True döner.

        Bekleyen uyarısı olan hastanın yatağı değiştirilemez ve taburcu edilemez (PLAN.md 9):
        uyarı eski yatakta açık kalır ve müdahale kaydı yanlış yatağa yazılırdı.
        """
        hasta.dogrula()
        try:
            with self._baglan() as baglanti:
                eski = baglanti.execute(
                    "SELECT yatak_id, taburcu_tarihi FROM hasta WHERE id = ?", (hasta.id,)
                ).fetchone()
                bekleyen = baglanti.execute(
                    "SELECT COUNT(*) FROM uyari WHERE hasta_id = ? AND durum = 'bekliyor'",
                    (hasta.id,),
                ).fetchone()[0]
                if eski is not None and bekleyen and (
                        eski["yatak_id"] != hasta.yatak_id
                        or (eski["taburcu_tarihi"] is None and hasta.taburcu_tarihi is not None)):
                    raise ValueError(
                        "Bu hastanın bekleyen uyarısı var, önce müdahale edilmeli. "
                        "Yatağı o zamana kadar değiştirilemez.")
                imlec = baglanti.execute(
                    "UPDATE hasta SET ad_soyad = ?, yatak_id = ?, risk_seviyesi = ?, "
                    "yatis_tarihi = ?, taburcu_tarihi = ? WHERE id = ?",
                    (hasta.ad_soyad, hasta.yatak_id, hasta.risk_seviyesi,
                     hasta.yatis_tarihi, hasta.taburcu_tarihi, hasta.id),
                )
        except sqlite3.IntegrityError as hata:
            raise self._hasta_hatasi(hata) from hata
        return imlec.rowcount == 1

    def taburcu_et(self, hasta_id, tarih=None):
        """Hastayı taburcu eder, yatağı boşalır. Hasta yatıyorsa ve işlem yapıldıysa True döner.

        Bekleyen uyarısı olan hasta taburcu edilemez; önce müdahale kaydı girilmelidir.
        Yatak bilgisi silinmez, geçmiş kayıtlarda hangi yatakta yattığı görünür.
        """
        with self._baglan() as baglanti:
            bekleyen = baglanti.execute(
                "SELECT COUNT(*) FROM uyari WHERE hasta_id = ? AND durum = 'bekliyor'",
                (hasta_id,),
            ).fetchone()[0]
            if bekleyen:
                raise ValueError("Bu hastanın bekleyen uyarısı var, önce müdahale edilmeli.")
            imlec = baglanti.execute(
                "UPDATE hasta SET taburcu_tarihi = ? WHERE id = ? AND taburcu_tarihi IS NULL",
                (tarih or simdi(), hasta_id),
            )
        return imlec.rowcount == 1

    def hasta_sil(self, hasta_id):
        """Hastayı siler. Kayıt bulunursa True döner.

        Uyarı kaydı olan hasta silinemez (geçmiş kaybolmasın diye), taburcu edilebilir.
        """
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute("DELETE FROM hasta WHERE id = ?", (hasta_id,))
        except sqlite3.IntegrityError as hata:
            raise ValueError(
                "Bu hastanın uyarı kayıtları var, silinemez. Bunun yerine taburcu edebilirsiniz."
            ) from hata
        return imlec.rowcount == 1

    # ------------------------------------------------------------------
    # Uyarılar
    # Uyari nesne sınıfı takip.py'de (Oğuz) olduğu için burada sqlite3.Row döner.
    # ------------------------------------------------------------------

    # Uyarı listelerinde ortak kullanılan sorgu: uyarı + oda/yatak + hasta + hemşire adı.
    # sure_sn: uyarının oluşmasından müdahaleye kadar geçen saniye (bekleyende None).
    _UYARI_SORGUSU = (
        "SELECT u.*, y.oda_no, y.yatak_no, h.ad_soyad AS hasta_ad, h.risk_seviyesi, "
        "       hm.ad_soyad AS hemsire_ad, "
        "       strftime('%s', u.mudahale_zamani) - strftime('%s', u.olusma_zamani) AS sure_sn "
        "FROM uyari u "
        "JOIN yatak y ON y.id = u.yatak_id "
        "JOIN hasta h ON h.id = u.hasta_id "
        "LEFT JOIN hemsire hm ON hm.id = u.hemsire_id "
    )

    def _bekleyen_uyari_id(self, baglanti, yatak_id):
        """Yatağın bekleyen uyarısının id'sini döndürür, yoksa None."""
        satir = baglanti.execute(
            "SELECT id FROM uyari WHERE yatak_id = ? AND durum = 'bekliyor'", (yatak_id,)
        ).fetchone()
        return satir["id"] if satir else None

    def uyari_olustur(self, yatak_id, zaman=None):
        """Yatak için yeni uyarı açar ve id'sini döndürür.

        - Yatakta zaten bekleyen bir uyarı varsa yenisi açılmaz, onun id'si döner
          (tek olay, tek kayıt).
        - Yatak boşsa (yatan hasta yoksa) ya da böyle bir yatak yoksa kayıt
          açılmaz, hata da fırlatılmaz: None döner.
        Seri port thread'inden çağrılmaya uygundur.
        """
        try:
            with self._baglan() as baglanti:
                mevcut = self._bekleyen_uyari_id(baglanti, yatak_id)
                if mevcut is not None:
                    return mevcut
                hasta = baglanti.execute(
                    "SELECT id FROM hasta WHERE yatak_id = ? AND taburcu_tarihi IS NULL",
                    (yatak_id,),
                ).fetchone()
                if hasta is None:
                    return None  # boş yatak: uyarı yok
                imlec = baglanti.execute(
                    "INSERT INTO uyari (hasta_id, yatak_id, olusma_zamani) VALUES (?, ?, ?)",
                    (hasta["id"], yatak_id, zaman or simdi()),
                )
                return imlec.lastrowid
        except sqlite3.IntegrityError as hata:
            # Başka bir thread aynı anda aynı yatak için uyarı açtıysa
            # UNIQUE index ikinci kaydı engeller; açılmış olan kaydın id'si döner.
            if "UNIQUE" not in str(hata):
                raise
            with self._baglan() as baglanti:
                return self._bekleyen_uyari_id(baglanti, yatak_id)

    def uyari_getir(self, uyari_id):
        """id'si verilen uyarıyı (oda, yatak, hasta ve hemşire adıyla) döndürür, yoksa None."""
        with self._baglan() as baglanti:
            return baglanti.execute(
                self._UYARI_SORGUSU + "WHERE u.id = ?", (uyari_id,)
            ).fetchone()

    def bekleyen_uyarilar(self):
        """Müdahale bekleyen uyarıları en eski üstte olacak şekilde döndürür.

        Uygulama yeniden açıldığında açık uyarıları geri yüklemek için de kullanılır.
        """
        with self._baglan() as baglanti:
            return baglanti.execute(
                self._UYARI_SORGUSU + "WHERE u.durum = 'bekliyor' "
                "ORDER BY u.olusma_zamani, u.id"
            ).fetchall()

    def mudahale_edildi(self, uyari_id, hemsire_id, zaman=None):
        """Uyarıyı "müdahale edildi" yapar, hemşireyi ve zamanı yazar.

        Uyarı bekliyorsa ve güncellendiyse True döner. Zaten kapatılmış
        uyarı tekrar kapatılmaz (ilk müdahale zamanı korunur).
        """
        try:
            with self._baglan() as baglanti:
                imlec = baglanti.execute(
                    "UPDATE uyari SET durum = 'mudahale_edildi', hemsire_id = ?, "
                    "mudahale_zamani = ? WHERE id = ? AND durum = 'bekliyor'",
                    (hemsire_id, zaman or simdi(), uyari_id),
                )
        except sqlite3.IntegrityError as hata:
            raise ValueError("Seçilen hemşire bulunamadı.") from hata
        return imlec.rowcount == 1

    def sonuc_kaydet(self, uyari_id, sonuc, yaralanma=None, hekime_bildirildi=False,
                     not_metni=None):
        """Müdahale sonrası "Ne oldu?" formunu kaydeder (PLAN.md 4c).

        Yalnızca müdahale edilmiş uyarıya yazılır, sonradan düzeltilebilir.
        Müdahale süresini etkilemez. Kayıt güncellendiyse True döner.
        """
        if sonuc not in UYARI_SONUCLARI:
            raise ValueError("Geçersiz sonuç: " + str(sonuc))
        if yaralanma is not None and sonuc != "dusme":
            raise ValueError("Yaralanma bilgisi yalnızca düşme sonucunda girilir.")
        if yaralanma is not None and yaralanma not in YARALANMA_DERECELERI:
            raise ValueError("Yaralanma yok, hafif ya da ciddi olmalı.")
        if not_metni is not None and len(not_metni) > 200:
            raise ValueError("Not en fazla 200 karakter olabilir.")
        # "Diğer" tek başına bilgi vermediği için kısa bir açıklama zorunludur (PLAN.md 4c).
        if sonuc == "diger" and _bos_metin(not_metni):
            raise ValueError("'Diğer' seçildiğinde kısa bir not yazılmalı.")
        with self._baglan() as baglanti:
            imlec = baglanti.execute(
                "UPDATE uyari SET sonuc = ?, yaralanma = ?, hekime_bildirildi = ?, "
                "not_metni = ? WHERE id = ? AND durum = 'mudahale_edildi'",
                (sonuc, yaralanma, 1 if hekime_bildirildi else 0, not_metni, uyari_id),
            )
        return imlec.rowcount == 1

    # ------------------------------------------------------------------
    # Ayarlar (anahtar-değer)
    # ------------------------------------------------------------------

    def ayar_getir(self, anahtar, varsayilan=None):
        """Ayarın değerini metin olarak döndürür. Kayıt yoksa varsayilan."""
        with self._baglan() as baglanti:
            satir = baglanti.execute(
                "SELECT deger FROM ayar WHERE anahtar = ?", (anahtar,)).fetchone()
        return satir["deger"] if satir else varsayilan

    def ayar_kaydet(self, anahtar, deger):
        """Ayarı ekler ya da günceller."""
        with self._baglan() as baglanti:
            baglanti.execute(
                "INSERT INTO ayar (anahtar, deger) VALUES (?, ?) "
                "ON CONFLICT(anahtar) DO UPDATE SET deger = excluded.deger",
                (anahtar, str(deger)),
            )

    def esikleri_getir(self):
        """Müdahale süresi eşiklerini (hizli_sn, kritik_sn) döndürür (PLAN.md 4b)."""
        try:
            hizli = int(self.ayar_getir("hizli_sn", VARSAYILAN_HIZLI_SN))
            kritik = int(self.ayar_getir("kritik_sn", VARSAYILAN_KRITIK_SN))
        except ValueError:  # elle bozulmuş kayıt
            return VARSAYILAN_HIZLI_SN, VARSAYILAN_KRITIK_SN
        return hizli, kritik

    def esikleri_kaydet(self, hizli_sn, kritik_sn):
        """Eşikleri kalıcı olarak kaydeder. Hızlı eşik kritik eşikten küçük olmalı."""
        if not isinstance(hizli_sn, int) or not isinstance(kritik_sn, int):
            raise ValueError("Eşikler tam sayı (saniye) olmalı.")
        if not HIZLI_SN_ARALIGI[0] <= hizli_sn <= HIZLI_SN_ARALIGI[1]:
            raise ValueError("Hızlı müdahale eşiği %d–%d sn arasında olmalı." % HIZLI_SN_ARALIGI)
        if not KRITIK_SN_ARALIGI[0] <= kritik_sn <= KRITIK_SN_ARALIGI[1]:
            raise ValueError("Kritik eşik %d–%d sn arasında olmalı." % KRITIK_SN_ARALIGI)
        if hizli_sn >= kritik_sn:
            raise ValueError("Hızlı müdahale eşiği kritik eşikten küçük olmalı.")
        with self._baglan() as baglanti:
            for anahtar, deger in (("hizli_sn", hizli_sn), ("kritik_sn", kritik_sn)):
                baglanti.execute(
                    "INSERT INTO ayar (anahtar, deger) VALUES (?, ?) "
                    "ON CONFLICT(anahtar) DO UPDATE SET deger = excluded.deger",
                    (anahtar, str(deger)),
                )

    def uyari_gecmisi(self, limit=50):
        """Müdahale edilmiş uyarıları en yeni üstte olacak şekilde döndürür."""
        with self._baglan() as baglanti:
            return baglanti.execute(
                self._UYARI_SORGUSU + "WHERE u.durum = 'mudahale_edildi' "
                "ORDER BY u.mudahale_zamani DESC, u.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
