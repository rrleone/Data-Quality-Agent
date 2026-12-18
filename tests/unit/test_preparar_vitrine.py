"""scripts/preparar_vitrine.py: copia uma execução para vitrine/execucoes/<id>/ sem clean/ e sem entrada/."""
import importlib.util
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("preparar_vitrine", RAIZ / "scripts" / "preparar_vitrine.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ID = "8a9e3107-f0ba-4b4b-ae32-e11d5ce60c6a"


def _execucao(raiz: Path, id_: str = ID, status: str = "tratada") -> Path:
    pasta = raiz / id_
    for sub in ("saida/clean", "saida/quarantine", "saida/report", "entrada"):
        (pasta / sub).mkdir(parents=True)
    (pasta / "saida/clean/t.csv").write_text("a\n1\n", encoding="utf-8")
    (pasta / "entrada/t.csv").write_text("a\n1\n", encoding="utf-8")
    (pasta / "saida/quarantine/t.csv").write_text("a\n2\n", encoding="utf-8")
    (pasta / "saida/report/auditoria.csv").write_text("x\n", encoding="utf-8")
    for nome in ("relatorio.json", "regras.yaml", "contrato_sugerido.yaml", "invariantes.json"):
        (pasta / nome).write_text("{}", encoding="utf-8")
    (pasta / "execucao.json").write_text(json.dumps({"id": id_, "status": status}), encoding="utf-8")
    return pasta


def test_copia_sem_clean_e_sem_entrada(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    _execucao(origem)
    r = mod.preparar(ID, origem, destino)
    copiada = destino / ID
    assert (copiada / "execucao.json").is_file() and (copiada / "saida/quarantine/t.csv").is_file()
    assert (copiada / "saida/report/auditoria.csv").is_file() and (copiada / "regras.yaml").is_file()
    assert not (copiada / "saida/clean").exists() and not (copiada / "entrada").exists()
    assert (origem / ID / "saida/clean/t.csv").is_file()          # a origem não é tocada
    assert r["bytes"] == sum(p.stat().st_size for p in copiada.rglob("*") if p.is_file())
    assert r["omitidos"] == ["entrada", "saida/clean"]


def test_recusa_id_invalido_inexistente_ou_nao_concluida(tmp_path):
    origem, destino = tmp_path / "e", tmp_path / "v"
    with pytest.raises(ValueError):
        mod.preparar("../x", origem, destino)
    with pytest.raises(FileNotFoundError):
        mod.preparar(ID, origem, destino)
    _execucao(origem, status="em_execucao")
    with pytest.raises(ValueError):
        mod.preparar(ID, origem, destino)


def test_nao_sobrescreve_destino_existente(tmp_path):
    origem, destino = tmp_path / "e", tmp_path / "v"
    _execucao(origem)
    mod.preparar(ID, origem, destino)
    with pytest.raises(FileExistsError):
        mod.preparar(ID, origem, destino)


def test_tamanho_legivel():
    assert mod.tamanho_legivel(512) == "512 B"
    assert mod.tamanho_legivel(2048) == "2,0 KB"
    assert mod.tamanho_legivel(5 * 1024 * 1024) == "5,0 MB"


# ---------------------------------------------------------------- caminhos absolutos (6C, passo 5a)
ABS = "/Users/fulano/Meus Dados/analise/contrato_sugerido.yaml"
WIN = "C:\\dados\\analise\\contrato_sugerido.yaml"


def _com_caminhos(raiz: Path) -> Path:
    pasta = _execucao(raiz)
    rel = {"metadados_execucao": {"contrato": ABS, "execution_id": ID, "total_arquivos_processados": 3},
           "resultados_consolidados": {"detalhes": [{"linha": 1, "regra": "r"}, {"linha": 2, "regra": "r"}],
                                       "totais": {"erros": 2, "alertas": 0}},
           "descricao": "divisão 100/200 e ./relativo/x e https://exemplo.org/a"}
    (pasta / "relatorio.json").write_text(json.dumps(rel, ensure_ascii=False, indent=2), encoding="utf-8")
    (pasta / "contrato_sugerido.yaml").write_text("tabelas: {}\n", encoding="utf-8")
    (pasta / "saida/report/resumo_tratamento.json").write_text(
        json.dumps({"contrato": WIN, "totais": {"clean": 10, "quarentena": 4}}, indent=2) + "\n", encoding="utf-8")
    (pasta / "execucao.json").write_text(
        json.dumps({"id": ID, "status": "tratada", "totais": {"linhas": 14, "erros": 2}}, indent=2), encoding="utf-8")
    return pasta


def _textos(pasta: Path):
    return [(p, p.read_text(encoding="utf-8")) for p in pasta.rglob("*") if p.is_file() and p.suffix in (".json", ".yaml", ".csv")]


def test_reescreve_caminho_absoluto_so_na_copia(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    pasta = _com_caminhos(origem)
    antes = {p: p.read_bytes() for p in pasta.rglob("*") if p.is_file()}
    r = mod.preparar(ID, origem, destino)
    copiada = destino / ID
    # a origem não muda um byte
    assert {p: p.read_bytes() for p in pasta.rglob("*") if p.is_file()} == antes
    # na cópia, os campos de caminho ficam relativos à pasta da execução
    assert json.loads((copiada / "relatorio.json").read_text(encoding="utf-8"))["metadados_execucao"]["contrato"] == "contrato_sugerido.yaml"
    assert json.loads((copiada / "saida/report/resumo_tratamento.json").read_text(encoding="utf-8"))["contrato"] == "contrato_sugerido.yaml"
    for _, texto in _textos(copiada):
        assert "/Users/" not in texto and "/Volumes/" not in texto and "C:\\" not in texto
    assert sorted(r["campos_reescritos"]) == ["relatorio.json:metadados_execucao.contrato", "saida/report/resumo_tratamento.json:contrato"]


def test_totais_e_contagens_identicos_antes_e_depois(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    pasta = _com_caminhos(origem)
    mod.preparar(ID, origem, destino)
    copiada = destino / ID
    for nome in ("relatorio.json", "saida/report/resumo_tratamento.json", "execucao.json"):
        a = json.loads((pasta / nome).read_text(encoding="utf-8"))
        b = json.loads((copiada / nome).read_text(encoding="utf-8"))
        for d in (a, b):                                   # só o campo de caminho pode diferir
            d.get("metadados_execucao", {}).pop("contrato", None)
            d.pop("contrato", None)
        assert a == b, nome
    rel = json.loads((copiada / "relatorio.json").read_text(encoding="utf-8"))
    assert len(rel["resultados_consolidados"]["detalhes"]) == 2 and rel["resultados_consolidados"]["totais"] == {"erros": 2, "alertas": 0}
    assert json.loads((copiada / "execucao.json").read_text(encoding="utf-8"))["totais"] == {"linhas": 14, "erros": 2}
    # arquivo sem caminho absoluto sai byte a byte igual
    assert (copiada / "execucao.json").read_bytes() == (pasta / "execucao.json").read_bytes()


def test_valor_que_nao_e_caminho_absoluto_nao_muda(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    _com_caminhos(origem)
    mod.preparar(ID, origem, destino)
    rel = json.loads((destino / ID / "relatorio.json").read_text(encoding="utf-8"))
    assert rel["descricao"] == "divisão 100/200 e ./relativo/x e https://exemplo.org/a"


def test_recusa_e_nao_deixa_copia_se_sobra_caminho_da_maquina_em_texto(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    pasta = _com_caminhos(origem)
    (pasta / "regras.yaml").write_text("fonte: /Users/fulano/x.csv\n", encoding="utf-8")
    with pytest.raises(ValueError, match="caminho"):
        mod.preparar(ID, origem, destino)
    assert not (destino / ID).exists()


def test_recusa_caminho_windows_que_sobra_em_texto(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    pasta = _com_caminhos(origem)
    (pasta / "regras.yaml").write_text("fonte: C:\\dados\\x.csv\n", encoding="utf-8")
    with pytest.raises(ValueError, match="caminho"):
        mod.preparar(ID, origem, destino)
    assert not (destino / ID).exists()


def test_saida_da_linha_de_comando_nao_mostra_caminho_da_maquina(tmp_path, capsys):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    _com_caminhos(origem)
    assert mod.main(["--execucao", ID, "--origem", str(origem), "--destino", str(destino)]) == 0
    saida = capsys.readouterr().out
    assert str(tmp_path) not in saida and "/Users/" not in saida
    assert "relatorio.json:metadados_execucao.contrato" in saida


def test_texto_com_quebra_de_linha_escapada_nao_e_confundido_com_unidade_windows(tmp_path):
    origem, destino = tmp_path / "execucoes", tmp_path / "vitrine" / "execucoes"
    pasta = _com_caminhos(origem)
    (pasta / "regras.yaml").write_text('aviso: "Erro:\\nverifique"\n', encoding="utf-8")   # o:\nverifique no texto
    mod.preparar(ID, origem, destino)
    assert (destino / ID / "regras.yaml").is_file()
