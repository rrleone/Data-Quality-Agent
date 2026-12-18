"""run_id da execução em curso (ContextVar). `executar()` o define; o filtro do logger o põe em cada linha.

Não atravessa processo, e não precisa: o serviço roda inteiro dentro do processo que loga (inclusive no worker
spawn da API)."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

_RUN_ID: ContextVar[str | None] = ContextVar("dqa_run_id", default=None)


def run_id_atual() -> str | None:
    return _RUN_ID.get()


@contextmanager
def com_run_id(run_id: str) -> Iterator[None]:
    token = _RUN_ID.set(run_id)
    try:
        yield
    finally:
        _RUN_ID.reset(token)
