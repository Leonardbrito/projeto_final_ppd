"""Elementos visuais comuns às janelas."""
import sys

from PySide6.QtWidgets import QApplication

ESTILO = """
QWidget { font-size: 14px; }
QPushButton { padding: 6px 14px; border-radius: 5px;
              background: #2563eb; color: white; border: none; }
QPushButton:hover { background: #1d4ed8; }
QPushButton:disabled { background: #9ca3af; }
QLineEdit, QSpinBox { padding: 5px; }
QGroupBox { font-weight: bold; margin-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; }
"""


def executar(criar_janela) -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    janela = criar_janela()
    janela.show()
    sys.exit(app.exec())
