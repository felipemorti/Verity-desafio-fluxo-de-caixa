"""Casos de uso de Lançamentos. Não conhecem HTTP nem banco: falam com o repositório."""
from .dominio import (
    EntradaInvalida,
    FILIAL_PADRAO,
    Lancamento,
    LancamentoNaoEncontrado,
    evento_lancamento_registrado,
    hoje,
    validar_data,
)


class ServicoLancamentos:
    def __init__(self, repositorio):
        self.repo = repositorio

    def registrar(self, comerciante_id: str, dados: dict, chave_idempotencia, correlation_id):
        lancamento = Lancamento.novo(comerciante_id, dados)
        evento = evento_lancamento_registrado(lancamento, correlation_id)
        return self.repo.registrar(lancamento, evento, chave_idempotencia)

    def estornar(self, comerciante_id: str, lancamento_id: str, correlation_id):
        original = self.repo.buscar(comerciante_id, lancamento_id)
        if original is None:
            raise LancamentoNaoEncontrado("Lançamento não encontrado")
        estorno = original.estornar()
        evento = evento_lancamento_registrado(estorno, correlation_id)
        return self.repo.registrar_estorno(original, estorno, evento)

    def obter(self, comerciante_id: str, lancamento_id: str):
        lancamento = self.repo.buscar(comerciante_id, lancamento_id)
        if lancamento is None:
            raise LancamentoNaoEncontrado("Lançamento não encontrado")
        return lancamento

    def listar_dia(self, comerciante_id: str, dia: str | None, filial_id: str | None):
        dia = validar_data(dia) if dia else hoje()
        filial = filial_id or FILIAL_PADRAO
        if len(filial) > 50:
            raise EntradaInvalida("A filial_id deve ter até 50 caracteres")
        return self.repo.listar_dia(comerciante_id, dia, filial)
