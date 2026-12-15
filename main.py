"""MediSense arayüz önizlemesi. Yerel HTML dosyasını Qt penceresinde gösterir."""
from pathlib import Path
import sys

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = QWebEngineView()
    window.setWindowTitle("MediSense • Hasta yatak takibi | Demo")
    window.resize(1360, 810)
    window.load(QUrl.fromLocalFile(str(Path(__file__).resolve().with_name("MediSense.html"))))
    window.show()
    sys.exit(app.exec())
