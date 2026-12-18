"""Histórico: execuções novas e antigas; "Abrir" leva a Ocorrências e Entrega em modo leitura."""
import streamlit as st

from services import consultas, execucoes
from ui import componentes as c
from ui import navegacao

TODOS = "Todos"
POR_PAGINA = 20
COLUNAS = [1.4, 1.1, 1.1, 1, 1, 0.8, 1.2]


def _abrir(id_: str) -> None:
    st.session_state["execucao_id"] = id_
    navegacao.ir_para("ocorrencias")


def _filtrar(linhas: list[dict], conjunto: str) -> list[dict]:
    return linhas if conjunto == TODOS else [l for l in linhas if l["conjunto"] == conjunto]


def cabecalho_lista() -> None:
    for coluna, nome in zip(st.columns(COLUNAS), ("Data", "Conjunto", "Regras", "Ocorrências",
                                                  "Observações", "Prontos", "Ações")):
        coluna.html(f'<p class="dqa-cabecalho-lista">{nome}</p>')


def linha(l: dict) -> None:
    data, conjunto, regras_, ocorr, obs, prontos, acoes = st.columns(COLUNAS, vertical_alignment="center")
    data.markdown(consultas._data_tela(l["data"]) or "—")
    conjunto.markdown(c.esc(l["conjunto"] or "—"))
    regras_.markdown(c.esc(l["regras"] or "sem regras"))
    ocorr.markdown(c.num(l["ocorrencias"]))
    obs.markdown(c.num(l["observacoes"]))
    prontos.markdown(c.pct(l["pct_prontos"]))
    with acoes, st.container(horizontal=True):  # "Abrir" e "ZIP" lado a lado, juntos
        # switch_page não funciona dentro de callback: o clique é tratado no corpo da tela
        if st.button("Abrir", key=f"historico_abrir_{l['id']}", type="tertiary", width="content"):
            _abrir(l["id"])
        st.download_button("ZIP", data=lambda id_=l["id"]: consultas.zip_relatorio(id_),
                           file_name=f"relatorio_{l['id']}.zip", mime="application/zip",
                           key=f"historico_zip_{l['id']}", type="tertiary", width="content")


def lista(linhas: list[dict], chave_pagina: str, chave_container: str) -> None:
    paginas = max(1, -(-len(linhas) // POR_PAGINA))
    pagina = min(st.session_state.get(chave_pagina, 1), paginas)
    with st.container(key=chave_container):
        cabecalho_lista()
        for item in linhas[(pagina - 1) * POR_PAGINA: pagina * POR_PAGINA]:
            linha(item)
    if paginas > 1:
        st.number_input(f"Página (de {paginas})", min_value=1, max_value=paginas, key=chave_pagina)


c.cabecalho_tela("Execuções anteriores", "Histórico")
todas = execucoes.listar()
novas = [l for l in todas if not l["legado"]]
antigas = [l for l in todas if l["legado"]]
if not todas:
    st.info("Nenhuma execução ainda: as análises aparecem aqui depois da primeira.")
else:
    conjuntos = sorted({l["conjunto"] for l in novas if l["conjunto"]})
    filtro, _ = st.columns([1, 3])
    with filtro:
        conjunto = st.selectbox("Conjunto", [TODOS] + conjuntos, key="historico_conjunto")
    if novas:
        lista(_filtrar(novas, conjunto), "historico_pagina", "dqa_historico")
    else:
        st.caption("Nenhuma execução desta versão ainda.")
    # as antigas não têm conjunto: só aparecem sem filtro, num grupo recolhido abaixo das novas
    if antigas and conjunto == TODOS:
        with st.expander(f"Execuções da versão anterior ({len(antigas)})", expanded=False):
            st.caption("Sem regras nem tratamento; observações não calculadas (—). "
                       "Abrir mostra o relatório em modo leitura.")
            lista(antigas, "historico_pagina_antigas", "dqa_historico_antigas")

c.html('<div class="dqa-convite dqa-em-breve"><p class="dqa-convite-titulo">Comparar com a execução '
       'anterior</p><p>Volume, nulos, distribuição e novos valores de domínio (drift) · chega na Etapa 6'
       '</p><span class="dqa-selo">Em breve</span></div>')
c.rodape()
