"""Aviso de cascata (Etapa 5, passo 2b): quem arrasta quem para a quarentena.

Análise só de leitura sobre o plano já decidido por `politica.planejar_tratamento`:
não muda quarentena, clean, auditoria nem política. Responde, por linha de pai em
quarentena por erro próprio (a "origem"), quantas filhas ela arrasta, por qual
árvore de tabelas atingidas e por causa de qual coluna.

Definições
    origem     linha em quarentena com ao menos um motivo que não é cascata
    arrastada  linha com algum motivo de cascata (mesma contagem de PlanoTabela.cascata)

`origens` (as 10 maiores) vem ordenada por `exclusivos` (filhas que só essa origem prende),
depois `filhos`, tabela e linha.

Atribuição: a busca desce de cada origem pelas arestas de FK e não atravessa outra
origem, então um neto vai para a origem mais próxima. Uma linha pode ser arrastada
por mais de uma origem: ela conta uma vez em `linhas_unicas_em_cascata` e uma vez
por origem em `filhos` (a soma de `filhos` pode passar do total único).

Classe da causa, decidida pela aresta (a FK usada para chegar ao filho):
    chave_referenciada   a coluna com erro é a que a FK da aresta referencia no pai
    fk_do_proprio_pai    a coluna com erro é FK do pai para outra tabela
    coluna_comum         qualquer outra
Várias colunas com erro: vale a mais forte, nessa ordem. Linha única alcançada por
origens de classes diferentes: "mista".
"""
from __future__ import annotations

from collections import deque
from typing import Any

from src.treatment.politica import ACAO_CASCATA, _chave, posicao_para_linha

CHAVE_REFERENCIADA = "chave_referenciada"
FK_DO_PROPRIO_PAI = "fk_do_proprio_pai"
COLUNA_COMUM = "coluna_comum"
MISTA = "mista"
CLASSES = (CHAVE_REFERENCIADA, FK_DO_PROPRIO_PAI, COLUNA_COMUM)
FORCA = {c: i for i, c in enumerate(CLASSES)}
MAX_ORIGENS = 10

No = tuple[str, int]  # (tabela, posição)


def _erros_proprios(plano_tabela, posicao: int) -> list[tuple[str, str]]:
    """(coluna, regra) dos motivos que não são cascata, na ordem da tabela."""
    erros = {(m.coluna, m.regra) for m in plano_tabela.quarentena.get(posicao, [])
             if m.acao != ACAO_CASCATA}
    def ordem(erro):
        col = erro[0].split("+")[0]
        indice = plano_tabela.colunas.index(col) if col in plano_tabela.colunas else len(plano_tabela.colunas)
        return (indice, erro[0], erro[1])
    return sorted(erros, key=ordem)


def _rotulo(plano_tabela, erros, colunas_referenciadas: set[str], colunas_fk: set[str]):
    """(classe, coluna, regra) da causa mais forte entre os erros próprios."""
    melhor = None
    for coluna, regra in erros:  # já na ordem da tabela: o primeiro de cada força ganha
        partes = set(coluna.split("+"))
        if partes & colunas_referenciadas:
            classe = CHAVE_REFERENCIADA
        elif partes & colunas_fk:
            classe = FK_DO_PROPRIO_PAI
        else:
            classe = COLUNA_COMUM
        if melhor is None or FORCA[classe] < FORCA[melhor[0]]:
            melhor = (classe, coluna, regra)
    return melhor


def _arestas(tabelas, planos, fks):
    """Arestas pai -> filha com a mesma regra de politica._cascata, no estado final."""
    validas = [fk for fk in fks if fk[0] in planos and fk[2] in planos
               and all(c in tabelas[fk[0]].columns for c in fk[1])
               and all(c in tabelas[fk[2]].columns for c in fk[3])]
    filhas: dict[No, list[tuple[No, int]]] = {}
    for indice, (filha, cols_filha, pai, cols_pai) in enumerate(validas):
        plano_filha, plano_pai = planos[filha], planos[pai]
        candidatas = [p for p, ms in plano_filha.quarentena.items()
                      if any(m.acao == ACAO_CASCATA for m in ms)]
        if not candidatas or not plano_pai.quarentena:
            continue
        df_pai = tabelas[pai]
        no_clean: set[tuple] = set()
        em_quarentena: dict[tuple, list[int]] = {}
        for posicao in range(plano_pai.total):
            chave = _chave(df_pai, cols_pai, posicao)
            if chave is None:
                continue
            if posicao in plano_pai.quarentena:
                em_quarentena.setdefault(chave, []).append(posicao)
            else:
                no_clean.add(chave)
        df_filha = tabelas[filha]
        for posicao in sorted(candidatas):
            chave = _chave(df_filha, cols_filha, posicao)
            if chave is None or chave in no_clean or chave not in em_quarentena:
                continue
            for posicao_pai in em_quarentena[chave]:
                filhas.setdefault((pai, posicao_pai), []).append(((filha, posicao), indice))
    return validas, filhas


def analisar_cascata(tabelas, plano, fks) -> dict[str, Any]:
    planos = plano.tabelas
    validas, filhas = _arestas(tabelas, planos, fks)

    colunas_fk: dict[str, set[str]] = {}
    for filha, cols_filha, _pai, _cols_pai in validas:
        colunas_fk.setdefault(filha, set()).update(cols_filha)

    arrastadas = {(nome, p) for nome, t in planos.items() for p, ms in t.quarentena.items()
                  if any(m.acao == ACAO_CASCATA for m in ms)}
    erros_de = {(nome, p): _erros_proprios(t, p) for nome, t in planos.items()
                for p in t.quarentena}
    origens_no = sorted(no for no, erros in erros_de.items() if erros)

    # Busca por origem: no -> (força, classe, coluna, regra) mais forte que o alcança.
    alcancados: dict[No, dict[No, tuple]] = {}
    profundidade: dict[No, dict[No, int]] = {}
    ligacoes: dict[No, set[tuple[No, str]]] = {}  # origem -> {(linha filha, tabela pai pela FK)}
    for origem in origens_no:
        if origem not in filhas:
            continue
        nome = origem[0]
        rotulos_aresta: dict[int, tuple] = {}
        for _, indice in filhas[origem]:
            if indice not in rotulos_aresta:
                classe, coluna, regra = _rotulo(
                    planos[nome], erros_de[origem], set(validas[indice][3]),
                    colunas_fk.get(nome, set()))
                idx = planos[nome].colunas.index(coluna.split("+")[0]) \
                    if coluna.split("+")[0] in planos[nome].colunas else len(planos[nome].colunas)
                rotulos_aresta[indice] = (FORCA[classe], idx, classe, coluna, regra)
        rotulo: dict[No, tuple] = {}
        nivel: dict[No, int] = {}
        fila = deque()
        pares: set[tuple[No, str]] = set()
        for filho, indice in filhas[origem]:
            pares.add((filho, nome))
            r = rotulos_aresta[indice]
            if filho not in rotulo:
                nivel[filho] = 1
            if filho not in rotulo or r < rotulo[filho]:
                rotulo[filho] = r
                fila.append(filho)
        while fila:
            atual = fila.popleft()
            if erros_de.get(atual):
                continue  # outra origem: não atravessa
            for filho, _ in filhas.get(atual, []):
                if filho == origem:
                    continue
                pares.add((filho, atual[0]))
                if filho not in rotulo:
                    nivel[filho] = nivel[atual] + 1
                if filho not in rotulo or rotulo[atual] < rotulo[filho]:
                    rotulo[filho] = rotulo[atual]
                    fila.append(filho)
        alcancados[origem] = rotulo
        profundidade[origem] = nivel
        ligacoes[origem] = pares

    n_origens_por_no: dict[No, int] = {}
    classes_por_no: dict[No, set[str]] = {}
    for rotulo in alcancados.values():
        for no, r in rotulo.items():
            n_origens_por_no[no] = n_origens_por_no.get(no, 0) + 1
            classes_por_no.setdefault(no, set()).add(r[2])

    unicas_alcancadas = {no for no in classes_por_no if no in arrastadas}
    contagem_classes = {c: 0 for c in (*CLASSES, MISTA)}
    for no in unicas_alcancadas:
        classes = classes_por_no[no]
        contagem_classes[next(iter(classes)) if len(classes) == 1 else MISTA] += 1
    unicas = len(arrastadas)

    origens = []
    causas: dict[tuple, dict[str, Any]] = {}
    for origem, rotulo in alcancados.items():
        if not rotulo:
            continue
        nome, posicao = origem
        melhor = min(rotulo.values())
        por_tabela: dict[str, int] = {}
        menor_nivel: dict[str, int] = {}
        for no in rotulo:
            por_tabela[no[0]] = por_tabela.get(no[0], 0) + 1
            menor_nivel[no[0]] = min(menor_nivel.get(no[0], 99), profundidade[origem][no])
        exclusivos = sum(1 for no in rotulo if n_origens_por_no[no] == 1)
        contagem_arvore: dict[tuple[str, str], int] = {}
        for filho, tabela_pai in ligacoes[origem]:
            if filho in rotulo:
                contagem_arvore[(filho[0], tabela_pai)] = contagem_arvore.get((filho[0], tabela_pai), 0) + 1
        arvore = [{"tabela": t, "pai": pai, "nivel": menor_nivel[t], "linhas": n}
                  for (t, pai), n in sorted(contagem_arvore.items(),
                                            key=lambda kv: (menor_nivel[kv[0][0]], kv[0][0], kv[0][1]))]
        origens.append({
            "tabela": nome,
            "_linha_arquivo": posicao_para_linha(posicao),
            "erros": [{"coluna": c, "regra": r} for c, r in erros_de[origem]],
            "classe": melhor[2], "coluna_principal": melhor[3], "regra_principal": melhor[4],
            "filhos": len(rotulo), "exclusivos": exclusivos,
            "compartilhados": len(rotulo) - exclusivos,
            "por_tabela": dict(sorted(por_tabela.items())),
            "arvore": arvore,
        })
        vistos: set[tuple] = set()
        for no, r in rotulo.items():
            chave = (nome, r[3], r[4], r[2])
            causa = causas.setdefault(chave, {"origens": 0, "filhos": 0, "nos": set()})
            causa["filhos"] += 1
            causa["nos"].add(no)
            if chave not in vistos:
                vistos.add(chave)
                causa["origens"] += 1

    origens.sort(key=lambda o: (-o["exclusivos"], -o["filhos"], o["tabela"], o["_linha_arquivo"]))
    por_causa = [{"tabela": t, "coluna": c, "regra": r, "classe": k,
                  "origens": v["origens"], "filhos": v["filhos"], "linhas_unicas": len(v["nos"])}
                 for (t, c, r, k), v in causas.items()]
    por_causa.sort(key=lambda x: (-x["filhos"], x["tabela"], x["coluna"], x["regra"], x["classe"]))

    total_quarentena = sum(len(t.quarentena) for t in planos.values())
    return {
        "resumo": {
            "quarentena_total": total_quarentena,
            "quarentena_propria": total_quarentena - unicas,
            "linhas_unicas_em_cascata": unicas,
            "total_origens": len(origens),
            "sem_origem": len(arrastadas - unicas_alcancadas),
            "por_classe": {c: {"linhas": n, "fracao": round(n / unicas, 4) if unicas else 0.0}
                           for c, n in contagem_classes.items()},
        },
        "origens": origens[:MAX_ORIGENS],
        "por_causa": por_causa,
    }
