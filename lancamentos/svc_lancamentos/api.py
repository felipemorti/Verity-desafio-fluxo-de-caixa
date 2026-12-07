"""Borda HTTP do serviço de Lançamentos."""
import logging

from flask import Flask, Response, g, jsonify, request
from werkzeug.exceptions import HTTPException

from .auth import requer_escopo
from .casos_de_uso import ServicoLancamentos
from .db import Database
from .dominio import EntradaInvalida, ErroDeDominio
from .observabilidade import Metricas, instalar_hooks
from .repositorio import RepositorioLancamentos

log = logging.getLogger("lancamentos")


def criar_app(config, db=None) -> Flask:
    app = Flask(__name__)
    app.config["APP_CONFIG"] = config

    db = db or Database(config.database_url)
    repo = RepositorioLancamentos(db)
    repo.inicializar_schema()
    servico = ServicoLancamentos(repo)

    metricas = Metricas()
    metricas.definir_medidor("outbox_eventos_pendentes", lambda: repo.resumo_outbox()["pendentes"])
    metricas.definir_medidor("outbox_idade_maxima_segundos", lambda: repo.resumo_outbox()["idade_max_s"])
    instalar_hooks(app, metricas)

    app.config["REPOSITORIO"] = repo
    app.config["METRICAS"] = metricas

    # ---- erros ----------------------------------------------------------------------

    @app.errorhandler(ErroDeDominio)
    def _erro_dominio(e):
        return jsonify(erro=e.codigo, mensagem=str(e)), e.status

    @app.errorhandler(HTTPException)
    def _erro_http(e):
        return jsonify(erro=e.name.lower().replace(" ", "_"), mensagem=e.description), e.code

    @app.errorhandler(Exception)
    def _erro_inesperado(e):
        log.error("erro_inesperado", exc_info=True,
                  extra={"campos": {"correlation_id": g.get("correlation_id")}})
        return jsonify(erro="erro_interno", mensagem="Erro interno. Informe o correlation_id."), 500

    # ---- API ------------------------------------------------------------------------

    @app.post("/v1/lancamentos")
    @requer_escopo("lancamentos:escrita")
    def registrar():
        corpo = request.get_json(silent=True)
        if not isinstance(corpo, dict):
            raise EntradaInvalida("O corpo da requisição deve ser um JSON")
        chave = request.headers.get("Idempotency-Key")
        if chave is not None and not (1 <= len(chave) <= 100):
            raise EntradaInvalida("A Idempotency-Key deve ter de 1 a 100 caracteres")

        lancamento, repetido = servico.registrar(g.comerciante_id, corpo, chave, g.correlation_id)
        if not repetido:
            metricas.contar("lancamentos_registrados_total", tipo=lancamento.tipo)
            log.info("lancamento_registrado", extra={"campos": {
                "correlation_id": g.correlation_id, "lancamento_id": lancamento.id,
                "comerciante_id": g.comerciante_id}})
        resposta = jsonify(lancamento.como_dict())
        resposta.status_code = 200 if repetido else 201
        if repetido:
            resposta.headers["Idempotency-Replayed"] = "true"
        return resposta

    @app.post("/v1/lancamentos/<lancamento_id>/estorno")
    @requer_escopo("lancamentos:escrita")
    def estornar(lancamento_id):
        estorno = servico.estornar(g.comerciante_id, lancamento_id, g.correlation_id)
        metricas.contar("lancamentos_estornados_total")
        return jsonify(estorno.como_dict()), 201

    @app.get("/v1/lancamentos/<lancamento_id>")
    @requer_escopo("lancamentos:leitura")
    def obter(lancamento_id):
        return jsonify(servico.obter(g.comerciante_id, lancamento_id).como_dict())

    @app.get("/v1/lancamentos")
    @requer_escopo("lancamentos:leitura")
    def listar():
        itens = servico.listar_dia(
            g.comerciante_id, request.args.get("data"), request.args.get("filial_id")
        )
        return jsonify([i.como_dict() for i in itens])

    # ---- operação -------------------------------------------------------------------

    @app.get("/health/live")
    def vivo():
        return jsonify(status="vivo")

    @app.get("/health/ready")
    def pronto():
        try:
            repo.verificar_conexao()
        except Exception:
            return jsonify(status="indisponivel"), 503
        return jsonify(status="pronto")

    @app.get("/metrics")
    def metrics():
        return Response(metricas.exportar(), mimetype="text/plain; version=0.0.4")

    return app
