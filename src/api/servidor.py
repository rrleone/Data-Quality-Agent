"""`python -m src.api`: sobe a API (127.0.0.1 por padrão; sem DQA_TOKEN não há autenticação; sem TLS, não exponha na rede)."""
from __future__ import annotations

import argparse
from typing import Sequence

from src.api.config import Config


def argumentos(argv: Sequence[str] | None = None) -> argparse.Namespace:
    padrao = Config.from_env()
    p = argparse.ArgumentParser(prog="python -m src.api", description="API do Data Quality Agent.")
    p.add_argument("--host", default=padrao.host, help="endereço (padrão 127.0.0.1 ou DQA_HOST)")
    p.add_argument("--port", type=int, default=padrao.port, help="porta (padrão 8000 ou DQA_PORT)")
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    import uvicorn
    from src.api.app import criar_app
    a = argumentos(argv)
    uvicorn.run(criar_app(), host=a.host, port=a.port)
    return 0
