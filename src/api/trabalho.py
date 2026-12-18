"""Job que roda em processo separado (função de topo, picklável): chama só src.servico."""
from __future__ import annotations

from pathlib import Path

from src.api import estado


def executar_job(pasta: str) -> None:
    pasta_p = Path(pasta)
    dados = estado.ler(pasta_p)
    if dados is None:
        return
    dados.update(estado="em_execucao", iniciada_em=estado.agora())
    estado.gravar(pasta_p, dados)
    try:
        from src.servico import executar, resumir
        contrato = pasta_p / "contrato.yaml"
        resultado = executar(
            pasta_p / "entrada", saida=pasta_p / "resultado",
            contrato=contrato if contrato.is_file() else None,
            tratar=dados["tratar"], invariantes=dados["invariantes"], conjunto=dados["conjunto"],
            execucao_id=dados["id"])
        dados.update(estado="concluida", concluida_em=estado.agora(), erro=None, resumo=resumir(resultado))
    except Exception as erro:  # noqa: BLE001 — qualquer falha do job vira estado "erro"
        dados.update(estado="erro", concluida_em=estado.agora(), resumo=None,
                     erro={"codigo": "execucao_falhou", "mensagem": str(erro) or erro.__class__.__name__})
    estado.gravar(pasta_p, dados)
