"""Botões da seção "Baixar" da Entrega (funções puras, sem Streamlit)."""
from __future__ import annotations

from ui import componentes as c


def _formato(nome: str) -> str:
    return {"csv": "CSV", "parquet": "Parquet", "xlsx": "XLSX", "xls": "XLS"}.get(
        str(nome).lower().lstrip("."), str(nome).upper())


def botoes(id_: str, *, com_cascata: bool, com_prontos: bool = True) -> list[dict]:
    """Botões em ordem fixa; `cascata.json` só entra quando o arquivo existe (execuções antigas não têm)."""
    itens = [
        {"rotulo": "Dados prontos (ZIP)", "arquivo": f"dados_prontos_{id_}.zip",
         "mime": "application/zip", "chave": "entrega_prontos", "zip": "prontos"},
        {"rotulo": "Quarentena com motivos (ZIP)", "arquivo": f"quarentena_{id_}.zip",
         "mime": "application/zip", "chave": "entrega_quarentena", "zip": "quarentena"},
        {"rotulo": "auditoria.csv", "arquivo": "auditoria.csv", "mime": "text/csv",
         "chave": "entrega_auditoria", "relatorio": "auditoria.csv"},
        {"rotulo": "resumo_tratamento.json", "arquivo": "resumo_tratamento.json",
         "mime": "application/json", "chave": "entrega_resumo", "relatorio": "resumo_tratamento.json"},
    ]
    if not com_prontos:   # modo vitrine: os dados prontos (clean/) não são publicados
        itens = [i for i in itens if i["chave"] != "entrega_prontos"]
    if com_cascata:
        itens.append({"rotulo": "cascata.json", "arquivo": "cascata.json", "mime": "application/json",
                      "chave": "entrega_cascata", "relatorio": "cascata.json"})
    return itens


def legenda_formatos(formatos: list[str]) -> str:
    if not formatos:
        return ""
    return "O ZIP de dados prontos traz: " + ", ".join(_formato(f) for f in formatos) + "."


def grupos(itens: list, tamanho: int) -> list[list]:
    return [itens[i:i + tamanho] for i in range(0, len(itens), tamanho)]
