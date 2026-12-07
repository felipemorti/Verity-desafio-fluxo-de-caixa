"""Publicador da outbox: lê eventos pendentes e os publica na fila.

A entrega é 'pelo menos uma vez': se o processo cair entre publicar e marcar como publicado,
o evento sai de novo. Por isso o consumidor (Consolidado) é idempotente.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

log = logging.getLogger("publicador")

RETENCAO_DIAS = 7
INTERVALO_LIMPEZA_S = 3600


def executar_ciclo(repo, publicador, limite: int = 100) -> int:
    """Publica os eventos pendentes, na ordem. Se a fila falhar, interrompe e tenta no próximo ciclo."""
    publicados = 0
    for evento in repo.pendentes_outbox(limite):
        publicador.publicar(evento["payload"], evento["id"])
        repo.marcar_publicado(evento["id"])
        publicados += 1
    return publicados


def principal():
    from .broker import PublicadorRabbit
    from .config import Config
    from .db import Database
    from .observabilidade import configurar_logs
    from .repositorio import RepositorioLancamentos

    configurar_logs("publicador")
    config = Config.da_env()
    repo = RepositorioLancamentos(Database(config.database_url))
    publicador = PublicadorRabbit(config.rabbitmq_url)
    ultima_limpeza = 0.0
    log.info("publicador_iniciado")

    while True:
        try:
            publicados = executar_ciclo(repo, publicador)
            if publicados:
                log.info("eventos_publicados", extra={"campos": {"quantidade": publicados}})
            if time.time() - ultima_limpeza > INTERVALO_LIMPEZA_S:
                limite = (datetime.now(timezone.utc) - timedelta(days=RETENCAO_DIAS)).isoformat()
                removidos = repo.limpar_publicados(limite)
                ultima_limpeza = time.time()
                if removidos:
                    log.info("outbox_limpa", extra={"campos": {"removidos": removidos}})
            if publicados == 0:
                time.sleep(config.intervalo_publicacao_s)
        except Exception:
            # Fila ou banco indisponíveis: nada se perde, a outbox guarda os eventos.
            log.error("falha_no_ciclo_de_publicacao", exc_info=True)
            publicador.fechar()
            time.sleep(3)


if __name__ == "__main__":
    principal()
