FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DQA_DADOS=/dados \
    DQA_LOG=stderr

WORKDIR /app

# Dependências primeiro (camada em cache), com as versões exatas de constraints-api.txt.
COPY requirements-api.txt constraints-api.txt ./
RUN pip install -r requirements-api.txt -c constraints-api.txt

# Só o núcleo: src/ (sem app/, Streamlit, testes, benchmarks ou dados).
COPY --chmod=u=rwX,go=rX src/ ./src/

RUN useradd --system --uid 10001 --user-group --no-create-home dqa \
    && mkdir -p /dados \
    && chown dqa:dqa /dados
USER dqa
VOLUME /dados
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=3).status == 200 else 1)"]

# API em 0.0.0.0 dentro do contêiner (o compose publica só em 127.0.0.1). Sem DQA_TOKEN não há autenticação; com ele,
# só Bearer estático em HTTP puro: sem TLS, não exponha na rede.
# CLI: docker run <imagem> python -m src.cli ...
CMD ["python", "-m", "src.api", "--host", "0.0.0.0", "--port", "8000"]
