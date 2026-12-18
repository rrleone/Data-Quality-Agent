"""Configuração da API (variáveis de ambiente DQA_*)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

MB = 2**20
RAIZ_PADRAO = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Config:
    raiz_dados: Path = RAIZ_PADRAO
    max_arquivo: int = 200 * MB
    max_requisicao: int = 500 * MB
    max_contrato: int = 1 * MB
    workers: int = 1
    host: str = "127.0.0.1"
    port: int = 8000
    versao: str = field(default="1", repr=False)
    token: str | None = field(default=None, repr=False)   # DQA_TOKEN; ausente ou vazio = API aberta

    def __post_init__(self):
        if self.token is not None and self.token != "" and not self.token.strip():
            raise ValueError("DQA_TOKEN só tem espaços: defina um token de verdade ou deixe a variável vazia.")

    @property
    def pasta_execucoes(self) -> Path:
        # separada de data/execucoes, que é do app
        return Path(self.raiz_dados) / "api" / "execucoes"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        env = os.environ if env is None else env
        padrao = cls()

        def numero(nome: str, base: int, fator: int = 1) -> int:
            bruto = env.get(nome)
            if bruto in (None, ""):
                return base
            try:
                valor = int(bruto)
            except ValueError as erro:
                raise ValueError(f"{nome} deve ser um número inteiro (recebi {bruto!r}).") from erro
            if valor < 1:
                raise ValueError(f"{nome} deve ser maior que zero.")
            return valor * fator

        token = env.get("DQA_TOKEN")
        if token is not None and token != "" and not token.strip():
            raise ValueError("DQA_TOKEN só tem espaços: defina um token de verdade ou deixe a variável vazia.")

        return cls(
            token=(token.strip() or None) if token else None,
            raiz_dados=Path(env["DQA_DADOS"]) if env.get("DQA_DADOS") else padrao.raiz_dados,
            max_arquivo=numero("DQA_MAX_ARQUIVO_MB", padrao.max_arquivo, MB),
            max_requisicao=numero("DQA_MAX_REQUISICAO_MB", padrao.max_requisicao, MB),
            workers=numero("DQA_WORKERS", padrao.workers),
            host=env.get("DQA_HOST") or padrao.host,
            port=numero("DQA_PORT", padrao.port),
        )
