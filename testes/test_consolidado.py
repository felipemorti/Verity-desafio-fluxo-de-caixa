import logging
import unittest
from unittest import mock

from apoio import SEGREDO, cabecalhos, url_banco_temporario
from svc_consolidado.api import criar_app
from svc_consolidado.config import Config
from svc_consolidado.consumidor import tratar_mensagem
from svc_consolidado.dominio import EventoInvalido


def evento(event_id, tipo="CREDITO", valor=10000, comerciante="comerciante-001", filial="matriz", dia="2026-12-05"):
    return {"event_id": event_id, "tipo_evento": "LancamentoRegistrado", "versao": 1,
            "lancamento_id": "l-" + event_id, "comerciante_id": comerciante, "filial_id": filial,
            "tipo": tipo, "valor_centavos": valor, "data": dia, "ocorrido_em": "2026-12-05T12:00:00.000+00:00"}


class BaseConsolidado(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)  # silencia os logs de erro esperados nos testes
        self.addCleanup(logging.disable, logging.NOTSET)
        self.app = criar_app(Config(database_url=url_banco_temporario(), jwt_secret=SEGREDO, consumidor_ativo=False))
        self.servico = self.app.config["SERVICO"]
        self.cliente = self.app.test_client()

    def saldo(self, comerciante="comerciante-001", dia="2026-12-05", filial=None):
        url = f"/v1/saldos/{dia}" + (f"?filial_id={filial}" if filial else "")
        return self.cliente.get(url, headers=cabecalhos(comerciante))


class TestCalculoDoSaldo(BaseConsolidado):
    def test_dia_sem_movimento_devolve_saldo_zero(self):
        r = self.saldo()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["saldo_centavos"], 0)
        self.assertIsNone(r.get_json()["atualizado_em"])

    def test_saldo_e_creditos_menos_debitos(self):
        self.servico.processar_evento(evento("e1", "CREDITO", 10000))
        self.servico.processar_evento(evento("e2", "CREDITO", 5000))
        self.servico.processar_evento(evento("e3", "DEBITO", 3000))
        s = self.saldo().get_json()
        self.assertEqual(s["total_creditos_centavos"], 15000)
        self.assertEqual(s["total_debitos_centavos"], 3000)
        self.assertEqual(s["saldo_centavos"], 12000)

    def test_dias_e_filiais_sao_independentes(self):
        self.servico.processar_evento(evento("e1", valor=100, dia="2026-12-05"))
        self.servico.processar_evento(evento("e2", valor=200, dia="2026-12-06"))
        self.servico.processar_evento(evento("e3", valor=400, filial="filial-sp"))
        self.assertEqual(self.saldo(dia="2026-12-05").get_json()["saldo_centavos"], 100)
        self.assertEqual(self.saldo(dia="2026-12-06").get_json()["saldo_centavos"], 200)
        self.assertEqual(self.saldo(filial="filial-sp").get_json()["saldo_centavos"], 400)


class TestIdempotenciaEOrdem(BaseConsolidado):
    def test_evento_duplicado_nao_altera_o_saldo(self):
        self.assertTrue(self.servico.processar_evento(evento("e1", valor=10000)))
        self.assertFalse(self.servico.processar_evento(evento("e1", valor=10000)))
        self.assertFalse(self.servico.processar_evento(evento("e1", valor=10000)))
        self.assertEqual(self.saldo().get_json()["saldo_centavos"], 10000)

    def test_a_ordem_de_chegada_nao_altera_o_resultado(self):
        eventos = [evento("e1", "CREDITO", 10000), evento("e2", "DEBITO", 2500), evento("e3", "CREDITO", 700)]
        for e in reversed(eventos):
            self.servico.processar_evento(e)
        a = self.saldo().get_json()["saldo_centavos"]

        outro = criar_app(Config(database_url=url_banco_temporario(), jwt_secret=SEGREDO, consumidor_ativo=False))
        for e in eventos:
            outro.config["SERVICO"].processar_evento(e)
        b = outro.test_client().get("/v1/saldos/2026-12-05", headers=cabecalhos()).get_json()["saldo_centavos"]
        self.assertEqual(a, b)
        self.assertEqual(a, 8200)

    def test_falha_ao_atualizar_o_saldo_desfaz_a_marcacao_do_evento(self):
        """Atomicidade: se o saldo não for atualizado, o evento NÃO fica marcado como processado."""
        repo = self.servico.repo
        with mock.patch.object(repo, "_atualizar_saldo", side_effect=RuntimeError("banco caiu")):
            with self.assertRaises(RuntimeError):
                self.servico.processar_evento(evento("e1", valor=10000))
        # a reentrega do mesmo evento agora é aplicada normalmente
        self.assertTrue(self.servico.processar_evento(evento("e1", valor=10000)))
        self.assertEqual(self.saldo().get_json()["saldo_centavos"], 10000)


class TestEventosInvalidos(BaseConsolidado):
    def test_eventos_invalidos_sao_rejeitados(self):
        invalidos = [
            "texto", None, {}, evento("", "CREDITO"),
            {**evento("e1"), "tipo": "PIX"},
            {**evento("e1"), "valor_centavos": 0},
            {**evento("e1"), "valor_centavos": 10.5},
            {**evento("e1"), "data": "ontem"},
            {**evento("e1"), "versao": 99},
            {**evento("e1"), "tipo_evento": "Outro"},
        ]
        for payload in invalidos:
            with self.subTest(payload=payload):
                with self.assertRaises(EventoInvalido):
                    self.servico.processar_evento(payload)

    def test_tratamento_da_mensagem_decide_entre_ack_falha_e_repetir(self):
        metricas = self.app.config["METRICAS"]
        import json
        self.assertEqual(tratar_mensagem(json.dumps(evento("e1")).encode(), self.servico, metricas), "ack")
        self.assertEqual(tratar_mensagem(json.dumps(evento("e1")).encode(), self.servico, metricas), "ack")  # duplicado
        self.assertEqual(tratar_mensagem(b"nao e json", self.servico, metricas), "falha")
        self.assertEqual(tratar_mensagem(b'{"tipo": "PIX"}', self.servico, metricas), "falha")
        with mock.patch.object(self.servico.repo, "aplicar_evento", side_effect=RuntimeError("banco fora")):
            self.assertEqual(tratar_mensagem(json.dumps(evento("e9")).encode(), self.servico, metricas), "repetir")


class TestApiDoConsolidado(BaseConsolidado):
    def test_sem_token_retorna_401(self):
        self.assertEqual(self.cliente.get("/v1/saldos/2026-12-05").status_code, 401)

    def test_sem_escopo_de_saldo_retorna_403(self):
        h = cabecalhos(escopos="lancamentos:leitura")
        self.assertEqual(self.cliente.get("/v1/saldos/2026-12-05", headers=h).status_code, 403)

    def test_data_invalida_retorna_422(self):
        self.assertEqual(self.saldo(dia="ontem").status_code, 422)

    def test_comerciante_so_ve_o_proprio_saldo(self):
        self.servico.processar_evento(evento("e1", valor=9999, comerciante="comerciante-001"))
        self.assertEqual(self.saldo("comerciante-001").get_json()["saldo_centavos"], 9999)
        self.assertEqual(self.saldo("comerciante-002").get_json()["saldo_centavos"], 0)

    def test_health_e_metricas(self):
        self.assertEqual(self.cliente.get("/health/ready").status_code, 200)
        self.servico.processar_evento(evento("e1"))
        self.servico.processar_evento(evento("e1"))
        texto = self.cliente.get("/metrics").get_data(as_text=True)
        self.assertIn('eventos_processados_total{resultado="aplicado"} 1', texto)
        self.assertIn('eventos_processados_total{resultado="duplicado"} 1', texto)


if __name__ == "__main__":
    unittest.main()
