"""Borda HTTP do serviço do Consolidado."""
import logging

from flask import Flask, Response, g, jsonify, request
from werkzeug.exceptions import HTTPException

from .auth import requer_escopo
from .casos_de_uso import ServicoConsolidado
from .db import Database
from .dominio import ErroDeDominio
from .observabilidade import Metricas, instalar_hooks
from .repositorio import RepositorioSaldos

log = logging.getLogger("consolidado")


def criar_app(config, db=None) -> Flask:
    app = Flask(__name__)
    app.config["APP_CONFIG"] = config

    db = db or Database(config.database_url)
    repo = RepositorioSaldos(db)
    repo.inicializar_schema()
    metricas = Metricas()
    servico = ServicoConsolidado(repo, metricas)
    metricas.definir_medidor("atraso_ultimo_evento_segundos", lambda: servico.ultimo_atraso_s)
    instalar_hooks(app, metricas)

    app.config["SERVICO"] = servico
    app.config["METRICAS"] = metricas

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

    @app.get("/v1/saldos/<data>")
    @requer_escopo("saldo:leitura")
    def saldo(data):
        return jsonify(servico.consultar_saldo(g.comerciante_id, data, request.args.get("filial_id")))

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
