"""Conjunto sintético para os testes de tratamento (Etapa 3).

grupos (pai) -> lotes (filha) -> pecas (neta), com:
  - grupos posição 3: categoria " ALFA " (alerta de padronização, sugestão "alfa");
  - grupos posição 4: categoria "gama" (violação fora_do_dominio) -> grupo_id 5 em quarentena;
  - grupos posição 12: grupo_id 3 repetido (duplicata de PK, a 1ª ocorrência fica);
  - lotes posição 7: qtd 0 (violação abaixo_do_minimo);
  - lotes com grupo_id 5 (posições 4, 16, 28) caem em cascata; as peças desses
    lotes e do lote em violação caem em cascata (neta).
"""
from pathlib import Path

import pandas as pd
import pytest

CONTRATO = """\
tabelas:
  grupos:
    colunas:
      grupo_id: {tipo: inteiro, obrigatorio: true}
      categoria: {tipo: texto, dominio: [alfa, beta], padronizacao: true}
  lotes:
    colunas:
      qtd: {tipo: inteiro, min: 1}
"""


def _dataframes() -> dict[str, pd.DataFrame]:
    categoria = ["alfa" if i % 2 else "beta" for i in range(1, 13)]
    categoria[3] = " ALFA "
    categoria[4] = "gama"
    grupos = pd.DataFrame({
        "grupo_id": list(range(1, 13)) + [3],
        "nome": [f"g{i}" for i in range(1, 14)],
        "categoria": categoria + ["beta"],
    })
    lotes = pd.DataFrame({
        "lote_id": range(101, 131),
        "grupo_id": [(i % 12) + 1 for i in range(30)],
        "qtd": [2] * 30,
    })
    lotes.loc[7, "qtd"] = 0
    pecas = pd.DataFrame({
        "peca_id": range(1001, 1061),
        "lote_id": [101 + (i % 30) for i in range(60)],
    })
    return {"grupos": grupos, "lotes": lotes, "pecas": pecas}


def criar_conjunto(pasta: Path, formato: str = "csv") -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, df in _dataframes().items():
        if formato == "csv":
            df.to_csv(pasta / f"{nome}.csv", index=False)
        elif formato == "xlsx":
            df.to_excel(pasta / f"{nome}.xlsx", index=False)
        else:
            df.to_parquet(pasta / f"{nome}.parquet", engine="pyarrow", index=False)
    contrato = pasta.parent / f"contrato_{pasta.name}.yaml"
    contrato.write_text(CONTRATO, encoding="utf-8")
    return contrato


@pytest.fixture(params=["csv", "parquet", "xlsx"])
def conjunto(tmp_path, request):
    entrada = tmp_path / "entrada" / "sintetico"
    contrato = criar_conjunto(entrada, request.param)
    return {"entrada": entrada, "contrato": contrato, "formato": request.param,
            "saida": tmp_path / "saida" / "sintetico"}
