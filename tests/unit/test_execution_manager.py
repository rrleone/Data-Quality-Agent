
import threading
import time
from unittest.mock import Mock

import pytest

from src.monitoring.execution_manager import ExecutionManager


def test_execucao_autorizada():
    manager = ExecutionManager()
    callback = Mock(return_value="concluido")

    resultado = manager.execute(
        callback=callback,
        source="folder_watcher",
    )

    assert resultado == "concluido"
    callback.assert_called_once()


def test_execucao_simultanea_e_bloqueada():
    manager = ExecutionManager()

    iniciou = threading.Event()
    liberar = threading.Event()
    resultado_segundo = []

    def primeira_execucao():
        iniciou.set()
        liberar.wait(timeout=3)
        return "primeira"

    thread = threading.Thread(
        target=lambda: manager.execute(
            callback=primeira_execucao,
            source="folder_watcher",
        )
    )

    thread.start()

    assert iniciou.wait(timeout=2)

    callback_segundo = Mock()

    resultado = manager.execute(
        callback=callback_segundo,
        source="scheduler",
    )

    resultado_segundo.append(resultado)

    liberar.set()
    thread.join(timeout=3)

    assert not thread.is_alive()
    assert resultado_segundo == [None]
    callback_segundo.assert_not_called()


def test_execucao_posterior_e_liberada():
    manager = ExecutionManager()

    primeira = Mock(return_value="primeira")
    segunda = Mock(return_value="segunda")

    manager.execute(primeira, "folder_watcher")
    resultado = manager.execute(segunda, "scheduler")

    assert resultado == "segunda"
    primeira.assert_called_once()
    segunda.assert_called_once()


def test_falha_libera_bloqueio_para_nova_execucao():
    manager = ExecutionManager()

    callback_com_falha = Mock(
        side_effect=RuntimeError("Falha simulada")
    )

    with pytest.raises(RuntimeError):
        manager.execute(
            callback_com_falha,
            "folder_watcher",
        )

    callback_sucesso = Mock(return_value="concluido")

    resultado = manager.execute(
        callback_sucesso,
        "scheduler",
    )

    assert resultado == "concluido"
    callback_sucesso.assert_called_once()


def test_origem_invalida_e_rejeitada():
    manager = ExecutionManager()

    with pytest.raises(ValueError):
        manager.execute(
            callback=Mock(),
            source="",
        )
