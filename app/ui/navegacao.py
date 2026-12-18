"""Páginas do app (st.navigation / st.Page) e o menu lateral."""
from __future__ import annotations

import streamlit as st

from ui import componentes as c

# (arquivo em app/telas/, título, ícone)
PAGINAS = (
    ("inicio", "Início", ":material/home:"),
    ("analise", "Análise", ":material/database:"),
    ("regras", "Regras", ":material/fact_check:"),
    ("ocorrencias", "Ocorrências", ":material/search:"),
    ("entrega", "Entrega", ":material/filter_alt:"),
    ("historico", "Histórico", ":material/history:"),
    ("sobre", "Sobre", ":material/info:"),
)


def caminho(nome: str) -> str:
    return f"telas/{nome}.py"


def paginas() -> dict[str, st.Page]:
    return {nome: st.Page(caminho(nome), title=titulo, icon=icone, url_path=nome,
                          default=(nome == "inicio"))
            for nome, titulo, icone in PAGINAS}


def ir_para(nome: str) -> None:
    st.switch_page(caminho(nome))


def menu_lateral(atual: st.Page, todas: dict[str, st.Page]) -> None:
    """Logo no topo e os itens logo abaixo, na mesma posição em todas as telas.

    O monograma só aparece na base quando existe com fundo transparente.
    """
    with st.sidebar, st.container(key="dqa_lateral"):
        c.imagem("logo_dqa_menu.png", largura="stretch", altura_reservada=120)
        with st.container(key="dqa_menu"):
            for nome, titulo, icone in PAGINAS:
                pagina = todas[nome]
                if pagina.url_path == atual.url_path:
                    with st.container(key="dqa_menu_ativo"):
                        st.page_link(pagina, label=titulo, icon=icone, width="stretch")
                else:
                    st.page_link(pagina, label=titulo, icon=icone, width="stretch")
        if c.monograma_disponivel():
            with st.container(key="dqa_monograma"):
                c.monograma()
    with st.sidebar:
        c.html(c.ONDA_PONTILHADA)
