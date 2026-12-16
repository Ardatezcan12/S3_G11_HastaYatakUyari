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

def kopru_cagir(d, cagri):
    """Sayfada yeni bir kanal açıp kopru.<cagri> çağırır, JSON cevabı sözlük olarak döndürür.

    Örnek: kopru_cagir(d, "giris('selin', 'demo1234')")
    """
    d.js("window.__dt = undefined; new QWebChannel(qt.webChannelTransport, function (ch) {"
         " ch.objects.kopru." + cagri.rstrip(")") + (", " if not cagri.endswith("()") else "")
         + "function (r) { window.__dt = r; }); }); true")
    return json.loads(d.bekle("window.__dt"))


def adim1_kontrolleri(d):
    def qwebchannel_yuklendi():
        assert d.js("typeof QWebChannel") == "function"

    def tasiyici_var():
        assert d.js("typeof qt !== 'undefined' && !!qt.webChannelTransport") is True

    def dogru_giris():
        cevap = kopru_cagir(d, "giris('selin', 'demo1234')")
        assert cevap["ok"] and cevap["veri"]["ad_soyad"] == "Selin Y.", cevap

    def yanlis_giris():
        cevap = kopru_cagir(d, "giris('selin', 'yanlis')")
        assert not cevap["ok"] and cevap["mesaj"] == "Kullanıcı adı veya parola hatalı.", cevap

    def baslangic_verisi():
        veri = kopru_cagir(d, "baslangic_verisi()")["veri"]
        assert len(veri["hastalar"]) == 5 and len(veri["bekleyen_uyarilar"]) == 1, veri

    d.kontrol("qwebchannel.js sayfaya yüklendi", qwebchannel_yuklendi)
    d.kontrol("Qt taşıyıcısı (qt.webChannelTransport) var", tasiyici_var)
    d.kontrol("JS'ten kopru.giris doğru bilgiyle çalışıyor", dogru_giris)
    d.kontrol("JS'ten kopru.giris yanlış bilgiye hata veriyor", yanlis_giris)
    d.kontrol("JS'ten kopru.baslangic_verisi örnek verileri getiriyor", baslangic_verisi)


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

        print(f"\nSonuç: {d.gecen} geçti, {d.kalan} kaldı")
        pencere.close()
        pencere.deleteLater()
        app.processEvents()
    return 0 if d.kalan == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
