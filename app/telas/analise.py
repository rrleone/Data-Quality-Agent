"""Análise (passo 1 de 4): envio dos arquivos, tabelas carregadas e relacionamentos."""
import streamlit as st

from services import consultas, execucoes, modo
from ui import arquivos as arq
from ui import componentes as c
from ui import textos
from ui import deteccao
from ui import navegacao


def executar() -> None:
    arquivos = st.session_state.get("analise_arquivos") or []
    conjunto = (st.session_state.get("analise_conjunto") or "").strip()
    if not arquivos:
        st.error("Selecione pelo menos um arquivo do conjunto.")
        return
    if not conjunto:
        st.error("Informe o nome do conjunto.")
        return
    try:
        with st.spinner("Analisando os arquivos…"):
            id_ = execucoes.nova_analise([(a.name, a.getvalue()) for a in arquivos], conjunto)
    except execucoes.ErroEntrada as erro:
        st.error(str(erro))
        return
    except execucoes.ErroExecucao as erro:
        st.error(str(erro))
        return
    st.session_state["analise_id"] = id_
    st.session_state["execucao_id"] = id_
    st.session_state.pop("regras_carregadas_para", None)
    st.rerun()  # atualiza o botão "Próximo" do cabeçalho


def resultado(id_: str) -> None:
    meta = execucoes.carregar(id_)
    tabelas = consultas.tabelas_analise(id_)
    linhas = sum(t["linhas"] for t in tabelas)
    cab = consultas.cabecalho_execucao(id_)
    c.titulo_secao(textos.titulo_analise(len(tabelas), linhas),
                   f"conjunto {meta['conjunto']}", compacta=True)
    st.caption(f"Resultado da análise de {cab['data']}")
    c.html(c.tabela_html(
        [("Tabela", False), ("Formato", False), ("Linhas", True), ("Chave primária", False),
         ("Duplicatas de PK", True)],
        [[t["tabela"], t["formato"], t["linhas"], t["chave_primaria"] or "—", t["duplicatas_pk"]]
         for t in tabelas]))
    c.html(deteccao.tabela(consultas.deteccao_csv(id_)))  # só aparece quando há CSV

    ignoradas = consultas.abas_ignoradas(id_)
    if ignoradas:  # abas de Excel sem dados
        c.html('<p class="dqa-rotulo">Abas ignoradas (vazias): ' + ", ".join(
            f'{c.esc(a["arquivo"])} · {c.esc(a["aba"])}' for a in ignoradas) + "</p>")

    rel = consultas.relacionamentos(id_)
    c.titulo_secao("Relacionamentos descobertos",
                   f"{textos.orfas(rel['orfas'])} · detalhes em Ocorrências", compacta=True)
    if rel["lista"]:
        c.html(c.tabela_html(
            [("Origem", False), ("", False), ("Destino", False), ("Órfãs", True)],
            [[r["origem"], "→", r["destino"], r["orfas"]] for r in rel["lista"]]))
    else:
        c.html('<p class="dqa-rotulo">Nenhum relacionamento entre as tabelas foi encontrado.</p>')


cabecalho, proximo = st.columns([4, 1], vertical_alignment="bottom")
with cabecalho:
    c.cabecalho_tela("Passo 1 de 4", "Análise")
id_atual = st.session_state.get("analise_id")
if id_atual is None:  # sessão nova: mostra a análise mais recente, como Regras e Ocorrências
    ultima = execucoes.ultima_analise()
    if ultima:
        id_atual = st.session_state["analise_id"] = ultima["id"]
with proximo:
    if st.button("Próximo: Regras →", type="primary", key="analise_proximo",
                 disabled=id_atual is None, width="stretch"):
        navegacao.ir_para("regras")

clicou = False
if not modo.e_vitrine():   # em vitrine não há envio nem análise nova: só o resultado já feito
    with st.container(border=True):
        st.file_uploader(
            "Arraste os arquivos do conjunto aqui", type=["csv", "parquet", "xls", "xlsx"],
            accept_multiple_files=True, key="analise_arquivos")
        st.caption("Um arquivo por tabela · o nome do arquivo vira o nome da tabela")
        # o uploader mostra poucos arquivos por página; esta lista mostra todos
        c.html(arq.tabela(st.session_state.get("analise_arquivos") or []))
        # campo de largura limitada com o botão logo ao lado
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Nome do conjunto", key="analise_conjunto", placeholder="ex.: vendas_2026", width=420)
            clicou = st.button("Analisar", key="analise_executar", width="content")

if clicou:
    executar()
    id_atual = st.session_state.get("analise_id")

if id_atual:
    try:
        resultado(id_atual)
    except execucoes.ErroExecucao as erro:
        st.warning(str(erro))
c.rodape()
