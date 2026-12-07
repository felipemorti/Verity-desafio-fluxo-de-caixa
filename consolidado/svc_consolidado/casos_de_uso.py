"""Casos de uso do Consolidado."""
from datetime import datetime, timezone

from .dominio import EventoLancamento, FILIAL_PADRAO, EntradaInvalida, hoje, validar_data


class ServicoConsolidado:
    def __init__(self, repositorio, metricas):
        self.repo = repositorio
        self.metricas = metricas
        self.ultimo_atraso_s = 0.0

    def processar_evento(self, payload) -> bool:
        """Valida e aplica o evento. Devolve False se for repetido. Levanta EventoInvalido se for inválido."""
        evento = EventoLancamento.de_dict(payload)
        agora = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        aplicado = self.repo.aplicar_evento(evento, agora)
        self.metricas.contar("eventos_processados_total", resultado="aplicado" if aplicado else "duplicado")
        atraso = evento.atraso_segundos()
        if aplicado and atraso is not None:
            self.ultimo_atraso_s = atraso
        return aplicado

    def consultar_saldo(self, comerciante_id: str, dia: str, filial_id: str | None) -> dict:
        dia = validar_data(dia)
        filial = filial_id or FILIAL_PADRAO
        if len(filial) > 50:
            raise EntradaInvalida("A filial_id deve ter até 50 caracteres")
        return self.repo.buscar_saldo(comerciante_id, filial, dia)
