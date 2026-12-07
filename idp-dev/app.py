"""Provedor de identidade SOMENTE PARA DESENVOLVIMENTO.

Faz o papel do provedor OAuth2 externo (ex.: Keycloak, Cognito) no ambiente local:
emite tokens JWT pelo fluxo 'client credentials'. Não usar em produção.
"""
import hmac
import os
import time

import jwt
from flask import Flask, jsonify, request

SEGREDO = os.environ["JWT_SECRET"]
EMISSOR = os.environ.get("JWT_ISSUER", "idp-dev")
VALIDADE_S = 900
ESCOPOS = "lancamentos:escrita lancamentos:leitura saldo:leitura"

# "cliente:segredo,cliente:segredo". O cliente é o próprio comerciante.
CLIENTES = dict(
    par.split(":", 1)
    for par in os.environ.get("CLIENTES", "comerciante-001:segredo-001,comerciante-002:segredo-002").split(",")
)

app = Flask(__name__)


@app.post("/auth/token")
def emitir_token():
    dados = request.get_json(silent=True) or request.form
    cliente = dados.get("client_id")
    segredo = dados.get("client_secret", "")
    esperado = CLIENTES.get(cliente)
    if esperado is None or not hmac.compare_digest(esperado, str(segredo)):
        return jsonify(erro="credenciais_invalidas"), 401
    agora = int(time.time())
    token = jwt.encode(
        {"iss": EMISSOR, "sub": cliente, "comerciante_id": cliente, "scope": ESCOPOS,
         "iat": agora, "exp": agora + VALIDADE_S},
        SEGREDO, algorithm="HS256",
    )
    return jsonify(access_token=token, token_type="Bearer", expires_in=VALIDADE_S)


@app.get("/health/live")
def vivo():
    return jsonify(status="vivo")
