"""DQA_LOG: "stdout" ou uma pasta; sem a variável, o comportamento antigo (logs/ do repositório)."""
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from src.monitoring.logger import configure_logger

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture
def limpo():
    nomes = []

    def novo(nome):
        nomes.append(nome)
        return nome
    yield novo
    for n in nomes:
        lg = logging.getLogger(n)
        for h in list(lg.handlers):
            lg.removeHandler(h)
            h.close()


def test_sem_variavel_grava_em_logs_do_repositorio(monkeypatch, limpo):
    monkeypatch.delenv("DQA_LOG", raising=False)
    lg = configure_logger(limpo("t_sem_var"))
    h = lg.handlers[0]
    assert isinstance(h, RotatingFileHandler)
    assert Path(h.baseFilename) == RAIZ / "logs" / "data_quality_agent.log"


def test_stdout(monkeypatch, limpo, capsys):
    monkeypatch.setenv("DQA_LOG", "stdout")
    lg = configure_logger(limpo("t_stdout"))
    assert len(lg.handlers) == 1 and not isinstance(lg.handlers[0], RotatingFileHandler)
    lg.info("olá mundo")
    assert "olá mundo" in capsys.readouterr().out


def test_pasta(monkeypatch, limpo, tmp_path):
    monkeypatch.setenv("DQA_LOG", str(tmp_path / "meus_logs"))
    lg = configure_logger(limpo("t_pasta"))
    lg.info("registro")
    lg.handlers[0].flush()
    assert (tmp_path / "meus_logs" / "data_quality_agent.log").read_text(encoding="utf-8").count("registro") == 1


def test_arquivo_explicito_vence_a_variavel(monkeypatch, limpo, tmp_path):
    monkeypatch.setenv("DQA_LOG", "stdout")
    lg = configure_logger(limpo("t_expl"), log_file=tmp_path / "x" / "a.log")
    assert isinstance(lg.handlers[0], RotatingFileHandler)
    assert Path(lg.handlers[0].baseFilename) == tmp_path / "x" / "a.log"


def test_variavel_vazia_conta_como_ausente(monkeypatch, limpo):
    monkeypatch.setenv("DQA_LOG", "")
    lg = configure_logger(limpo("t_vazia"))
    assert isinstance(lg.handlers[0], RotatingFileHandler)


def test_stderr(monkeypatch, limpo, capsys):
    monkeypatch.setenv("DQA_LOG", "stderr")
    lg = configure_logger(limpo("t_stderr"))
    assert len(lg.handlers) == 1 and not isinstance(lg.handlers[0], RotatingFileHandler)
    lg.info("vai para o stderr")
    saida = capsys.readouterr()
    assert "vai para o stderr" in saida.err and saida.out == ""
