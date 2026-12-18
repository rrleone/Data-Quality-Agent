"""Evidências medidas, lidas de app/config/evidencias.yaml.

São números de testes feitos fora do app (conjunto de controle, volume, cascata), não dados da
execução do usuário. Ficam no arquivo, com a fonte de cada um, e nunca no código das telas.
Arquivo ausente ou inválido: `carregar` devolve None e as telas simplesmente não mostram o bloco.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

_ESPACOS = re.compile(r"[ \t\r\n]+")   # só espaço comum: o espaço não separável (U+00A0) tem de sobreviver


def _limpo(texto) -> str:
    return _ESPACOS.sub(" ", str(texto)).strip()


ARQUIVO = Path(__file__).resolve().parents[1] / "config" / "evidencias.yaml"


def carregar(arquivo: Path | None = None) -> dict | None:
    try:
        dados = yaml.safe_load(Path(arquivo or ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    return dados if isinstance(dados, dict) else None


def selos(dados: dict | None) -> list[dict]:
    """Selos da Início com valor e frase preenchidos (a letra miúda é opcional)."""
    itens = (dados or {}).get("selos")
    if not isinstance(itens, list):
        return []
    return [{"valor": str(s["valor"]).strip(), "frase": str(s["frase"]).strip(),
             "letra": str(s.get("letra") or "").strip(), "fonte": str(s.get("fonte") or "")}
            for s in itens if isinstance(s, dict) and str(s.get("valor") or "").strip()
            and str(s.get("frase") or "").strip()]


def diferencial(dados: dict | None, chave: str) -> dict | None:
    """Bloco de números de um cartão "O que o DQA faz de diferente"; None se faltar."""
    bloco = ((dados or {}).get("diferenciais") or {}).get(chave)
    return bloco if isinstance(bloco, dict) else None


def erros_dimensao(dados: dict | None, dimensao: str) -> int | None:
    """Erros da dimensão no teste (inteiro); None se faltar ou não for inteiro."""
    bloco = ((dados or {}).get("dimensoes") or {}).get(dimensao)
    erros = bloco.get("erros") if isinstance(bloco, dict) else None
    return erros if isinstance(erros, int) and not isinstance(erros, bool) else None


def abertura(dados: dict | None) -> str:
    """Parágrafo de abertura da Sobre; vazio se faltar."""
    bloco = (dados or {}).get("abertura")
    texto = bloco.get("texto") if isinstance(bloco, dict) else None
    return _limpo(texto) if texto else ""


def rotulo_dimensoes(dados: dict | None) -> str:
    """Conjunto e condição da medição "No teste: N erros" (uma frase para as 5 dimensões); vazio se faltar."""
    texto = (dados or {}).get("dimensoes_rotulo")
    return str(texto).strip() if texto else ""


def linhas_de_texto(bloco: dict | None) -> list[str]:
    """`texto` de um diferencial como lista de frases (aceita texto simples ou lista)."""
    texto = (bloco or {}).get("texto")
    itens = texto if isinstance(texto, list) else [texto]
    return [_limpo(i) for i in itens if i]


def credito(dados: dict | None) -> str:
    """Crédito dos dados de demonstração (rodapé de todas as telas); vazio se faltar."""
    bloco = (dados or {}).get("vitrine")
    texto = bloco.get("credito") if isinstance(bloco, dict) else None
    return _limpo(texto) if texto else ""


def texto_vitrine(dados: dict | None, chave: str) -> str:
    """Texto do modo vitrine (faixa do topo, aviso do cartão de volume); vazio se faltar."""
    bloco = (dados or {}).get("vitrine")
    texto = bloco.get(chave) if isinstance(bloco, dict) else None
    return _limpo(texto) if isinstance(texto, str) and texto.strip() else ""


def demonstracao(dados: dict | None) -> dict | None:
    """Conjunto da demonstração e os textos da faixa; None se faltar algum campo."""
    bloco = ((dados or {}).get("vitrine") or {}).get("demonstracao")
    campos = ("conjunto", "nome", "faixa", "regras_sem_edicao", "regras_editadas")
    if isinstance(bloco, dict) and all(isinstance(bloco.get(c), str) and bloco[c].strip() for c in campos):
        return {c: bloco[c].strip() for c in campos}
    return None
