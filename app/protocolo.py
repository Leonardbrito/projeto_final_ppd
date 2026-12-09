"""Protocolo do chat sobre TCP.

O TCP entrega um fluxo contínuo de bytes, sem noção de "mensagem". Por isso
cada mensagem é um objeto JSON em UMA linha: o '\\n' marca onde ela termina.

Tipos:
  cliente -> espião:  entrar {nome} | msg {texto}
  espião -> cliente:  msg {de, texto, hora} | sistema {texto}
                      usuarios {lista} | erro {texto}
"""
import json
import socket

PORTA_CHAT = 5000
TAMANHO_MAXIMO = 64 * 1024  # bytes por linha


def enviar(sock: socket.socket, dados: dict) -> None:
    linha = json.dumps(dados, ensure_ascii=False) + "\n"
    sock.sendall(linha.encode("utf-8"))


def receber(sock: socket.socket):
    """Gera um dicionário por mensagem, até a conexão ser encerrada."""
    with sock.makefile("rb") as arquivo:
        while True:
            linha = arquivo.readline(TAMANHO_MAXIMO)
            if not linha.endswith(b"\n"):
                return  # conexão fechada (ou linha grande demais)
            dados = json.loads(linha.decode("utf-8"))
            if isinstance(dados, dict):
                yield dados


def encerrar(sock: socket.socket) -> None:
    """Fecha o socket, desbloqueando threads paradas em recv/accept."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    sock.close()
