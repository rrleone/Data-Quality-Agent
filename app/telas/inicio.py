"""Início: apresentação, como funciona e o resultado real da última execução."""
from datetime import datetime

import streamlit as st

from services import consultas, evidencias, modo, vitrine
from ui import componentes as c
from ui import formato
from ui import textos
from ui import navegacao
from ui.vocabulario import dimensao

PASSOS = (
    ("01", "Analisa", "Examina os arquivos e identifica as tabelas, os tipos de dados, as chaves "
                      "e os relacionamentos."),
    ("02", "Recomenda", "Sugere as regras de qualidade a partir dos dados, para você revisar e "
                        "aprovar."),
    ("03", "Verifica", "Confere cada linha com as regras aprovadas e aponta os erros, os alertas e "
                       "as observações."),
    ("04", "Entrega", "Corrige o que tem correção segura, separa o restante com o motivo e "
                      "registra cada alteração."),
)


def _data(texto: str | None) -> str:
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return "—"


def selos() -> None:
    """Faixa de 3 selos: evidências medidas (app/config/evidencias.yaml), não dados da execução.

    Sem o arquivo (ou sem selo válido) a faixa não aparece.
    """
    itens = evidencias.selos(evidencias.carregar())
    if not itens:
        return
    blocos = "".join(
        f'<div class="dqa-evidencia"><div class="dqa-evidencia-valor dqa-metal">{c.esc(i["valor"])}</div>'
        f'<div class="dqa-evidencia-frase">{c.esc(i["frase"])}</div>'
        + (f'<div class="dqa-evidencia-letra">{c.esc(i["letra"])}</div>' if i["letra"] else "")
        + "</div>" for i in itens)
    c.html(f'<div class="dqa-evidencias">{blocos}</div>'
           f'<p class="dqa-legenda-leitura">{c.esc(textos.LEGENDA_LEITURA)}</p>')


def cabecalho(com_execucao: bool) -> None:
    c.html(c.ARCOS)
    texto, simbolo = st.columns([5, 1.2], vertical_alignment="center")
    with texto, st.container(key="dqa_cabecalho_texto"):
        c.html(
            '<h1 class="dqa-titulo-vitrine"><span class="dqa-metal">DATA </span>'
            '<span class="dqa-ciano dqa-brilho">QUALITY</span><span class="dqa-metal"> AGENT</span></h1>'
            '<p class="dqa-subtitulo-vitrine">Lê, confere, trata e audita seus dados, linha a linha, '
            f'explicando cada decisão.</p><p class="dqa-determinismo">{c.esc(textos.DETERMINISMO)}</p>')
        with st.container(horizontal=True, vertical_alignment="center", key="dqa_cabecalho_acoes"):
            somente_leitura = modo.e_vitrine()
            if not somente_leitura and st.button("Nova análise →", type="primary", key="inicio_nova_analise"):
                navegacao.ir_para("analise")
            # em vitrine é o botão principal (outra chave: a CSS de "inicio_ver_entrega" o deixa com cara de link)
            if com_execucao and st.button("Ver a última entrega",
                                          key="inicio_ver_entrega_principal" if somente_leitura else "inicio_ver_entrega",
                                          type="primary" if somente_leitura else "tertiary"):
                navegacao.ir_para("entrega")
    with simbolo, st.container(key="dqa_simbolo", horizontal_alignment="center"):
        c.imagem("simbolo_dqa.png", largura=206, altura_reservada=193)
    selos()


def como_funciona() -> None:
    c.titulo_secao("Como funciona", compacta=True)
    itens = "".join(
        f'<li><span class="dqa-passo-numero">{n}</span><span><strong class="dqa-passo-nome">'
        f'{c.esc(nome)}</strong><span class="dqa-passo-texto">{c.esc(texto)}</span></span></li>'
        for n, nome, texto in PASSOS)
    c.html(f'<ol class="dqa-passos">{itens}</ol>')


def convite() -> None:
    if modo.e_vitrine():
        c.html('<div class="dqa-convite"><h3>Sem execução para mostrar</h3>'
               "<p>Esta demonstração é somente leitura e ainda não tem uma execução publicada.</p></div>")
        return
    c.html('<div class="dqa-convite"><h3>Carregue seu primeiro conjunto</h3>'
           "<p>Envie os arquivos na Análise: o resultado aparece aqui, sempre com os dados da "
           "última execução.</p></div>")
    if st.button("Ir para a Análise →", key="inicio_convite"):
        navegacao.ir_para("analise")


def resultado(painel: dict) -> None:
    meta, k = painel["execucao"], painel["cartoes"]
    regras = meta.get("regras")
    nome_regras = ("sem regras" if not regras else
                   f"regras {regras['conjunto']} v{regras['versao']}" if regras.get("versao")
                   else f"regras {regras['conjunto']}")      # execução da CLI: contrato aplicado, sem versão
    faixa = vitrine.faixa(meta["id"], evidencias.carregar())
    if faixa:
        c.html(f'<div class="dqa-demonstracao">{c.esc(faixa)}</div>')
    c.titulo_secao("Resultado da última análise",
                   f"{meta.get('conjunto')} · {nome_regras} · {_data(meta.get('criada_em'))}",
                   compacta=True)

    aprovadas_cls = "dqa-positivo" if k["tabelas_aprovadas"] == k["total_tabelas"] else "dqa-erro"
    if k["pct_prontos"] is None:
        prontos = c.cartao("Dados prontos", "—", "aprove as regras para gerar")
    else:
        prontos = c.cartao(
            "Dados prontos", c.pct(k["pct_prontos"]),
            textos.linhas_prontas(k["prontos"], k["tabelas_prontas_aprovadas"], k["tabelas_tratadas"]),
            "dqa-destaque")
    c.cartoes([
        c.cartao("Tabelas aprovadas na entrada", f"{k['tabelas_aprovadas']} de {k['total_tabelas']}",
                 textos.linhas_analisadas(k["linhas"]), aprovadas_cls),
        c.cartao("Ocorrências", c.num(k["erros"] + k["alertas"]),
                 f'<span class="dqa-erro">{formato.contar(k["erros"], "erro")}</span> · '
                 f'<span class="dqa-alerta">{formato.contar(k["alertas"], "alerta")}</span>',
                 dica=textos.OCORRENCIA),
        c.cartao("Observações", c.num(k["observacoes"]), textos.OBSERVACAO_CURTA, "dqa-observacao",
                 dica=textos.OBSERVACAO),
        prontos,
    ], classe="dqa-cartoes-compactos")
    por_tabela = [[t["tabela"], t["linhas"], t["prontos"], t["quarentena"]]
                  for t in painel["por_tabela"]]
    c.paineis(
        c.barras("Ocorrências por categoria", [(dimensao(nome), n) for nome, n in painel["por_categoria"]]),
        c.tabela_html([("Tabela", False), ("Linhas", True), ("Prontos", True), ("Quarent.", True)],
                      por_tabela, "Por tabela"),
        c.destaques(painel["destaques"]),
        classe="dqa-paineis-resultado")


painel = consultas.painel_inicio()
cabecalho(painel is not None)
como_funciona()
if painel is None:
    convite()
else:
    resultado(painel)
c.rodape()
