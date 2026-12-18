"""Blocos visuais reutilizados pelas telas (classes em app/ui/estilo.css).

Tudo o que vem dos dados (nomes de tabela, valores) passa por `esc` antes de entrar no HTML.
"""
from __future__ import annotations

import html as _html
from pathlib import Path
from typing import Iterable

import streamlit as st

from services import evidencias, vitrine
from ui import formato

APP_DIR = Path(__file__).resolve().parents[1]
ASSETS = APP_DIR / "assets"
ESTILO = Path(__file__).with_name("estilo.css")
MONOGRAMA = "monograma_rl.png"
CAMINHO_MONOGRAMA = ASSETS / MONOGRAMA
VERSAO_APP = "Versão 3 · dezembro de 2026"
RODAPE = "DATA QUALITY AGENT · AI DATA ECOSYSTEM"


def esc(valor) -> str:
    return _html.escape("" if valor is None else str(valor))


def num(valor) -> str:
    """Número no formato brasileiro; vazio vira travessão (decimal arredondado a 1 casa)."""
    return formato.numero(valor, casas=1)


def pct(valor) -> str:
    return formato.percentual(valor)


def html(conteudo: str) -> None:
    st.markdown(conteudo, unsafe_allow_html=True)


def aplicar_estilo() -> None:
    html(f"<style>{ESTILO.read_text(encoding='utf-8')}</style>")


def imagem(nome: str, *, largura="stretch", altura_reservada: int = 150) -> None:
    """Imagem de app/assets/; se ainda não existir, um espaço vazio do mesmo tamanho."""
    caminho = ASSETS / nome
    if caminho.is_file():
        st.image(str(caminho), width=largura)
    else:
        largura_css = f"{largura}px" if isinstance(largura, int) else "100%"
        html(f'<div class="dqa-reservado" data-reservado="{esc(nome)}" '
             f'style="width:{largura_css};height:{altura_reservada}px"></div>')


def monograma_disponivel(caminho: Path | None = None) -> bool:
    """O monograma só aparece quando existe e tem fundo transparente (canal alfa com pixel < 255).

    Sem ele, nada é desenhado: nem caixa escura, nem espaço reservado.
    """
    caminho = Path(caminho or CAMINHO_MONOGRAMA)
    if not caminho.is_file():
        return False
    try:
        from PIL import Image

        with Image.open(caminho) as img:
            if img.mode == "P" and "transparency" in img.info:
                img = img.convert("RGBA")
            if img.mode not in ("RGBA", "LA", "PA"):
                return False
            minimo, _ = img.getchannel("A").getextrema()
            return minimo < 255
    except (OSError, ValueError):
        return False


def monograma(largura="stretch") -> None:
    if monograma_disponivel():
        st.image(str(CAMINHO_MONOGRAMA), width=largura)


# ---------------------------------------------------------------- títulos

def titulo_secao(texto: str, info: str | None = None, *, compacta: bool = False, classe_extra: str = "") -> None:
    classe = ("dqa-secao dqa-compacta" if compacta else "dqa-secao") + (f" {classe_extra}" if classe_extra else "")
    if info:
        html(f'<div class="dqa-secao-linha"><h2 class="{classe}">{esc(texto)}</h2>'
             f'<p class="dqa-secao-info">{esc(info)}</p></div>')
    else:
        html(f'<h2 class="{classe}">{esc(texto)}</h2>')


def cabecalho_tela(passo: str | None, titulo: str) -> None:
    passo_html = f'<p class="dqa-passo">{esc(passo)}</p>' if passo else ""
    html(f'{passo_html}<h1 class="dqa-titulo-tela">{esc(titulo)}</h1>')


def divisoria(compacta: bool = False) -> None:
    html(f'<hr class="dqa-divisoria{" dqa-compacta" if compacta else ""}">')


# ---------------------------------------------------------------- cartões e painéis

def cartao(rotulo: str, valor: str, detalhe_html: str = "", classe_valor: str = "", dica: str = "") -> str:
    """HTML de um cartão; `detalhe_html` já deve vir escapado. `dica` vira o title (tooltip) do cartão."""
    atributo = f' title="{esc(dica)}"' if dica else ""
    return (f'<div class="dqa-cartao"{atributo}><p class="dqa-cartao-rotulo">{esc(rotulo)}</p>'
            f'<p class="dqa-cartao-valor {classe_valor}">{esc(valor)}</p>'
            f'<p class="dqa-cartao-detalhe">{detalhe_html}</p></div>')


def cartoes(itens: Iterable[str], classe: str = "") -> None:
    html(f'<div class="dqa-cartoes {classe}">{"".join(itens)}</div>')


def barras(titulo: str, itens: list[tuple[str, int]]) -> str:
    maior = max((n for _, n in itens), default=0) or 1
    linhas = "".join(
        f'<div class="dqa-barra"><span class="dqa-barra-nome">{esc(nome)}</span>'
        f'<span class="dqa-barra-fundo"><span class="dqa-barra-valor" '
        f'style="width:{round(100 * n / maior)}%"></span></span>'
        f'<span class="dqa-barra-numero">{num(n)}</span></div>'
        for nome, n in itens) or '<p class="dqa-rotulo">Nenhum erro ou alerta.</p>'
    return f'<div class="dqa-painel"><h3>{esc(titulo)}</h3>{linhas}</div>'


def tabela_html(colunas: list[tuple[str, bool]], linhas: list[list], titulo: str | None = None,
                html_colunas: frozenset[int] | set[int] = frozenset(), classe: str = "",
                texto_direita: frozenset[int] | set[int] = frozenset()) -> str:
    """Tabela simples; colunas = [(nome, numerica)]. Valores são escapados aqui.

    `html_colunas`: índices das colunas cujas células já vêm em HTML (escapadas por quem chama).
    `texto_direita`: colunas de texto (já formatado) alinhadas à direita, como as numéricas.
    `classe`: classe extra da tabela.
    """
    def direita(i: int) -> str:
        return "num" if colunas[i][1] or i in texto_direita else ""

    cab = "".join(f'<th class="{direita(i)}">{esc(nome)}</th>' for i, (nome, _) in enumerate(colunas))
    corpo = "".join(
        "<tr>" + "".join(
            f'<td class="{direita(i)}">'
            f'{num(v) if colunas[i][1] else (v if i in html_colunas else esc(v if v is not None else "—"))}</td>'
            for i, v in enumerate(linha)) + "</tr>"
        for linha in linhas)
    titulo_html = f"<h3>{esc(titulo)}</h3>" if titulo else ""
    return (f'<div class="dqa-painel dqa-painel-tabela">{titulo_html}<table class="dqa-tabela {classe}">'
            f"<thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table></div>")


def tabela_pronta(colunas: list[tuple[str, bool]], linhas: list[list[str]], classe: str = "") -> str:
    """Tabela com células já em HTML (escapadas por quem chama); sem painel em volta."""
    cab = "".join(f'<th class="{"num" if n else ""}">{esc(nome)}</th>' for nome, n in colunas)
    corpo = "".join("<tr>" + "".join(
        f'<td class="{"num" if colunas[i][1] else ""}">{celula}</td>' for i, celula in enumerate(linha))
        + "</tr>" for linha in linhas)
    return (f'<div class="dqa-tabela-moldura"><table class="dqa-tabela {classe}">'
            f"<thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table></div>")


def destaques(frases: list[str]) -> str:
    corpo = "".join(f"<p>{esc(f)}</p>" for f in frases)
    return f'<div class="dqa-destaques"><h3>Destaques</h3>{corpo}</div>'


def paineis(*blocos: str, classe: str = "") -> None:
    html(f'<div class="dqa-paineis {classe}">{"".join(blocos)}</div>')


def faixa_modo() -> None:
    """Faixa do topo de todas as telas em modo vitrine (texto no YAML)."""
    texto = evidencias.texto_vitrine(evidencias.carregar(), "faixa_modo")
    if texto:
        html(f'<div class="dqa-faixa-modo">{esc(texto)}</div>')


def rodape(versao: bool = False) -> None:
    """Rodapé no fim da janela: o contêiner com chave leva `margin-top: auto` (ver estilo.css)."""
    with st.container(key="dqa_rodape"):
        if versao:
            html(f'<div class="dqa-rodape dqa-rodape-duplo"><span>DATA QUALITY AGENT · AI DATA ECOSYSTEM'
                 f'</span><span>{esc(VERSAO_APP)}</span></div>')
        else:
            html(f'<div class="dqa-rodape">{esc(RODAPE)}</div>')
        dados = evidencias.carregar()
        credito = evidencias.credito(dados)
        if credito and vitrine.credito_visivel(dados, st.session_state.get("execucao_id")):
            html(f'<div class="dqa-credito">{esc(credito)}</div>')


# ---------------------------------------------------------------- decoração (SVG)

def _arcos(brilho: str, linha: str, pontilhado: str, altura: int) -> str:
    """Arcos de luz decorativos (SVG) do canto superior direito, como nos protótipos."""
    return (
        '<div class="dqa-ancora-arcos" aria-hidden="true"><svg class="dqa-arcos" width="1180" '
        f'height="{altura}" viewBox="0 0 1180 {altura}" fill="none"><defs>'
        '<filter id="dqa-brilho-arco" x="-10%" y="-50%" width="120%" height="200%">'
        '<feGaussianBlur stdDeviation="5"/></filter>'
        '<linearGradient id="dqa-arco" x1="0" y1="1" x2="1" y2="0">'
        '<stop offset="0" stop-color="#19E0CC" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#19E0CC" stop-opacity=".7"/><stop offset="1" stop-color="#8FFFF3"/>'
        '</linearGradient></defs>'
        f'<path class="dqa-pulso" d="{brilho}" stroke="url(#dqa-arco)" stroke-width="10" '
        'filter="url(#dqa-brilho-arco)"/>'
        f'<path d="{brilho}" stroke="url(#dqa-arco)" stroke-width="1.6"/>'
        f'<path class="dqa-corre" d="{pontilhado}" stroke="#19E0CC" stroke-opacity=".55" '
        'stroke-width="1.6" stroke-linecap="round"/></svg></div>')


ARCOS = _arcos("M520 330 C 760 300, 980 200, 1180 40", "", "M600 380 C 830 350, 1010 260, 1180 130", 520)
ARCOS_SOBRE = _arcos("M600 300 C 820 270, 1010 180, 1180 40", "", "M680 350 C 880 320, 1040 240, 1180 130", 460)


# Pontilhado animado logo abaixo da onda da base do menu (a onda é o ::after do menu, em estilo.css). Mesma
# cor, espessura, ponta e classe (tracejado e animação "corre") do pontilhado dos arcos do cabeçalho. Mesmo
# viewBox da onda (270x120), curva deslocada 12 unidades para baixo.
ONDA_PONTILHADA = (
    '<div class="dqa-ancora-onda" aria-hidden="true"><svg class="dqa-onda-pontilhada" viewBox="0 0 270 120" '
    'preserveAspectRatio="none" fill="none"><path class="dqa-corre" d="M0 82 C 80 52, 160 122, 270 92" '
    'stroke="#19E0CC" stroke-opacity=".55" stroke-width="1.6" stroke-linecap="round"/></svg></div>')
