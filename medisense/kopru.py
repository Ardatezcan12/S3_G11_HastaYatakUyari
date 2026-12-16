"""Python ile arayüz (MediSense.html) arasındaki köprü.

Arayüz Qt WebEngine içinde çalışır ve bu sınıfın metotlarını QWebChannel
üzerinden "kopru" adıyla çağırır. Her metot JSON metni döndürür:

    başarılı:  {"ok": true,  "veri": ...}
    hatalı:    {"ok": false, "mesaj": "Türkçe hata mesajı"}

Bu sınıf SQL yazmaz; bütün kayıt işlemlerini Veritabani sınıfına yaptırır.
Veritabani'nın Türkçe ValueError mesajları olduğu gibi arayüze iletilir.
"""
import json
from dataclasses import asdict

from PySide6.QtCore import QObject, Slot

from medisense.kayit import Hasta, Hemsire

HATALI_GIRIS = "Kullanıcı adı veya parola hatalı."
GIRIS_GEREKLI = "Bu işlem için önce giriş yapın."


def _bos_mu(deger):
    """None, boş metin ya da yalnızca boşluk ise True."""
    return deger is None or str(deger).strip() == ""


class Kopru(QObject):
    """Arayüzün çağırdığı metotları toplayan sınıf.

    Giriş yapan hemşire nesnede tutulur (oturum). Kayıt ekleme, düzenleme,
    silme ve müdahale işlemleri yalnızca giriş yapılmışsa çalışır.
    """

    def __init__(self, veritabani, parent=None):
        super().__init__(parent)
        self.db = veritabani
        self.aktif_hemsire = None  # giriş yapınca Hemsire nesnesi olur

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------

    @staticmethod
    def _basarili(veri=None):
        return json.dumps({"ok": True, "veri": veri}, ensure_ascii=False)

    @staticmethod
    def _hatali(mesaj):
        return json.dumps({"ok": False, "mesaj": mesaj}, ensure_ascii=False)

    @staticmethod
    def _satirlar(satirlar):
        """sqlite3.Row listesini sözlük listesine çevirir (JSON'a yazılabilsin diye)."""
        return [dict(satir) for satir in satirlar]

    def _giris_yapildi_mi(self):
        return self.aktif_hemsire is not None

    # ------------------------------------------------------------------
    # Açılış
    # ------------------------------------------------------------------

    @Slot(result=str)
    def baslangic_verisi(self):
        """Arayüzün açılışta ihtiyaç duyduğu bütün kayıtları tek seferde verir."""
        return self._basarili({
            "hastalar": [asdict(h) for h in self.db.hastalari_listele()],
            "hemsireler": [asdict(h) for h in self.db.hemsireleri_listele()],
            "yataklar": self._satirlar(self.db.yataklari_listele()),
            "bekleyen_uyarilar": self._satirlar(self.db.bekleyen_uyarilar()),
            "aktif_hemsire": asdict(self.aktif_hemsire) if self.aktif_hemsire else None,
        })

    # ------------------------------------------------------------------
    # Giriş
    # ------------------------------------------------------------------

    @Slot(str, str, result=str)
    def giris(self, kullanici_adi, sifre):
        """Bilgiler doğruysa oturumu açar ve hemşireyi döndürür."""
        hemsire = self.db.giris_dogrula(kullanici_adi.strip(), sifre)
        if hemsire is None:
            return self._hatali(HATALI_GIRIS)
        self.aktif_hemsire = hemsire
        return self._basarili(asdict(hemsire))

    @Slot(result=str)
    def cikis(self):
        """Oturumu kapatır."""
        self.aktif_hemsire = None
        return self._basarili()

    # ------------------------------------------------------------------
    # Hastalar
    # ------------------------------------------------------------------

    @Slot(str, result=str)
    def hasta_kaydet(self, bilgi_json):
        """Hastayı ekler (id yoksa) ya da günceller (id varsa).

        Beklenen alanlar: id, ad_soyad, yatak_id, risk_seviyesi.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            bilgi = json.loads(bilgi_json)
            if _bos_mu(bilgi.get("ad_soyad")):
                return self._hatali("Hasta adı boş olamaz.")
            yatak_id = None if _bos_mu(bilgi.get("yatak_id")) else int(bilgi["yatak_id"])
            risk = bilgi.get("risk_seviyesi") or "orta"

            if _bos_mu(bilgi.get("id")):
                hasta = Hasta(bilgi["ad_soyad"].strip(), yatak_id=yatak_id, risk_seviyesi=risk)
                self.db.hasta_ekle(hasta)
            else:
                # Var olan kaydın tarihleri korunur, yalnızca formdaki alanlar değişir.
                hasta = self.db.hasta_getir(int(bilgi["id"]))
                if hasta is None:
                    return self._hatali("Hasta bulunamadı.")
                hasta.ad_soyad = bilgi["ad_soyad"].strip()
                hasta.yatak_id = yatak_id
                hasta.risk_seviyesi = risk
                self.db.hasta_guncelle(hasta)
        except (ValueError, KeyError, TypeError) as hata:
            return self._hatali(str(hata))
        return self._basarili(asdict(hasta))

    @Slot(int, result=str)
    def hasta_sil(self, hasta_id):
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            if not self.db.hasta_sil(hasta_id):
                return self._hatali("Hasta bulunamadı.")
        except ValueError as hata:
            return self._hatali(str(hata))
        return self._basarili()

    @Slot(int, result=str)
    def hasta_taburcu_et(self, hasta_id):
        """Hastayı taburcu eder, yatağı boşalır. Kayıt ve uyarı geçmişi silinmez.

        Uyarı kaydı olan hasta silinemediği için arayüzde silme yerine bu kullanılır.
        Bekleyen uyarısı olan hasta taburcu edilemez; önce müdahale edilmelidir.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            if not self.db.taburcu_et(hasta_id):
                return self._hatali("Hasta bulunamadı ya da zaten taburcu edilmiş.")
        except ValueError as hata:
            return self._hatali(str(hata))
        return self._basarili(asdict(self.db.hasta_getir(hasta_id)))

    # ------------------------------------------------------------------
    # Hemşireler
    # ------------------------------------------------------------------

    @Slot(str, result=str)
    def hemsire_kaydet(self, bilgi_json):
        """Hemşireyi ekler (id yoksa) ya da günceller (id varsa).

        Beklenen alanlar: id, ad_soyad, kullanici_adi, dahili, vardiya, sifre.
        Yeni hemşirede parola zorunludur. Düzenlemede parola boş bırakılırsa değişmez.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            bilgi = json.loads(bilgi_json)
            if _bos_mu(bilgi.get("ad_soyad")) or _bos_mu(bilgi.get("kullanici_adi")):
                return self._hatali("Ad soyad ve kullanıcı adı boş olamaz.")
            sifre = bilgi.get("sifre") or ""
            hemsire = Hemsire(
                ad_soyad=bilgi["ad_soyad"].strip(),
                kullanici_adi=bilgi["kullanici_adi"].strip(),
                dahili=None if _bos_mu(bilgi.get("dahili")) else str(bilgi["dahili"]).strip(),
                vardiya=None if _bos_mu(bilgi.get("vardiya")) else str(bilgi["vardiya"]).strip(),
            )
            if _bos_mu(bilgi.get("id")):
                if sifre == "":
                    return self._hatali("Yeni hemşire için parola girilmeli.")
                self.db.hemsire_ekle(hemsire, sifre)
            else:
                hemsire.id = int(bilgi["id"])
                if not self.db.hemsire_guncelle(hemsire):
                    return self._hatali("Hemşire bulunamadı.")
                if sifre != "":
                    self.db.sifre_degistir(hemsire.id, sifre)
                # Kendi bilgilerini düzenlediyse oturumdaki bilgi de güncellenir.
                if self.aktif_hemsire.id == hemsire.id:
                    self.aktif_hemsire = hemsire
        except (ValueError, KeyError, TypeError) as hata:
            return self._hatali(str(hata))
        return self._basarili(asdict(hemsire))

    @Slot(int, result=str)
    def hemsire_sil(self, hemsire_id):
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        if self.aktif_hemsire.id == hemsire_id:
            return self._hatali("Oturumu açık olan hemşire kendini silemez.")
        try:
            if not self.db.hemsire_sil(hemsire_id):
                return self._hatali("Hemşire bulunamadı.")
        except ValueError as hata:
            return self._hatali(str(hata))
        return self._basarili()

    # ------------------------------------------------------------------
    # Uyarılar
    # Arayüzde alarm açılınca (raise), "Müdahale edildi"ye basılınca (resolve)
    # ve "Ne oldu?" formu kaydedilince (saveOutcome) bu metotlar çağrılır.
    # ------------------------------------------------------------------

    @Slot(str, str, result=str)
    def yatak_icin_uyari_olustur(self, oda_no, yatak_no):
        """Oda ve yatak numarasıyla uyarı açar (sensör alarmı "201A" gibi anahtar kullanır).

        Giriş gerekmez: hasta yataktan kalktığında oturum açık olmasa da kayıt tutulmalı.
        Yatak boşsa ya da yoksa veri None olur, kayıt açılmaz. Yatakta zaten
        bekleyen uyarı varsa yenisi açılmaz, onun id'si döner.
        """
        yatak = self.db.yatak_bul(oda_no, yatak_no)
        if yatak is None:
            return self._basarili(None)
        return self._basarili(self.db.uyari_olustur(yatak["id"]))

    @Slot(int, str, result=str)
    def sonuc_kaydet(self, uyari_id, bilgi_json):
        """Müdahale sonrası "Ne oldu?" formunu kaydeder.

        Beklenen alanlar: sonuc, yaralanma, hekime_bildirildi, not_metni.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            bilgi = json.loads(bilgi_json)
            kaydedildi = self.db.sonuc_kaydet(
                uyari_id,
                bilgi.get("sonuc"),
                yaralanma=bilgi.get("yaralanma") or None,
                hekime_bildirildi=bool(bilgi.get("hekime_bildirildi")),
                not_metni=bilgi.get("not_metni") or None,
            )
        except (ValueError, TypeError) as hata:
            return self._hatali(str(hata))
        if not kaydedildi:
            return self._hatali("Uyarı bulunamadı ya da henüz müdahale edilmemiş.")
        return self._basarili()

    @Slot(result=str)
    def aktif_hemsire_id(self):
        return self._basarili(self.aktif_hemsire.id if self.aktif_hemsire else None)

    @Slot(int, result=str)
    def uyari_olustur(self, yatak_id):
        """Yatak için uyarı açar. Boş yatakta veri None olur (kayıt açılmaz)."""
        return self._basarili(self.db.uyari_olustur(yatak_id))

    @Slot(int, result=str)
    def mudahale_edildi(self, uyari_id):
        """Uyarıyı giriş yapan hemşire adına kapatır."""
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        if not self.db.mudahale_edildi(uyari_id, self.aktif_hemsire.id):
            return self._hatali("Uyarı bulunamadı ya da zaten kapatılmış.")
        return self._basarili()
