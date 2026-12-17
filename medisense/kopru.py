"""Python ile arayüz (MediSense.html) arasındaki köprü.

Arayüz Qt WebEngine içinde çalışır ve bu sınıfın metotlarını QWebChannel
üzerinden "kopru" adıyla çağırır. Her metot JSON metni döndürür:

    başarılı:  {"ok": true,  "veri": ...}
    hatalı:    {"ok": false, "mesaj": "Türkçe hata mesajı"}

Bu sınıf SQL yazmaz; bütün kayıt işlemlerini Veritabani sınıfına yaptırır.
Veritabani'nın Türkçe ValueError mesajları olduğu gibi arayüze iletilir.

Arduino da buradan bağlanır: Qt WebEngine tarayıcıdaki Web Serial'ı desteklemediği için
seri port Python'da (medisense/sensor.py) açılır ve ölçümler arduino_olcum sinyaliyle
arayüze gönderilir. Hastanın yataktan kalktığına TakipYoneticisi (medisense/takip.py) karar
verir; köprü ölçümü ona iletir, alarm açılırsa sensor_alarmi sinyaliyle arayüze haber verir.

Uyarılar ekipteki diğer bilgisayarlara da iletilir (medisense/ortak_kanal.py):
arayüz uyari_paylas ile gönderir, başkalarından gelenler uzak_uyari sinyaliyle gelir.
"""
import json
import threading
from dataclasses import asdict
from datetime import datetime

from PySide6.QtCore import QObject, Signal, Slot

from medisense.modeller import ROLLER, Hasta, Hemsire
from medisense.sensor import ArduinoCikis, ArduinoSensor, SeriBaglanti, arduino_portu_bul
from medisense.takip import TakipYoneticisi, Uyari, Yatak

HATALI_GIRIS = "Kullanıcı adı veya parola hatalı."
GIRIS_GEREKLI = "Bu işlem için önce giriş yapın."
YONETICI_GEREKLI = "Bu işlem için yönetici yetkisi gerekir."
ARDUINO_BULUNAMADI = "Arduino bulunamadı. USB kablosunu kontrol edin."
ARDUINO_ACILAMADI = "Port açılamadı. Seri monitörü kapatıp tekrar deneyin."
ARDUINO_BAGLI_DEGIL = "Arduino bağlı değil."
ARDUINO_KOMUT_HATASI = "Arduino komutu gönderilemedi."

# Kartın takılı olduğu yatak. Arayüz bu yatağı "201A" anahtarıyla tanır.
ARDUINO_YATAGI = "201A"
ARDUINO_ODA, ARDUINO_YATAK_NO = "201", "A"


def _bos_mu(deger):
    """None, boş metin ya da yalnızca boşluk ise True."""
    return deger is None or str(deger).strip() == ""


class Kopru(QObject):
    """Arayüzün çağırdığı metotları toplayan sınıf.

    Giriş yapan hemşire nesnede tutulur (oturum). Kayıt ekleme, düzenleme,
    silme ve müdahale işlemleri yalnızca giriş yapılmışsa çalışır.

    seri_ac parametresi testlerde sahte seri port vermek içindir (SeriBaglanti'ya iletilir).
    """

    # Karttan gelen her ölçümde yayınlanır: mesafe cm, geçersiz ölçümde -1.
    # Okuma thread'inden yayınlanır; Qt bunu arayüze ana thread üzerinden iletir.
    arduino_olcum = Signal(float)

    # TakipYoneticisi hastanın yataktan kalktığına karar verince yayınlanır (yatak: "201A").
    sensor_alarmi = Signal(str)

    # Başka bir bilgisayarda uyarı açılınca ya da kapanınca yayınlanır.
    # JSON metni: {"tur": "ac" | "kapat", "yatak": "201A", "kim": "Selin Y."}
    uzak_uyari = Signal(str)
    # Ortak kanala bağlanınca True, bağlantı kopunca False.
    kanal_durumu = Signal(bool)

    def __init__(self, veritabani, parent=None, seri_ac=None, kanal=None):
        super().__init__(parent)
        self.db = veritabani
        self.aktif_hemsire = None  # giriş yapınca Hemsire nesnesi olur
        self._seri_ac = seri_ac
        self._sensor = None  # Arduino bağlıyken ArduinoSensor
        self._cikis = None   # Arduino bağlıyken ArduinoCikis
        self._takip = None   # Arduino bağlıyken TakipYoneticisi
        self._yatak = None   # sensörün takılı olduğu Yatak
        # Ölçüm thread'i ile ekran çağrıları takibi aynı anda değiştirmesin diye.
        self._takip_kilidi = threading.Lock()
        self.kanal = kanal   # OrtakUyariKanali ya da None (kanal kapalı)
        if kanal is not None:
            kanal.olay_geldi = self._uzak_olay_ilet
            kanal.durum_degisti = self.kanal_durumu.emit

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

    def _yonetici_mi(self):
        return self.aktif_hemsire is not None and self.aktif_hemsire.yonetici_mi()

    @staticmethod
    def _uyari_nesnesi(kayit):
        """Müdahale edilmiş uyarının veritabanı satırını Uyari nesnesine çevirir."""
        return Uyari(
            yatak_id=kayit["yatak_id"],
            baslangic=datetime.fromisoformat(kayit["olusma_zamani"]),
            mudahale=datetime.fromisoformat(kayit["mudahale_zamani"]),
            hemsire_id=kayit["hemsire_id"],
            uyari_id=kayit["id"],
        )

    def _gecmis(self):
        """Müdahale edilmiş son uyarılar. Süre ve seviyeyi Uyari sınıfı hesaplar."""
        hizli, kritik = self.db.esikleri_getir()
        kayitlar = self._satirlar(self.db.uyari_gecmisi())
        for kayit in kayitlar:
            uyari = self._uyari_nesnesi(kayit)
            kayit["sure_sn"] = uyari.sure_sn()
            kayit["seviye"] = uyari.degerlendirme(hizli, kritik)
        return kayitlar

    def _esikler(self):
        hizli, kritik = self.db.esikleri_getir()
        return {"hizli_sn": hizli, "kritik_sn": kritik}

    # ------------------------------------------------------------------
    # Açılış
    # ------------------------------------------------------------------

    @Slot(result=str)
    def baslangic_verisi(self):
        """Arayüzün açılışta ihtiyaç duyduğu bütün kayıtları tek seferde verir.

        Arayüz her kayıt değişikliğinden sonra da bunu çağırır; sensörlü yatağın
        hastası değiştiyse takip de burada güncellenir.
        """
        self._sensor_hastasini_guncelle()
        return self._basarili({
            "hastalar": [asdict(h) for h in self.db.hastalari_listele()],
            "hemsireler": [asdict(h) for h in self.db.hemsireleri_listele()],
            "yataklar": self._satirlar(self.db.yataklari_listele()),
            "bekleyen_uyarilar": self._satirlar(self.db.bekleyen_uyarilar()),
            "gecmis": self._gecmis(),
            "aktif_hemsire": asdict(self.aktif_hemsire) if self.aktif_hemsire else None,
            "esikler": self._esikler(),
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

        Beklenen alanlar: id, ad_soyad, kullanici_adi, dahili, vardiya, rol, sifre.
        Yeni hemşirede parola zorunludur. Düzenlemede parola boş bırakılırsa değişmez.

        Yetki (PLAN.md 10): yönetici herkesi ekler, düzenler ve rol verir. Hemşire yalnızca
        kendi bilgilerini (ad, kullanıcı adı, dahili, vardiya, parola) değiştirebilir;
        kendi rolünü değiştiremez.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            bilgi = json.loads(bilgi_json)
            yeni = _bos_mu(bilgi.get("id"))
            kendisi = not yeni and int(bilgi["id"]) == self.aktif_hemsire.id
            if not self._yonetici_mi() and not kendisi:
                return self._hatali(YONETICI_GEREKLI)
            if _bos_mu(bilgi.get("ad_soyad")) or _bos_mu(bilgi.get("kullanici_adi")):
                return self._hatali("Ad soyad ve kullanıcı adı boş olamaz.")
            if self._yonetici_mi():
                rol = bilgi.get("rol") or ("hemsire" if yeni else None)
                if rol is None:  # rol gönderilmediyse mevcut rol korunur
                    mevcut = self.db.hemsire_getir(int(bilgi["id"]))
                    rol = mevcut.rol if mevcut else "hemsire"
                if rol not in ROLLER:
                    return self._hatali("Rol hemsire ya da yonetici olmalı.")
            else:
                rol = self.aktif_hemsire.rol  # hemşire kendi rolünü değiştiremez
            sifre = bilgi.get("sifre") or ""
            hemsire = Hemsire(
                ad_soyad=bilgi["ad_soyad"].strip(),
                kullanici_adi=bilgi["kullanici_adi"].strip(),
                dahili=None if _bos_mu(bilgi.get("dahili")) else str(bilgi["dahili"]).strip(),
                vardiya=None if _bos_mu(bilgi.get("vardiya")) else str(bilgi["vardiya"]).strip(),
                rol=rol,
            )
            if yeni:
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
        """Hemşireyi siler. Yalnızca yönetici yapabilir."""
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        if not self._yonetici_mi():
            return self._hatali(YONETICI_GEREKLI)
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
        Kuralları Uyari.sonuc_kaydet denetler, kaydı Veritabani yazar.
        """
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        try:
            bilgi = json.loads(bilgi_json)
            form = {
                "sonuc": bilgi.get("sonuc"),
                "yaralanma": bilgi.get("yaralanma") or None,
                "hekime_bildirildi": bool(bilgi.get("hekime_bildirildi")),
                "not_metni": bilgi.get("not_metni") or None,
            }
            kayit = self.db.uyari_getir(uyari_id)
            kaydedildi = False
            if kayit is not None and kayit["mudahale_zamani"] is not None:
                self._uyari_nesnesi(kayit).sonuc_kaydet(**form)
                kaydedildi = self.db.sonuc_kaydet(uyari_id, **form)
        except (ValueError, TypeError) as hata:
            return self._hatali(str(hata))
        if not kaydedildi:
            return self._hatali("Uyarı bulunamadı ya da henüz müdahale edilmemiş.")
        return self._basarili()

    # ------------------------------------------------------------------
    # Müdahale süresi eşikleri (PLAN.md 4b)
    # Veritabanındaki ayar tablosunda kalıcıdır; her bilgisayar kendi değerini tutar.
    # ------------------------------------------------------------------

    @Slot(result=str)
    def esikler(self):
        return self._basarili(self._esikler())

    @Slot(int, int, result=str)
    def esikleri_kaydet(self, hizli_sn, kritik_sn):
        """Eşikleri kaydeder. Yalnızca yönetici değiştirebilir."""
        if not self._giris_yapildi_mi():
            return self._hatali(GIRIS_GEREKLI)
        if not self._yonetici_mi():
            return self._hatali(YONETICI_GEREKLI)
        try:
            self.db.esikleri_kaydet(hizli_sn, kritik_sn)
        except ValueError as hata:
            return self._hatali(str(hata))
        return self._basarili(self._esikler())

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

    @Slot(int, str, result=str)
    def uzak_mudahale_edildi(self, uyari_id, kim):
        """Uyarıyı, başka bir bilgisayarda müdahale eden hemşire adına kapatır.

        kim ortak kanaldan gelen ad soyaddır. Bu adla tek bir hemşire kayıtlıysa o yazılır;
        kayıtlı değilse ya da aynı adla birden fazla hemşire varsa hemşire boş bırakılır.
        Bu bilgisayarda oturumu açık olan hemşire yazılmaz, çünkü müdahaleyi o yapmadı.
        Bu yüzden giriş de gerekmez.
        """
        eslesen = [h.id for h in self.db.hemsireleri_listele() if h.ad_soyad == kim]
        hemsire_id = eslesen[0] if len(eslesen) == 1 else None
        if not self.db.mudahale_edildi(uyari_id, hemsire_id):
            return self._hatali("Uyarı bulunamadı ya da zaten kapatılmış.")
        return self._basarili()

    # ------------------------------------------------------------------
    # Arduino (201/A yatağındaki HC-SR04, kırmızı LED ve buzzer)
    # ------------------------------------------------------------------

    def _olcum_ilet(self, olcum):
        """Her ölçümde okuma thread'inden çağrılır. Kararı TakipYoneticisi verir."""
        yatak, takip = self._yatak, self._takip
        self.arduino_olcum.emit(olcum.mesafe_cm if olcum.gecerli else -1.0)
        if takip is None:
            return
        with self._takip_kilidi:
            uyari = takip.olcum_geldi(yatak.yatak_id, olcum)
        if uyari is not None:  # sinyal kilit bırakıldıktan sonra yayınlanır
            self.sensor_alarmi.emit(ARDUINO_YATAGI)

    def _takibi_baslat(self):
        """Sensörlü yatak için yeni bir TakipYoneticisi kurar."""
        kayit = self.db.yatak_bul(ARDUINO_ODA, ARDUINO_YATAK_NO)
        self._yatak = Yatak(yatak_id=kayit["id"] if kayit else 0,
                            oda_no=ARDUINO_ODA, yatak_no=ARDUINO_YATAK_NO)
        self._sensor_hastasini_guncelle()
        self._takip = TakipYoneticisi([self._yatak])

    def _sensor_hastasini_guncelle(self):
        """Yatakta yatan hastayı veritabanından alır. Yatak boşsa sensör alarm vermez."""
        if self._yatak is not None:
            hasta = self.db.yataktaki_hasta(self._yatak.yatak_id)
            with self._takip_kilidi:
                self._yatak.hasta_id = hasta.id if hasta else None

    @Slot(result=str)
    def sensor_durumu(self):
        """Sensörlü yatağın durumunu verir. Arayüz bunu yarım saniyede bir sorar.

        Veri: {"durum": "izleniyor" | "alarm" | "ariza" | "baglanti_yok" | "bos", "hazir": bool}
        Arduino bağlı değilse veri None olur.
        """
        if self._sensor is None:
            return self._basarili(None)
        with self._takip_kilidi:
            if not self._sensor.baglanti_var_mi():
                self._takip.baglanti_koptu(self._yatak.yatak_id)
            veri = {
                "durum": self._yatak.durum().value,
                "hazir": self._takip.hazir_mi(self._yatak.yatak_id),
            }
        return self._basarili(veri)

    @Slot(result=str)
    def sensor_uyarisini_kapat(self):
        """Sensörlü yatağın alarmı ekrandan kalkınca takipteki kilidi de açar.

        Müdahale kaydı ayrıca mudahale_edildi / uzak_mudahale_edildi ile yazılır.
        """
        if self._takip is not None:
            hemsire_id = self.aktif_hemsire.id if self.aktif_hemsire else None
            with self._takip_kilidi:
                self._takip.mudahale_edildi(self._yatak.yatak_id, hemsire_id, datetime.now())
        return self._basarili()

    @Slot(str, result=str)
    def arduino_bagla(self, port=""):
        """Seri portu açar ve ölçümleri okumaya başlar. Port boşsa kart otomatik aranır.

        Giriş gerekmez: sensör, oturum açık olmasa da çalışmalı.
        Başarılıysa veri {"port": "/dev/..."} olur.
        """
        if self._sensor is not None:
            return self._basarili({"port": self._sensor.baglanti.port})
        if _bos_mu(port):
            try:
                port = arduino_portu_bul()
            except ImportError:  # pyserial kurulu değil
                port = None
            if port is None:
                return self._hatali(ARDUINO_BULUNAMADI)
        baglanti = SeriBaglanti(port, seri_ac=self._seri_ac)
        try:
            baglanti.ac()
        except Exception:  # port meşgul, izin yok ya da kart çekildi
            return self._hatali(ARDUINO_ACILAMADI)

        self._takibi_baslat()
        self._cikis = ArduinoCikis(baglanti, ARDUINO_YATAGI)
        self._sensor = ArduinoSensor(ARDUINO_YATAGI, baglanti)
        self._sensor.olcum_geldi = self._olcum_ilet
        # Kart her bağlantıda sıfırlanır; açık alarm varsa yeniden gönderilir.
        self._sensor.kart_hazir = self._cikis.durumu_yeniden_gonder
        self._sensor.baslat()
        return self._basarili({"port": port})

    @Slot(result=str)
    def arduino_kes(self):
        """Alarmı karta kapattırır ve portu bırakır. Bağlı değilse bir şey yapmaz."""
        sensor, cikis = self._sensor, self._cikis
        self._sensor = self._cikis = self._takip = self._yatak = None
        if cikis is not None:
            cikis.alarm_kapat(ARDUINO_YATAGI)
        if sensor is not None:
            sensor.kapat()
        return self._basarili()

    @Slot(bool, result=str)
    def arduino_alarm(self, acik):
        """Karttaki kırmızı LED ve buzzer'ı açar (True) ya da kapatır (False)."""
        if self._cikis is None:
            return self._hatali(ARDUINO_BAGLI_DEGIL)
        if acik:
            gonderildi = self._cikis.alarm_ac(ARDUINO_YATAGI)
        else:
            gonderildi = self._cikis.alarm_kapat(ARDUINO_YATAGI)
        if not gonderildi:
            return self._hatali(ARDUINO_KOMUT_HATASI)
        return self._basarili()

    # ------------------------------------------------------------------
    # Ortak uyarı kanalı (ekipteki diğer bilgisayarlar)
    # ------------------------------------------------------------------

    def _uzak_olay_ilet(self, olay):
        """Kanal thread'inden çağrılır; Qt sinyali arayüze ana thread üzerinden iletir."""
        self.uzak_uyari.emit(json.dumps(olay, ensure_ascii=False))

    @Slot(str, str, result=str)
    def uyari_paylas(self, tur, yatak):
        """Uyarının açıldığını ("ac"), kapandığını ("kapat") ya da kritik süreyi aştığını
        ("kritik") diğer bilgisayarlara bildirir.

        Giriş gerekmez (sensör alarmı oturum kapalıyken de açılabilir). Kanal kapalıysa
        veri False olur ve hiçbir şey gönderilmez. Gönderim arka planda yapılır.
        """
        if self.kanal is None:
            return self._basarili(False)
        kim = self.aktif_hemsire.ad_soyad if self.aktif_hemsire else ""
        try:
            self.kanal.gonder(tur, yatak, kim)
        except ValueError as hata:
            return self._hatali(str(hata))
        return self._basarili(True)
