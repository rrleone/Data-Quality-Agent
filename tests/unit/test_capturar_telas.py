"""Só a parte pura de scripts/capturar_telas.py (o navegador é conferido rodando o script)."""
import importlib.util
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("capturar_telas", RAIZ / "scripts" / "capturar_telas.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_todas_as_telas_tem_url_rotulo_e_expectativa():
    for tela in mod.TELAS:
        assert tela in mod.URLS and tela in mod.ROTULOS
        assert "sem" in mod.esperado_da_tela(tela)


def test_expectativas_dos_textos_novos():
    assert "autoverificação" in mod.esperado_da_tela("inicio")["texto"]
    assert "Formato" in mod.esperado_da_tela("analise", True)["texto"]
    assert "Suspeito" in mod.esperado_da_tela("regras")["texto"]


def test_as_tres_resolucoes_pedidas():
    assert mod.RESOLUCOES == ((1280, 1024), (1440, 780), (1920, 1080))


def test_saida_dentro_do_projeto_e_recusada(tmp_path):
    import pytest
    with pytest.raises(SystemExit):
        mod.main(["--saida", str(RAIZ / "capturas")])


def test_preparar_dados_copia_so_o_pedido(tmp_path, monkeypatch):
    origem = tmp_path / "raiz" / "data" / "execucoes" / "abc"
    origem.mkdir(parents=True)
    (origem / "execucao.json").write_text(json.dumps({"status": "tratada"}))
    monkeypatch.setattr(mod, "RAIZ", tmp_path / "raiz")
    destino = tmp_path / "dados"
    assert mod.preparar_dados(destino, ["abc"]) == ["abc"]
    assert (destino / "execucoes" / "abc" / "execucao.json").is_file()


def test_tema_do_projeto_e_escuro():
    import tomllib
    tema = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    assert tema["base"] == "dark"
    cor = tema["backgroundColor"].lstrip("#")
    r, g, b = (int(cor[i:i + 2], 16) for i in (0, 2, 4))
    assert 0.2126 * r + 0.7152 * g + 0.0722 * b < 60      # fundo escuro, não o branco padrão
    assert "light" not in tema                            # nenhum tema claro concorrente


def test_o_app_sobe_a_partir_da_raiz_para_achar_o_config_toml():
    """O Streamlit procura .streamlit/config.toml no diretório de onde roda. Fora da raiz o app abre com o tema
    padrão (claro no esquema claro do navegador): foi o que fez as capturas parecerem ter texto apagado."""
    fonte = (RAIZ / "scripts" / "capturar_telas.py").read_text(encoding="utf-8")
    assert "cwd=RAIZ, env=env" in fonte
    assert (RAIZ / ".streamlit" / "config.toml").is_file()


def test_css_reduz_selo_e_cartao_de_desempenho_em_tela_estreita():
    """A 1280 px o selo (Início) e o cartão de volume (Sobre) quebravam em 2 linhas com as fontes do tema."""
    css = (RAIZ / "app" / "ui" / "estilo.css").read_text(encoding="utf-8")
    bloco = css[css.index("@media (max-width: 1366px)"):]
    bloco = bloco[:bloco.index("}\n") + 2] if "}\n" in bloco else bloco
    assert ".dqa-evidencia-frase" in bloco and ".dqa-diferencial-texto" in bloco


def test_sobre_nao_exige_uma_linha_no_texto_do_volume():
    """6C: o cartão de volume ganhou a frase "o motor roda no seu computador" (3 a 4 linhas); o que cabe em
    uma linha é o valor ("8,9 min"). O estouro do cartão é medido à parte (sem transbordo)."""
    uma_linha = mod.esperado_da_tela("sobre")["uma_linha"]
    assert (".dqa-diferencial-texto", "autoverificação") not in uma_linha
    assert (".dqa-diferencial-valor", "8,9") in uma_linha


def test_medicao_de_ponto_zero_ignora_a_versao_da_licenca_do_credito():
    import re
    padroes = mod.esperado_da_tela("inicio")["sem"]
    ponto_zero = padroes[0]
    assert not re.search(ponto_zero, "Dados: Olist, CC BY-NC-SA 4.0. Relatório")
    assert not re.search(ponto_zero, "CC BY-NC-SA 4.0")
    assert re.search(ponto_zero, "tempo 8.0 min")


def test_entrega_mede_que_a_tabela_por_tabela_nao_rola_na_horizontal():
    assert ".dqa-painel-tabela" in mod.esperado_da_tela("entrega")["sem_rolagem"]


def test_inicio_mede_o_respiro_acima_da_faixa_de_demonstracao():
    assert (".dqa-demonstracao", 12) in mod.esperado_da_tela("inicio")["respiro_acima"]


def test_regras_mede_que_o_rotulo_pequeno_nao_sai_cortado():
    assert ".dqa-conjunto-pequeno" in mod.esperado_da_tela("regras")["sem_rolagem"]


def test_regras_mede_que_o_rotulo_quebra_em_no_maximo_duas_linhas():
    assert (".dqa-conjunto-pequeno", "gerada pelo perfil", 2) in mod.esperado_da_tela("regras")["ate_linhas"]


# ---- 5d, B1: o streamlit.log nunca é gravado na pasta de dados nem dentro do projeto ----
class _ProcFalso:
    def terminate(self): pass
    def wait(self, timeout=None): return 0
    def kill(self): pass


class _RespostaOk:
    status = 200


def _app_falso(monkeypatch):
    chamadas = {}

    def popen(cmd, **kw):
        chamadas["cmd"], chamadas["kw"] = cmd, kw
        return _ProcFalso()

    monkeypatch.setattr(mod.subprocess, "Popen", popen)
    monkeypatch.setattr(mod.urllib.request, "urlopen", lambda *a, **k: _RespostaOk())
    return chamadas


def test_log_vai_para_log_dir_e_nao_para_a_pasta_de_dados(tmp_path, monkeypatch):
    _app_falso(monkeypatch)
    dados, logs = tmp_path / "dados", tmp_path / "logs"
    dados.mkdir()
    with mod.subir_app(dados, 8999, log_dir=logs) as base:
        assert base == "http://localhost:8999"
    assert (logs / "streamlit.log").is_file()
    assert not (dados / "streamlit.log").exists()
    assert list(dados.iterdir()) == []


def test_sem_log_dir_usa_pasta_temporaria_fora_de_dados_e_do_projeto(tmp_path, monkeypatch):
    chamadas = _app_falso(monkeypatch)
    dados = tmp_path / "dados"
    dados.mkdir()
    with mod.subir_app(dados, 8999):
        pass
    assert not (dados / "streamlit.log").exists()
    log = Path(chamadas["kw"]["stdout"].name)
    assert log.name == "streamlit.log" and log.is_file()
    assert RAIZ not in log.resolve().parents and dados.resolve() not in log.resolve().parents
    assert chamadas["kw"]["env"]["DQA_DADOS"] == str(dados)


def test_log_dir_dentro_do_projeto_e_recusado(tmp_path, monkeypatch):
    import pytest
    _app_falso(monkeypatch)
    with pytest.raises(ValueError, match="fora do projeto"):
        with mod.subir_app(tmp_path, 8999, log_dir=RAIZ / "vitrine"):
            pass
    assert not (RAIZ / "vitrine" / "streamlit.log").exists()


# ---- 5d, B2 a B5: --url, texto ao lado da imagem, viewport exato, app dormindo ----
import contextlib

import pytest

SONO = ("Zzzz\n\nThis app has gone to sleep due to inactivity. Would you like to wake it back up?\n\n"
        "Yes, get this app back up!\n\nIf you believe this is a bug, please contact us.")


class _Loc:
    def __init__(self, pagina, seletor):
        self.pagina, self.seletor = pagina, seletor

    def count(self):
        return 1 if self.seletor in self.pagina.presentes else 0


class _Frame:
    def __init__(self, url="https://app.exemplo/~/+/", presentes=()):
        self.url, self.presentes = url, set(presentes)

    def locator(self, seletor):
        return _Loc(self, seletor)


class _Pagina(_Frame):
    """Página falsa que registra o que foi chamado (nada de navegador)."""

    def __init__(self, texto="", presentes=('[data-testid="stMain"]',), frames=(), js_texto="TEXTO DA TELA"):
        super().__init__("https://app.exemplo/", presentes)
        self.texto, self.js_texto, self.chamadas = texto, js_texto, []
        self.main_frame = _Frame("https://app.exemplo/")
        self.frames = [self.main_frame, *frames]

    def goto(self, url, **kw): self.chamadas.append(("goto", url))
    def inner_text(self, seletor, **kw): return self.texto
    def click(self, *a, **kw): self.chamadas.append(("click", a))
    def wait_for_function(self, *a, **kw): return None
    def wait_for_timeout(self, ms): return None
    def wait_for_selector(self, *a, **kw): return None
    def evaluate(self, js, arg=None): return self.js_texto

    def screenshot(self, path, full_page=False, **kw):
        self.chamadas.append(("screenshot", full_page))
        Path(path).write_bytes(b"png")


def test_app_dormindo_para_com_mensagem_clara_e_sem_clicar():
    pagina = _Pagina(texto=SONO, presentes=())
    with pytest.raises(mod.AppDormindo, match="hibernando"):
        mod.verificar_acordado(pagina)
    assert not [c for c in pagina.chamadas if c[0] == "click"]


def test_abrir_tela_com_app_dormindo_levanta_antes_de_esperar_o_app():
    pagina = _Pagina(texto=SONO, presentes=())
    with pytest.raises(mod.AppDormindo):
        mod.abrir_tela(pagina, "https://app.exemplo", "inicio")
    assert ("goto", "https://app.exemplo/") in pagina.chamadas
    assert not [c for c in pagina.chamadas if c[0] == "click"]


def test_app_acordado_passa_e_o_texto_de_outra_pagina_nao_aciona_o_aviso():
    mod.verificar_acordado(_Pagina(texto="Início Análise Regras sono leve"))
    mod.verificar_acordado(_Pagina(texto="", presentes=()), espera_ms=0)       # nada achado: segue, as esperas falham depois


def test_escopo_e_a_pagina_quando_o_app_esta_nela():
    pagina = _Pagina()
    assert mod.escopo(pagina) is pagina


def test_escopo_e_o_iframe_quando_o_app_roda_dentro_de_um_iframe():
    iframe = _Frame("https://app.exemplo/~/+/", presentes=('[data-testid="stMain"]',))
    pagina = _Pagina(presentes=(), frames=[iframe])
    assert mod.escopo(pagina) is iframe


def test_escopo_sem_app_nem_iframe_diz_quais_frames_viu():
    pagina = _Pagina(presentes=(), frames=[_Frame("https://outro.exemplo/embed")])
    with pytest.raises(RuntimeError, match="https://outro.exemplo/embed"):
        mod.escopo(pagina, espera_ms=0)


def test_capturar_grava_png_do_viewport_e_txt_ao_lado(tmp_path):
    pagina = _Pagina(js_texto="BARRA LATERAL\n\nCONTEÚDO PRINCIPAL")
    png = mod.capturar(pagina, tmp_path / "1280x1024" / "inicio.png")
    assert png.read_bytes() == b"png"
    assert ("screenshot", False) in pagina.chamadas
    assert (tmp_path / "1280x1024" / "inicio.txt").read_text(encoding="utf-8") == "BARRA LATERAL\n\nCONTEÚDO PRINCIPAL"


def test_capturar_pagina_inteira_so_quando_pedido(tmp_path):
    pagina = _Pagina()
    mod.capturar(pagina, tmp_path / "a.png", pagina_inteira=True)
    assert ("screenshot", True) in pagina.chamadas


def test_texto_da_tela_pega_barra_lateral_e_conteudo_principal():
    assert "stSidebar" in mod.JS_TEXTO_TELA and "stMain" in mod.JS_TEXTO_TELA


def test_upload_sem_o_campo_falha_com_mensagem(tmp_path):
    with pytest.raises(RuntimeError, match="campo de upload"):
        mod.fazer_upload(_Pagina(), [tmp_path / "t.csv"])


def test_visitar_analise_com_upload_chama_o_upload(monkeypatch, tmp_path):
    chamadas = []
    monkeypatch.setattr(mod, "abrir_tela", lambda *a, **k: chamadas.append("abrir"))
    monkeypatch.setattr(mod, "fazer_upload", lambda p, arqs, **k: chamadas.append("upload"))
    mod.visitar(_Pagina(), "http://x", "analise", com_upload=True, material=[tmp_path / "t.csv"])
    assert chamadas == ["abrir", "upload"]


def test_visitar_analise_sem_upload_nunca_envia_arquivo(monkeypatch):
    chamadas = []
    monkeypatch.setattr(mod, "abrir_tela", lambda *a, **k: chamadas.append("abrir"))
    monkeypatch.setattr(mod, "fazer_upload", lambda *a, **k: chamadas.append("upload"))
    mod.visitar(_Pagina(), "http://x", "analise", com_upload=False, material=[])
    assert chamadas == ["abrir"]


def _main_falso(monkeypatch, tmp_path):
    visto = {"matriz": None, "subiu": []}

    @contextlib.contextmanager
    def subir(dados, porta=8765, espera_s=60, log_dir=None):
        visto["subiu"].append((Path(dados), porta, log_dir))
        yield f"http://localhost:{porta}"

    def matriz(base, saida, resolucoes=mod.RESOLUCOES, telas=mod.TELAS, esquema="dark", **kw):
        visto["matriz"] = (base, kw)
        kw.get("info", {}).setdefault("escopo", "https://app.exemplo/~/+/")
        return []

    monkeypatch.setattr(mod, "subir_app", subir)
    monkeypatch.setattr(mod, "rodar_matriz", matriz)
    monkeypatch.setattr(mod, "preparar_dados", lambda destino, ids=None: [])
    return visto


def test_com_url_nao_sobe_app_e_a_url_chega_a_matriz(monkeypatch, tmp_path):
    visto = _main_falso(monkeypatch, tmp_path)
    saida = tmp_path / "caps"
    assert mod.main(["--saida", str(saida), "--url", "https://vitrine.exemplo/"]) == 0
    assert visto["subiu"] == []
    base, kw = visto["matriz"]
    assert base == "https://vitrine.exemplo" and kw["com_upload"] is False
    resumo = json.loads((saida / "resumo_captura.json").read_text(encoding="utf-8"))
    assert resumo["url"] == "https://vitrine.exemplo" and resumo["log"] is None
    assert resumo["escopo"] == "https://app.exemplo/~/+/"


def test_url_nao_combina_com_porta_dados_ou_execucoes(monkeypatch, tmp_path, capsys):
    _main_falso(monkeypatch, tmp_path)
    for extra in (["--porta", "9000"], ["--dados", str(tmp_path)], ["--execucoes", "abc"]):
        with pytest.raises(SystemExit) as saiu:
            mod.main(["--saida", str(tmp_path / "c"), "--url", "https://v.exemplo", *extra])
        assert saiu.value.code == 2
        erro = capsys.readouterr().err
        assert "--url não combina" in erro and "unrecognized" not in erro      # a regra, não o argparse recusando --url


def test_sem_url_sobe_o_app_com_log_na_saida_e_exige_o_upload(monkeypatch, tmp_path):
    visto = _main_falso(monkeypatch, tmp_path)
    saida = tmp_path / "caps"
    assert mod.main(["--saida", str(saida)]) == 0
    (dados, porta, log_dir), = visto["subiu"]
    assert log_dir == saida.resolve() and dados == saida.resolve() / "_dados"
    base, kw = visto["matriz"]
    assert base == f"http://localhost:{porta}" and kw["com_upload"] is True
    resumo = json.loads((saida / "resumo_captura.json").read_text(encoding="utf-8"))
    assert resumo["log"] == str(saida.resolve() / "streamlit.log")


def _navegador_ou_pula():
    pw = pytest.importorskip("playwright.sync_api")
    ctx = pw.sync_playwright().start()
    try:
        return ctx, ctx.chromium.launch()
    except Exception as e:                      # chromium não instalado
        ctx.stop()
        pytest.skip(f"sem navegador: {e}")


@pytest.mark.parametrize("largura,altura", mod.RESOLUCOES)
def test_imagem_tem_exatamente_a_resolucao_pedida(tmp_path, largura, altura):
    from PIL import Image
    ctx, navegador = _navegador_ou_pula()
    try:
        pagina = navegador.new_page(viewport={"width": largura, "height": altura})
        pagina.set_content(
            '<div data-testid="stSidebar">Menu lateral</div><div data-testid="stMain">'
            '<p>Conteúdo principal</p><div style="height:5000px">alto</div></div>')
        png = mod.capturar(pagina, tmp_path / f"{largura}x{altura}.png")
        with Image.open(png) as img:
            assert img.size == (largura, altura)
        texto = png.with_suffix(".txt").read_text(encoding="utf-8")
        assert "Menu lateral" in texto and "Conteúdo principal" in texto
    finally:
        navegador.close()
        ctx.stop()
