"""Acesso ao MOM (RabbitMQ): nomes do tópico, publicação e topologia."""
import json

import pika

TOPICO = "chat.monitoramento"    # exchange do tipo 'topic'
CHAVE = "alerta.suspeito"        # routing key usada na publicação
PADRAO = "alerta.#"              # o que os mediadores assinam
FILA_PADRAO = "mediador"
PORTA_AMQP = 5672
PORTA_RPC = 8000


def conectar(host: str, porta: int = PORTA_AMQP,
             usuario: str = "ppd", senha: str = "ppd"):
    return pika.BlockingConnection(pika.ConnectionParameters(
        host=host, port=porta,
        credentials=pika.PlainCredentials(usuario, senha),
        socket_timeout=5, blocked_connection_timeout=10))


def declarar(canal, mediador: str) -> str:
    """Cria (se não existirem) o tópico e a fila durável de um mediador."""
    fila = f"fila.{mediador}"
    canal.exchange_declare(TOPICO, exchange_type="topic", durable=True)
    canal.queue_declare(fila, durable=True)
    canal.queue_bind(fila, TOPICO, routing_key=PADRAO)
    return fila


def publicar(host: str, notificacao: dict) -> None:
    conexao = conectar(host)
    try:
        canal = conexao.channel()
        # Garante a fila padrão: o alerta fica guardado mesmo que o
        # mediador ainda não tenha sido aberto
        declarar(canal, FILA_PADRAO)
        canal.confirm_delivery()  # o broker confirma que recebeu
        canal.basic_publish(
            TOPICO, CHAVE,
            json.dumps(notificacao, ensure_ascii=False).encode("utf-8"),
            pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent))  # grava em disco
    finally:
        conexao.close()
