import unittest

from svc_lancamentos.dominio import (
    EntradaInvalida, EstornoNaoPermitido, Lancamento, evento_lancamento_registrado,
)


def dados(**extra):
    base = {"tipo": "CREDITO", "valor_centavos": 15000, "descricao": "Venda", "data": "2026-12-05"}
    base.update(extra)
    return base


class TestLancamento(unittest.TestCase):
    def test_cria_lancamento_valido_com_filial_padrao(self):
        l = Lancamento.novo("c1", dados())
        self.assertEqual(l.filial_id, "matriz")
        self.assertEqual(l.valor_centavos, 15000)
        self.assertIsNone(l.estorno_de)

    def test_rejeita_tipo_invalido(self):
        with self.assertRaises(EntradaInvalida):
            Lancamento.novo("c1", dados(tipo="PIX"))

    def test_rejeita_valor_zero_negativo_decimal_e_booleano(self):
        for valor in (0, -5, 10.5, "100", True, None):
            with self.subTest(valor=valor):
                with self.assertRaises(EntradaInvalida):
                    Lancamento.novo("c1", dados(valor_centavos=valor))

    def test_rejeita_data_invalida(self):
        with self.assertRaises(EntradaInvalida):
            Lancamento.novo("c1", dados(data="05/12/2026"))

    def test_usa_hoje_quando_nao_informa_data(self):
        corpo = dados()
        del corpo["data"]
        self.assertEqual(len(Lancamento.novo("c1", corpo).data_lancamento), 10)

    def test_estorno_tem_tipo_oposto_mesma_data_e_referencia_o_original(self):
        original = Lancamento.novo("c1", dados(tipo="DEBITO"))
        estorno = original.estornar()
        self.assertEqual(estorno.tipo, "CREDITO")
        self.assertEqual(estorno.valor_centavos, original.valor_centavos)
        self.assertEqual(estorno.data_lancamento, original.data_lancamento)
        self.assertEqual(estorno.estorno_de, original.id)
        self.assertNotEqual(estorno.id, original.id)

    def test_estorno_nao_pode_ser_estornado(self):
        estorno = Lancamento.novo("c1", dados()).estornar()
        with self.assertRaises(EstornoNaoPermitido):
            estorno.estornar()

    def test_evento_segue_o_contrato(self):
        l = Lancamento.novo("c1", dados())
        ev = evento_lancamento_registrado(l, "corr-1")
        for campo in ("event_id", "lancamento_id", "comerciante_id", "filial_id", "tipo",
                      "valor_centavos", "data", "ocorrido_em", "versao"):
            self.assertIn(campo, ev)
        self.assertEqual(ev["tipo_evento"], "LancamentoRegistrado")
        self.assertEqual(ev["versao"], 1)
        self.assertEqual(ev["correlation_id"], "corr-1")


if __name__ == "__main__":
    unittest.main()
