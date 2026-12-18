"""Política de tratamento (Etapa 3): relatório com contrato -> plano de tratamento.

Motor puro, sem leitura nem escrita de arquivos. Decide, por tabela, quais linhas
vão para a quarentena (com os motivos) e quais células do clean são corrigidas.

    violacao (qualquer uma)          -> quarentena, linha original, todos os motivos
    alerta com valor_sugerido        -> clean, valor trocado pelo valor_sugerido
    alerta sem correção conhecida    -> clean, valor original, marcado na auditoria (acao "alerta");
                                        vale para sem sugestão, sugestões conflitantes, valor
                                        diferente do relatório, formato que recusa a correção,
                                        padronização desligada e alerta de severidade do contrato
    observacao / nulo opcional       -> clean, sem mudança
    filha de linha em quarentena     -> quarentena, motivo pai_em_quarentena (cascata,
                                        repetida até estabilizar)

Duplicata de PK: o relatório marca só a 2ª ocorrência em diante, então a 1ª fica
no clean sem regra especial. Nenhum valor é inventado: a única troca permitida é
pelo valor_sugerido do próprio relatório (mapeamento explícito do contrato).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from src.contract.contrato import TRATAMENTO_PADRAO
from src.validation.data_quality_rules import DataQualityRules

REGRA_CASCATA = "pai_em_quarentena"
REGRA_PADRONIZACAO = "padronizacao"

ACAO_CORRIGIDO = "corrigido"
ACAO_QUARENTENA = "quarentena"
ACAO_CASCATA = "cascata"
ACAO_ALERTA = "alerta"

COLUNAS_AUDITORIA = (
    "tabela", "_linha_arquivo", "coluna", "valor_antes", "valor_depois", "regra", "acao",
)


class ErroTratamento(ValueError):
    """O tratamento não pode ser planejado com o relatório recebido."""


def posicao_para_linha(posicao: int) -> int:
    """Mesma convenção do relatório: cabeçalho na linha 1."""
    return posicao + 2


def texto(valor: Any) -> str:
    """Representação estável de um valor para auditoria e motivos."""
    valor = DataQualityRules._convert_value(valor)
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


def _mesmo_valor(atual: Any, esperado: Any) -> bool:
    atual = DataQualityRules._convert_value(atual)
    if atual is None or esperado is None:
        return atual is None and esperado is None
    return atual == esperado or texto(atual) == texto(esperado)


@dataclass(frozen=True)
class Motivo:
    coluna: str
    regra: str
    acao: str
    valor: Any = None
    referencia: str | None = None


@dataclass(frozen=True)
class Correcao:
    posicao: int
    coluna: str
    valor_antes: Any
    valor_depois: Any
    regra: str


@dataclass(frozen=True)
class Marca:
    """Alerta que não vira quarentena nem correção: a linha segue e a auditoria registra."""
    posicao: int
    coluna: str
    regra: str
    valor: Any = None
    referencia: str | None = None


@dataclass
class PlanoTabela:
    nome: str
    colunas: list[str]
    total: int
    quarentena: dict[int, list[Motivo]] = field(default_factory=dict)
    sugestoes: dict[int, dict[str, list[str]]] = field(default_factory=dict)
    correcoes: list[Correcao] = field(default_factory=list)
    alertas_nao_corrigidos: int = 0
    marcas: list[Marca] = field(default_factory=list)   # alertas que ficam sem correção

    def posicoes_quarentena(self) -> list[int]:
        return sorted(self.quarentena)

    def posicoes_clean(self) -> list[int]:
        return [p for p in range(self.total) if p not in self.quarentena]

    @property
    def cascata(self) -> int:
        """Linhas com pai_em_quarentena, mesmo que tenham outros motivos."""
        return sum(
            1 for motivos in self.quarentena.values()
            if any(m.acao == ACAO_CASCATA for m in motivos)
        )

    def _ordem(self, motivo: Motivo) -> tuple:
        colunas = motivo.coluna.split("+")
        indice = self.colunas.index(colunas[0]) if colunas[0] in self.colunas else len(self.colunas)
        return (motivo.acao == ACAO_CASCATA, indice, motivo.coluna, motivo.regra,
                motivo.referencia or "")

    def motivos(self, posicao: int) -> list[Motivo]:
        return sorted(self.quarentena.get(posicao, []), key=self._ordem)

    def motivos_texto(self, posicao: int) -> str:
        partes = []
        for m in self.motivos(posicao):
            parte = f"{m.regra} [{m.coluna}]"
            if m.referencia:
                parte += f" ({m.referencia})"
            partes.append(parte)
        return "; ".join(partes)

    def sugestoes_texto(self, posicao: int) -> str:
        por_coluna = self.sugestoes.get(posicao, {})
        ordem = sorted(por_coluna, key=lambda c: (
            self.colunas.index(c) if c in self.colunas else len(self.colunas), c))
        return "; ".join(f"{c}={s}" for c in ordem for s in sorted(set(por_coluna[c])))

    @property
    def alertas_marcados(self) -> int:
        """Células com alerta que ficam marcadas na auditoria, sem correção."""
        return len({(m.posicao, m.coluna) for m in self.marcas if m.regra != REGRA_CASCATA})

    @property
    def filhas_pai_fora(self) -> int:
        """Linhas que ficam nos prontos com a chave do pai em quarentena (cascata: chave)."""
        return len({m.posicao for m in self.marcas if m.regra == REGRA_CASCATA})

    def quarentena_por_motivo(self) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for motivos in self.quarentena.values():
            for regra in sorted({m.regra for m in motivos}):
                contagem[regra] = contagem.get(regra, 0) + 1
        return dict(sorted(contagem.items()))

    def correcoes_por_regra(self) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for c in self.correcoes:
            contagem[c.regra] = contagem.get(c.regra, 0) + 1
        return dict(sorted(contagem.items()))

    def _adicionar(self, posicao: int, motivo: Motivo) -> None:
        motivos = self.quarentena.setdefault(posicao, [])
        if motivo not in motivos:
            motivos.append(motivo)


@dataclass
class Plano:
    config: dict[str, bool]
    tabelas: dict[str, PlanoTabela]
    violacoes_sem_linha: list[dict[str, Any]] = field(default_factory=list)

    def auditoria(self) -> list[dict[str, Any]]:
        linhas = []
        for nome, t in self.tabelas.items():
            for c in t.correcoes:
                linhas.append({
                    "tabela": nome, "_linha_arquivo": posicao_para_linha(c.posicao),
                    "coluna": c.coluna, "valor_antes": texto(c.valor_antes),
                    "valor_depois": texto(c.valor_depois), "regra": c.regra,
                    "acao": ACAO_CORRIGIDO,
                })
            for m in t.marcas:
                linhas.append({
                    "tabela": nome, "_linha_arquivo": posicao_para_linha(m.posicao),
                    "coluna": m.coluna, "valor_antes": texto(m.valor),
                    "valor_depois": "", "regra": m.regra, "acao": ACAO_ALERTA,
                })
            for posicao, motivos in t.quarentena.items():
                for m in motivos:
                    linhas.append({
                        "tabela": nome, "_linha_arquivo": posicao_para_linha(posicao),
                        "coluna": m.coluna, "valor_antes": texto(m.valor),
                        "valor_depois": "", "regra": m.regra, "acao": m.acao,
                    })
        unicas = {tuple(l[c] for c in COLUNAS_AUDITORIA): l for l in linhas}
        return sorted(unicas.values(), key=lambda l: (
            l["tabela"], l["_linha_arquivo"], l["coluna"], l["regra"], l["acao"],
            l["valor_antes"], l["valor_depois"]))


def chaves_estrangeiras(resultado: dict[str, Any]) -> list[tuple[str, tuple, str, tuple]]:
    """FKs efetivas validadas pelo agente, em ordem fixa."""
    fks = (resultado.get("validacao_relacionamentos") or {}).get("chaves_estrangeiras") or []
    saida = set()
    for fk in fks:
        origem = tuple(fk.get("colunas_origem") or [fk.get("coluna_origem")])
        destino = tuple(fk.get("colunas_destino") or [fk.get("coluna_destino")])
        if None in origem or None in destino or len(origem) != len(destino):
            continue
        saida.add((fk["tabela_origem"], origem, fk["tabela_destino"], destino))
    return sorted(saida)


def _chave(df: pd.DataFrame, colunas: tuple, posicao: int) -> tuple | None:
    valores = []
    for coluna in colunas:
        valor = DataQualityRules._convert_value(df.iat[posicao, df.columns.get_loc(coluna)])
        if valor is None:
            return None
        valores.append(valor)
    return tuple(valores)


def _toca_a_chave(plano: PlanoTabela, posicao: int, colunas_chave: tuple) -> bool:
    """A linha tem motivo (próprio ou de cascata) numa coluna que a FK referencia."""
    return any(set(m.coluna.split("+")) & set(colunas_chave) for m in plano.quarentena.get(posicao, []))


def _cascata(tabelas: dict[str, pd.DataFrame], planos: dict[str, PlanoTabela],
             fks: list[tuple[str, tuple, str, tuple]], por_chave: bool = False) -> None:
    """Arrasta as filhas. `por_chave`: só quando a chave que a filha usa está quebrada no pai."""
    fks = [fk for fk in fks if fk[0] in planos and fk[2] in planos
           and all(c in tabelas[fk[0]].columns for c in fk[1])
           and all(c in tabelas[fk[2]].columns for c in fk[3])]
    mudou = True
    while mudou:
        mudou = False
        for filha, colunas_filha, pai, colunas_pai in fks:
            df_pai, plano_pai = tabelas[pai], planos[pai]
            no_clean: set[tuple] = set()
            em_quarentena: dict[tuple, int] = {}
            for posicao in range(plano_pai.total):
                chave = _chave(df_pai, colunas_pai, posicao)
                if chave is None:
                    continue
                if posicao in plano_pai.quarentena:
                    if not por_chave or _toca_a_chave(plano_pai, posicao, colunas_pai):
                        em_quarentena.setdefault(chave, posicao)
                else:
                    no_clean.add(chave)
            if not em_quarentena:
                continue
            df_filha, plano_filha = tabelas[filha], planos[filha]
            for posicao in range(plano_filha.total):
                if posicao in plano_filha.quarentena:
                    continue
                chave = _chave(df_filha, colunas_filha, posicao)
                if chave is None or chave in no_clean or chave not in em_quarentena:
                    continue
                posicao_pai = em_quarentena[chave]
                valor_pai = "+".join(texto(v) for v in _chave(df_pai, colunas_pai, posicao_pai))
                referencia = (f"{pai}.{'+'.join(colunas_pai)}={valor_pai}, "
                              f"linha {posicao_para_linha(posicao_pai)}")
                plano_filha._adicionar(posicao, Motivo(
                    coluna="+".join(colunas_filha), regra=REGRA_CASCATA, acao=ACAO_CASCATA,
                    valor="+".join(texto(v) for v in chave), referencia=referencia))
                mudou = True


def _marcar_filhas_com_pai_fora(tabelas, planos, fks) -> None:
    """cascata: chave. Filha que fica nos prontos com a chave só em linhas do pai em quarentena:
    a auditoria registra (pai_em_quarentena), e uma junção interna com o pai a perderia."""
    for filha, colunas_filha, pai, colunas_pai in fks:
        if filha not in planos or pai not in planos:
            continue
        if not (all(c in tabelas[filha].columns for c in colunas_filha)
                and all(c in tabelas[pai].columns for c in colunas_pai)):
            continue
        df_pai, plano_pai = tabelas[pai], planos[pai]
        no_clean, fora = set(), {}
        for posicao in range(plano_pai.total):
            chave = _chave(df_pai, colunas_pai, posicao)
            if chave is None:
                continue
            if posicao in plano_pai.quarentena:
                fora.setdefault(chave, posicao)
            else:
                no_clean.add(chave)
        df_filha, plano_filha = tabelas[filha], planos[filha]
        for posicao in range(plano_filha.total):
            if posicao in plano_filha.quarentena:
                continue
            chave = _chave(df_filha, colunas_filha, posicao)
            if chave is None or chave in no_clean or chave not in fora:
                continue
            valor_pai = "+".join(texto(v) for v in chave)
            marca = Marca(posicao, "+".join(colunas_filha), REGRA_CASCATA, valor_pai,
                          f"{pai}.{'+'.join(colunas_pai)}={valor_pai}, linha "
                          f"{posicao_para_linha(fora[chave])}")
            if marca not in plano_filha.marcas:
                plano_filha.marcas.append(marca)


def planejar_tratamento(
    tabelas: dict[str, pd.DataFrame],
    resultado: dict[str, Any],
    config: dict[str, bool] | None = None,
    correcao_aceita: Callable[[str, str, Any], bool] | None = None,
) -> Plano:
    """correcao_aceita(tabela, coluna, valor): o formato de saída aceita o valor sugerido?"""
    if not (resultado.get("contrato") or {}).get("aplicado"):
        raise ErroTratamento(
            "O relatório não foi gerado com contrato de dados: sem contrato não há tratamento."
        )
    config = {**TRATAMENTO_PADRAO, **(config or {})}

    planos = {
        nome: PlanoTabela(nome=nome, colunas=[str(c) for c in df.columns], total=len(df))
        for nome, df in tabelas.items()
    }
    plano = Plano(config=config, tabelas=planos)

    detalhes = (resultado.get("resultados_consolidados") or {}).get("detalhes") or []
    alertas: dict[tuple[str, int, str], list[dict[str, Any]]] = {}

    for d in detalhes:
        nome = d.get("tabela")
        if nome not in planos:
            continue
        classificacao = d.get("classificacao")
        linha = d.get("linha_arquivo")
        if classificacao == "violacao":
            if linha is None:
                plano.violacoes_sem_linha.append(d)
                continue
            posicao = int(linha) - 2
            for regra in d.get("regras_violadas") or [d.get("regra") or "nao_informada"]:
                planos[nome]._adicionar(posicao, Motivo(
                    coluna=str(d.get("coluna")), regra=str(regra), acao=ACAO_QUARENTENA,
                    valor=d.get("valor")))
        elif classificacao == "alerta" and linha is not None:
            alertas.setdefault((nome, int(linha) - 2, str(d.get("coluna"))), []).append(d)

    # Alertas: decide a correção de cada célula. Sem correção conhecida, o alerta não manda a
    # linha para a quarentena: ela segue no clean e a auditoria registra a marca.
    pendentes: list[tuple[str, Correcao]] = []
    sem_correcao: list[tuple[str, int, str, list[dict[str, Any]]]] = []
    for (nome, posicao, coluna), lista in sorted(alertas.items()):
        t = planos[nome]
        regras = sorted({str(d.get("regra")) for d in lista})
        sugeridos = sorted({texto(d["valor_sugerido"]) for d in lista
                            if d.get("valor_sugerido") is not None})
        valor_relatorio = lista[0].get("valor")
        for s in sugeridos:
            t.sugestoes.setdefault(posicao, {}).setdefault(coluna, []).append(s)

        if not config["aplicar_padronizacao"]:
            if REGRA_PADRONIZACAO in regras:
                t.alertas_nao_corrigidos += 1
            sem_correcao.append((nome, posicao, coluna, lista))
            continue
        if len(sugeridos) != 1 or any(d.get("valor_sugerido") is None for d in lista):
            sem_correcao.append((nome, posicao, coluna, lista))
            continue
        df = tabelas[nome]
        atual = df.iat[posicao, df.columns.get_loc(coluna)]
        if not _mesmo_valor(atual, valor_relatorio):
            sem_correcao.append((nome, posicao, coluna, lista))
            continue
        sugerido = next(d["valor_sugerido"] for d in lista if d.get("valor_sugerido") is not None)
        if correcao_aceita is not None and not correcao_aceita(nome, coluna, sugerido):
            sem_correcao.append((nome, posicao, coluna, lista))
            continue
        pendentes.append((nome, Correcao(posicao, coluna, atual, sugerido, regras[0])))

    if config["cascata_quarentena"]:
        por_chave = config.get("cascata") == "chave"
        fks = chaves_estrangeiras(resultado)
        _cascata(tabelas, planos, fks, por_chave)
        if por_chave:
            _marcar_filhas_com_pai_fora(tabelas, planos, fks)

    for nome, correcao in pendentes:
        t = planos[nome]
        if correcao.posicao in t.quarentena:
            # Linha em quarentena fica original: o alerta vira motivo, a sugestão fica em _sugestoes.
            lista = alertas[(nome, correcao.posicao, correcao.coluna)]
            t._adicionar(correcao.posicao, Motivo(
                correcao.coluna, correcao.regra, ACAO_QUARENTENA, lista[0].get("valor")))
        else:
            t.correcoes.append(correcao)

    for nome, posicao, coluna, lista in sem_correcao:
        t = planos[nome]
        valor = lista[0].get("valor")
        for regra in sorted({str(d.get("regra")) for d in lista}):
            if (regra == REGRA_PADRONIZACAO and posicao in t.quarentena
                    and config["aplicar_padronizacao"]):
                # padronização em linha que já tinha violação: também vira motivo (sem correção)
                t._adicionar(posicao, Motivo(coluna, regra, ACAO_QUARENTENA, valor))
            else:
                marca = Marca(posicao, coluna, regra, valor)
                if marca not in t.marcas:
                    t.marcas.append(marca)

    # Alerta em linha que já tinha violação: também vira motivo (sem correção).
    for (nome, posicao, coluna), lista in alertas.items():
        t = planos[nome]
        if posicao in t.quarentena and config["aplicar_padronizacao"]:
            for regra in sorted({str(d.get("regra")) for d in lista}):
                if regra == REGRA_PADRONIZACAO:
                    t._adicionar(posicao, Motivo(coluna, regra, ACAO_QUARENTENA, lista[0].get("valor")))

    for t in planos.values():
        t.correcoes.sort(key=lambda c: (c.posicao, c.coluna))
        t.marcas.sort(key=lambda m: (m.posicao, m.coluna, m.regra))
    return plano
