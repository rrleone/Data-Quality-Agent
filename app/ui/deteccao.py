"""Detecção dos CSV (codificação, separador, decimal) em linhas de tabela, em português simples."""
from __future__ import annotations

from ui import componentes as c

SEPARADORES = {";": "ponto e vírgula", ",": "vírgula", "\t": "tabulação", "|": "barra vertical"}


def rotulo_separador(separador: str) -> str:
    return SEPARADORES.get(separador, separador)


def linhas(deteccoes: dict[str, dict]) -> list[list[str]]:
    """Uma linha por tabela, em ordem alfabética: tabela, codificação, separador, decimal."""
    return [[tabela, d.get("codificacao"), rotulo_separador(d.get("separador", "")), d.get("decimal")]
            for tabela, d in sorted(deteccoes.items())]


def tabela(deteccoes: dict[str, dict]) -> str:
    """HTML da tabela "Como cada CSV foi lido"; vazio quando não há CSV."""
    if not deteccoes:
        return ""
    return c.tabela_html([("Tabela", False), ("Codificação", False), ("Separador", False),
                          ("Decimal", False)], linhas(deteccoes), titulo="Como cada CSV foi lido")
