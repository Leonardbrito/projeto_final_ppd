"""Interface do usuário comum do chat."""
import socket
import threading
from html import escape

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPushButton, QSpinBox, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import protocolo


class JanelaUsuario(QWidget):
    # Threads de rede não podem mexer na tela: avisam por sinais do Qt
    recebido = Signal(object)
    conectado = Signal(object)
    falhou = Signal(str)
    desconectado = Signal(object)

    def __init__(self):
        super().__init__()
        self.sock = None
        self.setWindowTitle("Chat - Usuário")
        self.resize(720, 500)

        self.nome = QLineEdit(placeholderText="Seu nome")
        self.host = QLineEdit("127.0.0.1")
        self.porta = QSpinBox(minimum=1, maximum=65535,
                              value=protocolo.PORTA_CHAT)
        self.botao_conectar = QPushButton("Conectar")
        self.status = QLabel("Desconectado")
        self.conversa = QTextBrowser()
        self.usuarios = QListWidget(maximumWidth=170)
        self.entrada = QLineEdit(placeholderText="Digite sua mensagem")
        self.botao_enviar = QPushButton("Enviar")

        topo = QHBoxLayout()
        for item in (self.nome, QLabel("Servidor"), self.host, self.porta,
                     self.botao_conectar):
            topo.addWidget(item)
        meio = QHBoxLayout()
        meio.addWidget(self.conversa)
        meio.addWidget(self.usuarios)
        base = QHBoxLayout()
        base.addWidget(self.entrada)
        base.addWidget(self.botao_enviar)
        layout = QVBoxLayout(self)
        layout.addLayout(topo)
        layout.addLayout(meio)
        layout.addLayout(base)
        layout.addWidget(self.status)

        self.botao_conectar.clicked.connect(self.alternar_conexao)
        self.botao_enviar.clicked.connect(self.enviar)
        self.entrada.returnPressed.connect(self.enviar)
        self.nome.returnPressed.connect(self.alternar_conexao)
        self.recebido.connect(self.tratar)
        self.conectado.connect(self.ao_conectar)
        self.falhou.connect(self.ao_falhar)
        self.desconectado.connect(self.ao_desconectar)
        self._habilitar(False)

    def _habilitar(self, ligado: bool) -> None:
        for item in (self.nome, self.host, self.porta):
            item.setEnabled(not ligado)
        self.entrada.setEnabled(ligado)
        self.botao_enviar.setEnabled(ligado)
        self.botao_conectar.setEnabled(True)
        self.botao_conectar.setText("Sair" if ligado else "Conectar")

    def alternar_conexao(self) -> None:
        if self.sock:
            protocolo.encerrar(self.sock)
            return
        nome = self.nome.text().strip()
        if not nome or not self.botao_conectar.isEnabled():
            self.status.setText("Informe seu nome.")
            return
        self.botao_conectar.setEnabled(False)
        self.status.setText("Conectando...")
        threading.Thread(
            target=self._rede,
            args=(self.host.text().strip(), self.porta.value(), nome),
            daemon=True).start()

    def _rede(self, host, porta, nome) -> None:
        """Roda em outra thread: conecta e fica recebendo."""
        try:
            sock = socket.create_connection((host, porta), timeout=5)
            sock.settimeout(None)
            protocolo.enviar(sock, {"tipo": "entrar", "nome": nome})
        except OSError as erro:
            self.falhou.emit(f"Não foi possível conectar: {erro}")
            return
        self.conectado.emit(sock)
        try:
            for dados in protocolo.receber(sock):
                self.recebido.emit(dados)
        except (OSError, ValueError):
            pass
        self.desconectado.emit(sock)

    def ao_conectar(self, sock) -> None:
        self.sock = sock
        self.conversa.clear()
        self._habilitar(True)
        self.status.setText("Conectado")
        self.entrada.setFocus()

    def ao_falhar(self, texto: str) -> None:
        self._habilitar(False)
        self.status.setText(texto)

    def ao_desconectar(self, sock) -> None:
        sock.close()
        self.sock = None
        self.usuarios.clear()
        self._habilitar(False)
        if not self.status.text().startswith("Erro"):
            self.status.setText("Desconectado")

    def tratar(self, dados: dict) -> None:
        tipo = dados.get("tipo")
        if tipo == "msg":
            proprio = dados["de"] == self.nome.text().strip()
            cor = "#2563eb" if proprio else "#059669"
            # escape(): o texto de outro usuário não é interpretado como HTML
            self.conversa.append(
                f"<span style='color:gray'>{escape(dados['hora'])}</span> "
                f"<b style='color:{cor}'>{escape(dados['de'])}:</b> "
                f"{escape(dados['texto'])}")
        elif tipo == "sistema":
            self.conversa.append(
                f"<i style='color:gray'>{escape(dados['texto'])}</i>")
        elif tipo == "usuarios":
            self.usuarios.clear()
            self.usuarios.addItems(dados["lista"])
        elif tipo == "erro":
            self.status.setText(f"Erro: {dados['texto']}")

    def enviar(self) -> None:
        texto = self.entrada.text().strip()
        if not texto or not self.sock:
            return
        try:
            protocolo.enviar(self.sock, {"tipo": "msg", "texto": texto[:2000]})
            self.entrada.clear()
        except OSError as erro:
            self.status.setText(f"Erro ao enviar: {erro}")

    def closeEvent(self, evento) -> None:
        if self.sock:
            protocolo.encerrar(self.sock)
        super().closeEvent(evento)
