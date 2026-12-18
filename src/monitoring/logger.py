
import json
import logging
import os
import sys

from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.monitoring import contexto


class FiltroRunId(logging.Filter):
    """Põe `record.run_id` (o da execução em curso, ou None) em cada registro do logger."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = contexto.run_id_atual()
        return True


class FormatoTexto(logging.Formatter):
    """O formato de sempre; só ganha ` | run_id=<id>` no fim quando há uma execução em curso."""

    def format(self, record: logging.LogRecord) -> str:
        linha = super().format(record)
        run_id = getattr(record, "run_id", None)
        return f"{linha} | run_id={run_id}" if run_id else linha


class FormatoJson(logging.Formatter):
    """Uma linha JSON por registro: ts, nivel, logger, run_id, mensagem (+ excecao, se houver)."""

    def format(self, record: logging.LogRecord) -> str:
        dados = {
            "ts": self.formatTime(record, "%Y-%m-%d %H:%M:%S"),
            "nivel": record.levelname,
            "logger": record.name,
            "run_id": getattr(record, "run_id", None),
            "mensagem": record.getMessage(),
        }
        if record.exc_info:
            dados["excecao"] = self.formatException(record.exc_info)
        return json.dumps(dados, ensure_ascii=False)


def configure_logger(
    name: str = "data_quality_agent",
    log_file: str | Path | None = None
) -> logging.Logger:
    """
    Configura o logger do Data Quality Agent.

    Registra eventos em arquivo com rotação automática,
    evitando duplicação de handlers.
    """

    logger = logging.getLogger(name)

    logger.setLevel(logging.INFO)
    logger.propagate = False

    # O filtro vale também no retorno antecipado (logger configurado antes), sem duplicar.
    if not any(isinstance(f, FiltroRunId) for f in logger.filters):
        logger.addFilter(FiltroRunId())

    # Evita adicionar handlers duplicados.
    if logger.handlers:
        return logger

    # DQA_LOG_FORMATO: "texto" (padrão) ou "json"; qualquer outro valor vale como texto.
    formato = os.environ.get("DQA_LOG_FORMATO", "").strip().lower()
    if formato not in ("", "texto", "json"):
        print(f"AVISO: DQA_LOG_FORMATO={os.environ['DQA_LOG_FORMATO']!r} não é aceito (use 'texto' ou 'json'); "
              "seguindo em texto.", file=sys.stderr)
    if formato == "json":
        formatter: logging.Formatter = FormatoJson()
    else:
        formatter = FormatoTexto(
            fmt=(
                "%(asctime)s | %(levelname)s | "
                "%(name)s | %(message)s"
            ),
            datefmt="%Y-%m-%d %H:%M:%S"
        )

    # DQA_LOG (só quando nenhum arquivo foi pedido): "stdout", "stderr" ou uma pasta.
    destino = os.environ.get("DQA_LOG", "").strip() if log_file is None else ""
    if destino.lower() in ("stdout", "stderr"):
        console = logging.StreamHandler(sys.stderr if destino.lower() == "stderr" else sys.stdout)
        console.setLevel(logging.INFO)
        console.setFormatter(formatter)
        logger.addHandler(console)
        return logger

    if log_file is None and destino:
        log_file = Path(destino) / "data_quality_agent.log"

    if log_file is None:
        project_root = Path(__file__).resolve().parents[2]
        log_file = project_root / "logs" / "data_quality_agent.log"

    log_path = Path(log_file)

    # Cria os diretórios necessários.
    log_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    file_handler = RotatingFileHandler(
        filename=log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )

    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)

    return logger
