"""Estado de uma execução em disco: <pasta>/execucao.json (escrita atômica)."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from src.servico.entrada import id_valido  # noqa: F401 (reexportado: a API usa estado.id_valido)

ABERTOS = ("em_fila", "em_execucao")


def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ler(pasta: Path) -> dict[str, Any] | None:
    arquivo = pasta / "execucao.json"
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def gravar(pasta: Path, dados: dict[str, Any]) -> None:
    temporario = pasta / f".execucao.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporario, pasta / "execucao.json")


def marcar_erro(pasta: Path, codigo: str, mensagem: str, *, so_se_aberta: bool = False) -> None:
    dados = ler(pasta)
    if dados is None or (so_se_aberta and dados.get("estado") not in ABERTOS):
        return
    dados.update(estado="erro", erro={"codigo": codigo, "mensagem": mensagem}, resumo=None, concluida_em=agora())
    gravar(pasta, dados)


def marcar_interrompidas(raiz: Path) -> int:
    """No início da API: o que ficou aberto de uma execução anterior não vai terminar."""
    n = 0
    if not raiz.is_dir():
        return n
    for pasta in raiz.iterdir():
        if pasta.is_dir() and id_valido(pasta.name):
            dados = ler(pasta)
            if dados and dados.get("estado") in ABERTOS:
                marcar_erro(pasta, "interrompida", "A API foi reiniciada antes de a execução terminar.")
                n += 1
    return n
