"""Raiz única dos dados do app.

    data/execucoes/<id>/       uma pasta por execução (services/execucoes.py)
    data/regras/<conjunto>/    versões aprovadas das regras (services/regras.py)

A variável de ambiente DQA_DADOS troca a raiz (usada nos testes). Lida a cada
chamada, nunca guardada em constante.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from services import modo

PROJECT_DIR = Path(__file__).resolve().parents[2]


def raiz_dados() -> Path:
    return Path(os.environ.get("DQA_DADOS") or PROJECT_DIR / "data")


def pasta_execucoes() -> Path:
    return raiz_dados() / "execucoes"


def pasta_regras() -> Path:
    return raiz_dados() / "regras"


_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")
_CONJUNTO = re.compile(r"^[\w][\w.-]*$")


def nome_conjunto(nome: str) -> str:
    """Nome de conjunto que vira nome de pasta: letras, números, _ - . (espaços viram _)."""
    texto = str(nome or "").strip()
    if _CONTROLE.search(texto):
        raise ValueError("O nome do conjunto tem caracteres de controle.")
    texto = re.sub(r"\s+", "_", texto)
    if not texto or ".." in texto or not _CONJUNTO.match(texto):
        raise ValueError(
            f"Nome de conjunto inválido: '{nome}'. Use letras, números, espaço, _ - ou ponto "
            "(sem barras e sem começar com ponto).")
    return texto


def gravar_texto_atomico(caminho: Path, texto: str) -> None:
    """Grava por substituição atômica: quem lê nunca vê o arquivo pela metade."""
    modo.exigir_escrita("gravar arquivos")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=caminho.parent,
                                     prefix=f".{caminho.name}.", suffix=".tmp",
                                     delete=False) as arquivo:
        arquivo.write(texto)
        temporario = Path(arquivo.name)
    os.replace(temporario, caminho)


def gravar_json(caminho: Path, dados: Any) -> None:
    gravar_texto_atomico(caminho, json.dumps(dados, ensure_ascii=False, indent=2, default=str))


def ler_json(caminho: Path) -> Any:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))
