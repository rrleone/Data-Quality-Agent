"""Verificações avulsas do serviço: validar um contrato e conferir um tratamento já gravado."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Sequence

from src.contract.contrato import ErroContrato, validar_contrato
from src.ingestion.data_loader import DataLoader
from src.servico.erros import ErroEntrada
from src.servico.execucao import _arquivos, _contrato
from src.treatment.invariantes import Checagem, checar


def validar_contrato_arquivo(
    contrato: str | Path | dict[str, Any],
    entrada: str | Path | Sequence[str | Path] | None = None,
    ignorar: Iterable[str] = (),
) -> dict[str, int]:
    """Valida o formato do contrato; com `entrada`, confere também as tabelas e colunas contra os dados.
    Devolve {"tabelas": n, "colunas": n}. Contrato inválido ou ausente é ErroEntrada."""
    dados, _, _ = _contrato(contrato)
    if entrada is not None:
        arquivos, _ = _arquivos(entrada, ignorar)
        try:
            tabelas = DataLoader().load_multiple(arquivos)
            validar_contrato(dados, tabelas)
        except ErroContrato as erro:
            raise ErroEntrada(f"O contrato é inválido para estes dados: {erro}") from erro
    tabelas_contrato = (dados or {}).get("tabelas") or {}
    return {"tabelas": len(tabelas_contrato),
            "colunas": sum(len((t or {}).get("colunas") or {}) for t in tabelas_contrato.values())}


def conferir_tratamento(
    entrada: str | Path | Sequence[str | Path],
    tratamento: str | Path,
    contrato: str | Path | dict[str, Any],
    relatorio: str | Path,
    *,
    ignorar: Iterable[str] = (),
    conjunto: str | None = None,
) -> list[Checagem]:
    """Os 5 invariantes sobre um tratamento já gravado (`tratamento` é a pasta com clean/, quarantine/, report/)."""
    arquivos, _ = _arquivos(entrada, ignorar)
    dados, _, _ = _contrato(contrato)
    arquivo_relatorio = Path(relatorio)
    if not arquivo_relatorio.is_file():
        raise ErroEntrada(f"O relatório do motor não foi encontrado: {arquivo_relatorio}")
    destino = Path(tratamento)
    resumo_arquivo = destino / "report" / "resumo_tratamento.json"
    if not resumo_arquivo.is_file():
        raise ErroEntrada(f"Tratamento não encontrado: {resumo_arquivo} não existe (rode o comando tratar).")
    resumo = json.loads(resumo_arquivo.read_text(encoding="utf-8"))
    resultado = json.loads(arquivo_relatorio.read_text(encoding="utf-8"))
    return checar(arquivos, destino, resultado, dados, conjunto=conjunto or resumo["conjunto"])
