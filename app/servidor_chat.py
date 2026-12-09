"""Servidor de sockets do Espião: todo o chat passa por aqui."""
import socket
import threading
from datetime import datetime

from . import protocolo


class ServidorChat:
    def __init__(self, ao_mensagem, ao_usuarios, ao_log):
        # Funções chamadas a partir das threads de rede
        self.ao_mensagem = ao_mensagem  # (nome, texto, hora)
        self.ao_usuarios = ao_usuarios  # (lista de nomes)
        self.ao_log = ao_log            # (texto)
        self._servidor = None
        self._clientes: dict[str, socket.socket] = {}
        # Várias threads acessam a lista de clientes e escrevem nos sockets
        self._trava = threading.Lock()

    def iniciar(self, porta: int) -> None:
        # 0.0.0.0 aceita conexões vindas de outras máquinas
        self._servidor = socket.create_server(("0.0.0.0", porta))
        threading.Thread(target=self._aceitar, args=(self._servidor,),
                         daemon=True).start()

    def parar(self) -> None:
        if self._servidor:
            protocolo.encerrar(self._servidor)
            self._servidor = None
        with self._trava:
            for sock in self._clientes.values():
                protocolo.encerrar(sock)

    def _aceitar(self, servidor) -> None:
        while True:
            try:
                sock, endereco = servidor.accept()
            except OSError:
                return  # servidor parado
            threading.Thread(target=self._atender, args=(sock, endereco),
                             daemon=True).start()

    def _atender(self, sock, endereco) -> None:
        """Uma thread por usuário conectado."""
        nome = None
        try:
            mensagens = protocolo.receber(sock)
            primeira = next(mensagens, {})
            pedido = str(primeira.get("nome", "")).strip()[:30]
            if primeira.get("tipo") != "entrar" or not pedido:
                return
            with self._trava:
                repetido = pedido in self._clientes
                if not repetido:
                    self._clientes[pedido] = sock
            if repetido:
                protocolo.enviar(sock, {"tipo": "erro",
                                        "texto": "Esse nome já está em uso."})
                return
            nome = pedido
            self.ao_log(f"{nome} conectou de {endereco[0]}:{endereco[1]}")
            self._anunciar(f"{nome} entrou no chat")

            for dados in mensagens:
                texto = str(dados.get("texto", "")).strip()
                if dados.get("tipo") != "msg" or not texto:
                    continue
                hora = datetime.now().strftime("%H:%M:%S")
                # 1) entrega a todos  2) o espião inspeciona
                self._difundir({"tipo": "msg", "de": nome,
                                "texto": texto, "hora": hora})
                self.ao_mensagem(nome, texto, hora)
        except (OSError, ValueError):
            pass  # conexão caiu ou dados inválidos
        finally:
            protocolo.encerrar(sock)
            if nome:
                with self._trava:
                    self._clientes.pop(nome, None)
                self.ao_log(f"{nome} desconectou")
                self._anunciar(f"{nome} saiu do chat")

    def _anunciar(self, texto: str) -> None:
        with self._trava:
            nomes = sorted(self._clientes)
        self._difundir({"tipo": "sistema", "texto": texto})
        self._difundir({"tipo": "usuarios", "lista": nomes})
        self.ao_usuarios(nomes)

    def _difundir(self, dados: dict) -> None:
        with self._trava:
            for sock in self._clientes.values():
                try:
                    protocolo.enviar(sock, dados)
                except OSError:
                    pass  # a thread daquele cliente cuida da remoção
