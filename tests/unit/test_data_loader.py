
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from src.ingestion.data_loader import DataLoader


@pytest.fixture
def arquivos_teste(tmp_path):
    dataframe = pd.DataFrame({
        "id": [1, 2, 3],
        "nome": ["Ana", "Bruno", "Carlos"],
        "valor": [100.0, 200.0, 300.0],
    })

    caminho_csv = tmp_path / "clientes_csv.csv"
    caminho_xlsx = tmp_path / "clientes_excel.xlsx"
    caminho_parquet = tmp_path / "clientes_parquet.parquet"

    dataframe.to_csv(caminho_csv, index=False)
    dataframe.to_excel(caminho_xlsx, index=False)
    dataframe.to_parquet(caminho_parquet, index=False)

    return {
        "dataframe": dataframe,
        "csv": caminho_csv,
        "xlsx": caminho_xlsx,
        "parquet": caminho_parquet,
    }


def test_carrega_arquivo_csv(arquivos_teste):
    loader = DataLoader()

    resultado = loader.load_file(arquivos_teste["csv"])

    assert_frame_equal(
        resultado,
        arquivos_teste["dataframe"],
        check_dtype=False,
    )


def test_carrega_arquivo_xlsx(arquivos_teste):
    loader = DataLoader()

    resultado = loader.load_file(arquivos_teste["xlsx"])

    assert_frame_equal(
        resultado,
        arquivos_teste["dataframe"],
        check_dtype=False,
    )


def test_carrega_arquivo_parquet(arquivos_teste):
    loader = DataLoader()

    resultado = loader.load_file(arquivos_teste["parquet"])

    assert_frame_equal(
        resultado,
        arquivos_teste["dataframe"],
        check_dtype=False,
    )


def test_carrega_multiplos_arquivos(arquivos_teste):
    loader = DataLoader()

    caminhos = [
        arquivos_teste["csv"],
        arquivos_teste["xlsx"],
        arquivos_teste["parquet"],
    ]

    resultado = loader.load_multiple(caminhos)

    assert len(resultado) == 3

    assert "clientes_csv" in resultado
    assert "clientes_excel" in resultado
    assert "clientes_parquet" in resultado

    for dataframe in resultado.values():
        assert_frame_equal(
            dataframe,
            arquivos_teste["dataframe"],
            check_dtype=False,
        )


def test_rejeita_arquivo_inexistente(tmp_path):
    loader = DataLoader()

    caminho = tmp_path / "inexistente.csv"

    with pytest.raises(FileNotFoundError):
        loader.load_file(caminho)


def test_rejeita_formato_nao_suportado(tmp_path):
    loader = DataLoader()

    caminho = tmp_path / "arquivo.json"
    caminho.write_text('{"id": 1}')

    with pytest.raises(ValueError, match="Formato não suportado"):
        loader.load_file(caminho)


def test_rejeita_lista_invalida():
    loader = DataLoader()

    with pytest.raises(TypeError, match="lista"):
        loader.load_multiple("clientes.csv")


def test_rejeita_nomes_duplicados(arquivos_teste):
    loader = DataLoader()

    caminhos = [
        arquivos_teste["csv"],
        arquivos_teste["csv"].with_name("clientes_csv.xlsx"),
    ]

    with pytest.raises(ValueError, match="Nome de tabela duplicado"):
        loader.load_multiple(caminhos)


def test_rejeita_caminho_que_seja_diretorio(tmp_path):
    loader = DataLoader()

    with pytest.raises(ValueError, match="não é um arquivo"):
        loader.load_file(tmp_path)
