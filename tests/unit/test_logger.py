
import logging

from pathlib import Path

from src.monitoring.logger import configure_logger


def test_cria_logger_com_nivel_info(tmp_path):
    log_file = tmp_path / "teste.log"

    logger = configure_logger(
        name="teste_data_quality",
        log_file=log_file
    )

    assert logger.level == logging.INFO


def test_cria_arquivo_de_log(tmp_path):
    log_file = tmp_path / "teste_data_quality.log"

    logger = configure_logger(
        name="teste_arquivo_log",
        log_file=log_file
    )

    logger.info("Teste de registro")

    for handler in logger.handlers:
        handler.flush()

    assert log_file.exists()
    assert "Teste de registro" in log_file.read_text(
        encoding="utf-8"
    )


def test_nao_duplica_handlers(tmp_path):
    log_file = tmp_path / "teste_handlers.log"

    logger = configure_logger(
        name="teste_handlers",
        log_file=log_file
    )

    quantidade_inicial = len(logger.handlers)

    configure_logger(
        name="teste_handlers",
        log_file=log_file
    )

    assert len(logger.handlers) == quantidade_inicial


def test_cria_diretorio_de_logs(tmp_path):
    log_file = tmp_path / "logs" / "subpasta" / "teste.log"

    logger = configure_logger(
        name="teste_diretorio",
        log_file=log_file
    )

    logger.info("Diretorio criado")

    assert log_file.parent.exists()
    assert log_file.exists()
