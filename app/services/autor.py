"""Dados do autor para a tela Sobre, lidos de app/config/autor.yaml."""
from __future__ import annotations

from pathlib import Path

import yaml

ARQUIVO = Path(__file__).resolve().parents[1] / "config" / "autor.yaml"
CAMPOS = {
    "nome": "Renato Leone",
    "areas": "DADOS | IA | BI",
    "bio": "[SUA BIO]",
    "linkedin": "[LINKEDIN]",
    "github": "[GITHUB]",
    "email": "[E-MAIL]",
    "site": "[SITE]",
}


def preenchido(valor: str | None) -> bool:
    """Falso para vazio ou para o marcador entre colchetes ainda não trocado."""
    texto = str(valor or "").strip()
    return bool(texto) and not (texto.startswith("[") and texto.endswith("]"))


def carregar(arquivo: Path | None = None) -> dict[str, str]:
    arquivo = Path(arquivo or ARQUIVO)
    dados = {}
    if arquivo.is_file():
        dados = yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {}
    return {campo: str(dados.get(campo) or padrao) for campo, padrao in CAMPOS.items()}


def contatos(dados: dict[str, str]) -> list[tuple[str, str]]:
    """Contatos (linkedin, e-mail, site, github) que estão preenchidos, nessa ordem; marcador não conta."""
    return [(campo, dados[campo].strip()) for campo in ("linkedin", "email", "site", "github")
            if preenchido(dados.get(campo))]


def bio(dados: dict[str, str]) -> str | None:
    """Texto da bio, ou None se estiver vazio ou ainda for o marcador entre colchetes."""
    return dados["bio"].strip() if preenchido(dados.get("bio")) else None
