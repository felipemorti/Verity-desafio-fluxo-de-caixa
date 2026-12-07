"""Persistência do Consolidado. Marcar o evento como processado e atualizar o saldo é UMA transação."""
from .dominio import EventoLancamento, montar_saldo

DDL = [
    """CREATE TABLE IF NOT EXISTS saldos (
        comerciante_id TEXT NOT NULL,
        filial_id TEXT NOT NULL,
        dia TEXT NOT NULL,
        total_creditos BIGINT NOT NULL,
        total_debitos BIGINT NOT NULL,
        atualizado_em TEXT NOT NULL,
        PRIMARY KEY (comerciante_id, filial_id, dia)
    )""",
    """CREATE TABLE IF NOT EXISTS eventos_processados (
        event_id TEXT PRIMARY KEY,
        processado_em TEXT NOT NULL
    )""",
]


class RepositorioSaldos:
    def __init__(self, db):
        self.db = db

    def inicializar_schema(self):
        self.db.executar_ddl(DDL)

    def _atualizar_saldo(self, tx, ev: EventoLancamento, agora: str):
        # Soma incremental: a ordem de chegada dos eventos não altera o resultado.
        tx.executar(
            """INSERT INTO saldos (comerciante_id, filial_id, dia, total_creditos, total_debitos, atualizado_em)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (comerciante_id, filial_id, dia) DO UPDATE SET
                   total_creditos = saldos.total_creditos + excluded.total_creditos,
                   total_debitos = saldos.total_debitos + excluded.total_debitos,
                   atualizado_em = excluded.atualizado_em""",
            (ev.comerciante_id, ev.filial_id, ev.dia, ev.credito_centavos, ev.debito_centavos, agora),
        )

    def aplicar_evento(self, ev: EventoLancamento, agora: str) -> bool:
        """Devolve True se aplicou e False se o evento já tinha sido processado (duplicado)."""
        with self.db.transacao() as tx:
            inseridos = tx.executar(
                """INSERT INTO eventos_processados (event_id, processado_em) VALUES (?, ?)
                   ON CONFLICT (event_id) DO NOTHING""",
                (ev.event_id, agora),
            )
            if inseridos == 0:
                return False
            self._atualizar_saldo(tx, ev, agora)
            return True

    def buscar_saldo(self, comerciante_id: str, filial_id: str, dia: str) -> dict:
        with self.db.transacao() as tx:
            linha = tx.um(
                """SELECT total_creditos, total_debitos, atualizado_em FROM saldos
                   WHERE comerciante_id = ? AND filial_id = ? AND dia = ?""",
                (comerciante_id, filial_id, dia),
            )
        if linha is None:
            return montar_saldo(comerciante_id, filial_id, dia, 0, 0, None)
        return montar_saldo(comerciante_id, filial_id, dia, int(linha["total_creditos"]),
                            int(linha["total_debitos"]), linha["atualizado_em"])

    def verificar_conexao(self):
        with self.db.transacao() as tx:
            tx.um("SELECT 1 AS ok")
