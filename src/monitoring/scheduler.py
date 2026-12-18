
import os
import subprocess
import sys

from pathlib import Path
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler

from src.monitoring.execution_manager import ExecutionManager
from src.monitoring.logger import configure_logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_SCRIPT = (
    PROJECT_ROOT
    / "scripts"
    / "executar_teste_operacional.py"
)


class DataQualityScheduler:
    """
    Agenda execuções periódicas do Data Quality Agent V3.

    Utiliza o mesmo ExecutionManager compartilhado
    com o Folder Watcher para impedir concorrência.
    """

    def __init__(
        self,
        execution_manager: ExecutionManager,
        execution_callback: Callable[[], object] | None = None,
        script_path: Path = DEFAULT_SCRIPT,
        timezone: str = "America/Sao_Paulo",
    ):
        if execution_manager is None:
            raise ValueError(
                "É necessário informar um ExecutionManager."
            )

        self.execution_manager = execution_manager
        self.execution_callback = execution_callback
        self.script_path = Path(script_path)

        self.logger = configure_logger(
            name="data_quality_scheduler"
        )

        self.scheduler = BackgroundScheduler(
            timezone=timezone
        )

        self._started = False

    def _execute_operational_script(self):
        """
        Executa o mesmo script operacional utilizado
        pelo Folder Watcher.
        """

        if self.execution_callback is not None:
            return self.execution_callback()

        if not self.script_path.is_file():
            raise FileNotFoundError(
                f"Script operacional não encontrado: "
                f"{self.script_path}"
            )

        environment = os.environ.copy()

        existing_pythonpath = environment.get("PYTHONPATH", "")

        environment["PYTHONPATH"] = (
            str(PROJECT_ROOT)
            if not existing_pythonpath
            else f"{PROJECT_ROOT}{os.pathsep}{existing_pythonpath}"
        )

        processo = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
            ],
            cwd=str(PROJECT_ROOT),
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        if processo.stdout:
            self.logger.info(
                "Saída do processamento:\n%s",
                processo.stdout,
            )

        if processo.stderr:
            self.logger.warning(
                "Saída de erro do processamento:\n%s",
                processo.stderr,
            )

        if processo.returncode != 0:
            raise RuntimeError(
                "O script operacional terminou com código "
                f"{processo.returncode}."
            )

        return processo.returncode

    def execute_scheduled_job(self):
        """
        Solicita uma execução ao gerenciador central.
        """

        self.logger.info(
            "Execução programada solicitada pelo Scheduler."
        )

        try:
            resultado = self.execution_manager.try_execute(
                callback=self._execute_operational_script,
                source="scheduler",
            )

            if not resultado.started:
                self.logger.warning(
                    "Execução programada não iniciada: "
                    "já existe outro processamento ativo."
                )
                return None

            self.logger.info(
                "Execução programada concluída."
            )

            return resultado.result

        except Exception:
            self.logger.exception(
                "Falha na execução programada."
            )
            return None

    def add_interval_job(
        self,
        minutes: int = 60,
        job_id: str = "data_quality_interval",
    ):
        if minutes < 1:
            raise ValueError(
                "O intervalo deve ser de pelo menos 1 minuto."
            )

        self.scheduler.add_job(
            func=self.execute_scheduled_job,
            trigger="interval",
            minutes=minutes,
            id=job_id,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

        self.logger.info(
            "Agendamento configurado: intervalo de %s minutos.",
            minutes,
        )

    def start(self):
        if self._started:
            self.logger.warning(
                "Scheduler já está em execução."
            )
            return

        self.scheduler.start()
        self._started = True
        self.logger.info("Data Quality Scheduler iniciado.")

    def stop(self, wait: bool = True):
        if not self._started:
            return

        self.scheduler.shutdown(wait=wait)
        self._started = False
        self.logger.info("Data Quality Scheduler encerrado.")
