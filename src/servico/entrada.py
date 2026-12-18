"""Regras de entrada compartilhadas pela CLI, pela API e pela interface."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from src.servico.erros import ErroEntrada

EXTENSOES = (".csv", ".parquet", ".xls", ".xlsx")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")


def nome_arquivo_seguro(nome: str) -> str:
    """Nome final do arquivo enviado, sem caminho; recusa o que não for tabela suportada."""
    bruto = str(nome or "")
    if _CONTROLE.search(bruto):
        raise ErroEntrada(f"Arquivo '{bruto!r}' recusado: o nome tem caracteres de controle.")
    texto = bruto.strip()
    if "/" in texto or "\\" in texto:
        raise ErroEntrada(f"Arquivo '{texto}' recusado: o nome não pode ter pastas.")
    if not texto or texto in (".", "..") or ".." in texto:
        raise ErroEntrada(f"Arquivo '{texto}' recusado: nome inválido.")
    caminho = Path(texto)
    if caminho.suffix.lower() not in EXTENSOES or not caminho.stem or caminho.stem.startswith("."):
        raise ErroEntrada(
            f"Arquivo '{texto}' recusado: use CSV, Parquet, XLS ou XLSX "
            "(o nome do arquivo vira o nome da tabela).")
    return texto


def id_valido(texto: object) -> bool:
    """Só o formato canônico de uuid (minúsculo, com hífens) vira run_id, nome de pasta e campo de log."""
    try:
        return str(uuid.UUID(texto)) == texto  # type: ignore[arg-type]
    except (ValueError, AttributeError, TypeError):
        return False
