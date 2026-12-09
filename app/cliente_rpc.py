"""Lado cliente do RPC (usado pelo Espião), sem travar a interface."""
import queue
import threading
import xmlrpc.client


class _ComTimeout(xmlrpc.client.Transport):
    def make_connection(self, host):
        conexao = super().make_connection(host)
        conexao.timeout = 8
        return conexao


class PublicadorRPC:
    """Fila local + thread: se o MOM cair, o alerta é reenviado depois."""

    def __init__(self, ao_status):
        self.url = ""
        self.ao_status = ao_status  # (texto, ok)
        self._fila: queue.Queue = queue.Queue()
        threading.Thread(target=self._trabalhar, daemon=True).start()

    def publicar(self, notificacao: dict) -> None:
        self._fila.put(notificacao)

    def _trabalhar(self) -> None:
        espera = threading.Event()
        while True:
            notificacao = self._fila.get()
            while True:
                try:
                    with xmlrpc.client.ServerProxy(
                            self.url, transport=_ComTimeout()) as remoto:
                        remoto.publicar(notificacao)  # chamada remota
                    self.ao_status(
                        f"Alerta de {notificacao['usuario']} entregue ao MOM",
                        True)
                    break
                except Exception as erro:  # rede, Fault, URL inválida...
                    self.ao_status(
                        f"Falha no RPC ({erro}). Nova tentativa em 3 s", False)
                    espera.wait(3)
