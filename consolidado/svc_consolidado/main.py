from .api import criar_app
from .config import Config
from .consumidor import iniciar_em_thread
from .observabilidade import configurar_logs

configurar_logs("consolidado")
_config = Config.da_env()
app = criar_app(_config)
if _config.consumidor_ativo:
    iniciar_em_thread(_config.rabbitmq_url, app.config["SERVICO"], app.config["METRICAS"])
