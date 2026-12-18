"""Formato, carga e validação do contrato de dados (contratos/<conjunto>.yaml).

Estrutura (todas as seções são opcionais):

    versao: 1
    chave_primaria:            # limites do critério de PK (src/relational/key_criteria.py)
      minimo_repeticoes_toleradas: 1
    tabelas:
      <tabela>:
        colunas:
          <coluna>:
            tipo: texto | inteiro | decimal | data | booleano
            obrigatorio: true | false
            min: <número ou data>
            max: <número ou data>
            dominio: [<valores>] | uf
            padronizacao: true | false   # ignora espaços, caixa e acentos ao comparar com o domínio
            unico: true | false | observacao
            formatos_data: ["%Y-%m-%d", ...]
            validar_documento: cpf | cnpj | false
            severidade:                  # Etapa 6B: nível de cada verificação da coluna (padrão violacao)
              max: alerta | violacao | observacao
              min: {nivel: alerta, warn_if: {linhas: 10}, error_if: {fracao: 0.05}}
              # verificações: obrigatorio, tipo, min, max, dominio
            sugestao: {...}              # informativo; o motor ignora
        regras:
          - nome: <nome>
            regra: <coluna> <op> <coluna>          # op: >= > <= < == !=
            coluna: <coluna>                       # onde registrar; omitida = nas duas
            severidade: violacao | alerta | observacao   # padrão: violacao ("erro" = violacao)
            warn_if: {linhas: <n>, fracao: <0..1>}       # opcional: alerta acima do limite
            error_if: {linhas: <n>, fracao: <0..1>}      # opcional: erro acima do limite
            sugestao: {...}                        # informativo; o motor ignora
    regras_entre_tabelas:
      - nome: <nome>
        regra: <tabela>.<coluna> <op> <tabela>.<coluna>
        ligacao: <tabela>.<coluna> -> <tabela>.<coluna>   # padrão: FK efetiva entre as duas
        severidade: violacao | alerta | observacao      # com warn_if / error_if como nas regras da tabela
        sugestao: {...}                                  # informativo; o motor ignora
    chaves:                      # Etapa 6A: fonte única das chaves primárias quando a seção existe
      <tabela>: <coluna> | [<coluna>, ...] | {colunas: [...], sugestao: {...}}
    relacionamentos:             # Etapa 6A: fonte única das ligações quando a seção existe
      - origem: <tabela>.<coluna>
        destino: <tabela>.<coluna>
        sugestao: {...}                                  # informativo; o motor ignora
    revisao_estrutura: {...}     # informativo (palpites ambíguos); o motor ignora
    tratamento:                  # Etapa 3 (src/treatment/politica.py)
      aplicar_padronizacao: true # alerta com valor_sugerido é corrigido no clean
      cascata_quarentena: true   # filha de linha em quarentena também vai
      cascata: chave | total     # Etapa 6B. chave: o filho só sai se a chave do pai que ele usa está quebrada
                                 # (erro em outra coluna do pai deixa o filho nos prontos, marcado
                                 # pai_em_quarentena). total: qualquer erro do pai arrasta os filhos.
                                 # Sem a chave: total (comportamento anterior); a sugestão grava chave.

validar_contrato devolve uma versão normalizada, com as regras já interpretadas.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import fields
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.relational.key_criteria import DEFAULT_PK_CRITERIA, PrimaryKeyCriteria

TIPOS = ("texto", "inteiro", "decimal", "data", "booleano")
SEVERIDADES = ("violacao", "alerta", "observacao")
APELIDOS_SEVERIDADE = {"erro": "violacao"}
VERIFICACOES_COLUNA = ("obrigatorio", "tipo", "min", "max", "dominio")
OPERADORES = (">=", "<=", "==", "!=", ">", "<")
DOCUMENTOS = ("cpf", "cnpj")
FORMATOS_DATA_PADRAO = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S")

CHAVES_RAIZ = {"versao", "chave_primaria", "chaves", "relacionamentos", "revisao_estrutura", "tabelas",
               "regras_entre_tabelas", "tratamento"}
TRATAMENTO_PADRAO = {"aplicar_padronizacao": True, "cascata_quarentena": True}
CASCATAS = ("chave", "total")
CHAVES_TABELA = {"colunas", "regras"}
CHAVES_COLUNA = {
    "tipo", "obrigatorio", "min", "max", "dominio", "padronizacao",
    "unico", "formatos_data", "validar_documento", "sugestao", "severidade",
}
CHAVES_REGRA = {"nome", "regra", "coluna", "severidade", "warn_if", "error_if", "sugestao"}
CHAVES_REGRA_ENTRE = {"nome", "regra", "ligacao", "severidade", "warn_if", "error_if", "sugestao"}

_EXPRESSAO = re.compile(r"^\s*(\S+)\s*(>=|<=|==|!=|>|<)\s*(\S+)\s*$")
_LIGACAO = re.compile(r"^\s*(\S+)\s*->\s*(\S+)\s*$")


class ErroContrato(ValueError):
    """Contrato inválido: a mensagem indica onde está o problema."""


def normalizar_texto(valor: Any) -> str:
    """Apara e colapsa espaços, ignora caixa e remove acentos."""
    texto = unicodedata.normalize("NFKD", str(valor))
    sem_acento = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(sem_acento.casefold().split())


def carregar_contrato(caminho: str | Path) -> dict[str, Any]:
    caminho = Path(caminho)
    try:
        with caminho.open(encoding="utf-8") as arquivo:
            conteudo = yaml.safe_load(arquivo)
    except yaml.YAMLError as erro:
        raise ErroContrato(f"YAML inválido em {caminho}: {erro}") from erro
    if conteudo is None:
        return {}
    if not isinstance(conteudo, dict):
        raise ErroContrato(f"O contrato {caminho} deve ser um mapa (chave: valor) na raiz.")
    return conteudo


def _sobrando(onde: str, valor: dict, permitidas: set[str]) -> None:
    desconhecidas = sorted(set(map(str, valor)) - permitidas)
    if desconhecidas:
        raise ErroContrato(
            f"{onde}: chave(s) desconhecida(s) {desconhecidas}. "
            f"Permitidas: {sorted(permitidas)}."
        )


def _mapa(onde: str, valor: Any) -> dict:
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise ErroContrato(f"{onde}: deve ser um mapa (chave: valor).")
    return valor


def _limite(onde: str, valor: Any) -> Any:
    if isinstance(valor, bool):
        raise ErroContrato(f"{onde}: limite deve ser número ou data.")
    if isinstance(valor, (int, float)):
        return valor
    try:
        return pd.Timestamp(valor)
    except (ValueError, TypeError) as erro:
        raise ErroContrato(f"{onde}: limite '{valor}' não é número nem data.") from erro


def _validar_coluna(onde: str, config: Any) -> dict[str, Any]:
    config = _mapa(onde, config)
    _sobrando(onde, config, CHAVES_COLUNA)
    saida: dict[str, Any] = {}

    tipo = config.get("tipo")
    if tipo is not None and tipo not in TIPOS:
        raise ErroContrato(f"{onde}: tipo '{tipo}' inválido. Use um de {list(TIPOS)}.")
    saida["tipo"] = tipo

    for chave in ("obrigatorio", "padronizacao"):
        valor = config.get(chave, False)
        if not isinstance(valor, bool):
            raise ErroContrato(f"{onde}: '{chave}' deve ser true ou false.")
        saida[chave] = valor

    for chave in ("min", "max"):
        saida[chave] = _limite(f"{onde}.{chave}", config[chave]) if chave in config else None
    if saida["min"] is not None and saida["max"] is not None:
        try:
            invertido = saida["min"] > saida["max"]
        except TypeError as erro:
            raise ErroContrato(f"{onde}: min e max de tipos diferentes.") from erro
        if invertido:
            raise ErroContrato(f"{onde}: min maior que max.")

    dominio = config.get("dominio")
    if dominio is not None and dominio != "uf" and not isinstance(dominio, list):
        raise ErroContrato(f"{onde}: 'dominio' deve ser uma lista de valores ou \"uf\".")
    saida["dominio"] = dominio

    unico = config.get("unico", False)
    if unico not in (True, False, "observacao"):
        raise ErroContrato(f"{onde}: 'unico' deve ser true, false ou observacao.")
    saida["unico"] = unico

    formatos = config.get("formatos_data")
    if formatos is not None:
        if isinstance(formatos, str):
            formatos = [formatos]
        if not isinstance(formatos, list) or not all(isinstance(f, str) for f in formatos):
            raise ErroContrato(f"{onde}: 'formatos_data' deve ser uma lista de textos.")
    saida["formatos_data"] = list(formatos) if formatos else list(FORMATOS_DATA_PADRAO)

    if "validar_documento" in config:
        documento = config["validar_documento"]
        if documento is not False and documento not in DOCUMENTOS:
            raise ErroContrato(f"{onde}: 'validar_documento' deve ser cpf, cnpj ou false.")
        saida["validar_documento"] = documento

    saida["severidade"] = _severidade_coluna(onde, config.get("severidade"))
    return saida


def _expressao(onde: str, texto: Any) -> tuple[str, str, str]:
    encontrado = _EXPRESSAO.match(str(texto or ""))
    if not encontrado:
        raise ErroContrato(
            f"{onde}: regra '{texto}' inválida. Use '<coluna> <op> <coluna>' "
            f"com op em {list(OPERADORES)}."
        )
    return encontrado.group(1), encontrado.group(2), encontrado.group(3)


def _qualificada(onde: str, texto: str, tabelas: dict[str, pd.DataFrame] | None) -> tuple[str, str]:
    if texto.count(".") != 1:
        raise ErroContrato(f"{onde}: '{texto}' deve estar no formato tabela.coluna.")
    tabela, coluna = texto.split(".")
    _existe(onde, tabela, coluna, tabelas)
    return tabela, coluna


def _existe(onde: str, tabela: str, coluna: str | None, tabelas) -> None:
    if tabelas is None:
        return
    if tabela not in tabelas:
        raise ErroContrato(f"{onde}: tabela '{tabela}' não foi carregada.")
    if coluna is not None and coluna not in tabelas[tabela].columns:
        raise ErroContrato(f"{onde}: coluna '{coluna}' não existe na tabela '{tabela}'.")


def _nivel(onde: str, severidade: Any) -> str:
    severidade = APELIDOS_SEVERIDADE.get(severidade, severidade)
    if severidade not in SEVERIDADES:
        raise ErroContrato(
            f"{onde}: severidade '{severidade}' inválida. Use {list(SEVERIDADES)} (ou 'erro').")
    return severidade


def _severidade(onde: str, regra: dict) -> str:
    return _nivel(onde, regra.get("severidade", "violacao"))


def _limite_quantidade(onde: str, chave: str, valor: Any) -> dict[str, Any] | None:
    """warn_if / error_if: {linhas: n} e/ou {fracao: f}; passar do limite muda o nível."""
    if valor is None:
        return None
    if not isinstance(valor, dict) or not valor or set(valor) - {"linhas", "fracao"}:
        raise ErroContrato(f"{onde}: {chave} deve ser {{linhas: <n>}} e/ou {{fracao: <0 a 1>}}.")
    saida: dict[str, Any] = {}
    if "linhas" in valor:
        linhas = valor["linhas"]
        if isinstance(linhas, bool) or not isinstance(linhas, int) or linhas < 0:
            raise ErroContrato(f"{onde}: {chave}.linhas deve ser um inteiro maior ou igual a 0.")
        saida["linhas"] = linhas
    if "fracao" in valor:
        fracao = valor["fracao"]
        if isinstance(fracao, bool) or not isinstance(fracao, (int, float)) or not 0 <= fracao <= 1:
            raise ErroContrato(f"{onde}: {chave}.fracao deve estar entre 0 e 1.")
        saida["fracao"] = fracao
    return saida


def _limites(onde: str, config: dict) -> tuple[dict | None, dict | None]:
    return (_limite_quantidade(onde, "warn_if", config.get("warn_if")),
            _limite_quantidade(onde, "error_if", config.get("error_if")))


def _severidade_coluna(onde: str, config: Any) -> dict[str, dict[str, Any]]:
    """Nível (e limites) de cada verificação da coluna; padrão: violacao, sem limites."""
    config = _mapa(f"{onde}.severidade", config)
    desconhecidas = sorted(set(map(str, config)) - set(VERIFICACOES_COLUNA))
    if desconhecidas:
        raise ErroContrato(
            f"{onde}.severidade: verificação(ões) desconhecida(s) {desconhecidas}. "
            f"Permitidas: {list(VERIFICACOES_COLUNA)}.")
    saida = {}
    for verificacao in VERIFICACOES_COLUNA:
        valor = config.get(verificacao, "violacao")
        onde_v = f"{onde}.severidade.{verificacao}"
        if isinstance(valor, dict):
            _sobrando(onde_v, valor, {"nivel", "warn_if", "error_if"})
            nivel = _nivel(onde_v, valor.get("nivel", "violacao"))
            warn_if, error_if = _limites(onde_v, valor)
        else:
            nivel, warn_if, error_if = _nivel(onde_v, valor), None, None
        saida[verificacao] = {"nivel": nivel, "warn_if": warn_if, "error_if": error_if}
    return saida


def _nome(onde: str, regra: dict) -> str:
    nome = regra.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        raise ErroContrato(f"{onde}: toda regra precisa de 'nome'.")
    return nome.strip()


def _validar_chaves(valor: Any, tabelas) -> dict[str, list[str]] | None:
    """None = seção ausente (comportamento legado: o motor descobre); {} = nenhuma chave."""
    if valor is None:
        return None
    if not isinstance(valor, dict):
        raise ErroContrato("chaves: deve ser um mapa (tabela: coluna).")
    chaves: dict[str, list[str]] = {}
    for tabela, definicao in valor.items():
        onde = f"chaves.{tabela}"
        if isinstance(definicao, dict):
            _sobrando(onde, definicao, {"colunas", "sugestao"})
            definicao = definicao.get("colunas")
        colunas = [definicao] if isinstance(definicao, str) else definicao
        if not isinstance(colunas, list) or not colunas or not all(isinstance(c, str) for c in colunas):
            raise ErroContrato(f"{onde}: informe uma coluna ou uma lista de colunas.")
        for coluna in colunas:
            _existe(onde, str(tabela), coluna, tabelas)
        chaves[str(tabela)] = list(colunas)
    return chaves


def _tabela_coluna(onde: str, campo: str, texto: Any) -> tuple[str, str]:
    if not isinstance(texto, str) or "." not in texto.strip(".") or texto.count(".") < 1:
        raise ErroContrato(f"{onde}: '{campo}' deve ser no formato tabela.coluna.")
    tabela, coluna = texto.rsplit(".", 1)
    return tabela, coluna


def _validar_relacionamentos(valor: Any, tabelas) -> list[dict[str, str]] | None:
    if valor is None:
        return None
    if not isinstance(valor, list):
        raise ErroContrato("relacionamentos: deve ser uma lista.")
    ligacoes = []
    for indice, item in enumerate(valor):
        onde = f"relacionamentos[{indice}]"
        item = _mapa(onde, item)
        _sobrando(onde, item, {"origem", "destino", "sugestao"})
        for campo in ("origem", "destino"):
            if campo not in item:
                raise ErroContrato(f"{onde}: falta '{campo}' (formato tabela.coluna).")
        tabela_o, coluna_o = _tabela_coluna(onde, "origem", item["origem"])
        tabela_d, coluna_d = _tabela_coluna(onde, "destino", item["destino"])
        _existe(onde, tabela_o, coluna_o, tabelas)
        _existe(onde, tabela_d, coluna_d, tabelas)
        ligacoes.append({"tabela_origem": tabela_o, "coluna_origem": coluna_o,
                         "tabela_destino": tabela_d, "coluna_destino": coluna_d})
    return ligacoes


def validar_contrato(
    contrato: dict[str, Any] | None,
    tabelas: dict[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Valida o contrato e devolve a versão normalizada usada pelo motor."""
    contrato = _mapa("contrato", contrato)
    _sobrando("contrato", contrato, CHAVES_RAIZ)

    chave_primaria = _mapa("chave_primaria", contrato.get("chave_primaria"))
    permitidas_pk = {f.name for f in fields(PrimaryKeyCriteria)}
    _sobrando("chave_primaria", chave_primaria, permitidas_pk)

    normalizado: dict[str, Any] = {
        "chave_primaria": dict(chave_primaria) or None,
        "chaves": _validar_chaves(contrato.get("chaves"), tabelas),
        "relacionamentos": _validar_relacionamentos(contrato.get("relacionamentos"), tabelas),
        "tabelas": {},
        "regras_entre_tabelas": [],
        "tratamento": config_tratamento(contrato),
    }

    for tabela, config_tabela in _mapa("tabelas", contrato.get("tabelas")).items():
        onde_tabela = f"tabelas.{tabela}"
        _existe(onde_tabela, tabela, None, tabelas)
        config_tabela = _mapa(onde_tabela, config_tabela)
        _sobrando(onde_tabela, config_tabela, CHAVES_TABELA)

        colunas = {}
        for coluna, config_coluna in _mapa(f"{onde_tabela}.colunas", config_tabela.get("colunas")).items():
            onde = f"{onde_tabela}.colunas.{coluna}"
            _existe(onde, tabela, coluna, tabelas)
            colunas[coluna] = _validar_coluna(onde, config_coluna)

        regras = []
        lista = config_tabela.get("regras") or []
        if not isinstance(lista, list):
            raise ErroContrato(f"{onde_tabela}.regras: deve ser uma lista.")
        for indice, regra in enumerate(lista):
            regra = _mapa(f"{onde_tabela}.regras[{indice}]", regra)
            nome = _nome(f"{onde_tabela}.regras[{indice}]", regra)
            onde = f"{onde_tabela}.regras '{nome}'"
            _sobrando(onde, regra, CHAVES_REGRA)
            esquerda, operador, direita = _expressao(onde, regra.get("regra"))
            for coluna in (esquerda, direita):
                _existe(onde, tabela, coluna, tabelas)
            coluna_alvo = regra.get("coluna")
            if coluna_alvo is not None and coluna_alvo not in (esquerda, direita):
                raise ErroContrato(
                    f"{onde}: 'coluna' ({coluna_alvo}) deve ser {esquerda} ou {direita}."
                )
            regras.append({
                "nome": nome,
                "expressao": f"{esquerda} {operador} {direita}",
                "esquerda": esquerda,
                "operador": operador,
                "direita": direita,
                "coluna": coluna_alvo,
                "severidade": _severidade(onde, regra),
                "warn_if": _limites(onde, regra)[0],
                "error_if": _limites(onde, regra)[1],
            })

        normalizado["tabelas"][tabela] = {"colunas": colunas, "regras": regras}

    lista = contrato.get("regras_entre_tabelas") or []
    if not isinstance(lista, list):
        raise ErroContrato("regras_entre_tabelas: deve ser uma lista.")
    for indice, regra in enumerate(lista):
        regra = _mapa(f"regras_entre_tabelas[{indice}]", regra)
        nome = _nome(f"regras_entre_tabelas[{indice}]", regra)
        onde = f"regras_entre_tabelas '{nome}'"
        _sobrando(onde, regra, CHAVES_REGRA_ENTRE)
        esquerda, operador, direita = _expressao(onde, regra.get("regra"))
        esquerda = _qualificada(onde, esquerda, tabelas)
        direita = _qualificada(onde, direita, tabelas)
        if esquerda[0] == direita[0]:
            raise ErroContrato(f"{onde}: as duas colunas são da mesma tabela; use 'regras' da tabela.")

        ligacao = None
        if regra.get("ligacao") is not None:
            encontrado = _LIGACAO.match(str(regra["ligacao"]))
            if not encontrado:
                raise ErroContrato(f"{onde}: ligacao deve ser 'tabela.coluna -> tabela.coluna'.")
            origem = _qualificada(onde, encontrado.group(1), tabelas)
            destino = _qualificada(onde, encontrado.group(2), tabelas)
            if {origem[0], destino[0]} != {esquerda[0], direita[0]}:
                raise ErroContrato(f"{onde}: a ligacao deve unir as mesmas tabelas da regra.")
            ligacao = (origem, destino)

        normalizado["regras_entre_tabelas"].append({
            "nome": nome,
            "expressao": f"{'.'.join(esquerda)} {operador} {'.'.join(direita)}",
            "esquerda": esquerda,
            "operador": operador,
            "direita": direita,
            "ligacao": ligacao,
            "severidade": _severidade(onde, regra),
            "warn_if": _limites(onde, regra)[0],
            "error_if": _limites(onde, regra)[1],
        })

    return normalizado


def config_tratamento(contrato: dict[str, Any] | None) -> dict[str, bool]:
    """Configuração de tratamento (seção opcional), com os padrões preenchidos."""
    secao = _mapa("tratamento", (contrato or {}).get("tratamento"))
    _sobrando("tratamento", secao, set(TRATAMENTO_PADRAO) | {"cascata"})
    config: dict[str, Any] = dict(TRATAMENTO_PADRAO)
    for chave, valor in secao.items():
        if chave == "cascata":   # só entra na configuração quando o contrato diz: o resto fica como era
            if valor not in CASCATAS:
                raise ErroContrato(f"tratamento.cascata: '{valor}' inválido. Use {list(CASCATAS)}.")
            config[chave] = valor
            continue
        if not isinstance(valor, bool):
            raise ErroContrato(f"tratamento.{chave}: deve ser true ou false.")
        config[chave] = valor
    return config


def criterio_pk(contrato: dict[str, Any] | None) -> PrimaryKeyCriteria | None:
    """Critério de PK definido no contrato (bruto ou normalizado), ou None."""
    limites = (contrato or {}).get("chave_primaria")
    if not limites:
        return None
    permitidas = {f.name for f in fields(PrimaryKeyCriteria)}
    _sobrando("chave_primaria", limites, permitidas)
    try:
        return PrimaryKeyCriteria(**{**DEFAULT_PK_CRITERIA.como_dict(), **limites})
    except (TypeError, ValueError) as erro:
        raise ErroContrato(f"chave_primaria: {erro}") from erro
