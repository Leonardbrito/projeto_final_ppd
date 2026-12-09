"""Interface do Mediador: mostra as notificações que chegam do tópico."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import mom
from .assinante import Assinante


class JanelaMediador(QWidget):
    alerta = Signal(dict)
    situacao = Signal(str)

    def __init__(self):
        super().__init__()
        self.assinante = None
        self.setWindowTitle("Mediador - Notificações")
        self.resize(820, 460)

        self.host = QLineEdit("127.0.0.1")
        self.nome = QLineEdit(mom.FILA_PADRAO)
        self.botao = QPushButton("Assinar tópico")
        limpar = QPushButton("Limpar tela")
        topo = QHBoxLayout()
        for item in (QLabel("Máquina do MOM"), self.host,
                     QLabel("Nome do mediador"), self.nome,
                     self.botao, limpar):
            topo.addWidget(item)

        self.tabela = QTableWidget(0, 4)
        self.tabela.setHorizontalHeaderLabels(
            ["Hora", "Usuário", "Palavras", "Mensagem"])
        self.tabela.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setWordWrap(True)

        self.contador = QLabel("0 notificações")
        self.status = QLabel("Não inscrito")
        base = QHBoxLayout()
        base.addWidget(self.status, 1)
        base.addWidget(self.contador)
        layout = QVBoxLayout(self)
        layout.addLayout(topo)
        layout.addWidget(self.tabela)
        layout.addLayout(base)

        self.botao.clicked.connect(self.alternar)
        limpar.clicked.connect(self.limpar)
        self.alerta.connect(self.mostrar)
        self.situacao.connect(self.mostrar_situacao)

    def alternar(self) -> None:
        if self.assinante:
            self.assinante.parar()
            self.assinante = None
            self.status.setText("Não inscrito")
        else:
            nome = self.nome.text().strip() or mom.FILA_PADRAO
            self.assinante = Assinante(self.host.text().strip(), nome,
                                       self.alerta.emit, self.situacao.emit)
            self.status.setText("Conectando ao MOM...")
            self.assinante.start()
        self.botao.setText("Cancelar assinatura" if self.assinante
                           else "Assinar tópico")
        self.host.setEnabled(self.assinante is None)
        self.nome.setEnabled(self.assinante is None)

    def mostrar_situacao(self, texto: str) -> None:
        if self.assinante:  # ignora avisos atrasados após cancelar
            self.status.setText(texto)

    def mostrar(self, alerta: dict) -> None:
        linha = self.tabela.rowCount()
        self.tabela.insertRow(linha)
        valores = (alerta.get("hora", ""), alerta.get("usuario", ""),
                   ", ".join(alerta.get("palavras", [])),
                   alerta.get("texto", ""))
        for coluna, valor in enumerate(valores):
            item = QTableWidgetItem(str(valor))
            if coluna == 2:
                item.setForeground(QColor("#dc2626"))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter)
            self.tabela.setItem(linha, coluna, item)
        self.tabela.resizeRowToContents(linha)
        self.tabela.scrollToBottom()
        self.contador.setText(f"{linha + 1} notificações")
        QApplication.alert(self)  # chama atenção na barra de tarefas

    def limpar(self) -> None:
        self.tabela.setRowCount(0)
        self.contador.setText("0 notificações")

    def closeEvent(self, evento) -> None:
        if self.assinante:
            self.assinante.parar()
            self.assinante.join(2)
        super().closeEvent(evento)
