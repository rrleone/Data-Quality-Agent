"""Modo de execução do app: DQA_MODO = "normal" (padrão) ou "vitrine" (somente leitura).

Em vitrine nenhuma função de serviço roda o motor ou grava arquivo, mesmo chamada direto; a
interface também esconde os controles, mas esta trava é a proteção de verdade. A variável é lida
a cada chamada (como DQA_DADOS). Valor desconhecido é erro, nunca "segue em normal".
"""
from __future__ import annotations

import os

from src.servico.erros import ErroExecucao

NORMAL, VITRINE = "normal", "vitrine"
MODOS = (NORMAL, VITRINE)


class ErroModo(ValueError):
    """DQA_MODO com valor que o app não conhece."""


class ErroSomenteLeitura(ErroExecucao):
    """Operação que roda o motor ou grava arquivo, pedida em modo vitrine."""


def modo() -> str:
    valor = os.environ.get("DQA_MODO")
    if valor is None or valor == "":
        return NORMAL
    if valor not in MODOS:
        raise ErroModo(f"DQA_MODO='{valor}' não é um modo conhecido. Use 'normal' (padrão) ou 'vitrine'.")
    return valor


def validar() -> str:
    """Chamada na inicialização do app: devolve o modo ou levanta ErroModo."""
    return modo()


def e_vitrine() -> bool:
    return modo() == VITRINE


def exigir_escrita(acao: str) -> None:
    """Primeira linha de toda função que roda o motor ou grava arquivo."""
    if e_vitrine():
        raise ErroSomenteLeitura(
            f"Demonstração somente leitura: não é possível {acao} neste modo (DQA_MODO=vitrine).")
