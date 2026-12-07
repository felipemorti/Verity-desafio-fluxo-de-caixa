"""Modelo de domínio de Lançamentos: regras de negócio sem dependência de tecnologia."""
import uuid
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")  # premissa P2: o dia fecha no fuso de São Paulo
TIPOS = ("DEBITO", "CREDITO")
FILIAL_PADRAO = "matriz"


class ErroDeDominio(Exception):
    codigo = "erro_de_dominio"
    status = 400


class EntradaInvalida(ErroDeDominio):
    codigo = "entrada_invalida"
    status = 422


class LancamentoNaoEncontrado(ErroDeDominio):
    codigo = "lancamento_nao_encontrado"
    status = 404


class EstornoJaRealizado(ErroDeDominio):
    codigo = "estorno_ja_realizado"
    status = 409


class EstornoNaoPermitido(ErroDeDominio):
    codigo = "estorno_nao_permitido"
    status = 422


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def hoje() -> str:
    return datetime.now(FUSO).date().isoformat()


def validar_data(valor) -> str:
    if not isinstance(valor, str):
        raise EntradaInvalida("A data deve ser um texto no formato AAAA-MM-DD")
    try:
        return date.fromisoformat(valor).isoformat()
    except ValueError:
        raise EntradaInvalida("Data inválida. Use o formato AAAA-MM-DD")


@dataclass(frozen=True)
class Lancamento:
    id: str
    comerciante_id: str
    filial_id: str
    tipo: str
    valor_centavos: int
    data_lancamento: str
    descricao: str
    estorno_de: str | None
    criado_em: str

    @staticmethod
    def novo(comerciante_id: str, dados: dict) -> "Lancamento":
        tipo = dados.get("tipo")
        if tipo not in TIPOS:
            raise EntradaInvalida("O tipo deve ser DEBITO ou CREDITO")

        valor = dados.get("valor_centavos")
        if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
            raise EntradaInvalida("O valor_centavos deve ser um número inteiro maior que zero")

        filial = dados.get("filial_id", FILIAL_PADRAO)
        if not isinstance(filial, str) or not filial.strip() or len(filial) > 50:
            raise EntradaInvalida("A filial_id deve ser um texto de 1 a 50 caracteres")

        descricao = dados.get("descricao", "")
        if not isinstance(descricao, str) or len(descricao) > 200:
            raise EntradaInvalida("A descrição deve ser um texto de até 200 caracteres")

        data_lanc = validar_data(dados["data"]) if "data" in dados else hoje()

        return Lancamento(
            id=str(uuid.uuid4()),
            comerciante_id=comerciante_id,
            filial_id=filial.strip(),
            tipo=tipo,
            valor_centavos=valor,
            data_lancamento=data_lanc,
            descricao=descricao.strip(),
            estorno_de=None,
            criado_em=agora_iso(),
        )

    def estornar(self) -> "Lancamento":
        """Estorno: novo lançamento de tipo oposto, com a mesma data e o mesmo valor."""
        if self.estorno_de is not None:
            raise EstornoNaoPermitido("Um estorno não pode ser estornado")
        return Lancamento(
            id=str(uuid.uuid4()),
            comerciante_id=self.comerciante_id,
            filial_id=self.filial_id,
            tipo="CREDITO" if self.tipo == "DEBITO" else "DEBITO",
            valor_centavos=self.valor_centavos,
            data_lancamento=self.data_lancamento,
            descricao=f"Estorno do lançamento {self.id}",
            estorno_de=self.id,
            criado_em=agora_iso(),
        )

    def como_dict(self) -> dict:
        return asdict(self)


def evento_lancamento_registrado(l: Lancamento, correlation_id: str | None) -> dict:
    """Contrato do evento publicado (ver docs/01-requisitos.md)."""
    return {
        "event_id": str(uuid.uuid4()),
        "tipo_evento": "LancamentoRegistrado",
        "versao": 1,
        "lancamento_id": l.id,
        "comerciante_id": l.comerciante_id,
        "filial_id": l.filial_id,
        "tipo": l.tipo,
        "valor_centavos": l.valor_centavos,
        "data": l.data_lancamento,
        "estorno_de": l.estorno_de,
        "ocorrido_em": l.criado_em,
        "correlation_id": correlation_id,
    }
