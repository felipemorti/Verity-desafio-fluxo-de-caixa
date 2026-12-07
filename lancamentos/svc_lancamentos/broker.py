"""Adaptador da fila (RabbitMQ) para publicar eventos."""
import logging

import pika

log = logging.getLogger("broker")

EXCHANGE = "lancamentos.eventos"
CHAVE_ROTEAMENTO = "lancamento.registrado"
FILA = "consolidado.lancamentos"
EXCHANGE_FALHAS = "lancamentos.eventos.falhas"
FILA_FALHAS = "consolidado.lancamentos.falhas"


def declarar_topologia(canal):
    """Cria a fila antes de publicar, para que nenhum evento se perca se o consolidado estiver parado.

    A mesma função existe no serviço do Consolidado, com os mesmos parâmetros (declarar é idempotente).
    """
    canal.exchange_declare(exchange=EXCHANGE, exchange_type="direct", durable=True)
    canal.exchange_declare(exchange=EXCHANGE_FALHAS, exchange_type="fanout", durable=True)
    canal.queue_declare(queue=FILA_FALHAS, durable=True)
    canal.queue_bind(queue=FILA_FALHAS, exchange=EXCHANGE_FALHAS)
    canal.queue_declare(queue=FILA, durable=True,
                        arguments={"x-dead-letter-exchange": EXCHANGE_FALHAS})
    canal.queue_bind(queue=FILA, exchange=EXCHANGE, routing_key=CHAVE_ROTEAMENTO)


class PublicadorRabbit:
    def __init__(self, url: str):
        self._url = url
        self._conexao = None
        self._canal = None

    def _conectar(self):
        self._conexao = pika.BlockingConnection(pika.URLParameters(self._url))
        self._canal = self._conexao.channel()
        self._canal.confirm_delivery()  # só considera publicado após a confirmação do broker
        declarar_topologia(self._canal)
        log.info("publicador_conectado")

    def publicar(self, corpo: str, mensagem_id: str):
        if self._canal is None or self._conexao.is_closed:
            self._conectar()
        self._canal.basic_publish(
            exchange=EXCHANGE,
            routing_key=CHAVE_ROTEAMENTO,
            body=corpo.encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json", delivery_mode=2, message_id=mensagem_id
            ),
            mandatory=True,
        )

    def fechar(self):
        try:
            if self._conexao is not None and self._conexao.is_open:
                self._conexao.close()
        except Exception:
            pass
        self._conexao = None
        self._canal = None
