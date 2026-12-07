"""Validação do token JWT (OAuth2) e dos escopos.

O token é emitido por um provedor de identidade. Localmente, ele é substituído pelo
serviço 'idp-dev' (apenas para desenvolvimento). O comerciante vem sempre do token.
"""
from functools import wraps

import jwt
from flask import current_app, g, jsonify, request


def requer_escopo(escopo: str):
    def decorador(funcao):
        @wraps(funcao)
        def interno(*args, **kwargs):
            cfg = current_app.config["APP_CONFIG"]
            cabecalho = request.headers.get("Authorization", "")
            if not cabecalho.startswith("Bearer "):
                return jsonify(erro="nao_autenticado", mensagem="Token ausente"), 401
            try:
                claims = jwt.decode(
                    cabecalho[7:],
                    cfg.jwt_secret,
                    algorithms=["HS256"],
                    issuer=cfg.jwt_issuer,
                    options={"require": ["exp", "iss", "sub"]},
                )
            except jwt.PyJWTError:
                return jsonify(erro="nao_autenticado", mensagem="Token inválido ou expirado"), 401

            comerciante = claims.get("comerciante_id")
            if not comerciante:
                return jsonify(erro="nao_autenticado", mensagem="Token sem comerciante"), 401
            if escopo not in str(claims.get("scope", "")).split():
                return jsonify(erro="sem_permissao", mensagem=f"Escopo necessário: {escopo}"), 403

            g.comerciante_id = comerciante
            return funcao(*args, **kwargs)

        return interno

    return decorador
