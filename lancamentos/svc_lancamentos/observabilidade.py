"""Logs estruturados (JSON), identificador de correlação e métricas no formato Prometheus."""
import json
import logging
import sys
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from flask import g, request

LIMITES_DURACAO = (0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.5)


class FormatadorJson(logging.Formatter):
    def __init__(self, servico: str):
        super().__init__()
        self._servico = servico

    def format(self, record):
        dado = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "servico": self._servico,
            "evento": record.getMessage(),
        }
        dado.update(getattr(record, "campos", {}))
        if record.exc_info:
            dado["excecao"] = self.formatException(record.exc_info)
        return json.dumps(dado, ensure_ascii=False, default=str)


def configurar_logs(servico: str):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatadorJson(servico))
    raiz = logging.getLogger()
    raiz.handlers = [handler]
    raiz.setLevel(logging.INFO)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def _rotulos(rotulos) -> str:
    return ",".join(f'{k}="{v}"' for k, v in rotulos)


class Metricas:
    """Contadores, histograma de duração das requisições e medidores calculados na leitura."""

    def __init__(self):
        self._lock = threading.Lock()
        self._contadores = defaultdict(float)
        self._duracoes = {}
        self._medidores = {}

    def contar(self, nome: str, valor: float = 1, **rotulos):
        with self._lock:
            self._contadores[(nome, tuple(sorted(rotulos.items())))] += valor

    def definir_medidor(self, nome: str, fonte):
        """'fonte' é um número ou uma função que devolve o valor atual."""
        self._medidores[nome] = fonte

    def observar_requisicao(self, rota: str, metodo: str, status: int, duracao: float):
        self.contar("http_requests_total", rota=rota, metodo=metodo, status=status)
        with self._lock:
            h = self._duracoes.setdefault(
                (rota, metodo), {"faixas": [0] * len(LIMITES_DURACAO), "soma": 0.0, "n": 0}
            )
            h["soma"] += duracao
            h["n"] += 1
            for i, limite in enumerate(LIMITES_DURACAO):
                if duracao <= limite:
                    h["faixas"][i] += 1
                    break

    def exportar(self) -> str:
        linhas = []
        with self._lock:
            nomes = sorted({n for (n, _) in self._contadores})
            for nome in nomes:
                linhas.append(f"# TYPE {nome} counter")
                for (n, rot), valor in sorted(self._contadores.items()):
                    if n == nome:
                        linhas.append(f"{n}{{{_rotulos(rot)}}} {valor:g}")
            if self._duracoes:
                linhas.append("# TYPE http_request_duration_seconds histogram")
            for (rota, metodo), h in sorted(self._duracoes.items()):
                acumulado = 0
                base = f'rota="{rota}",metodo="{metodo}"'
                for limite, qtd in zip(LIMITES_DURACAO, h["faixas"]):
                    acumulado += qtd
                    linhas.append(
                        f'http_request_duration_seconds_bucket{{{base},le="{limite}"}} {acumulado}'
                    )
                linhas.append(f'http_request_duration_seconds_bucket{{{base},le="+Inf"}} {h["n"]}')
                linhas.append(f"http_request_duration_seconds_sum{{{base}}} {h['soma']:.6f}")
                linhas.append(f"http_request_duration_seconds_count{{{base}}} {h['n']}")
        for nome, fonte in sorted(self._medidores.items()):
            try:
                valor = fonte() if callable(fonte) else fonte
            except Exception:
                continue
            linhas.append(f"# TYPE {nome} gauge")
            linhas.append(f"{nome} {valor:g}")
        return "\n".join(linhas) + "\n"


def instalar_hooks(app, metricas: Metricas):
    """Identificador de correlação, métricas e log de acesso para cada requisição."""
    log = logging.getLogger("http")

    @app.before_request
    def _antes():
        g.inicio = time.perf_counter()
        g.correlation_id = request.headers.get("X-Correlation-Id") or uuid.uuid4().hex

    @app.after_request
    def _depois(resposta):
        resposta.headers["X-Correlation-Id"] = g.get("correlation_id", "")
        if request.path == "/metrics" or request.path.startswith("/health"):
            return resposta
        duracao = time.perf_counter() - g.get("inicio", time.perf_counter())
        rota = request.url_rule.rule if request.url_rule else "desconhecida"
        metricas.observar_requisicao(rota, request.method, resposta.status_code, duracao)
        log.info(
            "requisicao",
            extra={"campos": {
                "correlation_id": g.get("correlation_id"),
                "metodo": request.method,
                "caminho": request.path,
                "status": resposta.status_code,
                "duracao_ms": round(duracao * 1000, 1),
                "comerciante_id": g.get("comerciante_id"),
            }},
        )
        return resposta
