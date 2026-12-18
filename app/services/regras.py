"""Regras aprovadas (o "contrato" do motor) versionadas em data/regras/<conjunto>/v<N>.yaml.

A validação é a do motor (`validar_contrato`), contra as tabelas da entrada da execução.
Aprovar valida antes de gravar: regras inválidas nunca viram uma versão.
As regras dos benchmarks em contratos/ não são tocadas pelo app.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

import yaml

from src.contract.contrato import ErroContrato, validar_contrato
from src.ingestion.data_loader import DataLoader

from services import caminhos, execucoes, modo
from ui import formato
from ui import vocabulario as v

_VERSAO = re.compile(r"^v(\d+)\.yaml$")


class ErroRegras(ValueError):
    """Conjunto inválido ou versão inexistente."""


@dataclass
class Validacao:
    ok: bool
    mensagem: str
    tabelas: int = 0
    regras_entre_tabelas: int = 0


@dataclass
class Aprovacao:
    ok: bool
    mensagem: str
    versao: int | None = None
    execucao: str | None = None


def conjunto_seguro(nome: str) -> str:
    try:
        return caminhos.nome_conjunto(nome)
    except ValueError as erro:
        raise ErroRegras(str(erro)) from erro


def _pasta(conjunto: str):
    return caminhos.pasta_regras() / conjunto_seguro(conjunto)


def versoes(conjunto: str) -> list[int]:
    pasta = _pasta(conjunto)
    if not pasta.is_dir():
        return []
    return sorted(int(m.group(1)) for p in pasta.iterdir() if (m := _VERSAO.match(p.name)))


def ler(conjunto: str, versao: int) -> str:
    arquivo = _pasta(conjunto) / f"v{int(versao)}.yaml"
    if not arquivo.is_file():
        raise ErroRegras(f"A versão {versao} das regras de '{conjunto}' não existe.")
    return arquivo.read_text(encoding="utf-8")


def salvar_versao(conjunto: str, texto: str) -> int:
    """Grava a próxima versão; nunca sobrescreve uma versão existente."""
    modo.exigir_escrita("salvar regras")
    pasta = _pasta(conjunto)
    pasta.mkdir(parents=True, exist_ok=True)
    versao = (versoes(conjunto) or [0])[-1] + 1
    while True:
        try:
            with (pasta / f"v{versao}.yaml").open("x", encoding="utf-8") as arquivo:
                arquivo.write(texto)
            return versao
        except FileExistsError:  # outra aprovação gravou ao mesmo tempo
            versao += 1


def _carregar_texto(texto: str) -> dict[str, Any]:
    try:
        conteudo = yaml.safe_load(texto)
    except yaml.YAMLError as erro:
        raise ErroContrato(f"YAML inválido: {erro}") from erro
    if conteudo is None:
        return {}
    if not isinstance(conteudo, dict):
        raise ErroContrato("As regras devem ser um mapa (chave: valor) na raiz.")
    return conteudo


def validar(texto: str, execucao_id: str) -> Validacao:
    """Valida as regras com o validador do motor, contra as tabelas da execução."""
    try:
        contrato = _carregar_texto(texto)
        tabelas = DataLoader().load_multiple(execucoes.arquivos_entrada(execucao_id))
        normalizado = validar_contrato(contrato, tabelas)
    except (ErroContrato, execucoes.ErroExecucao) as erro:
        return Validacao(False, str(erro))
    return Validacao(True, "Regras válidas.", len(normalizado["tabelas"]),
                     len(normalizado["regras_entre_tabelas"]))


def aprovar(conjunto: str, texto: str, id_origem: str) -> Aprovacao:
    """Valida; só se válidas grava v<N>.yaml e roda a execução com as regras."""
    modo.exigir_escrita("aprovar regras")
    validacao = validar(texto, id_origem)
    if not validacao.ok:
        return Aprovacao(False, validacao.mensagem)
    versao = salvar_versao(conjunto, texto)
    execucao = execucoes.executar_com_regras(
        id_origem, texto, versao=versao, conjunto=conjunto_seguro(conjunto))
    return Aprovacao(True, f"Versão {versao} das regras aprovada.", versao, execucao)


CABECALHO_SUGESTAO = ("Regras sugeridas automaticamente a partir do perfil dos dados. "
                      "Revise antes de aprovar.")


def texto_sugestao(execucao_id: str) -> str:
    """Sugestão do motor com o cabeçalho no vocabulário do app (regras, não contrato).

    O motor grava contrato_sugerido.yaml com um cabeçalho de comentários pensado para a linha
    de comando (cita contratos/); aqui só esse bloco inicial de comentários é trocado.
    """
    texto = (execucoes.pasta(execucao_id) / "contrato_sugerido.yaml").read_text(encoding="utf-8")
    linhas = texto.splitlines(keepends=True)
    inicio = 0
    while inicio < len(linhas) and linhas[inicio].startswith("#"):
        inicio += 1
    return f"# {CABECALHO_SUGESTAO}\n" + "".join(linhas[inicio:])


def sugestao(execucao_id: str) -> dict[str, Any]:
    return yaml.safe_load(texto_sugestao(execucao_id)) or {}


def diferencas_texto(execucao_id: str, texto: str) -> list[str] | None:
    """Diferenças do texto em relação à sugestão; None se o texto não for um YAML de mapa."""
    try:
        aprovada = _carregar_texto(texto)
    except ErroContrato:
        return None
    return diferencas(sugestao(execucao_id), aprovada)


def _id_ligacao(origem: str, destino: str) -> str:
    return f"ligacao:{origem}->{destino}"


def _id_limite(tabela: str, coluna: str) -> str:
    return f"limite:{tabela}.{coluna}"


# Ordem do "Para revisar": chaves, ligações, limites, valores suspeitos (e variantes).
GRUPOS_REVISAR = (
    ("Chaves", ("chave", "chave_ambigua")),
    ("Ligações", ("ligacao", "ligacao_ambigua")),
    ("Limites", ("limite",)),
    ("Valores suspeitos", ("suspeito", "variante")),
)


def grupo_do_item(tipo: str) -> str:
    return next(nome for nome, tipos in GRUPOS_REVISAR if tipo in tipos)


def _numero(valor: Any) -> str:
    """Limite em texto curto: sem ".0" e com vírgula decimal."""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).replace(".", ",")


def _decimal_br(valor: Any) -> str:
    return formato.numero(float(valor), casas=2, fixas=True)


def resumo_limite(item: dict[str, Any]) -> str:
    """Uma linha por coluna: "itens.price: 0 a 1300 · maior valor visto 6.735,00"."""
    limites = item["limites"]
    onde = f"{item['tabela']}.{item['coluna']}"
    if "min" in limites and "max" in limites:
        faixa = f"{_numero(limites['min'])} a {_numero(limites['max'])}"
    elif "max" in limites:
        faixa = f"até {_numero(limites['max'])}"
    else:
        faixa = f"a partir de {_numero(limites['min'])}"
    texto = f"{onde}: {faixa}"
    observado = (item.get("evidencia") or {}).get("maior_observado")
    if observado is not None:
        texto += f" · maior valor visto {_decimal_br(observado)}"
    return texto


def suspeitos_agrupados(itens: list[dict[str, Any]]) -> dict[tuple[str, str], list[tuple[str, int | None]]]:
    """Valores suspeitos por (tabela, coluna), do mais frequente ao menos (a tela mostra uma linha por coluna)."""
    grupos: dict[tuple[str, str], list[tuple[str, int | None]]] = {}
    for item in itens:
        if item["tipo"] == "suspeito":
            grupos.setdefault((item["tabela"], item["coluna"]), []).append((item["valor"], item.get("frequencia")))
    for pares in grupos.values():
        pares.sort(key=lambda p: -(p[1] or 0))   # estável: empate mantém a ordem original
    return grupos


def para_revisar(sugestao: dict[str, Any], decisoes: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """O que o motor pede para uma pessoa olhar: chaves e ligações inferidas (com a evidência e a
    situação: pendente, aceito ou recusado) e valores suspeitos e variantes dos blocos `sugestao`."""
    decisoes = decisoes or {}
    itens = []

    def estrutura(item: dict[str, Any]) -> dict[str, Any]:
        item["situacao"] = decisoes.get(item["id"], "pendente")
        return item

    for tabela, definicao in (sugestao.get("chaves") or {}).items():
        itens.append(estrutura({
            "tipo": "chave", "id": f"chave:{tabela}", "tabela": tabela,
            "colunas": list((definicao or {}).get("colunas") or []),
            "evidencia": (definicao or {}).get("sugestao") or {}}))
    for ligacao in sugestao.get("relacionamentos") or []:
        itens.append(estrutura({
            "tipo": "ligacao", "id": _id_ligacao(ligacao["origem"], ligacao["destino"]),
            "origem": ligacao["origem"], "destino": ligacao["destino"],
            "evidencia": ligacao.get("sugestao") or {}}))
    revisao = sugestao.get("revisao_estrutura") or {}
    for chave in revisao.get("chaves_ambiguas") or []:
        itens.append(estrutura({
            "tipo": "chave_ambigua", "id": f"chave:{chave['tabela']}", "tabela": chave["tabela"],
            "colunas": [chave["coluna"]], "citada_por": chave.get("citada_por") or []}))
    for ligacao in revisao.get("ligacoes_ambiguas") or []:
        itens.append(estrutura({
            "tipo": "ligacao_ambigua", "id": _id_ligacao(ligacao["origem"], ligacao["destino"]),
            "origem": ligacao["origem"], "destino": ligacao["destino"],
            "evidencia": {"correspondencia_pct": ligacao.get("correspondencia_pct")}}))

    for tabela, config in (sugestao.get("tabelas") or {}).items():
        for coluna, col in ((config or {}).get("colunas") or {}).items():
            bloco = (col or {}).get("sugestao") or {}
            pendentes = bloco.get("pendente_revisao_limites") or {}
            limites = {k: col[k] for k in ("min", "max") if k in pendentes and k in (col or {})}
            if limites:   # um item por coluna: mínimo e máximo decididos juntos
                evidencia = {}
                for k in limites:
                    evidencia.update(pendentes.get(k) or {})
                itens.append(estrutura({
                    "tipo": "limite", "id": _id_limite(tabela, coluna), "tabela": tabela,
                    "coluna": coluna, "limites": limites, "evidencia": evidencia}))
            for valor, freq in (bloco.get("valores_suspeitos") or {}).items():
                itens.append({"tipo": "suspeito", "tabela": tabela, "coluna": coluna,
                              "valor": valor, "canonico": None, "frequencia": freq})
            for valor, info in (bloco.get("variantes") or {}).items():
                itens.append({"tipo": "variante", "tabela": tabela, "coluna": coluna,
                              "valor": valor, "canonico": (info or {}).get("canonico"),
                              "frequencia": (info or {}).get("frequencia")})
    ordem = [nome for nome, _ in GRUPOS_REVISAR]
    return sorted(itens, key=lambda i: ordem.index(grupo_do_item(i["tipo"])))   # estável: mantém a ordem dentro do grupo


def _cabecalho_e_dados(texto: str) -> tuple[str, dict[str, Any]]:
    dados = _carregar_texto(texto)
    cabecalho = []
    for linha in texto.splitlines(keepends=True):
        if not linha.startswith("#"):
            break
        cabecalho.append(linha)
    return "".join(cabecalho), dados


def _montar(cabecalho: str, dados: dict[str, Any]) -> str:
    return cabecalho + yaml.safe_dump(dados, sort_keys=False, allow_unicode=True,
                                       default_flow_style=False, width=100)


def _semear(dados: dict[str, Any], sugestao: dict[str, Any]) -> None:
    """Primeira decisão sobre a estrutura: as seções passam a existir (fonte única) com o que o motor
    sugeriu, para que só o item decidido mude."""
    if not isinstance(dados.get("chaves"), dict):
        dados["chaves"] = copy.deepcopy(sugestao.get("chaves") or {})
    if not isinstance(dados.get("relacionamentos"), list):
        dados["relacionamentos"] = copy.deepcopy(sugestao.get("relacionamentos") or [])


def _itens(sugestao: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {i["id"]: i for i in para_revisar(sugestao) if "id" in i}


def _severidade_do_limite(dados: dict[str, Any], item: dict[str, Any], nivel: str) -> dict[str, Any]:
    """Confirmar como erro (violacao) ou manter como alerta: muda só a severidade desse limite."""
    colunas = ((dados.get("tabelas") or {}).get(item["tabela"]) or {}).get("colunas") or {}
    coluna = colunas.get(item["coluna"])
    if not isinstance(coluna, dict):
        raise ErroContrato(f"{item['tabela']}.{item['coluna']}: a coluna não está nas regras em edição.")
    severidade = coluna.get("severidade")
    severidade = dict(severidade) if isinstance(severidade, dict) else {}
    for limite in item["limites"]:
        severidade[limite] = nivel
    coluna["severidade"] = severidade
    return dados


def aceitar_item(texto: str, sugestao: dict[str, Any], item_id: str) -> str:
    """Põe a chave ou a ligação nas regras em edição (levanta ErroContrato se o texto não for YAML de mapa)."""
    cabecalho, dados = _cabecalho_e_dados(texto)
    item = _itens(sugestao)[item_id]
    if item["tipo"] == "limite":
        return _montar(cabecalho, _severidade_do_limite(dados, item, "violacao"))
    _semear(dados, sugestao)
    if item["tipo"] in ("chave", "chave_ambigua"):
        dados["chaves"][item["tabela"]] = (
            copy.deepcopy(sugestao["chaves"][item["tabela"]]) if item["tipo"] == "chave"
            else (item["colunas"][0] if len(item["colunas"]) == 1 else list(item["colunas"])))
    else:
        if not any(r.get("origem") == item["origem"] and r.get("destino") == item["destino"]
                   for r in dados["relacionamentos"]):
            nova = {"origem": item["origem"], "destino": item["destino"]}
            if item.get("evidencia") and item["tipo"] == "ligacao":
                nova["sugestao"] = dict(item["evidencia"])
            dados["relacionamentos"].append(nova)
    return _montar(cabecalho, dados)


def recusar_item(texto: str, sugestao: dict[str, Any], item_id: str) -> str:
    """Tira a chave ou a ligação das regras em edição (as demais ficam)."""
    cabecalho, dados = _cabecalho_e_dados(texto)
    item = _itens(sugestao)[item_id]
    if item["tipo"] == "limite":
        return _montar(cabecalho, _severidade_do_limite(dados, item, "alerta"))
    _semear(dados, sugestao)
    if item["tipo"] in ("chave", "chave_ambigua"):
        dados["chaves"].pop(item["tabela"], None)
    else:
        dados["relacionamentos"] = [r for r in dados["relacionamentos"]
                                    if not (r.get("origem") == item["origem"] and r.get("destino") == item["destino"])]
    return _montar(cabecalho, dados)


def _sem_sugestao(config: Any) -> dict[str, Any]:
    return {k: v for k, v in (config or {}).items() if k != "sugestao"}


def _texto(valor: Any) -> str:
    return v.valor_regra(valor)


def diferencas(sugestao: dict[str, Any], aprovada: dict[str, Any]) -> list[str]:
    """Diferenças das regras aprovadas em relação à sugestão, uma frase curta por item."""
    linhas = []
    tab_s = sugestao.get("tabelas") or {}
    tab_a = aprovada.get("tabelas") or {}
    for tabela in sorted(set(tab_s) | set(tab_a)):
        if tabela not in tab_a:
            linhas.append(f"{tabela}: tabela sem regras")
            continue
        if tabela not in tab_s:
            linhas.append(f"{tabela}: tabela acrescentada")
        col_s = (tab_s.get(tabela) or {}).get("colunas") or {}
        col_a = (tab_a.get(tabela) or {}).get("colunas") or {}
        for coluna in sorted(set(col_s) | set(col_a)):
            s, a = _sem_sugestao(col_s.get(coluna)), _sem_sugestao(col_a.get(coluna))
            if coluna not in col_a:
                linhas.append(f"{tabela}.{coluna}: sem regras")
                continue
            for chave in sorted(set(s) | set(a)):
                if s.get(chave) != a.get(chave):
                    linhas.append(f"{tabela}.{coluna}: {v.propriedade(chave)}: {_texto(s.get(chave))} → "
                                  f"{_texto(a.get(chave))}")
        regras_s = {r.get("nome"): r for r in (tab_s.get(tabela) or {}).get("regras") or []}
        regras_a = {r.get("nome"): r for r in (tab_a.get(tabela) or {}).get("regras") or []}
        linhas += _diferencas_regras(tabela, regras_s, regras_a)

    entre_s = {r.get("nome"): r for r in sugestao.get("regras_entre_tabelas") or []}
    entre_a = {r.get("nome"): r for r in aprovada.get("regras_entre_tabelas") or []}
    linhas += _diferencas_regras("entre tabelas", entre_s, entre_a)

    chaves_s = {t: tuple((d or {}).get("colunas") or ()) if isinstance(d, dict) else tuple([d] if isinstance(d, str) else d or ())
                for t, d in (sugestao.get("chaves") or {}).items()}
    chaves_a = {t: tuple((d or {}).get("colunas") or ()) if isinstance(d, dict) else tuple([d] if isinstance(d, str) else d or ())
                for t, d in (aprovada.get("chaves") or {}).items()}
    for tabela in sorted(set(chaves_s) | set(chaves_a)):
        if tabela not in chaves_a:
            linhas.append(f"chave de {tabela}: recusada")
        elif tabela not in chaves_s:
            linhas.append(f"chave de {tabela}: acrescentada ({', '.join(chaves_a[tabela])})")
        elif chaves_s[tabela] != chaves_a[tabela]:
            linhas.append(f"chave de {tabela}: alterada")
    lig_s = {(r.get("origem"), r.get("destino")) for r in sugestao.get("relacionamentos") or []}
    lig_a = {(r.get("origem"), r.get("destino")) for r in aprovada.get("relacionamentos") or []}
    for origem, destino in sorted(lig_s - lig_a, key=str):
        linhas.append(f"ligação {origem} → {destino}: recusada")
    for origem, destino in sorted(lig_a - lig_s, key=str):
        linhas.append(f"ligação {origem} → {destino}: acrescentada")

    trat_s, trat_a = sugestao.get("tratamento") or {}, aprovada.get("tratamento") or {}
    for chave in sorted(set(trat_s) | set(trat_a)):
        if trat_s.get(chave) != trat_a.get(chave):
            linhas.append(f"tratamento: {v.TRATAMENTO_CHAVE.get(chave, chave)}: {_texto(trat_s.get(chave))} → "
                          f"{_texto(trat_a.get(chave))}")
    for chave in ("chave_primaria",):
        if sugestao.get(chave) != aprovada.get(chave):
            linhas.append("chave primária: alterada")
    return linhas


def _diferencas_regras(onde: str, antes: dict, depois: dict) -> list[str]:
    linhas = []
    for nome in sorted(set(antes) | set(depois), key=str):
        if nome not in depois:
            linhas.append(f"{onde}: regra {nome} removida")
        elif nome not in antes:
            sev = v.severidade_regra(depois[nome].get("severidade"))
            linhas.append(f"{onde}: regra {nome} acrescentada ({sev})")
        elif antes[nome] != depois[nome]:
            linhas.append(f"{onde}: regra {nome} alterada")
    return linhas
