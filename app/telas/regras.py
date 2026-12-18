"""Regras (passo 2 de 4): sugestão do motor, regras aprovadas em YAML e versões.

Cada aprovação grava data/regras/<conjunto>/v<N>.yaml e roda uma nova execução com
as regras. Regras inválidas nunca viram versão. As regras de contratos/ não são tocadas.
"""
import streamlit as st

from src.contract.contrato import ErroContrato

from services import execucoes, modo, regras
from ui import componentes as c
from ui import textos
from ui import navegacao

TEXTO = "regras_texto"
VERSAO = "regras_versao"
STATUS = "regras_status"
DECISOES = "regras_decisoes"   # chave/ligação inferida -> "aceito" | "recusado" (só desta análise)
ALTURA_CAIXA = 420   # as duas caixas de YAML: mesma altura fixa, cada uma com rolagem própria


def _analise_atual() -> str | None:
    id_ = st.session_state.get("analise_id")
    if id_:
        try:
            meta = execucoes.carregar(id_)
            return meta.get("origem") or id_
        except execucoes.ErroExecucao:
            st.session_state.pop("analise_id", None)
    ultima = execucoes.ultima_analise()
    if ultima:
        st.session_state["analise_id"] = ultima["id"]
        return ultima["id"]
    return None


def _preparar(id_: str, conjunto: str) -> None:
    """Na primeira visita a uma análise: última versão aprovada ou, sem versão, a sugestão."""
    if st.session_state.get("regras_carregadas_para") == id_:
        return
    versoes = regras.versoes(conjunto)
    st.session_state[TEXTO] = regras.ler(conjunto, versoes[-1]) if versoes else regras.texto_sugestao(id_)
    if versoes:
        st.session_state[VERSAO] = versoes[-1]
    else:
        st.session_state.pop(VERSAO, None)
    st.session_state.pop(STATUS, None)
    st.session_state[DECISOES] = {}
    st.session_state["regras_carregadas_para"] = id_


def _carregar_versao(conjunto: str) -> None:
    versao = st.session_state.get(VERSAO)
    if versao:
        st.session_state[TEXTO] = regras.ler(conjunto, versao)
        st.session_state.pop(STATUS, None)


def _usar_sugestao(id_: str) -> None:
    st.session_state[TEXTO] = regras.texto_sugestao(id_)
    st.session_state[DECISOES] = {}
    st.session_state.pop(STATUS, None)


def _decidir(id_: str, item_id: str, acao: str) -> None:
    """Aceitar ou recusar uma chave/ligação inferida: muda o texto das regras em edição e marca o item."""
    funcao = regras.aceitar_item if acao == "aceito" else regras.recusar_item
    try:
        st.session_state[TEXTO] = funcao(st.session_state.get(TEXTO, ""), regras.sugestao(id_), item_id)
    except ErroContrato as erro:
        st.session_state[STATUS] = {"ok": False, "mensagem": str(erro)}
        return
    st.session_state.setdefault(DECISOES, {})[item_id] = acao
    st.session_state.pop(STATUS, None)


def _validar(id_: str) -> None:
    v = regras.validar(st.session_state.get(TEXTO, ""), id_)
    st.session_state[STATUS] = {"ok": v.ok, "mensagem": v.mensagem, "tabelas": v.tabelas,
                                "entre": v.regras_entre_tabelas}


def _aprovar(id_: str, conjunto: str) -> None:
    try:
        with st.spinner("Aprovando as regras e executando a verificação e a entrega…"):
            r = regras.aprovar(conjunto, st.session_state.get(TEXTO, ""), id_)
    except execucoes.ErroExecucao as erro:
        st.session_state[STATUS] = {"ok": False, "mensagem": str(erro)}
        return
    if not r.ok:
        st.session_state[STATUS] = {"ok": False, "mensagem": r.mensagem}
        return
    st.session_state["execucao_id"] = r.execucao
    st.session_state[STATUS] = {"ok": True, "mensagem": r.mensagem}
    st.session_state.pop("regras_carregadas_para", None)
    navegacao.ir_para("ocorrencias")


def faixa_status() -> None:
    status = st.session_state.get(STATUS)
    if not status:
        return
    if status["ok"]:
        partes = [status["mensagem"]]
        if "tabelas" in status:
            partes.append(textos.status_regras(status["tabelas"], status["entre"]))
        st.success(" · ".join(partes))
    else:
        st.error(f"Regras com erro: {status['mensagem']}")


ESTRUTURA = ("chave", "ligacao", "chave_ambigua", "ligacao_ambigua")

ROTULOS = {"chave": "Chave inferida", "ligacao": "Ligação inferida",
           "chave_ambigua": "Chave ambígua", "ligacao_ambigua": "Ligação ambígua"}


def _evidencia(item: dict) -> str:
    ev = item.get("evidencia") or {}
    partes = []
    if item["tipo"] == "chave":
        partes.append(textos.evidencia_chave(ev.get("linhas"), ev.get("valores_repetidos", 0), ev.get("nulos", 0)))
    elif item["tipo"] == "chave_ambigua":
        partes.append("única, mas citada por " + ", ".join(item.get("citada_por") or []) +
                      " (que também não tem chave): não virou regra")
    elif ev.get("correspondencia_pct") is not None:
        partes.append(f"{str(ev['correspondencia_pct']).replace('.', ',')}% dos valores achados no destino")
        if item["tipo"] == "ligacao_ambigua":
            partes.append("a origem tem mais de um destino possível: não virou regra")
    return " · ".join(partes)


def _item_de_estrutura(id_: str, numero: int, item: dict) -> None:
    if item["tipo"] in ("chave", "chave_ambigua"):
        o_que = f"{item['tabela']}.{', '.join(item['colunas'])}"
    else:
        o_que = f"{item['origem']} → {item['destino']}"
    situacao = item["situacao"]
    marca = {"aceito": '<span class="dqa-positivo">Aceito</span>',
             "recusado": '<span class="dqa-alerta">Recusado</span>', "pendente": ""}[situacao]
    c.html(f'<p class="dqa-revisar"><span class="dqa-observacao">{ROTULOS[item["tipo"]]}</span> · '
           f'{c.esc(o_que)} · {c.esc(_evidencia(item))} {marca}</p>')
    if modo.e_vitrine():
        return
    with st.container(horizontal=True, gap="small", key=f"regras_acoes_{numero}"):
        st.button("Aceitar", key=f"regras_aceitar_{numero}", on_click=_decidir,
                  args=(id_, item["id"], "aceito"), disabled=situacao == "aceito", width="content")
        st.button("Recusar", key=f"regras_recusar_{numero}", on_click=_decidir,
                  args=(id_, item["id"], "recusado"), disabled=situacao == "recusado", width="content")


def _item_de_limite(id_: str, numero: int, item: dict) -> None:
    """Limite inferido dos dados: alerta até confirmar como erro (Etapa 6B)."""
    situacao = item["situacao"]
    marca = {"aceito": '<span class="dqa-positivo">Confirmado como erro</span>',
             "recusado": '<span class="dqa-alerta">Mantido como alerta</span>',
             "pendente": '<span class="dqa-alerta">Alerta até confirmar</span>'}[situacao]
    c.html(f'<p class="dqa-revisar"><span class="dqa-observacao">Limite inferido</span> · '
           f'{c.esc(regras.resumo_limite(item))} {marca}</p>')
    if modo.e_vitrine():
        return
    # botões com a largura do texto (o rótulo inteiro, sem cortar); a CSS impede a quebra de linha
    with st.container(horizontal=True, gap="small", key=f"regras_limite_{numero}"):
        st.button("Confirmar como erro", key=f"regras_confirmar_{numero}", on_click=_decidir,
                  args=(id_, item["id"], "aceito"), disabled=situacao == "aceito", width="content")
        st.button("Manter como alerta", key=f"regras_manter_{numero}", on_click=_decidir,
                  args=(id_, item["id"], "recusado"), disabled=situacao == "recusado", width="content")


def coluna_sugestao(id_: str) -> None:
    with st.container(horizontal=True, vertical_alignment="center", key="regras_cab_sugestao"):
        c.titulo_secao("Sugestão automática", compacta=True)
        c.html('<p class="dqa-secao-info dqa-conjunto-pequeno">só leitura · gerada pelo perfil</p>')
    with st.container(key="regras_caixa_sugestao"):
        st.code(regras.texto_sugestao(id_), language="yaml", height=ALTURA_CAIXA, wrap_lines=True)
    itens = regras.para_revisar(regras.sugestao(id_), st.session_state.get(DECISOES))
    c.html('<p class="dqa-subsecao">Para revisar</p>')
    if not itens:
        st.caption("Nenhuma chave, ligação, limite, valor suspeito ou variante encontrado.")
    grupo_atual = None
    suspeitos = regras.suspeitos_agrupados(itens)
    for numero, item in enumerate(itens):
        grupo = regras.grupo_do_item(item["tipo"])
        if grupo != grupo_atual:
            grupo_atual = grupo
            c.html(f'<p class="dqa-grupo-revisar">{c.esc(grupo)}</p>')
        if item["tipo"] in ESTRUTURA:
            _item_de_estrutura(id_, numero, item)
            continue
        if item["tipo"] == "limite":
            _item_de_limite(id_, numero, item)
            continue
        onde = f"{item['tabela']}.{item['coluna']}"
        if item["tipo"] == "suspeito":
            pares = suspeitos.pop((item["tabela"], item["coluna"]), None)
            if pares:   # uma linha por coluna, no lugar do primeiro valor dela
                c.html(f'<p class="dqa-revisar"><span class="dqa-alerta">Suspeito</span> · {c.esc(onde)} · '
                       f'{c.esc(textos.suspeitos(pares))}</p>')
        else:
            c.html(f'<p class="dqa-revisar"><span class="dqa-observacao">Variante</span> · '
                   f'{c.esc(onde)}: <code>{c.esc(repr(item["valor"]))}</code> → '
                   f'<code>{c.esc(repr(item["canonico"]))}</code></p>')
    if not modo.e_vitrine():
        st.button("Usar sugestão como base", key="regras_usar_sugestao",
                  on_click=_usar_sugestao, args=(id_,))


def coluna_aprovadas(id_: str, conjunto: str) -> None:
    versoes = regras.versoes(conjunto)
    # o título, o conjunto (letra pequena) e o seletor de versão ficam na mesma linha; o seletor à direita
    with st.container(horizontal=True, vertical_alignment="center", key="regras_cab_aprovadas"):
        c.titulo_secao("Regras aprovadas", compacta=True)
        with st.container(key="regras_versao_grupo", horizontal_alignment="right"):
            c.html(f'<p class="dqa-secao-info dqa-conjunto-pequeno">conjunto {c.esc(conjunto)}</p>')
            if versoes:
                ultima = versoes[-1]
                st.selectbox("Versão", options=list(reversed(versoes)), key=VERSAO,
                             format_func=lambda v: f"Versão {v} · atual" if v == ultima else f"Versão {v}",
                             on_change=_carregar_versao, args=(conjunto,), width=190,
                             label_visibility="collapsed")
            else:
                c.html('<p class="dqa-secao-info dqa-conjunto-pequeno">nenhuma versão aprovada ainda: '
                       'a primeira aprovação grava a versão 1</p>')
    st.text_area("Regras em YAML", key=TEXTO, height=ALTURA_CAIXA, label_visibility="collapsed")
    diferencas = regras.diferencas_texto(id_, st.session_state.get(TEXTO, ""))
    c.html('<p class="dqa-subsecao">Diferenças em relação à sugestão</p>')
    if diferencas is None:
        st.caption("O texto não é um YAML válido: valide para ver o erro.")
    elif not diferencas:
        st.caption("Igual à sugestão.")
    else:
        c.html('<ul class="dqa-lista">' + "".join(f"<li>{c.esc(d)}</li>" for d in diferencas) + "</ul>")


def coluna_aplicadas(id_: str, conjunto: str) -> None:
    """Modo vitrine: as regras que a execução aplicou, só para ler (sem edição, versão ou aprovação)."""
    texto = execucoes.texto_regras(id_) or ""
    c.titulo_secao("Regras aplicadas", compacta=True)
    c.html(f'<p class="dqa-secao-info dqa-conjunto-pequeno">conjunto {c.esc(conjunto)} · só leitura</p>')
    with st.container(key="regras_caixa_aplicadas"):
        st.code(texto or "# esta execução não guardou as regras", language="yaml", height=ALTURA_CAIXA,
                wrap_lines=True)
    diferencas = regras.diferencas_texto(id_, texto) if texto else None
    c.html('<p class="dqa-subsecao">Diferenças em relação à sugestão</p>')
    if diferencas is None:
        st.caption("Sem regras guardadas para comparar.")
    elif not diferencas:
        st.caption("Igual à sugestão: as regras sugeridas foram aceitas sem edição.")
    else:
        c.html('<ul class="dqa-lista">' + "".join(f"<li>{c.esc(d)}</li>" for d in diferencas) + "</ul>")


id_analise = _analise_atual()
cabecalho, acoes = st.columns([3, 2], vertical_alignment="bottom")
with cabecalho:
    c.cabecalho_tela("Passo 2 de 4", "Regras")

if id_analise is None:
    st.info("Nenhuma análise ainda: envie os arquivos na Análise para receber a sugestão de regras.")
    if st.button("Ir para a Análise →", key="regras_ir_analise"):
        navegacao.ir_para("analise")
else:
    conjunto_atual = execucoes.carregar(id_analise)["conjunto"]
    if modo.e_vitrine():   # só leitura: sem validar, aprovar, editar nem escolher versão
        esquerda, direita = st.columns(2, gap="large")
        with esquerda:
            coluna_sugestao(id_analise)
        with direita:
            coluna_aplicadas(id_analise, conjunto_atual)
        c.rodape()
        st.stop()
    _preparar(id_analise, conjunto_atual)
    with acoes:
        validar_col, aprovar_col = st.columns(2)
        with validar_col:
            validar = st.button("Validar", key="regras_validar", width="stretch")
        with aprovar_col:
            aprovar = st.button("Aprovar e executar →", type="primary", key="regras_aprovar",
                                width="stretch")
    if validar:
        _validar(id_analise)
    if aprovar:
        _aprovar(id_analise, conjunto_atual)
    faixa_status()
    esquerda, direita = st.columns(2, gap="large")
    with esquerda:
        coluna_sugestao(id_analise)
    with direita:
        coluna_aprovadas(id_analise, conjunto_atual)
c.rodape()
