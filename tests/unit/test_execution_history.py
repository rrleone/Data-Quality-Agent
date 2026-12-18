
import json
import pytest

from src.monitoring import execution_history


@pytest.fixture
def historico_temporario(tmp_path, monkeypatch):
    history_dir = tmp_path / "historico"
    history_dir.mkdir()

    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        history_dir,
    )

    def criar_relatorio(
        execution_id,
        total_ocorrencias,
        total_regras,
        total_tabelas,
        duracao,
        data_inicio,
    ):
        relatorio = {
            "metadados_execucao": {
                "execution_id": execution_id,
                "data_inicio": data_inicio,
                "data_fim": data_inicio,
                "duracao_segundos": duracao,
                "status": "concluido",
                "total_arquivos_processados": 2,
                "arquivos_processados": ["clientes.csv", "pedidos.xlsx"],
            },
            "resultados_consolidados": {
                "resumo": {
                    "total_ocorrencias": total_ocorrencias,
                    "total_regras_violadas": total_regras,
                    "total_tabelas_com_violacoes": total_tabelas,
                }
            },
        }

        arquivo = (
            history_dir
            / f"relatorio_data_quality_{execution_id}.json"
        )

        arquivo.write_text(
            json.dumps(relatorio),
            encoding="utf-8",
        )

        return relatorio

    return criar_relatorio


def test_lista_execucoes(historico_temporario):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )
    historico_temporario(
        "exec-002", 5, 4, 1, 0.10, "2026-11-21T11:00:00"
    )

    execucoes = execution_history.listar_execucoes()

    assert len(execucoes) == 2
    assert execucoes[0]["execution_id"] == "exec-002"
    assert execucoes[1]["execution_id"] == "exec-001"


def test_lista_vazia_quando_nao_existirem_relatorios(
    tmp_path,
    monkeypatch,
):
    history_dir = tmp_path / "historico_vazio"
    history_dir.mkdir()

    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        history_dir,
    )

    assert execution_history.listar_execucoes() == []


def test_ignora_relatorio_sem_execution_id(
    historico_temporario,
):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )

    arquivo_invalido = (
        execution_history.HISTORY_DIR
        / "relatorio_data_quality_sem_id.json"
    )

    arquivo_invalido.write_text(
        json.dumps({"metadados_execucao": {}}),
        encoding="utf-8",
    )

    execucoes = execution_history.listar_execucoes()

    assert len(execucoes) == 1
    assert execucoes[0]["execution_id"] == "exec-001"


def test_ignora_json_corrompido(historico_temporario):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )

    arquivo_corrompido = (
        execution_history.HISTORY_DIR
        / "relatorio_data_quality_corrompido.json"
    )

    arquivo_corrompido.write_text(
        "{json inválido",
        encoding="utf-8",
    )

    assert len(execution_history.listar_execucoes()) == 1


def test_obtem_execucao_por_id(historico_temporario):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )

    resultado = execution_history.obter_execucao("exec-001")

    assert resultado["metadados_execucao"]["execution_id"] == "exec-001"


def test_rejeita_execution_id_invalido():
    with pytest.raises(ValueError):
        execution_history.obter_execucao("")

    with pytest.raises(ValueError):
        execution_history.obter_execucao(None)


def test_execucao_inexistente():
    with pytest.raises(FileNotFoundError):
        execution_history.obter_execucao("nao-existe")


def test_compara_duas_execucoes(historico_temporario):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )
    historico_temporario(
        "exec-002", 5, 4, 1, 0.10, "2026-11-21T11:00:00"
    )

    resultado = execution_history.comparar_execucoes(
        "exec-001",
        "exec-002",
    )

    comparacao = resultado["comparacao"]

    assert resultado["execucao_1"] == "exec-001"
    assert resultado["execucao_2"] == "exec-002"

    assert comparacao["total_ocorrencias"]["diferenca"] == -5
    assert comparacao["total_regras_violadas"]["diferenca"] == -4
    assert comparacao["total_tabelas_com_violacoes"]["diferenca"] == -1
    assert comparacao["duracao_segundos"]["diferenca"] == -0.05


def test_comparacao_rejeita_execucao_inexistente(
    historico_temporario,
):
    historico_temporario(
        "exec-001", 10, 8, 2, 0.15, "2026-11-21T10:00:00"
    )

    with pytest.raises(FileNotFoundError):
        execution_history.comparar_execucoes(
            "exec-001",
            "nao-existe",
        )


def test_lista_nomes_dos_arquivos_processados(historico_temporario):
    historico_temporario(
        "exec-arquivos", 3, 2, 1, 0.20, "2026-11-24T10:00:00"
    )

    execucao = execution_history.listar_execucoes()[0]

    assert execucao["arquivos_processados"] == [
        "clientes.csv",
        "pedidos.xlsx",
    ]


def test_lista_vazia_de_arquivos_quando_metadado_nao_for_lista(
    historico_temporario,
):
    historico_temporario(
        "exec-arquivos-invalidos", 0, 0, 0, 0.10, "2026-11-24T10:00:00"
    )
    arquivo = (
        execution_history.HISTORY_DIR
        / "relatorio_data_quality_exec-arquivos-invalidos.json"
    )
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["metadados_execucao"]["arquivos_processados"] = "clientes.csv"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")

    execucao = execution_history.listar_execucoes()[0]

    assert execucao["arquivos_processados"] == []
