"""Ajudas para os testes de tela (AppTest)."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[3] / "app" / "app.py"
TELAS = ("inicio", "analise", "regras", "ocorrencias", "entrega", "historico", "sobre")
TEMPO = 60


def abrir(tela: str = "inicio", estado: dict | None = None) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=TEMPO)
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    if tela != "inicio":
        at.switch_page(f"telas/{tela}.py")
    return at.run()


def menu_ativo(at: AppTest) -> list[str]:
    """Rótulos dos itens dentro do contêiner do item atual do menu."""
    ativos = []

    def visitar(no, dentro=False):
        dentro = dentro or getattr(getattr(no, "proto", None), "id", None) == "dqa_menu_ativo" or (
            "dqa_menu_ativo" in str(getattr(no, "key", "") or ""))
        if getattr(no, "type", None) == "page_link" and dentro:
            ativos.append(no.proto.label)
        for filho in getattr(no, "children", {}).values():
            visitar(filho, dentro)

    visitar(at.sidebar)
    return ativos


def texto(at: AppTest) -> str:
    """Todo o markdown, captions e textos da tela principal."""
    partes = [m.value for m in at.main.markdown]
    partes += [c.value for c in at.main.caption]
    partes += [e.value for e in at.main.get("info")] + [e.value for e in at.main.get("warning")]
    partes += [e.value for e in at.main.get("error")] + [e.value for e in at.main.get("success")]
    return "\n".join(str(p) for p in partes)


def tabela_ocorrencias(at: AppTest) -> list[dict]:
    """Linhas da primeira tabela de ocorrências (HTML) da tela, com o texto de cada célula.

    A dica (title) de cada célula, quando há, fica em "<coluna>:dica".
    """
    import html as _html
    import re

    for m in at.main.markdown:
        if "<table" not in str(m.value) or "dqa-ocorrencias" not in str(m.value):
            continue
        tabela = str(m.value)
        cabecalho = [_html.unescape(re.sub(r"<[^>]+>", "", h))
                     for h in re.findall(r"<th[^>]*>(.*?)</th>", tabela)]
        linhas = []
        for tr in re.findall(r"<tbody>(.*?)</tbody>", tabela, re.S)[0].split("<tr>")[1:]:
            celulas = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            linha = {}
            for nome, celula in zip(cabecalho, celulas):
                linha[nome] = _html.unescape(re.sub(r"<[^>]+>", "", celula))
                dica = re.search(r'title="([^"]*)"', celula)
                if dica:
                    linha[f"{nome}:dica"] = _html.unescape(dica.group(1))
            linhas.append(linha)
        return linhas
    return []


def abrir_aba(at: AppTest, indice: int) -> AppTest:
    """Seleciona a aba `indice` das Ocorrências (st.tabs com key="oc_aba")."""
    rotulo = [t.label for t in at.tabs][indice]
    at.session_state["oc_aba"] = rotulo
    return at.run()
