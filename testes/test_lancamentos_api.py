import json
import unittest

from apoio import SEGREDO, cabecalhos, token, url_banco_temporario
from svc_lancamentos.api import criar_app
from svc_lancamentos.config import Config
from svc_lancamentos.publicador import executar_ciclo


class BaseApi(unittest.TestCase):
    def setUp(self):
        self.app = criar_app(Config(database_url=url_banco_temporario(), jwt_secret=SEGREDO))
        self.cliente = self.app.test_client()
        self.repo = self.app.config["REPOSITORIO"]

    def registrar(self, comerciante="comerciante-001", chave=None, **extra):
        corpo = {"tipo": "CREDITO", "valor_centavos": 10000, "data": "2026-12-05", "descricao": "Venda"}
        corpo.update(extra)
        h = cabecalhos(comerciante)
        if chave:
            h["Idempotency-Key"] = chave
        return self.cliente.post("/v1/lancamentos", json=corpo, headers=h)


class TestSeguranca(BaseApi):
    def test_sem_token_retorna_401(self):
        r = self.cliente.post("/v1/lancamentos", json={})
        self.assertEqual(r.status_code, 401)

    def test_token_com_assinatura_errada_retorna_401(self):
        h = {"Authorization": "Bearer " + token(segredo="outro-segredo-diferente-com-32-caracteres")}
        r = self.cliente.get("/v1/lancamentos", headers=h)
        self.assertEqual(r.status_code, 401)

    def test_token_expirado_retorna_401(self):
        h = {"Authorization": "Bearer " + token(expira_em=-10)}
        self.assertEqual(self.cliente.get("/v1/lancamentos", headers=h).status_code, 401)

    def test_sem_escopo_de_escrita_retorna_403(self):
        h = cabecalhos(escopos="lancamentos:leitura")
        r = self.cliente.post("/v1/lancamentos", json={"tipo": "CREDITO", "valor_centavos": 1}, headers=h)
        self.assertEqual(r.status_code, 403)

    def test_comerciante_nao_acessa_lancamento_de_outro(self):
        criado = self.registrar("comerciante-001").get_json()
        r = self.cliente.get(f"/v1/lancamentos/{criado['id']}", headers=cabecalhos("comerciante-002"))
        self.assertEqual(r.status_code, 404)
        r = self.cliente.post(f"/v1/lancamentos/{criado['id']}/estorno", headers=cabecalhos("comerciante-002"))
        self.assertEqual(r.status_code, 404)

    def test_listagem_mostra_somente_os_lancamentos_do_comerciante(self):
        self.registrar("comerciante-001")
        self.registrar("comerciante-002")
        r = self.cliente.get("/v1/lancamentos?data=2026-12-05", headers=cabecalhos("comerciante-001"))
        self.assertEqual(len(r.get_json()), 1)
        self.assertEqual(r.get_json()[0]["comerciante_id"], "comerciante-001")


class TestRegistro(BaseApi):
    def test_registra_lancamento_e_devolve_201(self):
        r = self.registrar()
        self.assertEqual(r.status_code, 201)
        corpo = r.get_json()
        self.assertEqual(corpo["tipo"], "CREDITO")
        self.assertEqual(corpo["comerciante_id"], "comerciante-001")

    def test_entrada_invalida_retorna_422(self):
        self.assertEqual(self.registrar(valor_centavos=-1).status_code, 422)
        self.assertEqual(self.registrar(tipo="X").status_code, 422)

    def test_corpo_que_nao_e_json_retorna_422(self):
        r = self.cliente.post("/v1/lancamentos", data="texto", headers=cabecalhos())
        self.assertEqual(r.status_code, 422)

    def test_mesma_chave_de_idempotencia_nao_duplica(self):
        primeira = self.registrar(chave="chave-1")
        segunda = self.registrar(chave="chave-1")
        self.assertEqual(primeira.status_code, 201)
        self.assertEqual(segunda.status_code, 200)
        self.assertEqual(segunda.headers.get("Idempotency-Replayed"), "true")
        self.assertEqual(primeira.get_json()["id"], segunda.get_json()["id"])
        itens = self.cliente.get("/v1/lancamentos?data=2026-12-05", headers=cabecalhos()).get_json()
        self.assertEqual(len(itens), 1)
        self.assertEqual(len(self.repo.pendentes_outbox()), 1)  # um único evento

    def test_chaves_diferentes_criam_lancamentos_diferentes(self):
        self.registrar(chave="a")
        self.registrar(chave="b")
        itens = self.cliente.get("/v1/lancamentos?data=2026-12-05", headers=cabecalhos()).get_json()
        self.assertEqual(len(itens), 2)

    def test_mesma_chave_para_comerciantes_diferentes_nao_colide(self):
        a = self.registrar("comerciante-001", chave="mesma")
        b = self.registrar("comerciante-002", chave="mesma")
        self.assertEqual((a.status_code, b.status_code), (201, 201))


class TestEstorno(BaseApi):
    def test_estorno_cria_lancamento_oposto_e_o_original_continua_igual(self):
        original = self.registrar(tipo="DEBITO", valor_centavos=3000).get_json()
        r = self.cliente.post(f"/v1/lancamentos/{original['id']}/estorno", headers=cabecalhos())
        self.assertEqual(r.status_code, 201)
        estorno = r.get_json()
        self.assertEqual(estorno["tipo"], "CREDITO")
        self.assertEqual(estorno["estorno_de"], original["id"])
        relido = self.cliente.get(f"/v1/lancamentos/{original['id']}", headers=cabecalhos()).get_json()
        self.assertEqual(relido, original)  # imutável

    def test_nao_estorna_duas_vezes(self):
        original = self.registrar().get_json()
        url = f"/v1/lancamentos/{original['id']}/estorno"
        self.assertEqual(self.cliente.post(url, headers=cabecalhos()).status_code, 201)
        self.assertEqual(self.cliente.post(url, headers=cabecalhos()).status_code, 409)

    def test_nao_estorna_um_estorno(self):
        original = self.registrar().get_json()
        estorno = self.cliente.post(f"/v1/lancamentos/{original['id']}/estorno", headers=cabecalhos()).get_json()
        r = self.cliente.post(f"/v1/lancamentos/{estorno['id']}/estorno", headers=cabecalhos())
        self.assertEqual(r.status_code, 422)

    def test_estorno_de_lancamento_inexistente_retorna_404(self):
        r = self.cliente.post("/v1/lancamentos/nao-existe/estorno", headers=cabecalhos())
        self.assertEqual(r.status_code, 404)


class TestOutbox(BaseApi):
    def test_lancamento_gera_um_evento_pendente_com_o_contrato_correto(self):
        criado = self.registrar(valor_centavos=7500, filial_id="filial-sp").get_json()
        pendentes = self.repo.pendentes_outbox()
        self.assertEqual(len(pendentes), 1)
        evento = json.loads(pendentes[0]["payload"])
        self.assertEqual(evento["lancamento_id"], criado["id"])
        self.assertEqual(evento["valor_centavos"], 7500)
        self.assertEqual(evento["filial_id"], "filial-sp")
        self.assertEqual(evento["tipo_evento"], "LancamentoRegistrado")

    def test_lancamento_invalido_nao_gera_evento(self):
        self.registrar(valor_centavos=0)
        self.assertEqual(self.repo.pendentes_outbox(), [])

    def test_estorno_tambem_gera_evento(self):
        original = self.registrar().get_json()
        self.cliente.post(f"/v1/lancamentos/{original['id']}/estorno", headers=cabecalhos())
        self.assertEqual(len(self.repo.pendentes_outbox()), 2)


class FilaIndisponivel:
    def publicar(self, corpo, mensagem_id):
        raise ConnectionError("fila fora do ar")


class FilaEmMemoria:
    def __init__(self):
        self.mensagens = []

    def publicar(self, corpo, mensagem_id):
        self.mensagens.append((mensagem_id, corpo))


class TestPublicador(BaseApi):
    def test_com_a_fila_fora_do_ar_o_lancamento_continua_sendo_aceito(self):
        """RNF-01: o serviço de lançamentos não depende da fila nem do consolidado."""
        self.registrar()
        with self.assertRaises(ConnectionError):
            executar_ciclo(self.repo, FilaIndisponivel())
        # a fila continua fora do ar e novos lançamentos continuam sendo aceitos
        self.assertEqual(self.registrar().status_code, 201)
        self.assertEqual(len(self.repo.pendentes_outbox()), 2)

    def test_quando_a_fila_volta_publica_o_acumulado_e_marca_como_publicado(self):
        self.registrar()
        self.registrar()
        fila = FilaEmMemoria()
        self.assertEqual(executar_ciclo(self.repo, fila), 2)
        self.assertEqual(len(fila.mensagens), 2)
        self.assertEqual(self.repo.pendentes_outbox(), [])
        self.assertEqual(executar_ciclo(self.repo, fila), 0)  # nada a repetir

    def test_falha_no_meio_nao_marca_o_que_nao_foi_publicado(self):
        self.registrar()
        self.registrar()

        class Falha2:
            def __init__(self):
                self.n = 0

            def publicar(self, corpo, mensagem_id):
                self.n += 1
                if self.n == 2:
                    raise ConnectionError("caiu")

        with self.assertRaises(ConnectionError):
            executar_ciclo(self.repo, Falha2())
        self.assertEqual(len(self.repo.pendentes_outbox()), 1)  # só o segundo continua pendente


class TestOperacao(BaseApi):
    def test_health_e_metricas(self):
        self.assertEqual(self.cliente.get("/health/live").status_code, 200)
        self.assertEqual(self.cliente.get("/health/ready").status_code, 200)
        self.registrar()
        texto = self.cliente.get("/metrics").get_data(as_text=True)
        self.assertIn("lancamentos_registrados_total", texto)
        self.assertIn("outbox_eventos_pendentes 1", texto)
        self.assertIn("http_request_duration_seconds_bucket", texto)

    def test_correlation_id_e_devolvido_e_propagado_ao_evento(self):
        h = cabecalhos()
        h["X-Correlation-Id"] = "corr-abc"
        r = self.cliente.post("/v1/lancamentos", json={"tipo": "CREDITO", "valor_centavos": 100}, headers=h)
        self.assertEqual(r.headers["X-Correlation-Id"], "corr-abc")
        evento = json.loads(self.repo.pendentes_outbox()[0]["payload"])
        self.assertEqual(evento["correlation_id"], "corr-abc")


if __name__ == "__main__":
    unittest.main()
