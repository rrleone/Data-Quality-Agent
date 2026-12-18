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
