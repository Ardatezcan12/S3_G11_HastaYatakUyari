"""Arayüz duman testi: uygulamayı görünmez pencerede açıp köprüyü gerçek sayfa üzerinden dener.

Asıl veritabanına dokunmaz; geçici bir veritabanına seed.py örnek verilerini ekler.
Pencere ekranda açılmaz (QT_QPA_PLATFORM=offscreen).

Çalıştırma (proje kökünde):  <venv python> tests/arayuz_duman_testi.py
Bütün kontroller geçerse çıkış kodu 0, biri bile kalırsa 1 olur.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from main import pencere_olustur  # noqa: E402
from medisense.kayit import Veritabani  # noqa: E402
from seed import ornek_verileri_ekle  # noqa: E402


class ArayuzDenetci:
    """Sayfada JavaScript çalıştırıp sonucunu bekleyen yardımcı sınıf."""

    def __init__(self, pencere):
        self.pencere = pencere
        self.gecen = 0
        self.kalan = 0

    def _dongu_bekle(self, baslat, zaman_asimi):
        """baslat(bitir) çağrılır; bitir(sonuc) gelene ya da süre dolana kadar beklenir."""
        dongu = QEventLoop()
        kutu = {}

        def bitir(sonuc):
            kutu["sonuc"] = sonuc
            dongu.quit()

        QTimer.singleShot(int(zaman_asimi * 1000), dongu.quit)
        baslat(bitir)
        if "sonuc" not in kutu:
            dongu.exec()
        if "sonuc" not in kutu:
            raise TimeoutError("zaman aşımı")
        return kutu["sonuc"]

    def sayfa_yuklensin(self, zaman_asimi=30):
        return self._dongu_bekle(
            lambda bitir: self.pencere.loadFinished.connect(bitir), zaman_asimi)

    def js(self, kod, zaman_asimi=10):
        """JavaScript ifadesini çalıştırıp sonucunu döndürür."""
        return self._dongu_bekle(
            lambda bitir: self.pencere.page().runJavaScript(kod, 0, bitir), zaman_asimi)

    def bekle(self, ifade, zaman_asimi=10):
        """JS ifadesi boş olmayan bir değer verene kadar 100 ms arayla dener."""
        kalan = zaman_asimi
        while kalan > 0:
            deger = self.js(ifade)
            if deger:
                return deger
            self._dongu_bekle(lambda bitir: QTimer.singleShot(100, lambda: bitir(None)), 1)
            kalan -= 0.1
        raise TimeoutError("beklenen değer gelmedi: " + ifade)

    def kontrol(self, ad, fonksiyon):
        """Bir kontrolü çalıştırır, sonucu ekrana yazar."""
        try:
            fonksiyon()
            print("  GEÇTİ  ", ad)
            self.gecen += 1
        except Exception as hata:  # noqa: BLE001
            print("  KALDI  ", ad, "->", repr(hata))
            self.kalan += 1


# ----------------------------------------------------------------------
# Kontroller
# ----------------------------------------------------------------------

def kopru_cagir(d, metot, *argumanlar):
    """Sayfanın kendi kopru nesnesiyle kopru.<metot>(argumanlar) çağırır, cevabı sözlük döndürür.

    Sayfada ikinci bir QWebChannel açılmaz; açılırsa sayfanın kendi kanalının
    mesajlarını devralır ve arayüz cevap alamaz.
    Örnek: kopru_cagir(d, "giris", "selin", "demo1234")
    """
    d.bekle("kopru !== null")
    args = "".join(json.dumps(a) + ", " for a in argumanlar)
    d.js("window.__dt = undefined; kopru." + metot + "(" + args
         + "function (r) { window.__dt = r; }); true")
    return json.loads(d.bekle("window.__dt"))


def giris_formu_doldur(d, kullanici, sifre):
    """Giriş penceresindeki alanları doldurup "Giriş yap" düğmesine basar."""
    d.js("$('#girisKullanici').value = " + json.dumps(kullanici) + ";"
         " $('#girisSifre').value = " + json.dumps(sifre) + ";"
         " $('#girisDugme').click(); true")


def adim1_kontrolleri(d):
    def qwebchannel_yuklendi():
        assert d.js("typeof QWebChannel") == "function"

    def tasiyici_var():
        assert d.js("typeof qt !== 'undefined' && !!qt.webChannelTransport") is True

    def yanlis_giris():
        cevap = kopru_cagir(d, "giris", "selin", "yanlis")
        assert not cevap["ok"] and cevap["mesaj"] == "Kullanıcı adı veya parola hatalı.", cevap

    def baslangic_verisi():
        veri = kopru_cagir(d, "baslangic_verisi")["veri"]
        assert len(veri["hastalar"]) == 5 and len(veri["bekleyen_uyarilar"]) == 1, veri

    d.kontrol("qwebchannel.js sayfaya yüklendi", qwebchannel_yuklendi)
    d.kontrol("Qt taşıyıcısı (qt.webChannelTransport) var", tasiyici_var)
    d.kontrol("JS'ten kopru.giris yanlış bilgiye hata veriyor", yanlis_giris)
    d.kontrol("JS'ten kopru.baslangic_verisi örnek verileri getiriyor", baslangic_verisi)


def adim2_kontrolleri(d, pencere):
    hata_metni = "$('#girisHata').textContent"

    def acilista_giris_zorunlu():
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        assert d.js("!!document.querySelector('#dlg button[type=button]')") is False, "Kapat düğmesi var"
        # Esc (cancel olayı) engellenmeli: dispatchEvent false döner
        assert d.js("dlg.dispatchEvent(new Event('cancel', {cancelable: true}))") is False

    def yanlis_parola():
        giris_formu_doldur(d, "selin", "yanlis")
        assert d.bekle(hata_metni) == "Kullanıcı adı veya parola hatalı."
        assert d.js("dlg.open") is True
        assert d.js("$('#girisSifre').value") == ""

    def bos_giris():
        d.js(hata_metni + " = ''; true")
        giris_formu_doldur(d, "", "")
        assert d.bekle(hata_metni) == "Kullanıcı adı veya parola hatalı."
        assert d.js("dlg.open") is True

    def dogru_giris():
        giris_formu_doldur(d, "emre", "demo1234")
        assert d.bekle("!dlg.open")
        assert d.js("ME") == "Emre D."
        assert pencere.kopru.aktif_hemsire.kullanici_adi == "emre"
        # "Hastalarım" ME'ye göre süzülür: Emre'nin 2 yatağı var
        assert d.js("beds.filter(b => b.nurse === ME).length") == 2

    def profil_karti_giris_yapani_gosterir():
        assert d.js("$('.profile .who-av').textContent") == "ED"
        assert d.js("$('.profile .identity').textContent") == "Emre D.Hemşire · Gündüz"

    def profil_dugmesi_kullanici_degistirir():
        d.js("document.querySelector('.profile').click(); true")
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        assert d.js("!!document.querySelector('#dlg button[type=button]')") is True, "Kapat düğmesi yok"
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open")
        assert d.js("ME") == "Selin Y."
        assert pencere.kopru.aktif_hemsire.kullanici_adi == "selin"

    def esc_artik_kapatir():
        d.js("login(); true")
        assert d.js("dlg.dispatchEvent(new Event('cancel', {cancelable: true}))") is True
        d.js("dlg.close(); true")

    d.kontrol("Açılışta giriş penceresi açılıyor, kapatılamıyor", acilista_giris_zorunlu)
    d.kontrol("Yanlış parola: hata mesajı, pencere açık, parola temizlendi", yanlis_parola)
    d.kontrol("Boş giriş: aynı hata mesajı", bos_giris)
    d.kontrol("Doğru giriş: pencere kapanıyor, ME ve Python oturumu Emre", dogru_giris)
    d.kontrol("Profil kartı giriş yapan hemşireyi gösteriyor (ED, Emre D., Gündüz)",
              profil_karti_giris_yapani_gosterir)
    d.kontrol("Profil düğmesiyle kullanıcı değiştirilebiliyor (Kapat düğmesi var)", profil_dugmesi_kullanici_degistirir)
    d.kontrol("Girişten sonra Esc pencereyi kapatabiliyor", esc_artik_kapatir)


def form_kaydet(d, alanlar):
    """Açık formdaki alanları doldurup Kaydet'e basar. alanlar: {"fAd": "...", ...}"""
    kod = "".join("$('#" + k + "').value = " + json.dumps(v) + "; " for k, v in alanlar.items())
    d.js(kod + "$('#kayitDugme').click(); true")


def islem_sonucu(d):
    """Pencere kapanırsa None, açık kalıp hata gösterirse hata metnini döndürür."""
    return d.bekle("!dlg.open ? 'kapandi' : ($('#kayitHata').textContent || '')").replace("kapandi", "") or None


def satir_sayisi(d):
    return d.js("document.querySelectorAll('#view table tr[data-id]').length")


def adim3_kontrolleri(d, db):
    def yatak_id(oda, yatak):
        return db.yatak_bul(oda, yatak)["id"]

    def hasta_bul(ad):
        return next((h for h in db.hastalari_listele() if h.ad_soyad == ad), None)

    def hastalar_listesi():
        d.js("go(2); true")
        assert d.bekle("document.querySelectorAll('#view table tr[data-id]').length") == 5
        assert "Risk" in d.js("$('#view table tr').textContent")
        assert "Değişiklikler veritabanına kaydedilir." in d.js("$('#view').textContent")

    def dolu_yatak_secilemez():
        d.js("edit(-1); true")
        kapali = d.js("$('#fYatak option[value=\"" + str(yatak_id("201", "A")) + "\"]').disabled")
        bos = d.js("$('#fYatak option[value=\"" + str(yatak_id("203", "A")) + "\"]').disabled")
        assert kapali is True and bos is False, (kapali, bos)
        d.js("dlg.close(); true")

    def hasta_ekle():
        d.js("edit(-1); true")
        form_kaydet(d, {"fAd": "Mira K.", "fYatak": str(yatak_id("203", "A")), "fRisk": "yuksek"})
        assert islem_sonucu(d) is None
        hasta = hasta_bul("Mira K.")
        assert hasta and hasta.yatak_id == yatak_id("203", "A") and hasta.risk_seviyesi == "yuksek"
        assert d.bekle("document.querySelectorAll('#view table tr[data-id]').length") == 6
        # Canlı takip ve Yataklar ekranları da yeni hastayı görmeli
        assert d.js("byKey('203A').patient") == "Mira K."
        assert ["203 / A", "Mira K.", "Selin Y."] in json.loads(d.js("JSON.stringify(tables[4][1])"))
        assert "Kayıt eklendi: Mira K." in d.js("$('#toast').textContent")

    def hasta_duzenle_tarih_korunur():
        ege = hasta_bul("Ege K.")
        d.js("edit(" + str(ege.id) + "); true")
        assert d.js("$('#fAd').value") == "Ege K."
        form_kaydet(d, {"fRisk": "dusuk"})
        assert islem_sonucu(d) is None
        yeni = db.hasta_getir(ege.id)
        assert yeni.risk_seviyesi == "dusuk" and yeni.yatis_tarihi == ege.yatis_tarihi

    def uyarisi_olan_hasta_silinemez():
        deniz = hasta_bul("Deniz A.")
        d.js("edit(" + str(deniz.id) + ", true); true")
        d.js("$('#kayitDugme').click(); true")
        hata = islem_sonucu(d)
        assert hata and "uyarı kayıtları var" in hata, hata
        d.js("dlg.close(); true")
        assert db.hasta_getir(deniz.id) is not None

    def hasta_sil():
        mira = hasta_bul("Mira K.")
        d.js("edit(" + str(mira.id) + ", true); true")
        d.js("$('#kayitDugme').click(); true")
        assert islem_sonucu(d) is None
        assert db.hasta_getir(mira.id) is None
        assert d.bekle("byKey('203A').patient === null")

    def hemsire_hatalari():
        d.js("go(3); true")
        assert d.bekle("document.querySelectorAll('#view table tr[data-id]').length") == 2
        d.js("edit(-1); true")
        form_kaydet(d, {"fAd": "Ali V.", "fKullanici": "ali", "fSifre": ""})
        assert islem_sonucu(d) == "Yeni hemşire için parola girilmeli."
        form_kaydet(d, {"fKullanici": "selin", "fSifre": "x"})
        assert islem_sonucu(d) == "Bu kullanıcı adı zaten kayıtlı."
        d.js("dlg.close(); true")

    def hemsire_ekle_ve_giris():
        d.js("edit(-1); true")
        form_kaydet(d, {"fAd": "Ali V.", "fKullanici": "ali", "fDahili": "154", "fVardiya": "Gece", "fSifre": "gizli1"})
        assert islem_sonucu(d) is None
        assert db.giris_dogrula("ali", "gizli1") is not None
        assert satir_sayisi(d) == 3

    def kullanilan_hemsire_ve_kendisi_silinemez():
        emre = db.yatak_bul("202", "A")["hemsire_id"]
        d.js("edit(" + str(emre) + ", true); true")
        d.js("$('#kayitDugme').click(); true")
        assert "silinemez" in (islem_sonucu(d) or ""), "atanmış hemşire silindi"
        d.js("dlg.close(); true")
        selin = next(h for h in db.hemsireleri_listele() if h.kullanici_adi == "selin")
        d.js("edit(" + str(selin.id) + ", true); true")
        d.js("$('#kayitDugme').click(); true")
        assert islem_sonucu(d) == "Oturumu açık olan hemşire kendini silemez."
        d.js("dlg.close(); true")

    def hemsire_sil():
        ali = next(h for h in db.hemsireleri_listele() if h.kullanici_adi == "ali")
        d.js("edit(" + str(ali.id) + ", true); true")
        d.js("$('#kayitDugme').click(); true")
        assert islem_sonucu(d) is None
        assert db.hemsire_getir(ali.id) is None

    def kendi_adini_degistirince_profil_guncellenir():
        selin = next(h for h in db.hemsireleri_listele() if h.kullanici_adi == "selin")
        d.js("edit(" + str(selin.id) + "); true")
        form_kaydet(d, {"fAd": "Selin Yılmaz"})
        assert islem_sonucu(d) is None
        assert d.bekle("ME === 'Selin Yılmaz'")
        assert d.js("$('.profile .identity').textContent").startswith("Selin Yılmaz")
        # geri al (sonraki kontroller ve yatak adları için)
        d.js("edit(" + str(selin.id) + "); true")
        form_kaydet(d, {"fAd": "Selin Y."})
        assert islem_sonucu(d) is None

    def sayfa_yenilenince_degisiklik_duruyor():
        # Uygulamayı kapatıp açmanın benzeri: sayfa baştan yüklenir, yeniden giriş yapılır.
        d.pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open")
        d.js("go(2); true")
        assert d.bekle("kayit.hastalar.length") == 5
        assert "Düşük" in d.js("[...document.querySelectorAll('#view tr')].find(r => r.textContent.includes('Ege K.')).textContent")

    d.kontrol("Hastalar listesi veritabanından (5 hasta, Risk sütunu)", hastalar_listesi)
    d.kontrol("Yeni hasta formunda dolu yatak seçilemiyor", dolu_yatak_secilemez)
    d.kontrol("Hasta ekleme: veritabanı, liste, canlı takip ve Yataklar güncel", hasta_ekle)
    d.kontrol("Hasta düzenleme: risk değişiyor, yatış tarihi korunuyor", hasta_duzenle_tarih_korunur)
    d.kontrol("Uyarı kaydı olan hasta silinemiyor (mesaj pencerede)", uyarisi_olan_hasta_silinemez)
    d.kontrol("Hasta silme: veritabanından ve yataktan kalkıyor", hasta_sil)
    d.kontrol("Hemşire formu: parolasız ve aynı kullanıcı adı hata veriyor", hemsire_hatalari)
    d.kontrol("Hemşire ekleme: yeni hemşire giriş yapabiliyor", hemsire_ekle_ve_giris)
    d.kontrol("Yatağa atanmış hemşire ve oturumdaki hemşire silinemiyor", kullanilan_hemsire_ve_kendisi_silinemez)
    d.kontrol("Hemşire silme", hemsire_sil)
    d.kontrol("Kendi adını değiştirince profil kartı güncelleniyor", kendi_adini_degistirince_profil_guncellenir)
    d.kontrol("Sayfa yeniden yüklenince değişiklik duruyor (kalıcılık)", sayfa_yenilenince_degisiklik_duruyor)


def adim4_kontrolleri(d, db, pencere):
    from datetime import datetime

    def yeniden_ac_ve_gir():
        pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open")

    def seed_uyarisi_ekranda():
        uyari = db.bekleyen_uyarilar()[0]  # seed: 201/A
        assert d.bekle("!!S.alarms['201A']")
        alarm = json.loads(d.js("JSON.stringify(S.alarms['201A'])"))
        assert alarm["uyariId"] == uyari["id"], alarm
        beklenen_ms = datetime.fromisoformat(uyari["olusma_zamani"]).timestamp() * 1000
        assert abs(alarm["start"] - beklenen_ms) < 1000, (alarm["start"], beklenen_ms)
        assert alarm["at"] == uyari["olusma_zamani"][11:19]
        # sayaç veritabanındaki zamandan işliyor: seed uyarısı en az 20 sn önce açıldı
        assert d.js("elapsed('201A')") >= 20

    def ekranda_alarm_gorunuyor():
        d.js("go(1); true")
        assert d.bekle("document.body.classList.contains('warn')")
        assert d.bekle("document.querySelectorAll('#view .is-alarm').length") == 1

    def kullanici_degisince_tekrar_yuklenmiyor():
        d.js("document.querySelector('.profile').click(); true")
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "emre", "demo1234")
        assert d.bekle("!dlg.open")
        d.bekle("ME === 'Emre D.'")
        assert d.js("Object.keys(S.alarms).length") == 1

    def yeni_uyari_yeniden_acinca_geliyor():
        # 202/B için veritabanında yeni bir bekleyen uyarı aç (sensör thread'inin yapacağı gibi)
        yeni_id = db.uyari_olustur(db.yatak_bul("202", "B")["id"])
        yeniden_ac_ve_gir()
        assert d.bekle("Object.keys(S.alarms).length === 2")
        assert d.js("S.alarms['202B'].uyariId") == yeni_id
        # en eski üstte: 201/A önce açıldı
        assert d.js("S.alarms['201A'].start < S.alarms['202B'].start") is True

    def mudahale_edilen_uyari_gelmiyor():
        # 201/A veritabanında kapatılırsa (Oğuz'un bağlayacağı akış) açılışta gelmemeli
        selin = next(h for h in db.hemsireleri_listele() if h.kullanici_adi == "selin")
        db.mudahale_edildi(db.bekleyen_uyarilar()[0]["id"], selin.id)
        yeniden_ac_ve_gir()
        assert d.bekle("Object.keys(S.alarms).length === 1")
        assert d.js("Object.keys(S.alarms)[0]") == "202B"

    d.kontrol("Seed'deki 201/A uyarısı açılışta geliyor (id ve zaman veritabanından)", seed_uyarisi_ekranda)
    d.kontrol("Canlı takipte alarm görünüyor (kırmızı zemin, alarm kartı)", ekranda_alarm_gorunuyor)
    d.kontrol("Kullanıcı değişince uyarılar ikinci kez yüklenmiyor", kullanici_degisince_tekrar_yuklenmiyor)
    d.kontrol("Veritabanına yeni uyarı eklenince yeniden açılışta geliyor", yeni_uyari_yeniden_acinca_geliyor)
    d.kontrol("Veritabanında kapatılan uyarı yeniden açılışta gelmiyor", mudahale_edilen_uyari_gelmiyor)


def uyari_zinciri_kontrolleri(d, db, pencere):
    """Sensör alarmı -> veritabanı kaydı -> müdahale -> sonuç -> yeniden açılış.

    Sensör kodu (usbSample) hasta kalkınca raise('201A', true) çağırır; burada aynı
    çağrı elle yapılır. Kart bağlı olmadığı için alarmCommand Arduino'ya bir şey göndermez.
    """
    def yatak_uyarilari(oda, yatak):
        yatak_id = db.yatak_bul(oda, yatak)["id"]
        with db._baglan() as b:
            return b.execute("SELECT * FROM uyari WHERE yatak_id = ? ORDER BY id", (yatak_id,)).fetchall()

    def yeniden_ac_ve_gir():
        pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open")
        d.bekle("kayit.yataklar.length > 0")

    def sonuc_formunu_doldur(neden, yaralanma=None, hekim=False, notu=""):
        kod = ("document.querySelector('#whyForm input[name=why][value=" + neden + "]').checked = true;"
               " whyChanged(); const f = $('#whyForm');")
        if yaralanma:
            kod += " f.injury.value = " + json.dumps(yaralanma) + "; f.doctor.checked = " + json.dumps(hekim) + ";"
        kod += " f.note.value = " + json.dumps(notu) + "; saveOutcome(history.indexOf(S.fresh)); true"
        d.js(kod)

    durum = {}

    def sensor_alarmi_kayit_aciyor():
        onceki = len(yatak_uyarilari("201", "B"))
        d.js("raise('201B', true); true")
        uyari_id = d.bekle("S.alarms['201B'] && S.alarms['201B'].uyariId")
        uyari = db.uyari_getir(uyari_id)
        assert uyari["durum"] == "bekliyor" and uyari["hasta_ad"] == "Ege K.", dict(uyari)
        assert len(yatak_uyarilari("201", "B")) == onceki + 1
        durum["id"] = uyari_id

    def mudahale_veritabanina_yaziliyor():
        d.js("resolve('201B'); true")
        assert d.bekle("dlg.open && !!document.getElementById('whyForm')")  # "Ne oldu?" formu
        d.bekle("true")
        for _ in range(50):
            uyari = db.uyari_getir(durum["id"])
            if uyari["durum"] == "mudahale_edildi":
                break
            d.js("true")
        assert uyari["durum"] == "mudahale_edildi", dict(uyari)
        assert uyari["hemsire_ad"] == "Selin Y." and uyari["mudahale_zamani"]

    def sonuc_veritabanina_yaziliyor():
        sonuc_formunu_doldur("dusme", "hafif", True, "Test notu")
        for _ in range(50):
            uyari = db.uyari_getir(durum["id"])
            if uyari["sonuc"]:
                break
            d.js("true")
        assert (uyari["sonuc"], uyari["yaralanma"], uyari["hekime_bildirildi"], uyari["not_metni"]) == \
            ("dusme", "hafif", 1, "Test notu"), dict(uyari)

    def mudahale_edilen_yeniden_acilista_gelmiyor():
        yeniden_ac_ve_gir()
        alarmlar = json.loads(d.js("JSON.stringify(Object.keys(S.alarms))"))
        assert "201B" not in alarmlar, alarmlar
        # Bildirilen hata: bekleyen 202B arayüzden kapatılınca bir daha gelmemeli
        assert alarmlar == ["202B"], alarmlar
        d.js("resolve('202B'); true")
        sonuc_formunu_doldur("tuvalet")
        d.bekle("!dlg.open")
        for _ in range(50):
            if not db.bekleyen_uyarilar():
                break
            d.js("true")
        yeniden_ac_ve_gir()
        d.bekle("true")
        assert d.js("Object.keys(S.alarms).length") == 0
        assert db.bekleyen_uyarilar() == []

    def hizli_mudahalede_kayit_kaybolmuyor():
        # id Python'dan gelmeden "Müdahale edildi"ye basılır ve sonuç kaydedilir (aynı anda)
        onceki = len(yatak_uyarilari("201", "B"))
        d.js("raise('201B', true); resolve('201B'); true")
        sonuc_formunu_doldur("su")
        for _ in range(50):
            satirlar = yatak_uyarilari("201", "B")
            if len(satirlar) == onceki + 1 and satirlar[-1]["sonuc"]:
                break
            d.js("true")
        son = satirlar[-1]
        assert len(satirlar) == onceki + 1, "kayıt açılmadı ya da iki kez açıldı"
        assert (son["durum"], son["sonuc"]) == ("mudahale_edildi", "su"), dict(son)
        assert db.bekleyen_uyarilar() == []

    def uzak_mudahale_dogru_hemsireye_yaziliyor():
        # Oturumda Selin var, uyarıyı başka bilgisayardan Emre kapatıyor
        d.js("raise('201B'); true")
        uyari_id = d.bekle("S.alarms['201B'] && S.alarms['201B'].uyariId")
        d.js("uzakUyari(JSON.stringify({tur: 'kapat', yatak: '201B', kim: 'Emre D.'})); true")
        for _ in range(50):
            uyari = db.uyari_getir(uyari_id)
            if uyari["durum"] == "mudahale_edildi":
                break
            d.js("true")
        assert uyari["durum"] == "mudahale_edildi", dict(uyari)
        assert uyari["hemsire_ad"] == "Emre D.", dict(uyari)

    d.kontrol("Sensör alarmı (raise) veritabanında uyarı açıyor", sensor_alarmi_kayit_aciyor)
    d.kontrol("Müdahale edildi (resolve) veritabanına yazılıyor, hemşire Selin", mudahale_veritabanina_yaziliyor)
    d.kontrol("Ne oldu? formu (saveOutcome) veritabanına yazılıyor", sonuc_veritabanina_yaziliyor)
    d.kontrol("Müdahale edilen uyarı yeniden açılışta gelmiyor (bildirilen hata)", mudahale_edilen_yeniden_acilista_gelmiyor)
    d.kontrol("Hızlı müdahalede (id gelmeden) kayıt ve sonuç kaybolmuyor", hizli_mudahalede_kayit_kaybolmuyor)
    d.kontrol("Başka bilgisayardan yapılan müdahale o hemşire adına yazılıyor", uzak_mudahale_dogru_hemsireye_yaziliyor)


class KayitciKanal:
    """Ortak kanal yerine geçer: gönderilenleri saklar, internete çıkmaz."""

    def __init__(self):
        self.gonderilenler = []

    def gonder(self, tur, yatak, kim=""):
        self.gonderilenler.append((tur, yatak, kim))


def acik_karar_kontrolleri(d, db, pencere):
    """PLAN.md'deki açık kararlar: Diğer notu (4c), kalıcı eşikler ve kritik çağrı (4b), roller (10)."""

    def oturum_ac(kullanici):
        pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, kullanici, "demo1234")
        assert d.bekle("!dlg.open")
        d.bekle("kayit.yataklar.length > 0")

    def bekle_db(kosul):
        for _ in range(50):
            deger = kosul()
            if deger:
                return deger
            d.js("true")
        return kosul()

    def diger_secilince_not_zorunlu():
        oturum_ac("selin")
        d.js("raise('201B', true); resolve('201B'); true")
        assert d.bekle("dlg.open && !!document.getElementById('whyForm')")
        d.js("document.querySelector('#whyForm input[name=why][value=diger]').checked = true; whyChanged(); true")
        assert d.js("$('#whySave').disabled") is True, "not yokken kaydedilebiliyor"
        assert "zorunlu" in d.js("$('#notZorunlu').textContent")
        d.js("$('#whyForm').note.value = 'Pencereyi açmak istedi'; whyChanged(); true")
        assert d.js("$('#whySave').disabled") is False
        d.js("$('#whySave').click(); true")
        uyari = bekle_db(lambda: next((u for u in db.uyari_gecmisi(limit=1) if u["sonuc"] == "diger"), None))
        assert uyari and uyari["not_metni"] == "Pencereyi açmak istedi", uyari and dict(uyari)

    def esikler_kalici():
        d.js("go(6); setGoal('fast', 20); true")
        assert bekle_db(lambda: db.esikleri_getir() == (20, 45))
        oturum_ac("selin")
        assert d.bekle("S.fast === 20 && S.crit === 45")
        d.js("setGoal('fast', 15); true")
        assert bekle_db(lambda: db.esikleri_getir() == (15, 45))

    def kritik_esikte_ekibe_cagri():
        kanal = KayitciKanal()
        pencere.kopru.kanal = kanal
        try:
            d.js("raise('201B', true); S.alarms['201B'].start -= 50000; true")
            assert d.bekle("S.alarms['201B'].kritikPaylasildi"), "kritik paylaşılmadı"
            d._dongu_bekle(lambda bitir: QTimer.singleShot(300, lambda: bitir(None)), 1)  # birkaç tick daha
            assert ("kritik", "201B", "Selin Y.") in kanal.gonderilenler, kanal.gonderilenler
            assert kanal.gonderilenler.count(("kritik", "201B", "Selin Y.")) == 1, "birden fazla gönderildi"
            d.js("resolve('201B'); true")
            assert d.bekle("dlg.open && !!document.getElementById('whyForm')")
            d.js("document.querySelector('#whyForm input[name=why][value=su]').checked = true;"
                 " whyChanged(); $('#whySave').click(); true")
            assert bekle_db(lambda: db.bekleyen_uyarilar() == [])
        finally:
            pencere.kopru.kanal = None

    def gelen_kritik_cagri_gosteriliyor():
        onceki = len(db.uyari_gecmisi(limit=1000))
        d.js("uzakUyari(JSON.stringify({tur: 'kritik', yatak: '203A', kim: 'Emre D.'})); true")
        assert d.bekle("S.alarms['203A'] && S.alarms['203A'].kritik"), "alarm açılmadı"
        seviye = d.js("level(elapsed('203A'))")
        assert seviye == "crit", seviye
        bildirim = d.js("$('#toast').textContent")
        assert "kritik" in bildirim, bildirim
        d.js("uzakUyari(JSON.stringify({tur: 'kapat', yatak: '203A', kim: 'Emre D.'})); true")
        assert d.bekle("!S.alarms['203A']"), "alarm kapanmadı"
        assert db.bekleyen_uyarilar() == [], [dict(u) for u in db.bekleyen_uyarilar()]
        assert len(db.uyari_gecmisi(limit=1000)) == onceki, "uzak uyarı kayıt açtı"

    def yonetici_profili():
        assert d.js("$('.profile .identity').textContent") == "Selin Y.Yönetici · Gündüz"
        d.js("go(3); true")
        assert d.js("!!document.querySelector('#view .card-head .btn-main')"), "Yeni kayıt yok"
        assert d.js("!!document.getElementById('esikNot')") is False

    def hemsire_yetkisi_sinirli():
        oturum_ac("emre")
        assert d.js("$('.profile .identity').textContent") == "Emre D.Hemşire · Gündüz"
        d.js("go(3); true")
        assert d.js("!!document.querySelector('#view .card-head .btn-main')") is False, "Yeni kayıt görünüyor"
        assert d.js("document.querySelectorAll('#view .btn-danger').length") == 0, "Sil görünüyor"
        duzenle = json.loads(d.js("JSON.stringify([...document.querySelectorAll('#view tr[data-id]')]"
                                  ".filter(r => r.querySelector('button')).map(r => +r.dataset.id))"))
        emre = next(h for h in db.hemsireleri_listele() if h.kullanici_adi == "emre")
        assert duzenle == [emre.id], duzenle
        d.js("go(6); true")
        assert d.js("document.querySelector('input[aria-label^=\\'Kritik eşik\\']').disabled") is True
        assert d.js("!!document.getElementById('esikNot')")
        oturum_ac("selin")  # sonraki adımlar için

    d.kontrol("Diğer seçilince not yazılmadan kaydedilemiyor", diger_secilince_not_zorunlu)
    d.kontrol("Eşikler veritabanında kalıcı (yeniden açılınca duruyor)", esikler_kalici)
    d.kontrol("Kritik eşik aşılınca ekibe bir kez kritik çağrısı gidiyor", kritik_esikte_ekibe_cagri)
    d.kontrol("Başka bilgisayardan gelen kritik çağrı kritik olarak gösteriliyor", gelen_kritik_cagri_gosteriliyor)
    d.kontrol("Yönetici: profilde Yönetici, hemşire ekleyebiliyor", yonetici_profili)
    d.kontrol("Hemşire: ekleyemiyor, silemiyor, yalnızca kendini düzenliyor, eşik kilitli", hemsire_yetkisi_sinirli)


class SahteKart:
    """Arduino yerine geçer: 0,1 saniyede bir `satir`ı gönderir, gelen komutları saklar."""

    def __init__(self):
        self.satir = "D,12.0"
        self.komutlar = []

    def readline(self):
        time.sleep(0.1)
        return (self.satir + "\n").encode("ascii") if self.satir else b""

    def write(self, veri):
        self.komutlar.append(veri.decode("ascii").strip())

    def flush(self):
        pass

    def close(self):
        pass


def takip_kontrolleri(d, db, pencere):
    """Sahte kart -> TakipYoneticisi -> arayüzde alarm -> müdahale -> yeniden izleme."""
    kart = SahteKart()
    pencere.kopru._seri_ac = lambda ad, hiz: kart

    def kart_baglaniyor():
        pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open && kayit.yataklar.length > 0")
        d.js("for (const k of Object.keys(S.alarms)) { resolve(k); dlg.close() } true")
        assert kopru_cagir(d, "arduino_bagla", "TEST")["ok"]
        d.js("toggleUsbKopru(); true")  # köprü zaten bağlı, arayüz aynı bağlantıyı kullanır
        assert d.bekle("usb.armed")  # hasta yatakta görüldü
        assert d.js("Object.keys(S.alarms).length") == 0

    def hasta_kalkinca_alarm():
        kart.satir = "D,80.0"
        assert d.bekle("S.alarms['201A'] && S.alarms['201A'].sensor && S.alarms['201A'].uyariId")
        assert d.bekle("usb.durum === 'alarm'")
        assert kart.komutlar[-1] == "A1", kart.komutlar
        assert len(db.bekleyen_uyarilar()) == 1

    def donunce_alarm_suruyor():
        kart.satir = "D,12.0"
        bitis = time.monotonic() + 2
        while time.monotonic() < bitis:
            d.bekle("true")
            assert d.js("!!S.alarms['201A']")

    def mudahale_kapatiyor():
        d.js("resolve('201A'); dlg.close(); true")
        assert d.bekle("usb.durum === 'izleniyor' && usb.armed")
        assert kart.komutlar[-1] == "A0", kart.komutlar
        assert db.bekleyen_uyarilar() == []

    def ariza_ve_baglanti_ayri():
        kart.satir = "D,-1"
        assert d.bekle("document.querySelector('[data-usb]').textContent.includes('Sensör arızası')")
        kart.satir = ""
        assert d.bekle("document.querySelector('[data-usb]').textContent.includes('Bağlantı yok')")
        assert d.js("Object.keys(S.alarms).length") == 0
        kopru_cagir(d, "arduino_kes")

    def gecmis_veritabanindan():
        pencere.reload()
        assert d.sayfa_yuklensin()
        assert d.bekle("dlg.open && !!document.getElementById('girisSifre')")
        giris_formu_doldur(d, "selin", "demo1234")
        assert d.bekle("!dlg.open && kayit.yataklar.length > 0")
        kayitlar = db.uyari_gecmisi()
        assert d.js("history.map(h => h.uyariId).join()") == ",".join(str(u["id"]) for u in kayitlar)
        d.js("go(5); true")
        assert d.js("document.querySelectorAll('.log tr:not(.pending) td:first-child').length") == len(kayitlar)
        d.js("go(0); true")
        assert "NaN" not in d.js("view.textContent")

    def gecmis_bosken_hata_yok():
        d.js("gecmisiYukle([]); go(0); true")
        metin = d.js("view.textContent")
        assert "NaN" not in metin and "Infinity" not in metin

    d.kontrol("Arduino bağlanınca hasta yatakta görülüyor", kart_baglaniyor)
    d.kontrol("Hasta kalkınca TakipYoneticisi alarm açıyor (ekran, kayıt, buzzer)", hasta_kalkinca_alarm)
    d.kontrol("Hasta dönse de alarm açık kalıyor", donunce_alarm_suruyor)
    d.kontrol("Müdahale alarmı kapatıyor, izleme yeniden başlıyor", mudahale_kapatiyor)
    d.kontrol("Sensör arızası ile bağlantı kopması ayrı gösteriliyor", ariza_ve_baglanti_ayri)
    d.kontrol("Geçmiş ve genel bakış veritabanındaki kayıtları gösteriyor", gecmis_veritabanindan)
    d.kontrol("Kayıt yokken genel bakış bozulmuyor", gecmis_bosken_hata_yok)


def main():
    app = QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as klasor:
        db = Veritabani(Path(klasor) / "duman.db")
        ornek_verileri_ekle(db)
        pencere = pencere_olustur(db)
        d = ArayuzDenetci(pencere)
        print("Sayfa yükleniyor...")
        assert d.sayfa_yuklensin(), "sayfa yüklenemedi"

        print("Adım 1: köprü")
        adim1_kontrolleri(d)
        print("Adım 2: giriş")
        adim2_kontrolleri(d, pencere)
        print("Adım 3: hasta ve hemşire kayıtları")
        adim3_kontrolleri(d, db)
        print("Adım 4: açılışta bekleyen uyarılar")
        adim4_kontrolleri(d, db, pencere)
        print("Uyarı zinciri: sensör alarmı -> müdahale -> sonuç -> yeniden açılış")
        uyari_zinciri_kontrolleri(d, db, pencere)
        print("Açık kararlar: Diğer notu, kalıcı eşikler, kritik çağrı, roller")
        acik_karar_kontrolleri(d, db, pencere)
        print("Yataktan çıkış kararı (TakipYoneticisi)")
        takip_kontrolleri(d, db, pencere)

        print(f"\nSonuç: {d.gecen} geçti, {d.kalan} kaldı")
        pencere.close()
        pencere.deleteLater()
        app.processEvents()
    return 0 if d.kalan == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
