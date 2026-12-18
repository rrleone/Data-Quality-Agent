"""CLI do DQA (Etapa 6D). Só chama src/servico; não tem regra de qualidade.

    python -m src.cli analisar --entrada PASTA --saida PASTA
    python -m src.cli tratar   --entrada PASTA --contrato ARQ --saida PASTA [--sem-invariantes]
    python -m src.cli checar   --entrada PASTA --tratamento PASTA --contrato ARQ --relatorio ARQ
    python -m src.cli contrato validar --contrato ARQ [--entrada PASTA]

Saída: com --json, um único objeto JSON no stdout e as mensagens humanas no stderr; sem --json, as mensagens
vão para o stdout. Erros sempre no stderr.

Códigos de saída: 0 sucesso; 1 invariante quebrado; 2 erro de entrada ou de uso; 3 algum arquivo não foi
tratado; 4 erro interno (falha do motor ou bug).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from src.servico import (ErroEntrada, ErroExecucao, Resultado, conferir_tratamento, executar, resumir,
                         validar_contrato_arquivo)

STATUS = {0: "ok", 1: "invariante_quebrado", 3: "aviso"}   # (a CLI usa o mesmo mapa de src/servico/resumo.py)


def _lista(texto: str | None) -> tuple[str, ...]:
    return tuple(n.strip() for n in (texto or "").split(",") if n.strip())


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m src.cli", description="Data Quality Agent: linha de comando.",
                                epilog="Códigos de saída: 0 sucesso; 1 invariante quebrado; 2 erro de entrada ou de "
                                       "uso; 3 arquivo não tratado; 4 erro interno.")
    sub = p.add_subparsers(dest="comando", required=True, metavar="comando")

    def comum(c, saida=True):
        c.add_argument("--entrada", required=True, help="pasta com as tabelas (CSV, XLS, XLSX, Parquet)")
        c.add_argument("--ignorar", default="", help="nomes de arquivo a ignorar, separados por vírgula")
        c.add_argument("--json", action="store_true", help="resultado em JSON no stdout (mensagens no stderr)")
        if saida:
            c.add_argument("--saida", required=True, help="pasta nova (ou vazia) para as saídas")
            c.add_argument("--conjunto", default=None, help="nome do conjunto (padrão: nome da pasta de entrada)")

    a = sub.add_parser("analisar", help="roda o motor sem tratar (só sugere regras)")
    comum(a)
    a.add_argument("--contrato", default=None, help="contrato aprovado (YAML); sem ele o agente só sugere")

    t = sub.add_parser("tratar", help="motor + tratamento (clean, quarentena, auditoria) + 5 invariantes")
    comum(t)
    t.add_argument("--contrato", required=True, help="contrato aprovado (YAML)")
    t.add_argument("--sem-invariantes", action="store_true", help="não confere os 5 invariantes")

    c = sub.add_parser("checar", help="confere os 5 invariantes de um tratamento já gravado")
    comum(c, saida=False)
    c.add_argument("--tratamento", required=True, help="pasta do tratamento (a que tem clean/, quarantine/, report/)")
    c.add_argument("--contrato", required=True, help="contrato usado no tratamento (YAML)")
    c.add_argument("--relatorio", required=True, help="relatorio.json do motor")

    k = sub.add_parser("contrato", help="comandos sobre o contrato")
    ksub = k.add_subparsers(dest="acao", required=True, metavar="acao")
    v = ksub.add_parser("validar", help="valida o formato do contrato (e as colunas, com --entrada)")
    v.add_argument("--contrato", required=True)
    v.add_argument("--entrada", default=None, help="confere tabelas e colunas contra estes dados")
    v.add_argument("--ignorar", default="")
    v.add_argument("--json", action="store_true")
    return p


# ---------------------------------------------------------------- saída
def _emitir(args, dados: dict[str, Any], linhas: list[str]) -> None:
    if args.json:
        print(json.dumps(dados, ensure_ascii=False, indent=2, default=str))
        print("\n".join(linhas), file=sys.stderr)
    else:
        print("\n".join(linhas))


def _erro(args, comando: str, codigo: int, tipo: str, mensagem: str) -> int:
    print(f"ERRO: {mensagem}", file=sys.stderr)
    if getattr(args, "json", False):
        print(json.dumps({"status": "erro", "codigo_saida": codigo, "comando": comando,
                          "erro": {"tipo": tipo, "mensagem": mensagem}}, ensure_ascii=False, indent=2))
    return codigo


def _linhas_invariantes(checagens) -> list[str]:
    linhas = ["Invariantes: " + " | ".join(f"{c.numero} {c.status}" for c in checagens)]
    for c in checagens:
        if c.status == "falha":
            linhas.append(f"  FALHA no invariante {c.numero} ({c.nome}):")
            linhas += [f"    {d.strip()}" for d in c.detalhes]
    return linhas


def _resumo(comando: str, r: Resultado) -> tuple[dict[str, Any], list[str]]:
    base = resumir(r)
    dados = {"status": base.pop("status"), "codigo_saida": base.pop("codigo_saida"), "comando": comando, **base}
    t, m = dados["tratamento"], r.metadados
    linhas = [f"Conjunto {r.conjunto}: {len(m['arquivos_processados'])} arquivos ({', '.join(m['arquivos_processados'])})",
              f"Análise: {r.totais.get('violacoes', 0)} violações, {r.totais.get('alertas', 0)} alertas "
              f"em {m['duracao_segundos']:.2f}s"]
    if t:
        linhas.append(f"Tratamento: entrada {t['entrada']} | clean {t['clean']} | quarentena {t['quarantine']} "
                      f"(cascata {t['cascata']}) | correções {t['correcoes']}")
    if r.invariantes is not None:
        linhas += _linhas_invariantes(r.invariantes)
    linhas += [f"AVISO: {a}" for a in dados["avisos"]]
    linhas.append(f"Saída: {r.saida}")
    return dados, linhas


# ---------------------------------------------------------------- comandos
def _executar(args) -> int:
    tratar = args.comando == "tratar"
    r = executar(args.entrada, saida=args.saida, contrato=args.contrato, tratar=tratar,
                 invariantes=not getattr(args, "sem_invariantes", False), conjunto=args.conjunto,
                 ignorar=_lista(args.ignorar))
    dados, linhas = _resumo(args.comando, r)
    _emitir(args, dados, linhas)
    return r.codigo_saida


def _checar(args) -> int:
    checagens = conferir_tratamento(args.entrada, args.tratamento, args.contrato, args.relatorio,
                                    ignorar=_lista(args.ignorar))
    codigo = 1 if any(c.status == "falha" for c in checagens) else 0
    dados = {"status": STATUS[codigo], "codigo_saida": codigo, "comando": "checar",
             "invariantes": [{"numero": c.numero, "nome": c.nome, "status": c.status} for c in checagens]}
    _emitir(args, dados, _linhas_invariantes(checagens))
    return codigo


def _contrato_validar(args) -> int:
    n = validar_contrato_arquivo(args.contrato, args.entrada, _lista(args.ignorar))
    dados = {"status": "ok", "codigo_saida": 0, "comando": "contrato validar", "contrato": str(args.contrato), **n}
    destino = " e confere com os dados" if args.entrada else ""
    _emitir(args, dados, [f"Contrato válido{destino}: {n['tabelas']} tabelas, {n['colunas']} colunas."])
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    comando = args.comando if args.comando != "contrato" else "contrato validar"
    try:
        if args.comando in ("analisar", "tratar"):
            return _executar(args)
        if args.comando == "checar":
            return _checar(args)
        return _contrato_validar(args)
    except ErroEntrada as erro:
        return _erro(args, comando, 2, "entrada", str(erro))
    except ErroExecucao as erro:
        return _erro(args, comando, 4, "execucao", str(erro))
    except Exception as erro:  # bug: nunca vira traceback solto nem código 1
        return _erro(args, comando, 4, "interno", f"Erro interno: {type(erro).__name__}: {erro}")
