"""Detecção automática de encoding, separador e decimal em CSV (Etapa 5)."""
import pandas as pd
import pytest

from src.ingestion.data_loader import DataLoader
from src.ingestion.detector_csv import ForaDaConvencao, detectar_csv, ler_csv


def _grava(tmp_path, texto, codificacao="utf-8", nome="t.csv"):
    caminho = tmp_path / nome
    caminho.write_bytes(texto.encode(codificacao))
    return caminho


# ---------------------------------------------------------------- encoding
@pytest.mark.parametrize("codificacao,rotulo", [("utf-8", "UTF-8"), ("utf-8-sig", "UTF-8 com BOM"),
                                                ("latin-1", "Latin-1")])
def test_detecta_encoding_e_le_acentos(tmp_path, codificacao, rotulo):
    p = _grava(tmp_path, "id,cidade\n1,São Paulo\n2,Cartão\n", codificacao)
    d = detectar_csv(p)
    assert d.rotulo_codificacao == rotulo
    df = ler_csv(p)[0]
    assert list(df["cidade"]) == ["São Paulo", "Cartão"]
    assert list(df.columns) == ["id", "cidade"]  # BOM não vaza para o nome da coluna


def test_cp1252_com_aspas_tipograficas_nao_quebra(tmp_path):
    p = _grava(tmp_path, "id;nome\n1;“x”\n", "cp1252")
    assert list(ler_csv(p)[0]["nome"]) == ["“x”"]


# ---------------------------------------------------------------- separador
@pytest.mark.parametrize("sep,rotulo", [(",", ","), (";", ";"), ("\t", "tab"), ("|", "|")])
def test_detecta_separador(tmp_path, sep, rotulo):
    p = _grava(tmp_path, sep.join(["a", "b", "c"]) + "\n" + sep.join(["1", "2", "3"]) + "\n"
               + sep.join(["4", "5", "6"]) + "\n")
    d = detectar_csv(p)
    assert d.separador == sep and d.rotulo_separador == rotulo
    assert ler_csv(p)[0].shape == (2, 3)


def test_separador_com_virgula_dentro_de_aspas(tmp_path):
    p = _grava(tmp_path, 'id;nome\n1;"Silva, João"\n2;"Souza, Ana"\n')
    assert detectar_csv(p).separador == ";"
    assert list(ler_csv(p)[0]["nome"]) == ["Silva, João", "Souza, Ana"]


def test_uma_coluna_usa_virgula(tmp_path):
    p = _grava(tmp_path, "id\n1\n2\n")
    assert detectar_csv(p).separador == ","


# ---------------------------------------------------------------- decimal
def test_decimal_com_virgula_e_milhar(tmp_path):
    p = _grava(tmp_path, "id;valor\n1;1.234,56\n2;10,5\n3;-7,25\n4;\n5;1.000.000,00\n")
    d = detectar_csv(p)
    df = ler_csv(p)[0]
    assert d.colunas_decimal_virgula == ["valor"]
    assert df["valor"].dtype == "float64"
    assert df["valor"].dropna().tolist() == [1234.56, 10.5, -7.25, 1000000.0]
    assert df["id"].dtype == "int64"


def test_csv_americano_nao_e_convertido(tmp_path):
    # separado por vírgula: "1,5" (entre aspas) é texto; "1,234.56" e "1.5" não mudam
    p = _grava(tmp_path, 'id,valor\n1,"1,5"\n2,"1,234.56"\n3,2.5\n')
    d = detectar_csv(p)
    assert d.colunas_decimal_virgula == []
    assert list(ler_csv(p)[0]["valor"]) == ["1,5", "1,234.56", "2.5"]


def test_americano_com_ponto_e_virgula_nao_converte_a_coluna(tmp_path):
    p = _grava(tmp_path, "id;valor\n1;1,234.56\n2;2,5\n3;3\n")  # mistura: na dúvida, texto
    assert detectar_csv(p).colunas_decimal_virgula == []
    assert list(ler_csv(p)[0]["valor"]) == ["1,234.56", "2,5", "3"]


def test_virgula_ambigua_so_com_tres_casas_fica_texto(tmp_path):
    p = _grava(tmp_path, "id;valor\n1;1,234\n2;2,500\n")  # 1,234 pode ser milhar americano
    assert detectar_csv(p).colunas_decimal_virgula == []
    assert list(ler_csv(p)[0]["valor"]) == ["1,234", "2,500"]


def test_ponto_sozinho_nao_e_tocado(tmp_path):
    p = _grava(tmp_path, "id;valor\n1;1.234\n2;2.5\n")
    assert detectar_csv(p).colunas_decimal_virgula == []
    assert list(ler_csv(p)[0]["valor"]) == [1.234, 2.5]


def test_coluna_texto_com_um_valor_estranho_converte_o_resto_e_so_o_estranho_fica_texto(tmp_path):
    # Etapa 6: vale a convenção dominante da coluna; só o valor fora dela fica como texto (ForaDaConvencao).
    p = _grava(tmp_path, "id;valor\n1;10,5\n2;abc\n3;7,25\n4;8,5\n5;9,5\n6;1,5\n7;2,5\n8;3,5\n9;4,5\n10;5,5\n")
    df, d = ler_csv(p)
    assert d.colunas_decimal_virgula == ["valor"]
    assert not pd.api.types.is_numeric_dtype(df["valor"])
    assert list(df["valor"][:3]) == [10.5, "abc", 7.25]
    assert isinstance(df["valor"][1], ForaDaConvencao) and not isinstance(df["valor"][0], str)


def test_datas_brasileiras_continuam_texto(tmp_path):
    p = _grava(tmp_path, "id;data;valor\n1;31/12/2026;1,5\n2;01/01/2027;2,5\n")
    df = ler_csv(p)[0]
    assert list(df["data"]) == ["31/12/2026", "01/01/2027"]
    assert df["valor"].dtype == "float64"


def test_cpf_e_codigos_nao_viram_numero(tmp_path):
    p = _grava(tmp_path, "id;cpf;cod\n1;123.456.789-09;007\n2;987.654.321-00;008\n")
    df = ler_csv(p)[0]
    assert list(df["cpf"]) == ["123.456.789-09", "987.654.321-00"]


# ---------------------------------------------------------------- integração
def test_loader_usa_a_deteccao_e_guarda_o_que_detectou(tmp_path):
    p = _grava(tmp_path, "id;valor;cidade\n1;1.234,5;São Paulo\n2;3,25;Santos\n", "latin-1")
    carregador = DataLoader()
    df = carregador.load_file(p)
    assert df["valor"].tolist() == [1234.5, 3.25]
    assert df["cidade"].tolist() == ["São Paulo", "Santos"]
    info = carregador.deteccoes["t"]
    assert info["codificacao"] == "Latin-1" and info["separador"] == ";" and info["decimal"] == "vírgula"
    assert info["resumo"] == "Latin-1 · separador ; · decimal com vírgula"


def test_resumo_de_csv_padrao():
    from src.ingestion.detector_csv import Deteccao
    assert Deteccao("utf-8", ",", []).resumo == "UTF-8 · separador , · decimal com ponto"
    assert Deteccao("utf-8-sig", "\t", []).resumo == "UTF-8 com BOM · separador tab · decimal com ponto"


def test_csv_padrao_igual_ao_pandas(tmp_path):
    p = _grava(tmp_path, "a,b,c\n1,x,2.5\n2,y,\n3,,4.5\n")
    pd.testing.assert_frame_equal(ler_csv(p)[0], pd.read_csv(p))


# ---------------------------------------------------------------- decisão por coluna (3 casas)
def test_tres_casas_viram_decimal_quando_a_coluna_tem_evidencia(tmp_path):
    # peso em kg: "2,500" e "1,234" convertem junto com "10,5", na coluna inteira
    p = _grava(tmp_path, "id;peso\n1;10,5\n2;2,500\n3;1,234\n4;7\n")
    d = detectar_csv(p)
    df = ler_csv(p)[0]
    assert d.colunas_decimal_virgula == ["peso"]
    assert df["peso"].tolist() == [10.5, 2.5, 1.234, 7.0]


def test_tres_casas_com_milhar_na_mesma_coluna(tmp_path):
    p = _grava(tmp_path, "id;volume\n1;1.234,56\n2;2,500\n")
    assert ler_csv(p)[0]["volume"].tolist() == [1234.56, 2.5]


def test_decisao_e_por_coluna_nao_por_valor(tmp_path):
    # a coluna "a" tem evidência; a coluna "b" só tem valores ambíguos e fica como texto
    p = _grava(tmp_path, "a;b\n10,5;2,500\n2,500;1,234\n")
    df = ler_csv(p)[0]
    assert df["a"].tolist() == [10.5, 2.5]
    assert df["b"].tolist() == ["2,500", "1,234"]
