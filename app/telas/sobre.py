"""Sobre (vitrine, protótipo 7_Sobre.html): o que o DQA faz de diferente, as dimensões e o autor.

Os números e as frases de medição (testes fora do app) vêm de app/config/evidencias.yaml, cada um com
conjunto, cego e fonte; cartão ou linha cujo texto falta no arquivo é omitido. Nada de número escrito aqui.
"""
import streamlit as st

from services import autor as servico_autor
from services import evidencias, modo
from ui import componentes as c
from ui import formato
from ui import textos
from ui import vocabulario as v

GARANTIAS = ("Antes de liberar, confere: nenhuma linha sumiu, o original não mudou e toda ocorrência foi "
             "tratada e registrada.")
# (nome, o que confere, exemplo): a medição de cada dimensão vem de evidencias.yaml
DIMENSOES = (
    ("completude", "Completude", "Confere se os campos obrigatórios estão preenchidos.",
     "Especialidade sem nome"),
    ("validade", "Validade", "Confere formatos, faixas e listas de valores, como datas, CPF e CNPJ.",
     "Peso fora da faixa"),
    ("unicidade", "Unicidade", "Confere se chaves e campos únicos não se repetem.",
     "O mesmo CRM em dois médicos"),
    ("integridade", "Integridade", "Confere se cada referência aponta para um registro que existe.",
     "Consulta de um médico que não existe"),
    ("consistencia", "Consistência", "Confere as regras entre colunas e entre tabelas.",
     "Consulta com duração zero"),
)
PROJETOS = (
    ("DQA", "Data Quality Agent: qualidade de dados auditável, por regras"),
    ("DIA", "Data Intelligence Agent: análise e BI com inteligência artificial"),
    ("AI Data Ecosystem", "DQA → DCA → DIA → DSA, com o DOA coordenando"),
)


def _erros(n: int) -> str:
    return formato.contar(n, "erro")


def _cartao(valor: str, titulo: str, texto: str | list[str], dica: str = "") -> str:
    atributo = f' title="{c.esc(dica)}"' if dica else ""
    frases = [texto] if isinstance(texto, str) else texto
    corpo = "<br>".join(c.esc(f) for f in frases)
    return (f'<div class="dqa-diferencial"{atributo}><div class="dqa-diferencial-valor dqa-ciano">{c.esc(valor)}</div>'
            f'<div class="dqa-diferencial-titulo">{c.esc(titulo)}</div>'
            f'<div class="dqa-diferencial-texto">{corpo}</div></div>')


def diferenciais(dados: dict | None) -> list[str]:
    """Os 6 cartões, na ordem do protótipo. Os que dependem de medição saem se ela faltar."""
    cartoes = []
    t = evidencias.diferencial(dados, "conjuntos_de_teste")
    if t and t.get("valor") and t.get("titulo") and evidencias.linhas_de_texto(t):
        cartoes.append(_cartao(str(t["valor"]), str(t["titulo"]), evidencias.linhas_de_texto(t)))
    p = evidencias.diferencial(dados, "precisao_sugestao")
    if p and evidencias.linhas_de_texto(p):
        cartoes.append(_cartao("Você decide", "Sugere as regras, você\u00a0aprova", evidencias.linhas_de_texto(p)))
    k = evidencias.diferencial(dados, "cascata")
    if k and all(isinstance(k.get(x), int) for x in ("erros", "linhas")) and evidencias.linhas_de_texto(k):
        cartoes.append(_cartao(
            f"{_erros(k['erros'])}, {formato.contar(k['linhas'], 'linha')}", "Mostra a origem da cascata",
            evidencias.linhas_de_texto(k)))
    cartoes.append(_cartao(f"{len(v.INVARIANTE)} garantias", "Confere a própria entrega", GARANTIAS))
    cartoes.append(_cartao(
        "CSV, Parquet e Excel", "Lê os arquivos como eles vêm",
        "Reconhece acentos, separador e vírgula decimal de cada arquivo, e mostra o que detectou. "
        "Lê Excel com várias abas."))
    vol = evidencias.diferencial(dados, "volume")
    if vol and all(vol.get(x) for x in ("linhas", "tempo", "maquina")) and evidencias.linhas_de_texto(vol):
        frases = evidencias.linhas_de_texto(vol)
        aviso = evidencias.texto_vitrine(dados, "aviso_volume") if modo.e_vitrine() else ""
        cartoes.append(_cartao(str(vol["tempo"]), "Roda num notebook comum",
                               frases + [aviso] if aviso else frases, str(vol.get("nota") or "")))
    return cartoes


def dimensoes(dados: dict | None) -> str:
    blocos = []
    for chave, nome, confere, exemplo in DIMENSOES:
        n = evidencias.erros_dimensao(dados, chave)
        teste = (f'<div class="dqa-dimensao-teste">No teste: <strong>{c.esc(_erros(n))}</strong></div>'
                 if n is not None else "")
        blocos.append(
            f'<div class="dqa-dimensao"><div class="dqa-dimensao-nome">{c.esc(nome)}</div>'
            f'<div class="dqa-dimensao-texto">{c.esc(confere)}</div>'
            f'<div class="dqa-dimensao-rotulo">EXEMPLO</div><div class="dqa-dimensao-exemplo">{c.esc(exemplo)}</div>'
            f"{teste}</div>")
    return f'<div class="dqa-dimensoes">{"".join(blocos)}</div>'


def _url(valor: str) -> str | None:
    texto = valor.strip()
    return texto if texto.startswith(("https://", "http://")) else None


# Ícones de traço fino (1,8 px, currentColor, como os do menu); sem emoji.
_ICONE = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
          'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>')
ICONES = {
    "linkedin": _ICONE.format('<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 10v7M8 7v.01M12 17v-4a2 2 0 0 1 4 0v4M12 10v7"/>'),
    "github": _ICONE.format('<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>'),
    "site": _ICONE.format('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>'),
    "email": _ICONE.format('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>'),
}
# ordem e nome curto dos botões (o endereço completo vai no title)
BOTOES = (("linkedin", "LinkedIn"), ("github", "GitHub"), ("site", "Site"), ("email", "E-mail"))


def links_autor(dados: dict[str, str]) -> str:
    """Botões de contato, todos no padrão do LinkedIn (preenchidos) com ícone + nome curto; só os campos
    preenchidos (marcador entre colchetes não conta). O endereço completo aparece no title."""
    preenchidos = dict(servico_autor.contatos(dados))
    botoes = []
    for campo, rotulo in BOTOES:
        valor = preenchidos.get(campo)
        if not valor:
            continue
        href = f"mailto:{valor}" if campo == "email" else _url(valor)
        if not href:
            continue
        botoes.append(f'<a class="dqa-link-principal" href="{c.esc(href)}" title="{c.esc(valor)}" '
                      f'target="_blank" rel="noopener">{ICONES[campo]}<span>{c.esc(rotulo)}</span></a>')
    return f'<div class="dqa-autor-links">{"".join(botoes)}</div>' if botoes else ""


def cartao_autor(dados: dict[str, str]) -> str:
    bio = servico_autor.bio(dados)
    projetos = "".join(f'<div class="dqa-projeto"><strong class="dqa-ciano">{c.esc(t)}</strong>'
                       f"<span>{c.esc(d)}</span></div>" for t, d in PROJETOS)
    return ('<section class="dqa-autor-cartao" aria-label="O autor">'
            '<div class="dqa-autor-etiqueta">O AUTOR</div>'
            f'<div class="dqa-autor-nome dqa-metal">{c.esc(dados["nome"])}</div>'
            f'<div class="dqa-autor-area">{c.esc(dados["areas"])}</div>'
            + (f'<p class="dqa-autor-bio">{c.esc(bio)}</p>' if bio else "")
            + f'<div class="dqa-projetos">{projetos}</div>{links_autor(dados)}</section>')


def abertura(dados: dict | None) -> None:
    c.html(c.ARCOS_SOBRE)
    texto, simbolo = st.columns([4.2, 1.3], vertical_alignment="center")
    with texto:
        c.html('<div class="dqa-abertura"><div class="dqa-abertura-etiqueta">AI DATA ECOSYSTEM</div>'
               '<h1 class="dqa-abertura-titulo"><span class="dqa-metal">Regras que você lê.</span><br>'
               '<span class="dqa-ciano dqa-brilho">Resultados que se repetem.</span></h1>'
               + (f'<p class="dqa-abertura-texto">{c.esc(frase)}</p>' if (frase := evidencias.abertura(dados)) else "")
               + "</div>")
    with simbolo, st.container(key="dqa_simbolo", horizontal_alignment="center"):
        c.imagem("simbolo_dqa.png", largura=210, altura_reservada=197)


dados_evidencias = evidencias.carregar()
abertura(dados_evidencias)
c.titulo_secao("O que o DQA faz de diferente", classe_extra="dqa-secao-grande")
c.html(f'<p class="dqa-legenda-leitura dqa-legenda-sobre">{c.esc(textos.LEGENDA_LEITURA)} {c.esc(textos.NOTA_CONJUNTOS)}</p>')
c.html(f'<div class="dqa-diferenciais">{"".join(diferenciais(dados_evidencias))}</div>')
with st.container(key="dqa_sobre_dimensoes"):
    c.titulo_secao("Como o DQA verifica cada dimensão", evidencias.rotulo_dimensoes(dados_evidencias) or None,
                   classe_extra="dqa-secao-grande")
    c.html(dimensoes(dados_evidencias))
c.html(cartao_autor(servico_autor.carregar()))
c.rodape(versao=True)
