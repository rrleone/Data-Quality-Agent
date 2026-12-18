"""Entrega (passo 4 de 4): dados prontos, quarentena, invariantes e downloads.

Tudo vem do resumo do tratamento e dos invariantes gravados pela execução com regras.
"""
import streamlit as st

from services import consultas, execucoes, modo
from ui import cascata as cs
from ui import componentes as c
from ui import textos
from ui import downloads as dl
from ui import navegacao
from ui import vocabulario as v


def _ligada(valor) -> str:
    return "ligada" if valor else "desligada"


def _formato(nome: str) -> str:
    nome = str(nome).lower().lstrip(".")
    return consultas.FORMATOS.get(f".{nome}", nome.upper())


def _alterar_regras(id_: str) -> None:
    origem = execucoes.carregar(id_).get("origem")
    if origem:
        st.session_state["analise_id"] = origem
    navegacao.ir_para("regras")


def configuracao(id_: str, config: dict) -> None:
    """Linha "Correção: ligada · Em cascata: ligada" com o link para a Regras na mesma linha."""
    partes = [f"{rotulo}: {_ligada(config.get(chave, True))}" for chave, rotulo in v.TRATAMENTO.items()]
    if config.get("cascata") == "chave" and config.get("cascata_quarentena", True):
        partes[-1] += " (só pela chave)"
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="dqa_config"):
        st.markdown(f'<p class="dqa-config">{" · ".join(partes)}{"" if modo.e_vitrine() else " ·"}</p>', unsafe_allow_html=True,
                    width="content")
        # botão com cara de link: st.switch_page mantém a sessão (um <a href> recarregaria o app)
        if not modo.e_vitrine() and st.button("alterar nas regras", key="entrega_alterar_regras", type="tertiary"):
            _alterar_regras(id_)


def resumo(e: dict) -> None:
    t = e["totais"]
    c.cartoes([
        c.cartao("Dados prontos", c.num(t["clean"]),
                 textos.pct_das_linhas(e["pct_prontos"], t["entrada"])),
        c.cartao("Quarentena", c.num(t["quarantine"]),
                 f"{c.num(e['quarentena_propria'])} por erro próprio"),
        c.cartao("Em cascata", c.num(t["cascata"]), "filhas de linhas em quarentena"),
        c.cartao("Correções", c.num(t["correcoes"]), textos.correcoes_aplicadas(t["correcoes"])),
    ])


def por_tabela(e: dict) -> str:
    linhas = [[t["tabela"], _formato(t["formato"]), t["entrada"], t["prontos"], t["quarentena"], t["cascata"],
               t["correcoes"], v.SITUACAO.get(t["situacao"], t["situacao"] or "—")]
              for t in e["por_tabela"]]
    linhas += [[n["tabela"], _formato(n["arquivo"].rsplit(".", 1)[-1]), None, None, None, None, None,
                v.DESTINO["não tratada"]] for n in e["nao_tratadas"]]
    return c.tabela_html([("Tabela", False), ("Formato", False), ("Entrada", True), ("Prontos", True),
                          ("Quarentena", True), ("Cascata", True), ("Correções", True),
                          ("Situação", False)], linhas, titulo="Por tabela", classe="dqa-entrega-tabela")


def cascata(e: dict) -> None:
    """Quem arrasta quem para a quarentena (só informação: não muda o tratamento)."""
    dados = e.get("cascata")
    if not dados:
        return
    c.titulo_secao("Cascata", compacta=True)
    st.write(cs.frase(dados["resumo"]))
    if e.get("filhas_pai_fora"):
        st.warning(cs.aviso_pai_fora(e["filhas_pai_fora"]))
    if dados["origens"]:
        linhas = cs.linhas_origens(dados["origens"])
        for linha in linhas:
            linha[-1] = cs.celula_tabelas(linha[-1])
        c.html(c.tabela_html([("Linha com erro", False), ("Erro", False), ("Causa", False),
                              ("Só esta origem", True), ("No total", True), ("Tabelas atingidas", False)],
                             linhas, titulo="Maiores origens", html_colunas={5}))
        st.caption(cs.LEGENDA)


def invariantes(e: dict) -> str:
    itens = []
    for i in e["invariantes"]:
        marca = '<span class="dqa-ok">✓</span>' if i["ok"] else '<span class="dqa-erro">✗</span>'
        detalhes = "" if i["ok"] else "".join(
            f'<p class="dqa-cartao-detalhe">{c.esc(d)}</p>' for d in i["detalhes"])
        itens.append(f'<div class="dqa-invariante">{marca}<div><p>'
                     f'{c.esc(v.INVARIANTE.get(i["numero"], i["nome"]))}</p>{detalhes}</div></div>')
    return f'<div class="dqa-painel"><h3>Invariantes</h3>{"".join(itens)}</div>'


def _dados_botao(id_: str, b: dict):
    if b.get("zip") == "prontos":
        return lambda: consultas.zip_prontos(id_)
    if b.get("zip") == "quarentena":
        return lambda: consultas.zip_quarentena(id_)
    return lambda: consultas.arquivo_relatorio(id_, b["relatorio"])


def downloads(id_: str, e: dict) -> None:
    c.titulo_secao("Baixar", compacta=True)
    botoes = dl.botoes(id_, com_cascata=consultas.tem_arquivo_relatorio(id_, "cascata.json"),
                       com_prontos=not modo.e_vitrine())   # vitrine: sem download do clean/
    # um bloco horizontal: os botões têm a largura do rótulo, ficam numa linha só quando cabem
    # e só quebram de linha quando falta espaço
    with st.container(horizontal=True, key="entrega_baixar"):
        for b in botoes:
            st.download_button(b["rotulo"], data=_dados_botao(id_, b), file_name=b["arquivo"],
                               mime=b["mime"], key=b["chave"], width="content",
                               type="primary" if b["chave"] == "entrega_prontos" else "secondary")
    legenda = "" if modo.e_vitrine() else dl.legenda_formatos(e["formatos"])
    if legenda:
        st.caption(legenda)
    for aviso in e["avisos"]:
        st.warning(f"{aviso['tabela']}: {aviso['motivo']}. Arquivo: {aviso['arquivo']}.")
    if e["abas_ignoradas"]:
        st.caption("Abas vazias ignoradas: " + ", ".join(
            f"{a['arquivo']} · {a['aba']}" for a in e["abas_ignoradas"]) + ".")
    if e["nao_tratadas"]:
        st.caption("XLS (formato antigo do Excel) é lido e diagnosticado, mas não é tratado: "
                   "aparece aqui como \"não tratada nesta versão\". Salve como XLSX para tratar.")


id_execucao, nao_encontrada = consultas.resolver_execucao(st.session_state.get("execucao_id"))
c.cabecalho_tela("Passo 4 de 4", "Entrega")

if nao_encontrada and id_execucao:
    st.warning("Execução não encontrada; mostrando a mais recente.")

if id_execucao is None:
    st.info("Nenhuma execução ainda: envie os arquivos na Análise e aprove as regras para gerar a entrega.")
    if st.button("Ir para a Análise →", key="entrega_ir_analise"):
        navegacao.ir_para("analise")
else:
    st.session_state["execucao_id"] = id_execucao
    cab = consultas.cabecalho_execucao(id_execucao)
    dados_entrega = consultas.entrega(id_execucao)
    if dados_entrega is None:
        if cab["legado"]:
            st.info("Execução antiga: sem tratamento nesta execução (só o relatório, na tela Ocorrências).")
        else:
            st.info("Esta execução está sem tratamento: aprove as regras na tela Regras para gerar "
                    "os dados prontos e a quarentena.")
            if st.button("Ir para as Regras →", key="entrega_ir_regras", type="primary"):
                _alterar_regras(id_execucao)
    else:
        st.caption(f"Execução de {cab['data']} · conjunto {cab['conjunto']} · {cab['regras']}")
        configuracao(id_execucao, dados_entrega["config"])
        resumo(dados_entrega)
        c.html('<div class="dqa-espaco"></div>')
        c.html(por_tabela(dados_entrega))
        cascata(dados_entrega)
        c.html(invariantes(dados_entrega))
        downloads(id_execucao, dados_entrega)
c.rodape()
