import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    database_url: str
    jwt_secret: str
    jwt_issuer: str = "idp-dev"
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/%2F"
    intervalo_publicacao_s: float = 0.5

    @staticmethod
    def da_env() -> "Config":
        return Config(
            database_url=os.environ["DATABASE_URL"],
            jwt_secret=os.environ["JWT_SECRET"],
            jwt_issuer=os.environ.get("JWT_ISSUER", "idp-dev"),
            rabbitmq_url=os.environ.get("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F"),
            intervalo_publicacao_s=float(os.environ.get("INTERVALO_PUBLICACAO_S", "0.5")),
        )
