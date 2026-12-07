"""Fluxo completo dentro de um único processo: Lançamentos -> outbox -> fila (em memória) -> Consolidado.

A fila em memória faz o papel do RabbitMQ. O foco é provar o comportamento da arquitetura,
principalmente a independência entre os dois serviços (RNF-01).
"""
import json
import unittest

from apoio import SEGREDO, cabecalhos, url_banco_temporario
from svc_consolidado.api import criar_app as criar_consolidado
from svc_consolidado.config import Config as ConfigConsolidado
from svc_lancamentos.api import criar_app as criar_lancamentos
from svc_lancamentos.config import Config as ConfigLancamentos
from svc_lancamentos.publicador import executar_ciclo


class FilaEmMemoria:
    """Guarda as mensagens até alguém consumir (como a fila durável do RabbitMQ)."""

    def __init__(self):
        self.mensagens = []
        self.no_ar = True

    def publicar(self, corpo, mensagem_id):
        if not self.no_ar:
            raise ConnectionError("fila fora do ar")
        self.mensagens.append(corpo)

    def entregar_ao(self, servico_consolidado, vezes=1, inverter=False):
        lote, self.mensagens = self.mensagens, []
        for corpo in (reversed(lote) if inverter else lote):
            for _ in range(vezes):
                servico_consolidado.processar_evento(json.loads(corpo))


class TestPontaAPonta(unittest.TestCase):
    def setUp(self):
        self.lanc = criar_lancamentos(ConfigLancamentos(database_url=url_banco_temporario(), jwt_secret=SEGREDO))
        self.cons = criar_consolidado(
            ConfigConsolidado(database_url=url_banco_temporario(), jwt_secret=SEGREDO, consumidor_ativo=False))
        self.c_lanc = self.lanc.test_client()
        self.c_cons = self.cons.test_client()
        self.repo = self.lanc.config["REPOSITORIO"]
        self.servico_cons = self.cons.config["SERVICO"]
        self.fila = FilaEmMemoria()

    def lancar(self, tipo, valor, comerciante="comerciante-001", filial="matriz"):
        r = self.c_lanc.post("/v1/lancamentos", headers=cabecalhos(comerciante), json={
            "tipo": tipo, "valor_centavos": valor, "data": "2026-12-05", "filial_id": filial})
        self.assertEqual(r.status_code, 201)
        return r.get_json()

    def saldo(self, comerciante="comerciante-001", filial="matriz"):
        r = self.c_cons.get(f"/v1/saldos/2026-12-05?filial_id={filial}", headers=cabecalhos(comerciante))
        return r.get_json()["saldo_centavos"]

    def sincronizar(self, **entrega):
        executar_ciclo(self.repo, self.fila)
        self.fila.entregar_ao(self.servico_cons, **entrega)

    def test_fluxo_normal_o_saldo_reflete_os_lancamentos(self):
        self.lancar("CREDITO", 10000)
        self.lancar("CREDITO", 5000)
        self.lancar("DEBITO", 3000)
        self.assertEqual(self.saldo(), 0)  # consistência eventual: ainda não chegou
        self.sincronizar()
        self.assertEqual(self.saldo(), 12000)

    def test_RNF01_lancamentos_continua_com_o_consolidado_e_a_fila_fora_do_ar(self):
        self.fila.no_ar = False
        self.lancar("CREDITO", 10000)
        with self.assertRaises(ConnectionError):
            executar_ciclo(self.repo, self.fila)
        # tudo fora do ar, e os lançamentos continuam sendo aceitos e guardados
        self.lancar("DEBITO", 2000)
        self.lancar("CREDITO", 500)
        self.assertEqual(len(self.repo.pendentes_outbox()), 3)
        # tudo volta: nada se perdeu e o saldo fica correto
        self.fila.no_ar = True
        self.sincronizar()
        self.assertEqual(self.saldo(), 8500)
        self.assertEqual(self.repo.pendentes_outbox(), [])

    def test_consolidado_parado_acumula_na_fila_e_recupera_ao_voltar(self):
        self.lancar("CREDITO", 4000)
        executar_ciclo(self.repo, self.fila)       # a fila guarda (consolidado parado)
        self.lancar("CREDITO", 6000)
        executar_ciclo(self.repo, self.fila)
        self.assertEqual(len(self.fila.mensagens), 2)
        self.fila.entregar_ao(self.servico_cons)   # consolidado volta
        self.assertEqual(self.saldo(), 10000)

    def test_mensagens_duplicadas_pela_fila_nao_alteram_o_saldo(self):
        self.lancar("CREDITO", 10000)
        self.lancar("DEBITO", 1000)
        self.sincronizar(vezes=3)  # cada mensagem entregue 3 vezes
        self.assertEqual(self.saldo(), 9000)

    def test_mensagens_fora_de_ordem_dao_o_mesmo_saldo(self):
        self.lancar("CREDITO", 10000)
        self.lancar("DEBITO", 1000)
        self.lancar("CREDITO", 250)
        self.sincronizar(inverter=True)
        self.assertEqual(self.saldo(), 9250)

    def test_estorno_corrige_o_saldo(self):
        self.lancar("CREDITO", 10000)
        debito = self.lancar("DEBITO", 3000)
        self.sincronizar()
        self.assertEqual(self.saldo(), 7000)
        r = self.c_lanc.post(f"/v1/lancamentos/{debito['id']}/estorno", headers=cabecalhos())
        self.assertEqual(r.status_code, 201)
        self.sincronizar()
        self.assertEqual(self.saldo(), 10000)

    def test_isolamento_entre_comerciantes_ponta_a_ponta(self):
        self.lancar("CREDITO", 10000, comerciante="comerciante-001")
        self.lancar("CREDITO", 777, comerciante="comerciante-002")
        self.sincronizar()
        self.assertEqual(self.saldo("comerciante-001"), 10000)
        self.assertEqual(self.saldo("comerciante-002"), 777)

    def test_filiais_tem_saldos_separados(self):
        self.lancar("CREDITO", 1000, filial="filial-sp")
        self.lancar("CREDITO", 2000, filial="filial-rj")
        self.sincronizar()
        self.assertEqual(self.saldo(filial="filial-sp"), 1000)
        self.assertEqual(self.saldo(filial="filial-rj"), 2000)
        self.assertEqual(self.saldo(filial="matriz"), 0)


if __name__ == "__main__":
    unittest.main()
