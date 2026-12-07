from .api import criar_app
from .config import Config
from .observabilidade import configurar_logs

configurar_logs("lancamentos")
app = criar_app(Config.da_env())
