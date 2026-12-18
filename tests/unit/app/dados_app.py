"""Dados sintéticos dos testes do app (nenhum arquivo de benchmarks/).

Conjunto "lojas" (pai) -> "vendas" (filha):
  - lojas posição 2: categoria " ALFA " (alerta de padronização, corrigido para "alfa");
  - lojas posição 3: categoria "gama" (fora do domínio) -> loja 4 em quarentena;
  - vendas com loja_id 4 caem em cascata; vendas posição 5: qtd 0 (abaixo do mínimo).
"""
from __future__ import annotations

import io

import pandas as pd

REGRAS = """\
tabelas:
  lojas:
    colunas:
      loja_id: {tipo: inteiro, obrigatorio: true}
      categoria: {tipo: texto, dominio: [alfa, beta], padronizacao: true}
  vendas:
    colunas:
      qtd: {tipo: inteiro, min: 1}
"""

REGRAS_INVALIDAS = """\
tabelas:
  lojas:
    colunas:
      coluna_que_nao_existe: {tipo: inteiro}
"""


def dataframes() -> dict[str, pd.DataFrame]:
    categoria = ["alfa" if i % 2 else "beta" for i in range(1, 9)]
    categoria[2] = " ALFA "
    categoria[3] = "gama"
    lojas = pd.DataFrame({
        "loja_id": range(1, 9),
        "nome": [f"loja {i}" for i in range(1, 9)],
        "categoria": categoria,
    })
    vendas = pd.DataFrame({
        "venda_id": range(101, 125),
        "loja_id": [(i % 8) + 1 for i in range(24)],
        "qtd": [2] * 24,
    })
    vendas.loc[5, "qtd"] = 0
    return {"lojas": lojas, "vendas": vendas}


def bytes_de(df: pd.DataFrame, formato: str) -> bytes:
    buffer = io.BytesIO()
    if formato == "csv":
        df.to_csv(buffer, index=False)
    elif formato == "parquet":
        df.to_parquet(buffer, engine="pyarrow", index=False)
    elif formato == "xlsx":
        df.to_excel(buffer, index=False)
    else:  # pragma: no cover
        raise ValueError(formato)
    return buffer.getvalue()


def arquivos_sinteticos(formato: str = "csv") -> list[tuple[str, bytes]]:
    return [(f"{nome}.{formato}", bytes_de(df, formato)) for nome, df in dataframes().items()]


def arquivos_com_nulo(formato: str = "csv") -> list[tuple[str, bytes]]:
    """Mesmo conjunto com um nulo em lojas.nome (coluna opcional): o perfil do motor
    gera um diagnóstico de coluna classificado como observação e SEM linha."""
    dfs = dataframes()
    dfs["lojas"].loc[1, "nome"] = None
    return [(f"{nome}.{formato}", bytes_de(df, formato)) for nome, df in dfs.items()]
