"""Os 5 invariantes do tratamento (Etapa 3).

    1. clean + quarantine = entrada, por tabela
    2. arquivo de entrada intacto (sha256 antes = depois)
    3. duas execuções geram arquivos byte a byte idênticos
    4. o agente, com o mesmo contrato, não acha erro no clean; todo alerta que ainda
       existe no clean está marcado na auditoria (Etapa 6B: alerta não reprova)
    5. toda violação tem a linha na quarantine; todo alerta tem linha na auditoria
       (corrigido, quarentena ou alerta)

Status: "ok", "falha" ou "nao_aplicavel" (o contrato desligou o que o invariante supõe).

No invariante 4, tabela com o clean vazio tem status "vazia" (não "aprovada"): o
invariante passa para ela, e o agente roda só sobre as tabelas não vazias, com o
contrato sem as tabelas vazias e sem as regras entre tabelas que as citam.
"""
from __future__ import annotations

import copy
import csv
import json
import re
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.ingestion.data_loader import Fonte
from src.treatment.exportacao import arquivos_da_pasta, executar_tratamento, sha256
from src.treatment.formato import formato_de, ler_bruto
from src.treatment.politica import texto

NOMES = {
    1: "clean + quarantine = entrada",
    2: "entrada intacta (hash)",
    3: "idempotencia byte a byte",
    4: "clean sem erros; todo alerta na auditoria",
    5: "violacoes na quarantine, alertas na auditoria",
}
LIMITE_DETALHES = 10


@dataclass
class Checagem:
    numero: int
    status: str
    detalhes: list[str] = field(default_factory=list)
    tabelas: dict[str, str] = field(default_factory=dict)   # invariante 4: aprovada | vazia | reprovada

    @property
    def nome(self) -> str:
        return NOMES[self.numero]


_NUMERO_SIMPLES = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?")


def chave_valor(valor: Any) -> str:
    """Texto do valor para casar a marca da auditoria (texto da entrada) com o valor relido do clean.
    Numérico dos dois lados é o mesmo número ("-2.0" == "-2", "10.50" == "10.5"); o resto compara como texto.
    Código com zero à esquerda ("007") não é número aqui."""
    t = texto(valor)
    if _NUMERO_SIMPLES.fullmatch(t):
        return texto(float(t))
    return t


def _checagem(numero: int, problemas: list[str]) -> Checagem:
    return Checagem(numero, "falha" if problemas else "ok", problemas[:LIMITE_DETALHES])


def _resumo(destino: Path) -> dict[str, Any]:
    return json.loads((Path(destino) / "report" / "resumo_tratamento.json").read_text(encoding="utf-8"))


def _saida(destino: Path, lado: str, info: dict[str, Any]) -> Path:
    return destino / lado / info.get("saida", {}).get(lado, info["arquivo"])


def contagem(arquivos: list[Path], destino: str | Path, resumo: dict | None = None) -> Checagem:
    destino = Path(destino)
    resumo = resumo or _resumo(destino)
    por_nome = {p.name: p for p in arquivos}
    problemas = []
    for nome, info in sorted(resumo.get("tabelas", {}).items()):
        clean, quarentena = _saida(destino, "clean", info), _saida(destino, "quarantine", info)
        if not clean.exists() or not quarentena.exists():
            problemas.append(f"{nome}: falta clean ou quarantine")
            continue
        entrada = len(ler_bruto(por_nome[info["arquivo"]], info.get("aba")))
        n_clean = len(ler_bruto(clean, _aba_ou_none(clean, info)))
        n_q = len(ler_bruto(quarentena, _aba_ou_none(quarentena, info)))
        if n_clean + n_q != entrada:
            problemas.append(f"{nome}: clean {n_clean} + quarantine {n_q} != entrada {entrada}")
    return _checagem(1, problemas)


def _aba_ou_none(caminho: Path, info: dict[str, Any]) -> str | None:
    return info.get("aba") if caminho.suffix.lower() == ".xlsx" else None


def hash_entrada(arquivos: list[Path], resumo: dict[str, Any]) -> Checagem:
    antes = resumo.get("entradas_sha256", {})
    problemas = []
    for caminho in arquivos:
        if caminho.name not in antes:
            problemas.append(f"{caminho.name}: sem hash registrado antes do tratamento")
        elif sha256(caminho) != antes[caminho.name]:
            problemas.append(f"{caminho.name}: hash mudou durante o tratamento")
    return _checagem(2, problemas)


def idempotencia(destino_a: str | Path, destino_b: str | Path) -> Checagem:
    a, b = Path(destino_a), Path(destino_b)
    arquivos_a = {p.relative_to(a) for p in a.rglob("*") if p.is_file()}
    arquivos_b = {p.relative_to(b) for p in b.rglob("*") if p.is_file()}
    problemas = [f"{p}: so existe em uma das execucoes" for p in sorted(arquivos_a ^ arquivos_b)]
    for p in sorted(arquivos_a & arquivos_b):
        if (a / p).read_bytes() != (b / p).read_bytes():
            problemas.append(f"{p}: bytes diferentes entre as execucoes")
    return _checagem(3, problemas)


def contrato_sem_tabelas(contrato: dict[str, Any], remover: set[str]) -> dict[str, Any]:
    """Cópia do contrato sem as tabelas `remover` e sem as regras entre tabelas que as citam."""
    contrato = copy.deepcopy(contrato or {})
    if isinstance(contrato.get("tabelas"), dict):
        contrato["tabelas"] = {t: c for t, c in contrato["tabelas"].items() if t not in remover}
    if isinstance(contrato.get("chaves"), dict):
        contrato["chaves"] = {t: c for t, c in contrato["chaves"].items() if t not in remover}
    ligacoes = contrato.get("relacionamentos")
    if isinstance(ligacoes, list):
        def tabela_de(texto: Any) -> str:
            return str(texto).rsplit(".", 1)[0]
        contrato["relacionamentos"] = [
            r for r in ligacoes
            if not ({tabela_de(r.get("origem")), tabela_de(r.get("destino"))} & remover)
        ]
    regras = contrato.get("regras_entre_tabelas")
    if isinstance(regras, list):
        def cita(regra: dict) -> set[str]:
            textos = [str(regra.get("regra", "")), str(regra.get("ligacao") or "")]
            return {tok.split(".")[0] for txt in textos
                    for tok in txt.replace("->", " ").split() if "." in tok}
        contrato["regras_entre_tabelas"] = [r for r in regras if not (cita(r) & remover)]
    return contrato


def clean_aprovado(destino: str | Path, contrato: dict[str, Any], resumo: dict[str, Any],
                   forcar: bool = False) -> Checagem:
    config = resumo.get("config", {})
    if not forcar and not config.get("cascata_quarentena", True):
        return Checagem(4, "nao_aplicavel", [
            "o contrato desligou a cascata: o clean pode ter orfaos"])

    from src.orchestration.data_quality_pipeline import DataQualityPipeline

    destino = Path(destino)
    tabelas = resumo.get("tabelas", {})
    if not tabelas:
        return Checagem(4, "falha", ["clean/ sem tabelas"])
    # Tabela vazia no clean (0 linhas, conferido no arquivo): não há o que aprovar. As demais
    # entram com o nome e a aba do resumo (num Excel com várias abas, o nome não se deduz do arquivo).
    fontes = {}
    for nome, info in sorted(tabelas.items()):
        arquivo_clean = _saida(destino, "clean", info)
        fontes[nome] = Fonte(arquivo_clean, nome, _aba_ou_none(arquivo_clean, info))
    vazias = {nome for nome, f in fontes.items() if len(ler_bruto(f.caminho, f.aba)) == 0}
    status = {t: "vazia" for t in vazias}
    cheias = [f for nome, f in fontes.items() if nome not in vazias]
    # Tabelas do contrato que não estão no clean (ex.: .xls, lido mas não tratado).
    tabelas_contrato = (contrato or {}).get("tabelas")
    fora_do_clean = (set(tabelas_contrato) if isinstance(tabelas_contrato, dict) else set()) - set(tabelas)
    problemas = []
    if cheias:
        resultado = DataQualityPipeline().run(
            file_paths=cheias, interpret_with_ai=False,
            contrato=contrato_sem_tabelas(contrato, vazias | fora_do_clean))
        consolidado = resultado["resultados_consolidados"]
        marcados, pais_fora = _marcas_da_auditoria(destino)
        reprovadas: dict[str, int] = {}
        for d in consolidado["detalhes"]:
            if d.get("classificacao") == "violacao":
                chave = (d["tabela"], str(d.get("coluna")), chave_valor(d.get("valor")))
                # o consolidador junta regras da mesma célula: a referência pode vir ao lado de outra
                regras = {str(d.get("regra")), *map(str, d.get("regras_violadas") or [])}
                if "referencia_nao_encontrada" in regras and pais_fora[chave] > 0:
                    pais_fora[chave] -= 1    # cascata: chave; filha marcada pai_em_quarentena, esperada
                    continue
                reprovadas[d["tabela"]] = reprovadas.get(d["tabela"], 0) + 1
                problemas.append(f"  {d['tabela']} linha {d.get('linha_arquivo')} {d.get('coluna')} "
                                 f"{d.get('valor')!r}: {d.get('regra')} ({d['classificacao']})")
            elif d.get("classificacao") == "alerta":
                chave = (d["tabela"], str(d.get("coluna")), str(d.get("regra")), chave_valor(d.get("valor")))
                if marcados[chave] > 0:
                    marcados[chave] -= 1
                else:
                    problemas.append(f"  {d['tabela']} linha {d.get('linha_arquivo')} {d.get('coluna')} "
                                     f"{d.get('valor')!r}: alerta {d.get('regra')} sem marca na auditoria")
        for tabela in sorted(consolidado["aprovacao_tabelas"]):
            status[tabela] = "reprovada" if reprovadas.get(tabela) else "aprovada"
            if reprovadas.get(tabela):
                problemas.insert(0, f"{tabela}: aprovado false ({reprovadas[tabela]} violacoes)")
    checagem = _checagem(4, problemas)
    checagem.tabelas = dict(sorted(status.items()))
    if not problemas:
        checagem.detalhes = [f"{t}: vazia (sem linhas para aprovar)" for t in sorted(vazias)]
    return checagem


def _marcas_da_auditoria(destino: Path) -> tuple[Counter, Counter]:
    """Marcas da auditoria (acao 'alerta'): alertas por (tabela, coluna, regra, valor) e filhas com o
    pai em quarentena (cascata: chave) por (tabela, coluna, valor)."""
    alertas: Counter = Counter()
    pais_fora: Counter = Counter()
    with (destino / "report" / "auditoria.csv").open(encoding="utf-8", newline="") as arquivo:
        for linha in csv.DictReader(arquivo):
            if linha["acao"] != "alerta":
                continue
            if linha["regra"] == "pai_em_quarentena":
                pais_fora[(linha["tabela"], linha["coluna"], chave_valor(linha["valor_antes"]))] += 1
            else:
                alertas[(linha["tabela"], linha["coluna"], linha["regra"], chave_valor(linha["valor_antes"]))] += 1
    return alertas, pais_fora


def _linhas_quarentena(caminho: Path, aba: str | None = None) -> set[int]:
    bruta = ler_bruto(caminho, aba)
    if bruta.formato == "parquet":
        return {int(v) for v in bruta.tabela.column("_linha_arquivo").to_pylist()}
    indice = bruta.cabecalho.index("_linha_arquivo")
    return {int(r[indice]) for r in bruta.registros}


def cobertura(resultado: dict[str, Any], destino: str | Path, resumo: dict | None = None) -> Checagem:
    destino = Path(destino)
    resumo = resumo or _resumo(destino)
    tabelas = resumo.get("tabelas", {})

    quarentena = {nome: _linhas_quarentena(_saida(destino, "quarantine", t),
                                           _aba_ou_none(_saida(destino, "quarantine", t), t))
                  for nome, t in tabelas.items()}
    with (destino / "report" / "auditoria.csv").open(encoding="utf-8", newline="") as arquivo:
        auditadas = {(l["tabela"], int(l["_linha_arquivo"]), l["coluna"])
                     for l in csv.DictReader(arquivo)
                     if l["acao"] in ("corrigido", "quarentena", "alerta")}

    problemas = []
    for d in (resultado.get("resultados_consolidados") or {}).get("detalhes") or []:
        tabela, linha = d.get("tabela"), d.get("linha_arquivo")
        if tabela not in tabelas:
            continue
        if d.get("classificacao") == "violacao":
            if linha is None:
                problemas.append(f"{tabela}: violacao sem linha ({d.get('regra')} em "
                                 f"{d.get('coluna')}) nao pode ir para a quarantine")
            elif int(linha) not in quarentena[tabela]:
                problemas.append(f"{tabela} linha {linha}: violacao {d.get('regra')} fora da quarantine")
        elif d.get("classificacao") == "alerta" and linha is not None:
            if (tabela, int(linha), str(d.get("coluna"))) not in auditadas:
                problemas.append(f"{tabela} linha {linha}: alerta {d.get('regra')} em "
                                 f"{d.get('coluna')} sem linha na auditoria")
    return _checagem(5, problemas)


def checar(
    arquivos: list[Path],
    destino: str | Path,
    resultado: dict[str, Any],
    contrato: dict[str, Any],
    *,
    conjunto: str,
    pasta_temporaria: str | Path | None = None,
) -> list[Checagem]:
    """Os 5 invariantes. O 3 refaz agente + tratamento numa pasta temporária."""
    destino = Path(destino)
    resumo = _resumo(destino)
    checagens = [contagem(arquivos, destino, resumo), hash_entrada(arquivos, resumo)]

    def segunda_execucao(pasta: Path) -> Checagem:
        executar_tratamento(arquivos, contrato, pasta, conjunto=conjunto,
                            contrato_nome=resumo.get("contrato"))
        return idempotencia(destino, pasta)

    if pasta_temporaria is not None:
        checagens.append(segunda_execucao(Path(pasta_temporaria)))
    else:
        with tempfile.TemporaryDirectory() as pasta:
            checagens.append(segunda_execucao(Path(pasta)))

    checagens.append(clean_aprovado(destino, contrato, resumo))
    checagens.append(cobertura(resultado, destino, resumo))
    return checagens
