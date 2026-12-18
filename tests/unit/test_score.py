"""Testes do placar (scripts/score.py) com dados sintéticos."""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCORE = RAIZ / "scripts" / "score.py"

GABARITO = (
    "tabela,linha,coluna,tipo,categoria,valor_injetado,esperado\n"
    "t1,0,a,erro_a,faixa,-1,x\n"
    "t1,1,b,erro_b,dominio,zz,x\n"
)


def _detalhe(registro, coluna, regra, classificacao="violacao"):
    return {"tabela": "t1", "registro": registro, "coluna": coluna,
            "regra": regra, "classificacao": classificacao}


def _rodar(tmp_path, detalhes, baseline=None, salvar=False):
    gab = tmp_path / "gabarito.csv"
    gab.write_text(GABARITO, encoding="utf-8")
    rel = tmp_path / "rel.json"
    rel.write_text(json.dumps({"resultados_consolidados": {"detalhes": detalhes}}),
                   encoding="utf-8")
    args = [sys.executable, str(SCORE), "--gabarito", str(gab), "--relatorio", str(rel)]
    saida = tmp_path / "placar.json"
    if salvar:
        args += ["--salvar", str(saida)]
    if baseline is not None:
        base = tmp_path / "base.json"
        base.write_text(json.dumps(baseline), encoding="utf-8")
        args += ["--baseline", str(base)]
    proc = subprocess.run(args, capture_output=True, text=True)
    placar = json.loads(saida.read_text(encoding="utf-8")) if salvar else None
    return proc, placar


def _base(recall=0.5, precisao=1.0, obs=None):
    return {"recall": recall, "precisao": precisao,
            "por_categoria": {"faixa": {"detectado": 1}},
            "observacoes_por_regra": obs if obs is not None else {}}


def test_observacao_com_linha_nao_conta_como_falso_positivo(tmp_path):
    detalhes = [
        _detalhe(1, "a", "min"),                       # acerta t1 linha 0
        _detalhe(5, "c", "ordem_datas", "observacao"),  # fora do gabarito
        _detalhe(6, "c", "ordem_datas", "observacao"),
    ]
    proc, placar = _rodar(tmp_path, detalhes, salvar=True)
    assert placar["falsos_positivos"] == 0
    assert placar["precisao"] == 1.0
    assert placar["detectados"] == 1
    assert placar["observacoes_por_regra"] == {"ordem_datas": 2}
    assert "fora do placar" in proc.stdout


def test_observacao_na_celula_do_gabarito_nao_conta_como_deteccao(tmp_path):
    detalhes = [_detalhe(2, "b", "fora_do_dominio", "observacao")]
    _, placar = _rodar(tmp_path, detalhes, salvar=True)
    assert placar["detectados"] == 0


def test_alerta_conta_como_deteccao(tmp_path):
    detalhes = [_detalhe(2, "b", "padronizacao", "alerta")]
    _, placar = _rodar(tmp_path, detalhes, salvar=True)
    assert placar["detectados"] == 1


def test_baseline_igual_sai_com_zero(tmp_path):
    proc, _ = _rodar(tmp_path, [_detalhe(1, "a", "min")], baseline=_base())
    assert proc.returncode == 0, proc.stdout
    assert "AVISO" not in proc.stdout


def test_baseline_sem_campo_de_observacoes_equivale_a_vazio(tmp_path):
    base = _base()
    del base["observacoes_por_regra"]
    proc, _ = _rodar(tmp_path, [_detalhe(1, "a", "min")], baseline=base)
    assert proc.returncode == 0, proc.stdout


def test_mudanca_nas_observacoes_gera_aviso_com_codigo_3(tmp_path):
    detalhes = [_detalhe(1, "a", "min"), _detalhe(5, "c", "ordem", "observacao")]
    proc, _ = _rodar(tmp_path, detalhes, baseline=_base(obs={"outra": 4}))
    assert proc.returncode == 3, proc.stdout
    assert "AVISO" in proc.stdout
    assert "ordem" in proc.stdout and "outra" in proc.stdout


def test_regressao_tem_prioridade_sobre_aviso(tmp_path):
    detalhes = [_detalhe(5, "c", "ordem", "observacao")]
    proc, _ = _rodar(tmp_path, detalhes, baseline=_base())
    assert proc.returncode == 1, proc.stdout
    assert "REGRESSAO" in proc.stdout
