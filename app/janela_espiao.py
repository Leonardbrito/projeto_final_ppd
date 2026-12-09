"""Interface do Espião: servidor do chat, palavras suspeitas e alertas."""
from html import escape

from PySide6.QtCore import QSettings, Signal
from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QPushButton, QSpinBox,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import detector, mom, protocolo
from .cliente_rpc import PublicadorRPC
from .servidor_chat import ServidorChat

PALAVRAS_INICIAIS = ["bomba", "arma", "ataque", "senha", "roubo"]


class JanelaEspiao(QWidget):
    mensagem = Signal(str, str, str)
    lista_usuarios = Signal(list)
    log = Signal(str)
    status_rpc = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Espião - Monitor do Chat")
        self.resize(920, 600)
        self.config = QSettings("ifce-ppd", "espiao")
        self.servidor = None
        self.publicador = PublicadorRPC(self.status_rpc.emit)

        self.porta = QSpinBox(minimum=1, maximum=65535,
                              value=protocolo.PORTA_CHAT)
        self.url = QLineEdit(self.config.value(
            "url", f"http://127.0.0.1:{mom.PORTA_RPC}"))
        self.botao = QPushButton("Iniciar servidor")
        topo = QHBoxLayout()
        for item in (QLabel("Porta do chat"), self.porta,
                     QLabel("RPC do MOM"), self.url, self.botao):
            topo.addWidget(item)

        self.palavras = QListWidget()
        self.nova = QLineEdit(placeholderText="Nova palavra ou expressão")
        adicionar = QPushButton("Adicionar")
        remover = QPushButton("Remover selecionada")
        self.usuarios = QListWidget()
        lateral = QVBoxLayout()
        for titulo, itens in (
                ("Palavras suspeitas",
                 (self.palavras, self.nova, adicionar, remover)),
                ("Usuários conectados", (self.usuarios,))):
            grupo = QGroupBox(titulo)
            caixa = QVBoxLayout(grupo)
            for item in itens:
                caixa.addWidget(item)
            lateral.addWidget(grupo)

        self.conversa = QTextBrowser()
        grupo = QGroupBox("Mensagens interceptadas")
        QVBoxLayout(grupo).addWidget(self.conversa)
        meio = QHBoxLayout()
        meio.addWidget(grupo, 3)
        meio.addLayout(lateral, 1)

        self.status = QLabel("Servidor parado")
        self.status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(topo)
        layout.addLayout(meio)
        layout.addWidget(self.status)

        self.palavras.addItems(
            self.config.value("palavras", PALAVRAS_INICIAIS, type=list))
        self.botao.clicked.connect(self.alternar_servidor)
        adicionar.clicked.connect(self.adicionar_palavra)
        self.nova.returnPressed.connect(self.adicionar_palavra)
        remover.clicked.connect(self.remover_palavra)
        self.mensagem.connect(self.inspecionar)
        self.lista_usuarios.connect(self.mostrar_usuarios)
        self.log.connect(self.registrar)
        self.status_rpc.connect(self.mostrar_status_rpc)

    def alternar_servidor(self) -> None:
        if self.servidor:
            self.servidor.parar()
            self.servidor = None
            self.botao.setText("Iniciar servidor")
            self.status.setText("Servidor parado")
        else:
            servidor = ServidorChat(self.mensagem.emit,
                                    self.lista_usuarios.emit, self.log.emit)
            try:
                servidor.iniciar(self.porta.value())
            except OSError as erro:
                self.status.setText(f"Não foi possível iniciar: {erro}")
                return
            self.servidor = servidor
            self.publicador.url = self.url.text().strip()
            self.config.setValue("url", self.publicador.url)
            self.botao.setText("Parar servidor")
            self.status.setText(f"Escutando na porta {self.porta.value()}")
        self.porta.setEnabled(self.servidor is None)
        self.url.setEnabled(self.servidor is None)

    def lista_palavras(self) -> list[str]:
        return [self.palavras.item(i).text()
                for i in range(self.palavras.count())]

    def adicionar_palavra(self) -> None:
        palavra = self.nova.text().strip()
        existentes = map(detector.normalizar, self.lista_palavras())
        if palavra and detector.normalizar(palavra) not in existentes:
            self.palavras.addItem(palavra)
            self.config.setValue("palavras", self.lista_palavras())
        self.nova.clear()

    def remover_palavra(self) -> None:
        if self.palavras.currentRow() >= 0:
            self.palavras.takeItem(self.palavras.currentRow())
            self.config.setValue("palavras", self.lista_palavras())

    def inspecionar(self, nome: str, texto: str, hora: str) -> None:
        achadas = detector.encontrar(texto, self.lista_palavras())
        linha = (f"<span style='color:gray'>{hora}</span> "
                 f"<b>{escape(nome)}:</b> {escape(texto)}")
        if achadas:
            linha = (f"<span style='color:#dc2626'>&#9888; {linha} "
                     f"[{escape(', '.join(achadas))}]</span>")
            self.publicador.publicar({"usuario": nome, "texto": texto,
                                      "hora": hora, "palavras": achadas})
        self.conversa.append(linha)

    def mostrar_usuarios(self, nomes: list) -> None:
        self.usuarios.clear()
        self.usuarios.addItems(nomes)

    def registrar(self, texto: str) -> None:
        self.conversa.append(f"<i style='color:gray'>{escape(texto)}</i>")

    def mostrar_status_rpc(self, texto: str, ok: bool) -> None:
        self.status.setStyleSheet(f"color: {'#059669' if ok else '#dc2626'}")
        self.status.setText(texto)

    def closeEvent(self, evento) -> None:
        if self.servidor:
            self.servidor.parar()
        super().closeEvent(evento)
