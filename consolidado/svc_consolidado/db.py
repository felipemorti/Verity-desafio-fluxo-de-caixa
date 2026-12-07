"""Acesso ao banco com SQL portável: PostgreSQL em produção, SQLite nos testes.

Os comandos SQL usam '?' como marcador. Para o PostgreSQL ele é convertido em '%s'.
"""
import sqlite3
import threading
from contextlib import contextmanager


class Tx:
    """Uma transação aberta: tudo o que for executado aqui é confirmado ou desfeito junto."""

    def __init__(self, conn, dialeto: str):
        self._dialeto = dialeto
        if dialeto == "postgres":
            import psycopg2.extras
            self._cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        else:
            self._cur = conn.cursor()

    def executar(self, sql: str, params: tuple = ()) -> int:
        if self._dialeto == "postgres":
            sql = sql.replace("?", "%s")
        self._cur.execute(sql, params)
        return self._cur.rowcount

    def um(self, sql: str, params: tuple = ()):
        self.executar(sql, params)
        linha = self._cur.fetchone()
        return dict(linha) if linha is not None else None

    def todos(self, sql: str, params: tuple = ()) -> list:
        self.executar(sql, params)
        return [dict(l) for l in self._cur.fetchall()]


class Database:
    def __init__(self, url: str):
        self.url = url
        self._lock = threading.Lock()
        if url.startswith("sqlite:///"):
            self.dialeto = "sqlite"
            self._caminho = url[len("sqlite:///"):]
            self.IntegrityError = sqlite3.IntegrityError
            self._pool = None
        else:
            import psycopg2
            import psycopg2.pool
            self.dialeto = "postgres"
            self.IntegrityError = psycopg2.IntegrityError
            self._pool = psycopg2.pool.ThreadedConnectionPool(1, 10, dsn=url)

    def _abrir(self):
        if self.dialeto == "sqlite":
            conn = sqlite3.connect(self._caminho, timeout=10)
            conn.row_factory = sqlite3.Row
            return conn
        return self._pool.getconn()

    def _devolver(self, conn):
        if self.dialeto == "sqlite":
            conn.close()
        else:
            self._pool.putconn(conn)

    @contextmanager
    def transacao(self):
        conn = self._abrir()
        try:
            yield Tx(conn, self.dialeto)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            self._devolver(conn)

    def executar_ddl(self, comandos: list):
        with self.transacao() as tx:
            for sql in comandos:
                tx.executar(sql)
