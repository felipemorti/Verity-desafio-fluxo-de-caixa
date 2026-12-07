"""Ajudantes comuns dos testes: banco temporário (SQLite) e tokens de teste."""
import os
import tempfile
import time

import jwt

SEGREDO = "segredo-de-teste-com-mais-de-32-caracteres"
EMISSOR = "idp-dev"
ESCOPOS_TODOS = "lancamentos:escrita lancamentos:leitura saldo:leitura"


def url_banco_temporario() -> str:
    pasta = tempfile.mkdtemp(prefix="fluxo-teste-")
    return "sqlite:///" + os.path.join(pasta, "teste.db")


def token(comerciante="comerciante-001", escopos=ESCOPOS_TODOS, expira_em=600, segredo=SEGREDO):
    agora = int(time.time())
    return jwt.encode(
        {"iss": EMISSOR, "sub": comerciante, "comerciante_id": comerciante,
         "scope": escopos, "iat": agora, "exp": agora + expira_em},
        segredo, algorithm="HS256",
    )


def cabecalhos(comerciante="comerciante-001", escopos=ESCOPOS_TODOS, **extras):
    h = {"Authorization": f"Bearer {token(comerciante, escopos)}"}
    h.update(extras)
    return h
