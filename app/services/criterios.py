"""Critério único de contagem de observações do app: todas, com e sem linha (= resumo do motor).

Observação sem linha é um diagnóstico de coluna do perfil (ex.: valores_nulos_identificados):
entra na contagem e é listada no grupo "Diagnósticos de coluna (sem linha)". As listas por linha
(aba, agrupamento por regra) só têm as observações COM linha. O placar (scripts/score.py) segue
contando só as com linha: o app e o placar medem coisas diferentes.
"""
from __future__ import annotations

from typing import Any, Iterable

# Gravado em execucao.json: execuções sem esta marca são recontadas a partir do relatório.
CRITERIO_OBSERVACOES = "todas"


def e_observacao(d: dict[str, Any]) -> bool:
    return d.get("classificacao") == "observacao" and d.get("registro") is not None


def e_diagnostico_sem_linha(d: dict[str, Any]) -> bool:
    return d.get("classificacao") == "observacao" and d.get("registro") is None


def contar_observacoes(detalhes: Iterable[dict[str, Any]]) -> int:
    return sum(1 for d in detalhes if isinstance(d, dict) and d.get("classificacao") == "observacao")
