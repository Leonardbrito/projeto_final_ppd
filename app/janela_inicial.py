"""Tela de escolha do papel (usada quando o programa é aberto sem opções)."""
import sys

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class JanelaInicial(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Monitoramento de Chat")
        self.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Abrir como:"))
        for texto, papel in (("Usuário do chat", "usuario"),
                             ("Espião", "espiao"),
                             ("Mediador", "mediador")):
            botao = QPushButton(texto)
            botao.clicked.connect(lambda _=False, p=papel: self.abrir(p))
            layout.addWidget(botao)

    def abrir(self, papel: str) -> None:
        # Cada papel é um processo separado, como no sistema distribuído
        QProcess.startDetached(sys.executable, [sys.argv[0], papel])
