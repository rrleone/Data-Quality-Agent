
import os
import subprocess
import sys
import threading
import time

from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

from src.monitoring.execution_manager import ExecutionManager
from src.monitoring.logger import configure_logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_INPUT_DIR = PROJECT_ROOT / "data" / "entrada_teste"
DEFAULT_SCRIPT = PROJECT_ROOT / "scripts" / "executar_teste_operacional.py"

REQUIRED_FILES = (
    "clientes.csv",
    "pedidos.csv",
)


class DataQualityFileWatcher:

    def __init__(
        self,
        input_dir: str | Path = DEFAULT_INPUT_DIR,
        script_path: str | Path = DEFAULT_SCRIPT,
        required_files: tuple[str, ...] = REQUIRED_FILES,
        debounce_seconds: float = 5.0,
        stability_checks: int = 3,
        stability_interval: float = 1.0,
        process_existing: bool = False,
        execution_callback: Callable[[], object] | None = None,
        execution_manager: ExecutionManager | None = None,
    ):

        self.input_dir = Path(input_dir)
        self.script_path = Path(script_path)
        self.required_files = required_files

        self.debounce_seconds = debounce_seconds
        self.stability_checks = stability_checks
        self.stability_interval = stability_interval

        self.process_existing = process_existing
        self.execution_callback = execution_callback

        self.logger = configure_logger(
            name="data_quality_file_watcher"
        )

        self.execution_manager = (
            execution_manager
            if execution_manager is not None
            else ExecutionManager()
        )

        # PollingObserver verifica alterações periodicamente.
        # É mais adequado ao monitoramento do disco externo.
        self.observer = PollingObserver(timeout=1)

        self.timer: threading.Timer | None = None
        self.timer_lock = threading.Lock()

        self.last_processed_signature = None
        self.running = False

    def _required_files_exist(self) -> bool:

        return all(
            (self.input_dir / filename).is_file()
            for filename in self.required_files
        )

    def _get_file_signature(self) -> tuple | None:

        if not self._required_files_exist():
            return None

        signature = []

        for filename in self.required_files:

            file_path = self.input_dir / filename
            stat = file_path.stat()

            signature.append(
                (
                    filename,
                    stat.st_size,
                    stat.st_mtime_ns,
                )
            )

        return tuple(signature)

    def _wait_until_stable(self) -> bool:

        previous_signature = None
        stable_count = 0

        for _ in range(60):

            current_signature = self._get_file_signature()

            if current_signature is None:

                stable_count = 0
                previous_signature = None

            elif current_signature == previous_signature:

                stable_count += 1

                if stable_count >= self.stability_checks:
                    return True

            else:

                stable_count = 0
                previous_signature = current_signature

            time.sleep(self.stability_interval)

        self.logger.warning(
            "Arquivos não estabilizaram dentro do tempo limite."
        )

        return False

    def schedule_processing(self) -> None:

        with self.timer_lock:

            if self.timer is not None:
                self.timer.cancel()

            self.timer = threading.Timer(
                self.debounce_seconds,
                self._process_batch,
            )

            self.timer.daemon = True
            self.timer.start()

    def _execute_operational_script(self):

        if self.execution_callback is not None:
            return self.execution_callback()

        if not self.script_path.is_file():
            raise FileNotFoundError(
                f"Script operacional não encontrado: {self.script_path}"
            )

        environment = os.environ.copy()

        existing_pythonpath = environment.get("PYTHONPATH", "")

        environment["PYTHONPATH"] = (
            str(PROJECT_ROOT)
            if not existing_pythonpath
            else f"{PROJECT_ROOT}{os.pathsep}{existing_pythonpath}"
        )

        result = subprocess.run(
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

        if result.stdout:

            self.logger.info(
                "Saída operacional:\n%s",
                result.stdout,
            )

        if result.stderr:

            self.logger.error(
                "Saída de erro operacional:\n%s",
                result.stderr,
            )

        if result.returncode != 0:

            raise RuntimeError(
                "Script operacional terminou com código "
                f"{result.returncode}."
            )

        return result

    def _process_batch(self) -> None:

        if not self._required_files_exist():

            self.logger.info(
                "Aguardando os arquivos obrigatórios."
            )

            return

        if not self._wait_until_stable():
            return

        current_signature = self._get_file_signature()

        if current_signature is None:
            return

        if current_signature == self.last_processed_signature:

            self.logger.info(
                "Conjunto de arquivos sem alterações. "
                "Processamento ignorado."
            )

            return

        self.logger.info(
            "Solicitando execução ao gerenciador central."
        )

        try:

            outcome = self.execution_manager.try_execute(
                callback=self._execute_operational_script,
                source="folder_watcher",
            )

            if not outcome.started:

                self.logger.warning(
                    "Execução não autorizada pelo gerenciador central. "
                    "Novo processamento será agendado."
                )

                self.schedule_processing()
                return

            self.last_processed_signature = current_signature

            self.logger.info(
                "Processamento automático concluído."
            )

        except Exception:

            self.logger.exception(
                "Falha no processamento automático. "
                "Uma nova tentativa poderá ocorrer após outra alteração."
            )

    def start(self) -> None:

        if self.running:

            self.logger.warning(
                "Monitoramento já está ativo."
            )

            return

        if not self.input_dir.exists():

            raise FileNotFoundError(
                f"Pasta de entrada não encontrada: {self.input_dir}"
            )

        handler = _FolderEventHandler(self)

        self.observer.schedule(
            handler,
            str(self.input_dir),
            recursive=False,
        )

        self.observer.start()

        self.running = True

        self.logger.info(
            "Monitoramento iniciado: %s",
            self.input_dir,
        )

        if self.process_existing:
            self.schedule_processing()

    def stop(self) -> None:

        if not self.running:
            return

        with self.timer_lock:

            if self.timer is not None:
                self.timer.cancel()
                self.timer = None

        self.observer.stop()
        self.observer.join()

        self.running = False

        self.logger.info(
            "Monitoramento encerrado."
        )


class _FolderEventHandler(FileSystemEventHandler):

    def __init__(
        self,
        watcher: DataQualityFileWatcher,
    ):

        self.watcher = watcher

    def _handle_path(self, path: str) -> None:

        filename = Path(path).name

        if filename not in self.watcher.required_files:
            return

        self.watcher.logger.info(
            "Alteração detectada: %s",
            filename,
        )

        self.watcher.schedule_processing()

    def on_created(self, event: FileSystemEvent) -> None:

        if not event.is_directory:
            self._handle_path(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:

        if not event.is_directory:
            self._handle_path(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:

        if not event.is_directory:
            self._handle_path(event.dest_path)
