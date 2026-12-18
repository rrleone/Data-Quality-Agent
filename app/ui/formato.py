"""Formatação única da interface (padrão brasileiro): número, tamanho de arquivo e plural.

Função pura, sem Streamlit. Todas as telas e serviços passam por aqui: milhar com ponto, decimal com vírgula.
"""
from __future__ import annotations

import math
import numbers
from decimal import ROUND_HALF_UP, Decimal

TRAVESSAO = "—"
UNIDADES = ("KB", "MB", "GB")   # base 1.000 (como o Finder do macOS)


def _br(texto: str) -> str:
    """'1,234.50' (inglês) -> '1.234,50' (brasileiro)."""
    return texto.replace(",", "\0").replace(".", ",").replace("\0", ".")


def numero(valor, casas: int | None = None, fixas: bool = False) -> str:
    """Número no padrão brasileiro; None vira travessão; o que não é número volta como texto.

    Inteiro: milhar com ponto (1.820). Decimal: vírgula, sem perder casas (1.820,5; -181,26).
    `casas`: máximo de casas decimais (arredonda para cima na metade). `fixas=True` exige exatamente essas casas
    (6.735,00). Decimal inteiro (1820.0) sai sem casas, salvo `fixas`.
    """
    if valor is None:
        return TRAVESSAO
    if isinstance(valor, bool) or not isinstance(valor, numbers.Real):
        return str(valor)
    if isinstance(valor, numbers.Integral):
        d = Decimal(int(valor))
    else:
        if math.isnan(valor) or math.isinf(valor):
            return str(valor)
        d = Decimal(repr(float(valor)))
    if casas is not None:
        d = d.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    if d == d.to_integral_value() and not fixas:
        return _br(f"{int(d):,}")
    texto = f"{d:,f}"
    if not fixas and "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return _br(texto)


def pct_truncado(parte: int, todo: int) -> float | None:
    """Percentual TRUNCADO em uma casa (99,96% vira 99,9, nunca 100; 0,49% vira 0,4, nunca 0). Só dá 100 se parte == todo.

    Regra de número público da 6C: nada de arredondar a favor. Sem total, None."""
    if not todo:
        return None
    return (int(parte) * 1000 // int(todo)) / 10


def percentual(valor) -> str:
    """'99,6%', '0,4%', '90,0%'; 100 sai '100%'. Recebe o valor já truncado (pct_truncado); None vira travessão."""
    if valor is None:
        return TRAVESSAO
    decimos = round(float(valor) * 10)
    return "100%" if decimos == 1000 else f"{decimos // 10},{decimos % 10}%"


def tamanho(n_bytes: int) -> str:
    """Tamanho de arquivo legível: '455 bytes', '1 byte', '89,6 KB', '12,3 MB', '1,2 GB' (base 1.000)."""
    n = int(n_bytes)
    if n < 1000:
        return f"{n} {'byte' if n == 1 else 'bytes'}"
    valor, indice = n / 1000, 0
    while round(valor, 1) >= 1000 and indice < len(UNIDADES) - 1:
        valor, indice = valor / 1000, indice + 1
    return f"{numero(valor, casas=1)} {UNIDADES[indice]}"


def _plural(palavra: str) -> str:
    if palavra.endswith("ão"):
        return palavra[:-2] + "ões"
    if palavra.endswith("m"):
        return palavra[:-1] + "ns"
    if palavra.endswith("ês"):
        return palavra[:-2] + "eses"
    if palavra.endswith(("r", "z")):
        return palavra + "es"
    return palavra + "s"


def contar(n: int, singular: str, plural: str | None = None) -> str:
    """'1 regra', '2 regras', '0 regras'. Expressão composta: informe o plural ('referência órfã')."""
    palavra = singular if n == 1 else (plural or _plural(singular))
    return f"{numero(n)} {palavra}"


def como_texto(tabela):
    """DataFrame -> DataFrame de texto: número no padrão brasileiro, o resto como veio (vazio vira travessão)."""
    def celula(valor) -> str:
        if valor is None or (isinstance(valor, float) and math.isnan(valor)):
            return TRAVESSAO
        return numero(valor)
    return tabela.astype(object).map(celula)


def fracao(parte: int, total: int, singular: str, plural: str | None = None) -> str:
    """'3 de 5 tabelas tratadas': a palavra concorda com o total."""
    return f"{numero(parte)} de {contar(total, singular, plural)}"
