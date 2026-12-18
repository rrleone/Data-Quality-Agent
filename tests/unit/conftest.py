"""Conjunto sintético da camada de serviço (Etapa 6D): clientes (pai) -> pedidos (filha).

  - clientes posição 4: status "gama" (violação fora_do_dominio) -> cliente 5 em quarentena;
  - clientes posição 6: status " ATIVO " (alerta de padronização, sugestão "ativo");
  - pedidos posição 9: valor -5 (violação abaixo_do_minimo).
"""
import copy
from pathlib import Path

import pandas as pd
import pytest

CONTRATO = {
    "versao": 1,
    "chaves": {"clientes": "id_cliente", "pedidos": "id_pedido"},
    "relacionamentos": [{"origem": "pedidos.id_cliente", "destino": "clientes.id_cliente"}],
    "tabelas": {
        "clientes": {"colunas": {
            "id_cliente": {"tipo": "inteiro", "obrigatorio": True},
            "status": {"tipo": "texto", "dominio": ["ativo", "inativo"], "padronizacao": True},
        }},
        "pedidos": {"colunas": {
            "id_pedido": {"tipo": "inteiro", "obrigatorio": True},
            "valor": {"tipo": "decimal", "min": 0},
        }},
    },
    "tratamento": {"cascata": "chave"},
}


def _clientes() -> pd.DataFrame:
    status = ["ativo" if i % 2 else "inativo" for i in range(1, 13)]
    status[4] = "gama"
    status[5] = " ATIVO "
    return pd.DataFrame({"id_cliente": range(1, 13), "nome": [f"c{i}" for i in range(1, 13)],
                         "status": status})


def _pedidos() -> pd.DataFrame:
    pedidos = pd.DataFrame({"id_pedido": range(101, 131),
                            "id_cliente": [(i % 12) + 1 for i in range(30)],
                            "valor": [10.5 + i for i in range(30)]})
    pedidos.loc[9, "valor"] = -5.0
    return pedidos


@pytest.fixture
def entrada(tmp_path) -> Path:
    pasta = tmp_path / "escola"
    pasta.mkdir()
    _clientes().to_csv(pasta / "clientes.csv", index=False)
    _pedidos().to_csv(pasta / "pedidos.csv", index=False)
    return pasta


@pytest.fixture
def contrato() -> dict:
    return copy.deepcopy(CONTRATO)
