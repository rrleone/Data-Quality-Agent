"""Resumo JSON de uma execução: o mesmo objeto na CLI (--json) e na API (GET /v1/execucoes/{id})."""
from __future__ import annotations

from typing import Any

from src.servico.execucao import VERSAO_ESQUEMA, Resultado

STATUS = {0: "ok", 1: "invariante_quebrado", 3: "aviso"}
CAMPOS_TRATAMENTO = ("entrada", "clean", "quarantine", "cascata", "correcoes")


def resumir(r: Resultado) -> dict[str, Any]:
    """status, codigo_saida, run_id, versao_esquema, conjunto, saida, arquivos, totais, tratamento, invariantes, avisos, metadados."""
    resumo = r.resumo_tratamento
    avisos = [f"{n['arquivo']} não tratado: {n['motivo']}" for n in (resumo or {}).get("nao_tratadas", [])]
    m = r.metadados
    return {
        "status": STATUS[r.codigo_saida],
        "codigo_saida": r.codigo_saida,
        "run_id": m["execution_id"],
        "versao_esquema": VERSAO_ESQUEMA,
        "conjunto": r.conjunto,
        "saida": str(r.saida),
        "arquivos": m["arquivos_processados"],
        "totais": r.totais,
        "tratamento": {c: resumo["totais"][c] for c in CAMPOS_TRATAMENTO} if resumo else None,
        "invariantes": ([{"numero": c.numero, "nome": c.nome, "status": c.status} for c in r.invariantes]
                        if r.invariantes is not None else None),
        "avisos": avisos,
        "metadados": {c: m[c] for c in ("execution_id", "data_inicio", "data_fim", "duracao_segundos")},
    }
