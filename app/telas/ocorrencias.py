"""Ocorrências (passo 3 de 4): erros, alertas e observações da execução, com destino.

Mostra a execução da sessão (vinda da Regras ou do Histórico) ou, sem ela, a mais recente.
Execuções antigas abrem em modo leitura, pelas consultas do histórico.
"""
import pandas as pd
import streamlit as st

from services import consultas, execucoes
from ui import componentes as c
from ui import textos
from ui import formato
from ui import navegacao
from ui import vocabulario as v

TODAS = "Todas"
DIMENSOES = ("completude", "consistencia", "unicidade", "validade")


def identificacao(cab: dict) -> None:
    if cab["legado"]:
        partes = ["Execução antiga · modo leitura", cab["data"] or ""]
    else:
        partes = [f"Execução de {cab['data']}" if cab["data"] else "Execução",
                  f"conjunto {cab['conjunto']}", cab["regras"]]
    st.caption(" · ".join(p for p in partes if p))


def _zerar_pagina(chave: str) -> None:
    st.session_state[chave] = 1


def _mudar_pagina(chave: str, passo: int) -> None:
    st.session_state[chave] = max(1, st.session_state.get(chave, 1) + passo)


def filtros(id_: str, classificacao: str) -> tuple[str | None, str | None, str | None, str]:
    chave_pagina = f"oc_{classificacao}_pagina"
    opcoes = consultas.opcoes_filtro(id_, classificacao)
    col_tabela, col_regra, col_busca = st.columns([1, 1, 1])
    with col_tabela:
        tabela = st.selectbox("Tabela", [TODAS] + opcoes["tabelas"], key=f"oc_{classificacao}_tabela",
                              on_change=_zerar_pagina, args=(chave_pagina,))
    with col_regra:
        regra = st.selectbox("Regra", [TODAS] + opcoes["regras"], key=f"oc_{classificacao}_regra",
                             on_change=_zerar_pagina, args=(chave_pagina,),
                             format_func=lambda r: r if r == TODAS else f"{v.regra(r)} ({r})",
                             disabled=not opcoes["regras"])
    with col_busca:
        busca = st.text_input("Coluna ou linha", key=f"oc_{classificacao}_busca",
                              on_change=_zerar_pagina, args=(chave_pagina,))
    return (None if tabela == TODAS else tabela, None if regra == TODAS else regra,
            busca or None, chave_pagina)


def paginacao(r: dict, chave: str) -> None:
    anterior, meio, proxima = st.columns([1, 3, 1], vertical_alignment="center")
    with anterior:
        st.button("← Anterior", key=f"{chave}_anterior", disabled=r["pagina"] <= 1,
                  on_click=_mudar_pagina, args=(chave, -1))
    with meio, st.container(horizontal_alignment="center", key=f"{chave}_texto"):  # texto centrado na tela
        total = (f"Página {r['pagina']} de {r['paginas']} · {textos.total_ocorrencias(r['total'])}"
                 if r["paginas"] else f"Página {r['pagina']}")
        st.caption(f"{total} · 50 por página")
    with proxima, st.container(horizontal_alignment="right"):  # alinhada à margem direita da tabela
        st.button("Próxima →", key=f"{chave}_proxima", disabled=not r["tem_proxima"],
                  on_click=_mudar_pagina, args=(chave, 1))


def _regra_html(nome) -> str:
    """Regra em linguagem de leigo; o nome técnico fica na dica (title)."""
    return (f'<span class="dqa-dica" title="regra: {c.esc(nome)}">{c.esc(v.regra(nome))}</span>'
            if nome else "—")


def _valor_html(valor, regra=None) -> str:
    texto = v.valor(valor, regra)
    if valor is None or not str(valor).strip():
        return f'<span class="dqa-valor dqa-vazio">{texto}</span>'
    return f'<span class="dqa-valor">{c.esc(texto)}</span>'


def lista(id_: str, classificacao: str) -> None:
    tabela, regra, busca, chave = filtros(id_, classificacao)
    r = consultas.ocorrencias(id_, classificacao, tabela=tabela, regra=regra, busca=busca,
                              pagina=st.session_state.get(chave, 1))
    st.session_state[chave] = r["pagina"]
    if not r["itens"]:
        st.caption("Nenhuma ocorrência com estes filtros.")
        return
    alerta = classificacao == "alerta"
    colunas = [("Tabela", False), ("Linha", True), ("Coluna", False), ("Valor", False),
               ("Regra", False)] + ([("Sugestão", False)] if alerta else []) + [("Destino", False)]
    linhas = []
    for i in r["itens"]:
        celulas = [c.esc(i["tabela"]), c.num(i["linha"]), c.esc(i["coluna"]), _valor_html(i["valor"], i["regra"]),
                   _regra_html(i["regra"])]
        if alerta:
            celulas.append(_valor_html(i["sugestao"]) if i["sugestao"] is not None else "—")
        celulas.append(c.esc(v.DESTINO.get(i["destino"], i["destino"])) if i["destino"] else "—")
        linhas.append(celulas)
    # tabela HTML: a altura acompanha as linhas da página (sem rolagem interna)
    c.html(c.tabela_pronta(colunas, linhas, classe="dqa-ocorrencias"))
    st.caption("Passe o mouse sobre a regra para ver o nome técnico.")
    paginacao(r, chave)


def observacoes(id_: str) -> None:
    st.caption(textos.OBSERVACAO)
    grupos = consultas.observacoes_por_regra(id_)
    if grupos:
        c.html(c.tabela_pronta(
            [("Regra", False), ("Onde", False), ("Linhas", True), ("Motivo de ser observação", False)],
            [[_regra_html(g["regra"]), c.esc(g["onde"]), c.num(g["linhas"]), c.esc(g["motivo"])]
             for g in grupos], classe="dqa-ocorrencias"))
    else:
        st.caption("Nenhuma observação com linha nesta execução.")
    diagnosticos = consultas.diagnosticos_sem_linha(id_)
    if diagnosticos:
        c.html('<p class="dqa-subsecao">Diagnósticos de coluna (sem linha)</p>')
        st.caption("Avisos sobre a coluna inteira, sem uma linha a apontar: entram na contagem de observações.")
        c.html('<ul class="dqa-lista">' + "".join(
            f"<li><b>{c.esc(d['tabela'])}.{c.esc(d['coluna'])}</b> · {_regra_html(d['regra'])}: "
            f"{c.esc(d['mensagem'])}</li>" for d in diagnosticos) + "</ul>")


def consultas_detalhadas(id_: str) -> None:
    if not st.toggle("Mostrar consultas detalhadas (evidências por dimensão e diagnósticos automáticos)",
                     key="oc_detalhes"):
        return
    try:
        tabelas = consultas.tabelas(id_)
    except (FileNotFoundError, ValueError) as erro:
        st.warning(f"Consultas detalhadas indisponíveis: {erro}")
        return
    col_tabela, col_dimensao = st.columns(2)
    with col_tabela:
        tabela = st.selectbox("Tabela", tabelas, key="oc_det_tabela")
    with col_dimensao:
        dimensao = st.selectbox("Dimensão", DIMENSOES, key="oc_det_dimensao", format_func=v.dimensao)
    if tabela:
        evid = consultas.evidencias(id_, tabela, dimensao)
        c.html('<p class="dqa-subsecao">Evidências</p>')
        if evid["items"]:
            st.dataframe(formato.como_texto(pd.json_normalize(evid["items"])), hide_index=True, width="stretch")
        else:
            st.caption("Nenhuma evidência nesta dimensão.")
    diag = consultas.diagnosticos_automaticos(id_)
    c.html('<p class="dqa-subsecao">Diagnósticos automáticos</p>')
    if diag["items"]:
        st.dataframe(formato.como_texto(pd.json_normalize(diag["items"])), hide_index=True, width="stretch")
    else:
        st.caption("Nenhum diagnóstico automático.")


id_execucao, nao_encontrada = consultas.resolver_execucao(st.session_state.get("execucao_id"))
cabecalho, acoes = st.columns([3, 2], vertical_alignment="bottom")
with cabecalho:
    c.cabecalho_tela("Passo 3 de 4", "Ocorrências")

if nao_encontrada and id_execucao:
    st.warning("Execução não encontrada; mostrando a mais recente.")

if id_execucao is None:
    st.info("Nenhuma execução ainda: envie os arquivos na Análise para ver as ocorrências.")
    if st.button("Ir para a Análise →", key="oc_ir_analise"):
        navegacao.ir_para("analise")
else:
    st.session_state["execucao_id"] = id_execucao
    with acoes:
        baixar, entregar = st.columns(2)
        with baixar:
            st.download_button("Baixar relatório (ZIP)", data=lambda: consultas.zip_relatorio(id_execucao),
                               file_name=f"relatorio_{id_execucao}.zip", mime="application/zip",
                               key="oc_zip", width="stretch")
        with entregar:
            if st.button("Ver entrega →", type="primary", key="oc_ver_entrega", width="stretch"):
                navegacao.ir_para("entrega")
    identificacao(consultas.cabecalho_execucao(id_execucao))
    st.caption(textos.OCORRENCIA)

    n = consultas.contagens(id_execucao)
    rotulos = {s: f"{v.SEVERIDADE_PLURAL[s]} · {v.SEVERIDADE_EFEITO[s]} ({c.num(n[s])})"
               for s in consultas.SEVERIDADES}
    # abas com estado: só a aba aberta é consultada e desenhada
    abas = st.tabs(list(rotulos.values()), key="oc_aba", on_change="rerun")
    for classificacao, aba in zip(rotulos, abas):
        if not aba.open:
            continue
        with aba:
            if classificacao == "observacao":
                observacoes(id_execucao)
            else:
                lista(id_execucao, classificacao)
    c.divisoria(compacta=True)
    consultas_detalhadas(id_execucao)
c.rodape()
