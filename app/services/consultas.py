"""Consultas para as telas: só leitura do que o motor gravou.

Execuções novas: data/execucoes/<id>/ (relatorio.json, saida/report/*, invariantes.json).
Execuções antigas: resumo em data/saida_teste/historico e ZIP em data/relatorios_historico,
lidos pelos módulos de src/monitoring/ (sem tratamento: Entrega mostra "sem tratamento").

Nada aqui decide qualidade: contagens, agrupamentos e frases saem dos números do motor.
"""
from __future__ import annotations

import csv
import io
import math
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.monitoring import execution_history
from src.monitoring import historical_report_reader as leitor

from services import caminhos, criterios, execucoes
from ui import formato

SEVERIDADES = ("violacao", "alerta", "observacao")
FORMATOS = {".csv": "CSV", ".parquet": "Parquet", ".xlsx": "XLSX", ".xls": "XLS"}
ARQUIVOS_RELATORIO = ("auditoria.csv", "resumo_tratamento.json", "cascata.json")
MOTIVO_OBSERVACAO = {
    "consistencia": "não reprova: regra sem política de negócio definida",
    "unicidade": "não reprova: repetição numa coluna que não é chave",
    "completude": "não reprova: valor vazio numa coluna opcional",
}
MOTIVO_OBSERVACAO_PADRAO = "não reprova a tabela"


def _n(valor: int | float) -> str:
    """Número no formato brasileiro (1.234)."""
    return formato.numero(valor)


def _pct(parte: int, todo: int) -> int | None:
    return formato.pct_truncado(parte, todo)


# ---------------------------------------------------------------- leitura com cache

@lru_cache(maxsize=8)
def _json_cache(caminho: str, _mtime: int) -> Any:
    return caminhos.ler_json(Path(caminho))


def _ler(caminho: Path) -> Any:
    return _json_cache(str(caminho), caminho.stat().st_mtime_ns)


def _relatorio(execucao_id: str) -> dict[str, Any]:
    return _ler(execucoes.pasta(execucao_id) / "relatorio.json")


def _saida(execucao_id: str) -> Path:
    return execucoes.pasta(execucao_id) / "saida"


def _resumo_tratamento(execucao_id: str) -> dict[str, Any] | None:
    arquivo = _saida(execucao_id) / "report" / "resumo_tratamento.json"
    return _ler(arquivo) if arquivo.is_file() else None


def _cascata(execucao_id: str) -> dict[str, Any] | None:
    arquivo = _saida(execucao_id) / "report" / "cascata.json"
    return _ler(arquivo) if arquivo.is_file() else None


def _invariantes(execucao_id: str) -> list[dict[str, Any]]:
    arquivo = execucoes.pasta(execucao_id) / "invariantes.json"
    return _ler(arquivo) if arquivo.is_file() else []


def _situacao_tabelas(execucao_id: str) -> dict[str, str]:
    """Situação de cada tabela no clean, dada pelo invariante 4 (aprovada / vazia / reprovada)."""
    for checagem in _invariantes(execucao_id):
        if checagem.get("numero") == 4:
            return dict(checagem.get("tabelas") or {})
    return {}


def _detalhes(execucao_id: str) -> list[dict[str, Any]]:
    return _relatorio(execucao_id).get("resultados_consolidados", {}).get("detalhes", [])


# ---------------------------------------------------------------- Início

def painel(execucao_id: str) -> dict[str, Any]:
    meta = execucoes.carregar(execucao_id)
    rel = _relatorio(execucao_id)
    consolidados = rel.get("resultados_consolidados", {})
    resumo = consolidados.get("resumo", {})
    aprovacao = consolidados.get("aprovacao_tabelas", {})
    perfil = rel.get("perfilamento", {}).get("tabelas", {})
    trat = _resumo_tratamento(execucao_id)
    situacao = _situacao_tabelas(execucao_id)

    linhas = sum(int(t.get("resumo", {}).get("total_linhas", 0)) for t in perfil.values())
    prontos = trat["totais"]["clean"] if trat else None
    cartoes = {
        "total_tabelas": len(perfil),
        "linhas": linhas,
        "tabelas_aprovadas": sum(1 for t in aprovacao.values() if t.get("aprovado")),
        "erros": resumo.get("total_violacoes", 0),
        "alertas": resumo.get("total_alertas", 0),
        "observacoes": criterios.contar_observacoes(consolidados.get("detalhes", [])),
        "prontos": prontos,
        "pct_prontos": _pct(prontos, trat["totais"]["entrada"]) if trat else None,
        "tabelas_prontas_aprovadas": sum(1 for s in situacao.values() if s == "aprovada"),
        "tabelas_tratadas": len(trat["tabelas"]) if trat else 0,
        "cascata": trat["totais"]["cascata"] if trat else None,
    }

    por_tabela = []
    for tabela in sorted(perfil):
        t_trat = (trat or {}).get("tabelas", {}).get(tabela)
        por_tabela.append({
            "tabela": tabela,
            "linhas": int(perfil[tabela].get("resumo", {}).get("total_linhas", 0)),
            "aprovada_entrada": bool(aprovacao.get(tabela, {}).get("aprovado")),
            "prontos": t_trat["clean"] if t_trat else None,
            "quarentena": t_trat["quarantine"] if t_trat else None,
            "situacao": situacao.get(tabela),
        })

    dados = {
        "execucao": meta,
        "cartoes": cartoes,
        "por_categoria": categorias(consolidados.get("detalhes", [])),
        "por_tabela": por_tabela,
    }
    dados["destaques"] = destaques(dados)
    return dados


# Categorias da Início: PK duplicada é um caso de unicidade (uma barra só).
CATEGORIA_INICIO = {"chave_primaria": "unicidade"}


def categorias(detalhes) -> list[tuple[str, int]]:
    """Erros e alertas por dimensão, da maior para a menor."""
    contagem = Counter()
    for d in detalhes:
        if d.get("classificacao") in ("violacao", "alerta"):
            dimensao = d.get("dimensao") or "outras"
            contagem[CATEGORIA_INICIO.get(dimensao, dimensao)] += 1
    return sorted(contagem.items(), key=lambda par: (-par[1], par[0]))


def painel_inicio() -> dict[str, Any] | None:
    """Painel da última execução; None quando ainda não houve nenhuma."""
    ultima = execucoes.ultima()
    return painel(ultima["id"]) if ultima else None


def destaques(dados: dict[str, Any]) -> list[str]:
    """Frases montadas só a partir dos números do painel (nenhum texto fixo com valores)."""
    c = dados["cartoes"]
    frases = []
    if c["pct_prontos"] is not None:
        frases.append(
            f"{formato.percentual(c['pct_prontos'])} das linhas saem prontas depois do tratamento "
            f"({_n(c['prontos'])} de {_n(c['linhas'])}); "
            f"{formato.fracao(c['tabelas_prontas_aprovadas'], c['tabelas_tratadas'], 'tabela tratada', 'tabelas tratadas')} "
            f"{'passa' if c['tabelas_tratadas'] == 1 else 'passam'} nas próprias regras.")
        if c["cascata"]:
            um = c["cascata"] == 1
            frases.append(
                f"{formato.contar(c['cascata'], 'linha')} {'foi' if um else 'foram'} para a quarentena em cascata, "
                f"{'separada' if um else 'separadas'} junto com a linha de origem.")
    else:
        frases.append("Esta análise ainda não tem regras aprovadas: aprove as regras para gerar "
                      "os dados prontos e a quarentena.")
    com_problema = c["total_tabelas"] - c["tabelas_aprovadas"]
    if c["erros"] or c["alertas"]:
        frases.append(
            f"{formato.fracao(com_problema, c['total_tabelas'], 'tabela', 'tabelas')} "
            f"{'tem' if c['total_tabelas'] == 1 else 'têm'} erros ou alertas na entrada: "
            f"{formato.contar(c['erros'], 'erro')} e {formato.contar(c['alertas'], 'alerta')}.")
    if c["observacoes"]:
        um = c["observacoes"] == 1
        frases.append(f"{formato.contar(c['observacoes'], 'observação')} "
                      f"{'não reprova' if um else 'não reprovam'} as tabelas e {'aguarda' if um else 'aguardam'} "
                      "uma política de negócio.")
    return frases


# ---------------------------------------------------------------- Análise

def tabelas_analise(execucao_id: str) -> list[dict[str, Any]]:
    meta = execucoes.carregar(execucao_id)
    rel = _relatorio(execucao_id)
    perfil = rel.get("perfilamento", {}).get("tabelas", {})
    pks = rel.get("validacao_relacionamentos", {}).get("chaves_primarias", {}) or {}
    formatos = {Path(a).stem: FORMATOS.get(Path(a).suffix.lower(), Path(a).suffix)
                for a in meta.get("arquivos", [])}
    ingestao = rel.get("ingestao", {})
    deteccao = ingestao.get("deteccao_csv") or {}
    for nome, origem in (ingestao.get("origem_tabelas") or {}).items():  # Excel: arquivo + aba
        arquivo = Path(origem["arquivo"])
        formatos[nome] = f"{FORMATOS.get(arquivo.suffix.lower(), arquivo.suffix)} · aba {origem['aba']}"
    linhas = []
    for tabela in sorted(perfil):
        pk = pks.get(tabela) or {}
        colunas = pk.get("colunas") or ([pk["coluna"]] if pk.get("coluna") else [])
        linhas.append({
            "tabela": tabela,
            "formato": formatos.get(tabela),
            "linhas": int(perfil[tabela].get("resumo", {}).get("total_linhas", 0)),
            "chave_primaria": ", ".join(colunas) or None,
            "duplicatas_pk": int(pk.get("valores_duplicados", 0) or 0),
            "deteccao": (deteccao.get(tabela) or {}).get("resumo"),
        })
    return linhas


def deteccao_csv(execucao_id: str) -> dict[str, dict[str, Any]]:
    """Codificação, separador e decimal detectados em cada CSV (vazio sem CSV)."""
    return dict(_relatorio(execucao_id).get("ingestao", {}).get("deteccao_csv") or {})


def abas_ignoradas(execucao_id: str) -> list[dict[str, str]]:
    """Abas de Excel sem dados, ignoradas na leitura (arquivo, aba, motivo)."""
    return list(_relatorio(execucao_id).get("ingestao", {}).get("abas_ignoradas") or [])


def relacionamentos(execucao_id: str) -> dict[str, Any]:
    fks = _relatorio(execucao_id).get("validacao_relacionamentos", {}).get("chaves_estrangeiras") or []
    lista = []
    for fk in fks:
        origem = ", ".join(fk.get("colunas_origem") or [fk.get("coluna_origem")])
        destino = ", ".join(fk.get("colunas_destino") or [fk.get("coluna_destino")])
        lista.append({
            "origem": f"{fk.get('tabela_origem')}.{origem}",
            "destino": f"{fk.get('tabela_destino')}.{destino}",
            "orfas": int(fk.get("referencias_invalidas", 0) or 0),
        })
    lista.sort(key=lambda r: (r["origem"], r["destino"]))
    return {"lista": lista, "orfas": sum(r["orfas"] for r in lista)}


# ---------------------------------------------------------------- Ocorrências

def contagens(execucao_id: str) -> dict[str, int | None]:
    """Contagem por severidade; observação conta todas, com e sem linha (ver criterios)."""
    if execucoes.e_legado(execucao_id):
        resumo = execution_history.obter_execucao(execucao_id).get(
            "resultados_consolidados", {}).get("resumo", {})
        observacoes = execucoes.observacoes_legado(execucao_id)
    else:
        consolidados = _relatorio(execucao_id).get("resultados_consolidados", {})
        resumo = consolidados.get("resumo", {})
        observacoes = criterios.contar_observacoes(consolidados.get("detalhes", []))
    return {"violacao": resumo.get("total_violacoes", 0), "alerta": resumo.get("total_alertas", 0),
            "observacao": observacoes}


def _indice_destino(execucao_id: str) -> dict[str, Any] | None:
    """Do auditoria.csv: linhas em quarentena e células corrigidas, por tabela."""
    auditoria = _saida(execucao_id) / "report" / "auditoria.csv"
    trat = _resumo_tratamento(execucao_id)
    if trat is None or not auditoria.is_file():
        return None
    quarentena, corrigidas, marcadas = set(), set(), set()
    with auditoria.open(encoding="utf-8", newline="") as arquivo:
        for linha in csv.DictReader(arquivo):
            chave = (linha["tabela"], int(linha["_linha_arquivo"]))
            if linha["acao"] == "corrigido":
                corrigidas.add(chave + (linha["coluna"],))
            elif linha["acao"] == "alerta":   # Etapa 6B: o alerta não manda a linha para a quarentena
                marcadas.add(chave + (linha["coluna"],))
            else:
                quarentena.add(chave)
    return {"quarentena": quarentena, "corrigidas": corrigidas, "marcadas": marcadas,
            "tratadas": set(trat["tabelas"])}


def _destino(indice: dict[str, Any] | None, d: dict[str, Any]) -> str | None:
    if indice is None:
        return None
    tabela, linha = d.get("tabela"), d.get("linha_arquivo")
    if tabela not in indice["tratadas"]:
        return "não tratada"
    if linha is None:
        return None
    if (tabela, int(linha), str(d.get("coluna"))) in indice["corrigidas"]:
        return "corrigido"
    if (tabela, int(linha)) in indice["quarentena"]:
        return "quarentena"
    if (tabela, int(linha), str(d.get("coluna"))) in indice["marcadas"]:
        return "dados prontos (alerta marcado)"
    return "dados prontos"


def _regras_de(d: dict[str, Any]) -> set[str]:
    return {str(d.get("regra"))} | {str(r) for r in d.get("regras_violadas") or []}


def _filtrar(detalhes, classificacao, tabela, regra, busca):
    busca = (busca or "").strip().casefold()
    for d in detalhes:
        if d.get("classificacao") != classificacao:
            continue
        if classificacao == "observacao" and not criterios.e_observacao(d):
            continue
        if tabela and d.get("tabela") != tabela:
            continue
        if regra and regra not in _regras_de(d):
            continue
        if busca:
            linha_ok = busca.isdigit() and str(d.get("linha_arquivo")) == busca
            coluna_ok = busca in str(d.get("coluna") or "").casefold()
            if not (linha_ok or coluna_ok):
                continue
        yield d


def _item(d: dict[str, Any], destino: str | None) -> dict[str, Any]:
    return {
        "tabela": d.get("tabela"), "linha": d.get("linha_arquivo"), "coluna": d.get("coluna"),
        "valor": d.get("valor"), "regra": d.get("regra"), "sugestao": d.get("valor_sugerido"),
        "dimensao": d.get("dimensao"), "destino": destino,
    }


def ocorrencias(execucao_id: str, classificacao: str, *, tabela: str | None = None,
                regra: str | None = None, busca: str | None = None, pagina: int = 1,
                por_pagina: int = 50) -> dict[str, Any]:
    """Uma página das ocorrências de uma severidade, com o destino de cada linha no tratamento."""
    if classificacao not in SEVERIDADES:
        raise ValueError(f"Severidade inválida: {classificacao}")
    if execucoes.e_legado(execucao_id):
        return _ocorrencias_legado(execucao_id, classificacao, tabela, regra, busca,
                                   pagina, por_pagina)
    filtradas = list(_filtrar(_detalhes(execucao_id), classificacao, tabela, regra, busca))
    total = len(filtradas)
    paginas = max(1, math.ceil(total / por_pagina))
    pagina = min(max(1, int(pagina)), paginas)
    inicio = (pagina - 1) * por_pagina
    indice = _indice_destino(execucao_id)
    itens = [_item(d, _destino(indice, d)) for d in filtradas[inicio:inicio + por_pagina]]
    return {"itens": itens, "total": total, "pagina": pagina, "paginas": paginas,
            "tem_proxima": pagina < paginas}


def _ocorrencias_legado(execucao_id, classificacao, tabela, regra, busca, pagina, por_pagina):
    coluna = (busca or "").strip() or None
    if coluna and coluna.isdigit():
        coluna = None
    pagina = max(1, int(pagina))
    r = leitor.consultar_ocorrencias(execucao_id, tabela=tabela, classificacao=classificacao,
                                     regra=regra, coluna=coluna, page=pagina, page_size=por_pagina)
    itens = [d for d in r["items"]
             if classificacao != "observacao" or criterios.e_observacao(d)]
    return {"itens": [_item(d, None) for d in itens], "total": None, "pagina": pagina,
            "paginas": None, "tem_proxima": r["has_next"]}


def opcoes_filtro(execucao_id: str, classificacao: str) -> dict[str, list[str]]:
    if execucoes.e_legado(execucao_id):
        return {"tabelas": leitor.listar_tabelas(execucao_id), "regras": []}
    detalhes = list(_filtrar(_detalhes(execucao_id), classificacao, None, None, None))
    return {"tabelas": sorted({str(d.get("tabela")) for d in detalhes}),
            "regras": sorted({r for d in detalhes for r in _regras_de(d) if r != "None"})}


def _todas_observacoes_legado(execucao_id: str):
    pagina = 1
    while True:
        r = leitor.consultar_ocorrencias(execucao_id, classificacao="observacao",
                                         page=pagina, page_size=leitor.PAGE_SIZE_MAX)
        yield from r["items"]
        if not r["has_next"]:
            return
        pagina += 1


def _observacoes_brutas(execucao_id: str):
    """Todas as ocorrências classificadas como observação, com e sem linha."""
    if execucoes.e_legado(execucao_id):
        return _todas_observacoes_legado(execucao_id)
    return (d for d in _detalhes(execucao_id) if d.get("classificacao") == "observacao")


def diagnosticos_sem_linha(execucao_id: str) -> list[dict[str, Any]]:
    """Diagnósticos de coluna (observação sem linha): fora das contagens, só num grupo próprio."""
    return [{"tabela": d.get("tabela"), "coluna": d.get("coluna"), "regra": d.get("regra"),
             "mensagem": d.get("mensagem") or ""}
            for d in _observacoes_brutas(execucao_id) if criterios.e_diagnostico_sem_linha(d)]


def observacoes_por_regra(execucao_id: str) -> list[dict[str, Any]]:
    """Observações (com linha) por regra e tabela, com a contagem e o motivo de não reprovarem."""
    detalhes = (d for d in _observacoes_brutas(execucao_id) if criterios.e_observacao(d))
    grupos: dict[tuple, dict[str, Any]] = {}
    colunas: dict[tuple, set] = defaultdict(set)
    for d in detalhes:
        chave = (str(d.get("regra")), str(d.get("tabela")))
        grupo = grupos.setdefault(chave, {"linhas": 0, "dimensao": d.get("dimensao")})
        grupo["linhas"] += 1
        colunas[chave].add(str(d.get("coluna")))
    saida = []
    for (regra, tabela), grupo in grupos.items():
        cols = sorted(colunas[(regra, tabela)])
        onde = f"{tabela}.{cols[0]}" if len(cols) == 1 and cols[0] != "None" else tabela
        saida.append({"regra": regra, "onde": onde, "linhas": grupo["linhas"],
                      "motivo": MOTIVO_OBSERVACAO.get(grupo["dimensao"], MOTIVO_OBSERVACAO_PADRAO)})
    return sorted(saida, key=lambda g: (-g["linhas"], g["regra"], g["onde"]))


# ---------------------------------------------------------------- Entrega

def entrega(execucao_id: str) -> dict[str, Any] | None:
    """Resumo do tratamento; None quando a execução não teve tratamento."""
    if execucoes.e_legado(execucao_id):
        return None
    trat = _resumo_tratamento(execucao_id)
    if trat is None:
        return None
    totais = {k: trat["totais"][k] for k in ("entrada", "clean", "quarantine", "cascata", "correcoes")}
    situacao = _situacao_tabelas(execucao_id)
    por_tabela = [{
        "tabela": nome, "formato": t["formato"], "entrada": t["entrada"], "prontos": t["clean"],
        "quarentena": t["quarantine"], "cascata": t["cascata"], "correcoes": t["correcoes"],
        "situacao": situacao.get(nome),
    } for nome, t in sorted(trat["tabelas"].items())]
    invariantes = [{"numero": c["numero"], "nome": c["nome"], "status": c["status"],
                    "ok": c["status"] != "falha", "detalhes": c.get("detalhes", [])}
                   for c in _invariantes(execucao_id)]
    return {
        "config": dict(trat["config"]),
        "modo_cascata": trat["config"].get("cascata", "total"),
        "filhas_pai_fora": trat.get("filhas_marcadas", 0),
        "totais": totais,
        "pct_prontos": _pct(totais["clean"], totais["entrada"]),
        "quarentena_propria": totais["quarantine"] - totais["cascata"],
        "por_tabela": por_tabela,
        "cascata": _cascata(execucao_id),
        "invariantes": invariantes,
        "nao_tratadas": list(trat.get("nao_tratadas", [])),
        "avisos": list(trat.get("avisos", [])),
        "abas_ignoradas": list(trat.get("abas_ignoradas", [])),
        "formatos": sorted({t["formato"] for t in trat["tabelas"].values()}),
    }


# ---------------------------------------------------------------- downloads

def _zip(arquivos: list[tuple[str, Path]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
        for nome, caminho in arquivos:
            pacote.write(caminho, nome)
    return buffer.getvalue()


def _pasta_zip(pasta: Path) -> bytes:
    return _zip([(p.name, p) for p in sorted(pasta.iterdir()) if p.is_file()] if pasta.is_dir() else [])


def zip_prontos(execucao_id: str) -> bytes:
    return _pasta_zip(_saida(execucao_id) / "clean")


def zip_quarentena(execucao_id: str) -> bytes:
    return _pasta_zip(_saida(execucao_id) / "quarantine")


def zip_relatorio(execucao_id: str) -> bytes:
    """Relatório completo; para execução antiga, o ZIP gravado na época."""
    if execucoes.e_legado(execucao_id):
        return leitor._resolver_zip(execucao_id).read_bytes()
    pasta = execucoes.pasta(execucao_id)
    arquivos = [(nome, pasta / nome) for nome in (
        "execucao.json", "relatorio.json", "contrato_sugerido.yaml", "regras.yaml", "invariantes.json")
        if (pasta / nome).is_file()]
    report = pasta / "saida" / "report"
    if report.is_dir():
        arquivos += [(f"report/{p.name}", p) for p in sorted(report.iterdir()) if p.is_file()]
    return _zip(arquivos)


def arquivo_relatorio(execucao_id: str, nome: str) -> bytes:
    if nome not in ARQUIVOS_RELATORIO:
        raise ValueError(f"Arquivo não disponível para download: {nome}")
    return (_saida(execucao_id) / "report" / nome).read_bytes()


def tem_arquivo_relatorio(execucao_id: str, nome: str) -> bool:
    """Se o arquivo do relatório existe nesta execução (execuções antigas não têm cascata.json)."""
    return nome in ARQUIVOS_RELATORIO and (_saida(execucao_id) / "report" / nome).is_file()


# ---------------------------------------------------------------- telas de leitura

def _existe(execucao_id: str) -> bool:
    """Execução nova com execucao.json, ou antiga com resumo ou ZIP."""
    if not execucoes.e_legado(execucao_id):
        return True
    try:
        leitor._resolver_zip(execucao_id)
        return True
    except (FileNotFoundError, ValueError):
        return _resumo_antigo(execucao_id) is not None


def _resumo_antigo(execucao_id: str) -> dict[str, Any] | None:
    try:
        return execution_history.obter_execucao(execucao_id)
    except (FileNotFoundError, ValueError):
        return None


def _uuid(texto: str) -> bool:
    try:
        execucoes._id_valido(texto)
        return True
    except (ValueError, execucoes.ErroExecucao):
        return False


def resolver_execucao(execucao_id: str | None) -> tuple[str | None, bool]:
    """(execução a mostrar, a pedida não foi encontrada).

    Sem pedido, ou com um pedido que não existe, mostra a mais recente (nova); a tela
    avisa quando houve pedido e ele não foi encontrado, em vez de trocar em silêncio.
    """
    if execucao_id and _uuid(execucao_id) and _existe(execucao_id):
        return execucao_id, False
    ultima = execucoes.ultima()
    return (ultima["id"] if ultima else None), bool(execucao_id)


def execucao_para_tela(execucao_id: str | None) -> str | None:
    return resolver_execucao(execucao_id)[0]


def _data_tela(texto: str | None) -> str | None:
    if not texto:
        return None
    data = execucoes._data(texto)
    return None if data.year < 1900 else data.strftime("%d/%m/%Y %H:%M")


def cabecalho_execucao(execucao_id: str) -> dict[str, Any]:
    """Linha de identificação da execução no topo de Ocorrências e Entrega."""
    if not execucoes.e_legado(execucao_id):
        linha = execucoes._linha_nova(execucoes.carregar(execucao_id))
    else:
        resumo = _resumo_antigo(execucao_id) or {}
        linha = {"data": resumo.get("metadados_execucao", {}).get("data_inicio"),
                 "conjunto": None, "regras": None, "legado": True}
    return {"id": execucao_id, "data": _data_tela(linha["data"]), "conjunto": linha["conjunto"],
            "regras": f"regras {linha['regras']}" if linha["regras"] else "sem regras",
            "legado": linha["legado"]}


def tabelas(execucao_id: str) -> list[str]:
    return leitor.listar_tabelas(execucao_id)


def evidencias(execucao_id: str, tabela: str, dimensao: str, pagina: int = 1) -> dict[str, Any]:
    return leitor.consultar_evidencias(execucao_id, tabela=tabela, dimensao=dimensao,
                                       page=pagina, page_size=50)


def diagnosticos_automaticos(execucao_id: str, pagina: int = 1) -> dict[str, Any]:
    return leitor.consultar_diagnosticos(execucao_id, page=pagina, page_size=50)
