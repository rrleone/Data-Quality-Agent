"""Exportação do tratamento (Etapa 3): grava clean/, quarantine/ e report/.

    <destino>/clean/<tabela>.<ext>        linhas aprovadas, com as padronizações
    <destino>/quarantine/<tabela>.<ext>   linhas originais + _linha_arquivo, _motivos, _sugestoes
    <destino>/report/auditoria.csv        cada correção, quarentena e cascata
    <destino>/report/resumo_tratamento.json
    <destino>/report/cascata.json         aviso de cascata (só leitura; não muda o tratamento)

Os arquivos de entrada só são lidos. A escrita é determinística: duas execuções
sobre a mesma entrada geram arquivos byte a byte idênticos.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from src.contract.contrato import config_tratamento
from src.ingestion.data_loader import DataLoader
from src.treatment import formato as _formato
from src.treatment.cascata import analisar_cascata
from src.treatment.formato import (
    ErroFormato,
    correcao_compativel,
    formato_de,
    gravar_parquet_de_linhas,
    gravar_selecao,
    gravar_xlsx,
    linhas_selecionadas,
    ler_bruto,
)
from src.treatment.politica import (
    COLUNAS_AUDITORIA,
    chaves_estrangeiras,
    planejar_tratamento,
    posicao_para_linha,
)

IGNORAR_PADRAO = frozenset({"gabarito.csv"})
PASTAS = ("clean", "quarantine", "report")
COLUNAS_QUARENTENA = ("_linha_arquivo", "_motivos", "_sugestoes")


def arquivos_da_pasta(pasta: str | Path, ignorar=IGNORAR_PADRAO) -> list[Path]:
    """Mesmos arquivos que o rodar_agente.py lê: suportados, em ordem alfabética."""
    pasta = Path(pasta)
    return sorted(
        p for p in pasta.iterdir()
        if p.is_file() and p.suffix.lower() in DataLoader.SUPPORTED_EXTENSIONS
        and p.name not in ignorar
    )


def sha256(caminho: str | Path) -> str:
    h = hashlib.sha256()
    with Path(caminho).open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _gravar_auditoria(linhas: list[dict[str, Any]], destino: Path) -> None:
    with destino.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(COLUNAS_AUDITORIA), lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)


def gravar_json(dados: dict[str, Any], destino: Path) -> None:
    destino.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tratar(
    arquivos: list[Path],
    resultado: dict[str, Any],
    destino: str | Path,
    *,
    conjunto: str,
    config: dict[str, bool] | None = None,
    contrato_nome: str | None = None,
) -> dict[str, Any]:
    """Aplica a política ao relatório `resultado` e grava as saídas em `destino`."""
    destino = Path(destino)
    entradas = {p.name: sha256(p) for p in arquivos}

    nao_tratadas, tratavel = [], []
    for caminho in arquivos:
        if formato_de(caminho) is None:
            nao_tratadas.append({"tabela": caminho.stem, "arquivo": caminho.name,
                                 "motivo": f"formato {caminho.suffix.lower()} nao suportado nesta etapa"})
        else:
            tratavel.append(caminho)

    carregador = DataLoader()
    tabelas = carregador.load_multiple(tratavel)
    abas_ignoradas = list(carregador.abas_ignoradas)
    brutas = {}
    for nome in list(tabelas):
        fonte = carregador.fontes[nome]
        try:
            brutas[nome] = ler_bruto(fonte.caminho, fonte.aba)
        except ErroFormato as erro:
            nao_tratadas.append({"tabela": nome, "arquivo": fonte.caminho.name, "motivo": str(erro)})
            del tabelas[nome]
    for nome in list(brutas):
        if len(brutas[nome]) != len(tabelas[nome]):
            nao_tratadas.append({
                "tabela": nome, "arquivo": brutas[nome].caminho.name,
                "motivo": (f"leitura bruta com {len(brutas[nome])} linhas e DataFrame com "
                           f"{len(tabelas[nome])}: o tratamento nao grava o arquivo"),
            })
            del brutas[nome], tabelas[nome]

    plano = planejar_tratamento(
        tabelas, resultado, config,
        correcao_aceita=lambda tabela, coluna, valor: correcao_compativel(brutas[tabela], coluna, valor),
    )

    for pasta in PASTAS:
        shutil.rmtree(destino / pasta, ignore_errors=True)
        (destino / pasta).mkdir(parents=True)

    resumo_tabelas = {}
    excel: dict[str, dict[str, list]] = {}  # arquivo -> lado -> itens (uma aba por tabela)
    for nome, t in plano.tabelas.items():
        bruta = brutas[nome]
        arquivo = bruta.caminho.name
        correcoes = {(c.posicao, c.coluna): c.valor_depois for c in t.correcoes}
        quarentena = t.posicoes_quarentena()
        extras = {
            "_linha_arquivo": [posicao_para_linha(p) for p in quarentena],
            "_motivos": [t.motivos_texto(p) for p in quarentena],
            "_sugestoes": [t.sugestoes_texto(p) for p in quarentena],
        }
        saida = {"clean": arquivo, "quarantine": arquivo}
        if bruta.formato == "xlsx":
            lados = excel.setdefault(arquivo, {"clean": [], "quarantine": []})
            lados["clean"].append((nome, bruta.aba, *linhas_selecionadas(
                bruta, t.posicoes_clean(), correcoes)))
            lados["quarantine"].append((nome, bruta.aba, *linhas_selecionadas(
                bruta, quarentena, extras=extras)))
        else:
            gravar_selecao(bruta, t.posicoes_clean(), destino / "clean" / arquivo, correcoes=correcoes)
            gravar_selecao(bruta, quarentena, destino / "quarantine" / arquivo, extras=extras)
        resumo_tabelas[nome] = {
            "arquivo": arquivo,
            "aba": bruta.aba,
            "formato": bruta.formato,
            "saida": saida,
            "sha256_entrada": entradas[arquivo],
            "entrada": t.total,
            "clean": len(t.posicoes_clean()),
            "quarantine": len(quarentena),
            "quarantine_por_motivo": t.quarentena_por_motivo(),
            "cascata": t.cascata,
            "correcoes": len(t.correcoes),
            "correcoes_por_regra": t.correcoes_por_regra(),
            "alertas_nao_corrigidos": t.alertas_nao_corrigidos,
            "alertas_marcados": t.alertas_marcados,
            "filhas_pai_fora": t.filhas_pai_fora,
        }

    avisos = []
    for arquivo, lados in excel.items():
        for lado, itens in lados.items():
            if any(len(linhas) > _formato.LIMITE_LINHAS_XLSX for _, _, _, linhas in itens):
                # Acima do limite do Excel: uma tabela em Parquet por aba, e aviso.
                for nome, _, cabecalho, linhas in itens:
                    arquivo_saida = f"{nome}.parquet"
                    gravar_parquet_de_linhas(cabecalho, linhas, destino / lado / arquivo_saida)
                    resumo_tabelas[nome]["saida"][lado] = arquivo_saida
                    avisos.append({
                        "tabela": nome, "lado": lado, "arquivo": arquivo_saida,
                        "motivo": (f"{lado}: alguma aba de {arquivo} passa de {_formato.LIMITE_LINHAS_XLSX:,} "
                                   "linhas (limite do Excel); gravado em Parquet").replace(",", ".")})
            else:
                gravar_xlsx([(aba, cabecalho, linhas) for _, aba, cabecalho, linhas in itens],
                            destino / lado / arquivo)

    _gravar_auditoria(plano.auditoria(), destino / "report" / "auditoria.csv")
    gravar_json(analisar_cascata(tabelas, plano, chaves_estrangeiras(resultado)),
                destino / "report" / "cascata.json")

    chaves = ("entrada", "clean", "quarantine", "cascata", "correcoes")
    resumo = {
        "conjunto": conjunto,
        "contrato": contrato_nome,
        "config": plano.config,
        "entradas_sha256": entradas,
        "nao_tratadas": sorted(nao_tratadas, key=lambda n: (n["arquivo"], n["tabela"])),
        "abas_ignoradas": abas_ignoradas,
        "avisos": avisos,
        "violacoes_sem_linha": len(plano.violacoes_sem_linha),
        "filhas_marcadas": sum(t["filhas_pai_fora"] for t in resumo_tabelas.values()),
        "tabelas": resumo_tabelas,
        "tabelas_vazias": sorted(n for n, t in resumo_tabelas.items() if t["clean"] == 0),
        "totais": {c: sum(t[c] for t in resumo_tabelas.values()) for c in chaves},
    }
    gravar_json(resumo, destino / "report" / "resumo_tratamento.json")
    return resumo


def executar_tratamento(
    arquivos: list[Path],
    contrato: dict[str, Any],
    destino: str | Path,
    *,
    conjunto: str,
    contrato_nome: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda o agente com o contrato e trata: devolve (relatório, resumo)."""
    from src.orchestration.data_quality_pipeline import DataQualityPipeline

    resultado = DataQualityPipeline().run(
        file_paths=list(arquivos), interpret_with_ai=False, contrato=contrato)
    resumo = tratar(arquivos, resultado, destino, conjunto=conjunto,
                    config=config_tratamento(contrato), contrato_nome=contrato_nome)
    return resultado, resumo
