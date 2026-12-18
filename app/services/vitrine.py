"""Faixa "Dados de demonstração" do Início: o texto vem do YAML e os números, da execução.

Tabelas, formatos e "regras sem edição" são lidos da execução (execucao.json, relatorio.json, regras.yaml e
contrato_sugerido.yaml); nada disso é escrito no código nem no YAML.
"""
from __future__ import annotations

from pathlib import Path

from services import evidencias, execucoes, modo
from ui import formato


def formatos_distintos(arquivos: list[str]) -> list[str]:
    """Formatos distintos dos arquivos: CSV, Excel e Parquet. Separador e decimal do CSV são detalhe da leitura, não outro formato."""
    achados: set[str] = set()
    for arquivo in arquivos:
        sufixo = Path(arquivo).suffix.lower()
        if sufixo == ".csv":
            achados.add("CSV")
        elif sufixo == ".parquet":
            achados.add("Parquet")
        elif sufixo in (".xlsx", ".xls"):
            achados.add("Excel")
    return sorted(achados)


def regras_sem_edicao(execucao_id: str) -> bool:
    """O contrato aplicado é byte a byte a sugestão do agente? Sem os dois arquivos, não afirma."""
    pasta = execucoes.pasta(execucao_id)
    regras, sugestao = pasta / "regras.yaml", pasta / "contrato_sugerido.yaml"
    return regras.is_file() and sugestao.is_file() and regras.read_bytes() == sugestao.read_bytes()


def texto_faixa(modelo: str, nome: str, tabelas: int, formatos: int, sem_edicao: bool, textos: dict) -> str:
    return modelo.format(
        nome=nome, tabelas=formato.contar(tabelas, "tabela"), formatos=formato.contar(formatos, "formato"),
        regras=textos["sem_edicao"] if sem_edicao else textos["editadas"])


def faixa(execucao_id: str, dados_evidencias: dict | None) -> str | None:
    """Texto da faixa, ou None quando a execução não é a da demonstração."""
    demo = evidencias.demonstracao(dados_evidencias)
    if demo is None:
        return None
    meta = execucoes.carregar(execucao_id)
    if str(meta.get("conjunto") or "").strip().lower() != demo["conjunto"].lower():
        return None
    tabelas = (meta.get("totais") or {}).get("tabelas")
    arquivos = meta.get("arquivos") or []
    if not isinstance(tabelas, int) or not arquivos:
        return None
    formatos = formatos_distintos(arquivos)
    return texto_faixa(demo["faixa"], demo["nome"], tabelas, len(formatos), regras_sem_edicao(execucao_id),
                       {"sem_edicao": demo["regras_sem_edicao"], "editadas": demo["regras_editadas"]})


def credito_visivel(dados: dict | None, execucao_id: str | None = None) -> bool:
    """O crédito da Olist: sempre em modo vitrine; em modo normal, só quando a execução exibida é do conjunto da demonstração."""
    demo = evidencias.demonstracao(dados)
    if modo.e_vitrine():
        return True
    if not demo:
        return False
    exibida = execucao_id
    if not exibida:
        ultima = execucoes.ultima()
        exibida = ultima["id"] if ultima else None
    try:
        meta = execucoes.carregar(exibida) if exibida else {}
    except execucoes.ErroExecucao:
        meta = {}
    return meta.get("conjunto") == demo["conjunto"]
