"""Servidor XML-RPC que roda na máquina do MOM.

O Espião não fala AMQP: ele chama um procedimento remoto, e este processo
deposita a notificação no tópico do RabbitMQ.
"""
import argparse
from xmlrpc.server import SimpleXMLRPCServer

from . import mom


def main(argumentos=None) -> None:
    leitor = argparse.ArgumentParser(prog="mom", description=__doc__)
    leitor.add_argument("--porta", type=int, default=mom.PORTA_RPC)
    leitor.add_argument("--rabbit", default="localhost",
                        help="host do RabbitMQ")
    opcoes = leitor.parse_args(argumentos)

    def publicar(notificacao: dict) -> bool:
        mom.publicar(opcoes.rabbit, notificacao)  # erro vira Fault no cliente
        print(f"publicado no tópico: {notificacao}", flush=True)
        return True

    def ping() -> bool:
        mom.conectar(opcoes.rabbit).close()
        return True

    with SimpleXMLRPCServer(("0.0.0.0", opcoes.porta)) as servidor:
        servidor.register_function(publicar)
        servidor.register_function(ping)
        print(f"Servidor RPC na porta {opcoes.porta} "
              f"(RabbitMQ em {opcoes.rabbit}). Ctrl+C encerra.", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass
