"""MediSense uygulamasını açar.

Arayüz (MediSense.html) Qt WebEngine penceresinde gösterilir. Kopru nesnesi
QWebChannel ile sayfaya "kopru" adıyla tanıtılır; arayüz veriyi oradan alır.
Çalıştırma: baslat.bat ya da  <venv python> main.py
"""
from pathlib import Path
import sys

from PySide6.QtCore import QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

from medisense.kayit import Veritabani
from medisense.kopru import Kopru
from medisense.ortak_kanal import OrtakUyariKanali

HTML_DOSYASI = Path(__file__).resolve().with_name("MediSense.html")


def pencere_olustur(veritabani, kanal=None):
    """Pencereyi kurar, köprüyü bağlar ve arayüzü yükler. Testler de bunu kullanır."""
    window = QWebEngineView()
    window.setWindowTitle("MediSense • Hasta yatak takibi | Demo")
    window.resize(1360, 810)

    # Köprü ve kanal pencereye bağlanır ki pencere açık kaldıkça silinmesinler.
    window.kopru = Kopru(veritabani, parent=window, kanal=kanal)
    window.kanal = QWebChannel(window.page())
    window.kanal.registerObject("kopru", window.kopru)
    window.page().setWebChannel(window.kanal)

    window.load(QUrl.fromLocalFile(str(HTML_DOSYASI)))
    return window


if __name__ == "__main__":
    app = QApplication(sys.argv)
    # Ortak uyarı kanalı: uyarılar ekipteki diğer bilgisayarlara da gider.
    # MEDISENSE_KANAL=kapali verilirse kanal açılmaz (internetsiz demo).
    kanal = OrtakUyariKanali.ortamdan()
    pencere = pencere_olustur(Veritabani(), kanal=kanal)
    if kanal is not None:
        kanal.baslat()
        app.aboutToQuit.connect(kanal.durdur)
    # Pencere kapanınca Arduino'nun alarmı kapatılır ve seri port bırakılır.
    app.aboutToQuit.connect(pencere.kopru.arduino_kes)
    pencere.show()
    sys.exit(app.exec())
