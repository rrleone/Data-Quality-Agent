
import threading
from dataclasses import dataclass
from typing import Any, Callable

from src.monitoring.logger import configure_logger


@dataclass(frozen=True)
class ExecutionResult:
    started: bool
    result: Any = None


class ExecutionManager:
    """
    Centraliza o controle de concorrência das execuções
    iniciadas pelo Folder Watcher e pelo Scheduler.
    """

    def __init__(self, logger=None):

        self.logger = logger or configure_logger(
            name="data_quality_execution_manager"
        )

        self._execution_lock = threading.Lock()

    def execute(
        self,
        callback: Callable[[], Any],
        source: str,
    ) -> Any:
        """
        Mantém a interface original de execução.
        Retorna None quando outra execução está ativa.
        """

        outcome = self.try_execute(callback, source)

        if not outcome.started:
            return None

        return outcome.result

    def try_execute(
        self,
        callback: Callable[[], Any],
        source: str,
    ) -> ExecutionResult:
        """
        Executa uma rotina e informa separadamente
        se a execução foi autorizada.
        """

        if not callable(callback):
            raise TypeError(
                "callback deve ser uma função executável."
            )

        if not isinstance(source, str) or not source.strip():
            raise ValueError(
                "Informe uma origem válida para a execução."
            )

        if not self._execution_lock.acquire(blocking=False):

            self.logger.warning(
                "Execução recusada: já existe processamento ativo. "
                "Origem solicitante: %s",
                source,
            )

            return ExecutionResult(started=False)

        try:

            self.logger.info(
                "Execução autorizada | origem=%s",
                source,
            )

            resultado = callback()

            self.logger.info(
                "Execução finalizada | origem=%s",
                source,
            )

            return ExecutionResult(
                started=True,
                result=resultado,
            )

        except Exception:

            self.logger.exception(
                "Falha na execução | origem=%s",
                source,
            )

            raise

        finally:
            self._execution_lock.release()
