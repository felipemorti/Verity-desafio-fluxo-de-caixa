"""Persistência de Lançamentos. Gravar o lançamento e o evento (outbox) acontece na MESMA transação."""
import json
from datetime import datetime, timezone

from .dominio import EstornoJaRealizado, Lancamento, agora_iso

DDL = [
    """CREATE TABLE IF NOT EXISTS lancamentos (
        id TEXT PRIMARY KEY,
        comerciante_id TEXT NOT NULL,
        filial_id TEXT NOT NULL,
        tipo TEXT NOT NULL,
        valor_centavos BIGINT NOT NULL,
        data_lancamento TEXT NOT NULL,
        descricao TEXT NOT NULL,
        estorno_de TEXT UNIQUE,
        criado_em TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS ix_lancamentos_dia
        ON lancamentos (comerciante_id, filial_id, data_lancamento)""",
    """CREATE TABLE IF NOT EXISTS outbox (
        id TEXT PRIMARY KEY,
        tipo_evento TEXT NOT NULL,
        payload TEXT NOT NULL,
        criado_em TEXT NOT NULL,
        publicado_em TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS ix_outbox_pendentes ON outbox (publicado_em, criado_em)",
    """CREATE TABLE IF NOT EXISTS idempotencia (
        chave TEXT NOT NULL,
        comerciante_id TEXT NOT NULL,
        lancamento_id TEXT NOT NULL,
        PRIMARY KEY (chave, comerciante_id)
    )""",
]

COLUNAS = "id, comerciante_id, filial_id, tipo, valor_centavos, data_lancamento, descricao, estorno_de, criado_em"


def _para_lancamento(linha: dict) -> Lancamento:
    return Lancamento(**{k: linha[k] for k in linha})


class RepositorioLancamentos:
    def __init__(self, db):
        self.db = db

    def inicializar_schema(self):
        self.db.executar_ddl(DDL)

    # ---- escrita -------------------------------------------------------------------

    def _inserir(self, tx, l: Lancamento, evento: dict):
        tx.executar(
            f"INSERT INTO lancamentos ({COLUNAS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (l.id, l.comerciante_id, l.filial_id, l.tipo, l.valor_centavos,
             l.data_lancamento, l.descricao, l.estorno_de, l.criado_em),
        )
        tx.executar(
            "INSERT INTO outbox (id, tipo_evento, payload, criado_em) VALUES (?, ?, ?, ?)",
            (evento["event_id"], evento["tipo_evento"], json.dumps(evento), agora_iso()),
        )

    def registrar(self, l: Lancamento, evento: dict, chave: str | None):
        """Devolve (lançamento, repetido). Com a mesma chave de idempotência, não duplica."""
        try:
            with self.db.transacao() as tx:
                if chave:
                    achado = tx.um(
                        "SELECT lancamento_id FROM idempotencia WHERE chave = ? AND comerciante_id = ?",
                        (chave, l.comerciante_id),
                    )
                    if achado:
                        return self._buscar(tx, l.comerciante_id, achado["lancamento_id"]), True
                self._inserir(tx, l, evento)
                if chave:
                    tx.executar(
                        "INSERT INTO idempotencia (chave, comerciante_id, lancamento_id) VALUES (?, ?, ?)",
                        (chave, l.comerciante_id, l.id),
                    )
                return l, False
        except self.db.IntegrityError:
            if not chave:
                raise
            # Corrida: outra requisição com a mesma chave gravou primeiro. Devolve a dela.
            with self.db.transacao() as tx:
                achado = tx.um(
                    "SELECT lancamento_id FROM idempotencia WHERE chave = ? AND comerciante_id = ?",
                    (chave, l.comerciante_id),
                )
                if achado:
                    return self._buscar(tx, l.comerciante_id, achado["lancamento_id"]), True
            raise

    def registrar_estorno(self, original: Lancamento, estorno: Lancamento, evento: dict):
        try:
            with self.db.transacao() as tx:
                if tx.um("SELECT id FROM lancamentos WHERE estorno_de = ?", (original.id,)):
                    raise EstornoJaRealizado("Este lançamento já foi estornado")
                self._inserir(tx, estorno, evento)
            return estorno
        except self.db.IntegrityError:
            raise EstornoJaRealizado("Este lançamento já foi estornado")

    # ---- leitura (sempre filtrando pelo comerciante do token) ------------------------

    def _buscar(self, tx, comerciante_id: str, lancamento_id: str):
        linha = tx.um(
            f"SELECT {COLUNAS} FROM lancamentos WHERE id = ? AND comerciante_id = ?",
            (lancamento_id, comerciante_id),
        )
        return _para_lancamento(linha) if linha else None

    def buscar(self, comerciante_id: str, lancamento_id: str):
        with self.db.transacao() as tx:
            return self._buscar(tx, comerciante_id, lancamento_id)

    def listar_dia(self, comerciante_id: str, dia: str, filial_id: str):
        with self.db.transacao() as tx:
            linhas = tx.todos(
                f"""SELECT {COLUNAS} FROM lancamentos
                    WHERE comerciante_id = ? AND filial_id = ? AND data_lancamento = ?
                    ORDER BY criado_em, id""",
                (comerciante_id, filial_id, dia),
            )
        return [_para_lancamento(l) for l in linhas]

    def verificar_conexao(self):
        with self.db.transacao() as tx:
            tx.um("SELECT 1 AS ok")

    # ---- outbox ----------------------------------------------------------------------

    def pendentes_outbox(self, limite: int = 100) -> list:
        with self.db.transacao() as tx:
            return tx.todos(
                """SELECT id, tipo_evento, payload, criado_em FROM outbox
                   WHERE publicado_em IS NULL ORDER BY criado_em, id LIMIT ?""",
                (limite,),
            )

    def marcar_publicado(self, evento_id: str):
        with self.db.transacao() as tx:
            tx.executar("UPDATE outbox SET publicado_em = ? WHERE id = ?", (agora_iso(), evento_id))

    def limpar_publicados(self, antes_de_iso: str) -> int:
        """Rotina de limpeza da outbox (consequência registrada na ADR-003)."""
        with self.db.transacao() as tx:
            return tx.executar(
                "DELETE FROM outbox WHERE publicado_em IS NOT NULL AND publicado_em < ?",
                (antes_de_iso,),
            )

    def resumo_outbox(self) -> dict:
        with self.db.transacao() as tx:
            linha = tx.um(
                "SELECT COUNT(*) AS pendentes, MIN(criado_em) AS mais_antigo FROM outbox WHERE publicado_em IS NULL"
            )
        idade = 0.0
        if linha["mais_antigo"]:
            mais_antigo = datetime.fromisoformat(linha["mais_antigo"])
            idade = (datetime.now(timezone.utc) - mais_antigo).total_seconds()
        return {"pendentes": int(linha["pendentes"]), "idade_max_s": max(idade, 0.0)}
