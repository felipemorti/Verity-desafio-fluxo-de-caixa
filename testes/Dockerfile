# Imagem só para rodar os testes (usa SQLite e uma fila em memória: não precisa de banco nem de RabbitMQ).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir "Flask>=3.0,<4" "PyJWT>=2.8,<3" tzdata
COPY lancamentos/svc_lancamentos ./lancamentos/svc_lancamentos
COPY consolidado/svc_consolidado ./consolidado/svc_consolidado
COPY testes ./testes
ENV PYTHONPATH=/app/lancamentos:/app/consolidado:/app/testes
CMD ["python", "-m", "unittest", "discover", "-s", "testes", "-v"]
