"""Assinante do tópico (lado Subscriber do Publisher/Subscriber)."""
import json
import threading

from . import mom


class Assinante(threading.Thread):
    def __init__(self, host, nome, ao_alerta, ao_status):
        super().__init__(daemon=True)
        self.host, self.nome = host, nome
        self.ao_alerta = ao_alerta  # (dict)
        self.ao_status = ao_status  # (texto)
        self._parar = threading.Event()

    def parar(self) -> None:
        self._parar.set()

    def run(self) -> None:
        # A conexão do pika só pode ser usada pela thread que a criou
        while not self._parar.is_set():
            try:
                conexao = mom.conectar(self.host)
                try:
                    canal = conexao.channel()
                    fila = mom.declarar(canal, self.nome)
                    self.ao_status(f"Inscrito no tópico '{mom.TOPICO}'")
                    self._consumir(canal, fila)
                finally:
                    if conexao.is_open:
                        conexao.close()
            except Exception as erro:
                self.ao_status(f"Sem conexão com o MOM ({erro!r}). "
                               "Tentando novamente...")
                self._parar.wait(3)

    def _consumir(self, canal, fila) -> None:
        # O broker EMPURRA as mensagens; inactivity_timeout só permite
        # verificar de vez em quando se é para parar
        for metodo, _, corpo in canal.consume(fila, inactivity_timeout=0.5):
            if self._parar.is_set():
                return
            if metodo is None:
                continue
            try:
                alerta = json.loads(corpo)
                if isinstance(alerta, dict):
                    self.ao_alerta(alerta)
            except ValueError:
                pass
            # Só depois do ack o RabbitMQ apaga a mensagem da fila
            canal.basic_ack(metodo.delivery_tag)
