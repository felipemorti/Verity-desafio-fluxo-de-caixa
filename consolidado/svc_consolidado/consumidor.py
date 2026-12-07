"""Consumidor de eventos (RabbitMQ). Roda em uma thread dentro do serviço do Consolidado."""
import json
import logging
import threading
import time

from .dominio import EventoInvalido

log = logging.getLogger("consumidor")

EXCHANGE = "lancamentos.eventos"
CHAVE_ROTEAMENTO = "lancamento.registrado"
FILA = "consolidado.lancamentos"
EXCHANGE_FALHAS = "lancamentos.eventos.falhas"
FILA_FALHAS = "consolidado.lancamentos.falhas"


def declarar_topologia(canal):
    """Mesma topologia declarada pelo publicador (declarar é idempotente)."""
    canal.exchange_declare(exchange=EXCHANGE, exchange_type="direct", durable=True)
    canal.exchange_declare(exchange=EXCHANGE_FALHAS, exchange_type="fanout", durable=True)
    canal.queue_declare(queue=FILA_FALHAS, durable=True)
    canal.queue_bind(queue=FILA_FALHAS, exchange=EXCHANGE_FALHAS)
    canal.queue_declare(queue=FILA, durable=True,
                        arguments={"x-dead-letter-exchange": EXCHANGE_FALHAS})
    canal.queue_bind(queue=FILA, exchange=EXCHANGE, routing_key=CHAVE_ROTEAMENTO)


def tratar_mensagem(corpo: bytes, servico, metricas) -> str:
    """Devolve 'ack' (sucesso ou duplicado), 'falha' (vai para a fila de falhas) ou 'repetir'."""
    try:
        servico.processar_evento(json.loads(corpo))
        return "ack"
    except (json.JSONDecodeError, UnicodeDecodeError, EventoInvalido) as erro:
        metricas.contar("eventos_processados_total", resultado="invalido")
        log.error("evento_invalido", extra={"campos": {"motivo": str(erro)}})
        return "falha"
    except Exception:
        metricas.contar("eventos_processados_total", resultado="erro")
        log.error("erro_ao_processar_evento", exc_info=True)
        return "repetir"


class ConsumidorRabbit:
    def __init__(self, url: str, servico, metricas):
        self._url = url
        self._servico = servico
        self._metricas = metricas

    def _ao_receber(self, canal, metodo, propriedades, corpo):
        resultado = tratar_mensagem(corpo, self._servico, self._metricas)
        if resultado == "ack":
            canal.basic_ack(metodo.delivery_tag)
        elif resultado == "falha":
            canal.basic_nack(metodo.delivery_tag, requeue=False)  # vai para a fila de falhas
        else:
            time.sleep(1)  # evita laço apertado se o banco estiver fora
            canal.basic_nack(metodo.delivery_tag, requeue=True)

    def executar(self):
        import pika

        while True:
            try:
                conexao = pika.BlockingConnection(pika.URLParameters(self._url))
                canal = conexao.channel()
                declarar_topologia(canal)
                canal.basic_qos(prefetch_count=20)
                canal.basic_consume(queue=FILA, on_message_callback=self._ao_receber)
                log.info("consumidor_conectado")
                canal.start_consuming()
            except Exception:
                log.error("consumidor_desconectado", exc_info=True)
                time.sleep(3)


def iniciar_em_thread(url: str, servico, metricas):
    consumidor = ConsumidorRabbit(url, servico, metricas)
    thread = threading.Thread(target=consumidor.executar, name="consumidor", daemon=True)
    thread.start()
    return thread
