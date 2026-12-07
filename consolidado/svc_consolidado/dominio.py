"""Domínio do Consolidado: o evento recebido e o cálculo do saldo."""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")
TIPOS = ("DEBITO", "CREDITO")
FILIAL_PADRAO = "matriz"
VERSAO_SUPORTADA = 1


class ErroDeDominio(Exception):
    codigo = "erro_de_dominio"
    status = 400


class EntradaInvalida(ErroDeDominio):
    codigo = "entrada_invalida"
    status = 422


class EventoInvalido(Exception):
    """Mensagem que nunca poderá ser processada. Vai para a fila de falhas, sem repetição."""


def hoje() -> str:
    return datetime.now(FUSO).date().isoformat()


def validar_data(valor) -> str:
    try:
        return date.fromisoformat(valor).isoformat()
    except (TypeError, ValueError):
        raise EntradaInvalida("Data inválida. Use o formato AAAA-MM-DD")


def _texto(payload: dict, campo: str) -> str:
    valor = payload.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise EventoInvalido(f"Campo obrigatório ausente ou inválido: {campo}")
    return valor


@dataclass(frozen=True)
class EventoLancamento:
    event_id: str
    comerciante_id: str
    filial_id: str
    tipo: str
    valor_centavos: int
    dia: str
    ocorrido_em: str | None

    @staticmethod
    def de_dict(payload) -> "EventoLancamento":
        if not isinstance(payload, dict):
            raise EventoInvalido("O evento deve ser um objeto JSON")
        if payload.get("tipo_evento", "LancamentoRegistrado") != "LancamentoRegistrado":
            raise EventoInvalido("Tipo de evento não suportado")
        if payload.get("versao", VERSAO_SUPORTADA) != VERSAO_SUPORTADA:
            raise EventoInvalido("Versão do evento não suportada")

        tipo = payload.get("tipo")
        if tipo not in TIPOS:
            raise EventoInvalido("Tipo de lançamento inválido")
        valor = payload.get("valor_centavos")
        if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
            raise EventoInvalido("valor_centavos inválido")
        try:
            dia = date.fromisoformat(_texto(payload, "data")).isoformat()
        except ValueError:
            raise EventoInvalido("Data inválida")

        return EventoLancamento(
            event_id=_texto(payload, "event_id"),
            comerciante_id=_texto(payload, "comerciante_id"),
            filial_id=_texto(payload, "filial_id"),
            tipo=tipo,
            valor_centavos=valor,
            dia=dia,
            ocorrido_em=payload.get("ocorrido_em"),
        )

    @property
    def credito_centavos(self) -> int:
        return self.valor_centavos if self.tipo == "CREDITO" else 0

    @property
    def debito_centavos(self) -> int:
        return self.valor_centavos if self.tipo == "DEBITO" else 0

    def atraso_segundos(self):
        try:
            return max((datetime.now(timezone.utc) - datetime.fromisoformat(self.ocorrido_em)).total_seconds(), 0.0)
        except (TypeError, ValueError):
            return None


def montar_saldo(comerciante_id, filial_id, dia, creditos, debitos, atualizado_em) -> dict:
    """Saldo diário = créditos - débitos do dia (premissa P7)."""
    return {
        "comerciante_id": comerciante_id,
        "filial_id": filial_id,
        "data": dia,
        "total_creditos_centavos": creditos,
        "total_debitos_centavos": debitos,
        "saldo_centavos": creditos - debitos,
        "atualizado_em": atualizado_em,
    }
