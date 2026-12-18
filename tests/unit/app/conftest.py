"""Pastas isoladas para os testes dos serviços e das telas do app.

Nenhum teste escreve em data/: a raiz de dados do app vem da variável DQA_DADOS
(apontada para o tmp_path) e as pastas do histórico antigo são redirecionadas.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from dados_app import arquivos_sinteticos


@pytest.fixture
def dados(tmp_path, monkeypatch) -> Path:
    """Raiz de dados isolada: data/execucoes, data/regras e o histórico antigo no tmp_path."""
    raiz = tmp_path / "data"
    monkeypatch.setenv("DQA_DADOS", str(raiz))

    from src.monitoring import execution_history, historical_report_reader

    monkeypatch.setattr(execution_history, "HISTORY_DIR", raiz / "saida_teste" / "historico")
    monkeypatch.setattr(historical_report_reader, "REPORTS_HISTORY_DIR",
                        raiz / "relatorios_historico")
    monkeypatch.setattr(historical_report_reader, "TEMP_DIR", raiz / "execucoes_temporarias")
    return raiz


@pytest.fixture
def arquivos_csv():
    return arquivos_sinteticos("csv")
