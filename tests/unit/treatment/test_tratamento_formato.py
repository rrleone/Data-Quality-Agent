"""Etapa 3: leitura bruta e escrita fiel de CSV e Parquet."""
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.treatment.formato import ErroFormato, correcao_compativel, gravar_selecao, ler_bruto


def _grava(caminho, dados: bytes):
    caminho.write_bytes(dados)
    return caminho


@pytest.mark.parametrize("dados", [
    b"\xef\xbb\xbfid,nome\n1,Ana\n2,Bruno\n",                 # UTF-8 com BOM
    b"id;nome\r\n1;Ana\r\n2;Bruno\r\n",                      # ; e CRLF
    "id,cidade\n1,São Paulo\n2,Jundiaí\n".encode("cp1252"),  # cp1252
    b'id,nome\n1,"Souza, Ana"\n2,"diz ""oi"""\n',            # aspas
    b"id\tnome\n1\tAna\n",                                   # tab
])
def test_csv_ida_e_volta_sem_mudanca(tmp_path, dados):
    origem = _grava(tmp_path / "t.csv", dados)
    bruta = ler_bruto(origem)
    destino = tmp_path / "saida.csv"
    gravar_selecao(bruta, list(range(len(bruta))), destino)
    assert destino.read_bytes() == dados


def test_csv_campos_ficam_como_texto(tmp_path):
    origem = _grava(tmp_path / "t.csv", b"id,preco,data\n007,10.50,2026-01-01\n")
    bruta = ler_bruto(origem)
    assert bruta.cabecalho == ["id", "preco", "data"]
    assert bruta.registros == [["007", "10.50", "2026-01-01"]]


def test_csv_pula_linha_em_branco_como_o_pandas(tmp_path):
    origem = _grava(tmp_path / "t.csv", b"id,nome\n1,Ana\n\n2,Bruno\n")
    assert len(ler_bruto(origem)) == len(pd.read_csv(origem)) == 2


def test_csv_selecao_correcao_e_colunas_extras(tmp_path):
    origem = _grava(tmp_path / "t.csv", b"\xef\xbb\xbfid,tipo\n1,a\n2, B \n3,c\n")
    bruta = ler_bruto(origem)
    destino = tmp_path / "saida.csv"
    gravar_selecao(bruta, [1, 2], destino, correcoes={(1, "tipo"): "b"},
                   extras={"_linha_arquivo": [3, 4], "_motivos": ["x [tipo]", ""]})
    assert destino.read_bytes() == (
        b"\xef\xbb\xbfid,tipo,_linha_arquivo,_motivos\n2,b,3,x [tipo]\n3,c,4,\n")


def test_csv_selecao_vazia_grava_so_cabecalho(tmp_path):
    origem = _grava(tmp_path / "t.csv", b"id,nome\n1,Ana\n")
    destino = tmp_path / "saida.csv"
    gravar_selecao(ler_bruto(origem), [], destino)
    assert destino.read_bytes() == b"id,nome\n"


def test_csv_linhas_com_tamanho_errado_geram_erro(tmp_path):
    origem = _grava(tmp_path / "t.csv", b"id,nome\n1,Ana,extra\n")
    with pytest.raises(ErroFormato):
        ler_bruto(origem)


def test_formato_nao_suportado(tmp_path):
    origem = _grava(tmp_path / "t.xls", b"x")
    with pytest.raises(ErroFormato, match="nao suportado"):
        ler_bruto(origem)


def _parquet(tmp_path):
    df = pd.DataFrame({
        "id": pd.array([1, 2, 3], dtype="int64"),
        "tipo": ["a", " B ", "c"],
        "quando": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
        "valor": [1.5, None, 3.0],
    })
    caminho = tmp_path / "t.parquet"
    df.to_parquet(caminho, engine="pyarrow", index=False)
    return caminho


def test_parquet_preserva_schema_e_metadados(tmp_path):
    origem = _parquet(tmp_path)
    bruta = ler_bruto(origem)
    destino = tmp_path / "saida.parquet"
    gravar_selecao(bruta, [0, 2], destino)
    original = pq.read_table(origem)
    gravado = pq.read_table(destino)
    assert gravado.schema.equals(original.schema, check_metadata=True)
    assert gravado.to_pylist() == [original.to_pylist()[0], original.to_pylist()[2]]


def test_parquet_correcao_e_extras(tmp_path):
    origem = _parquet(tmp_path)
    bruta = ler_bruto(origem)
    destino = tmp_path / "saida.parquet"
    gravar_selecao(bruta, [1], destino, correcoes={(1, "tipo"): "b"},
                   extras={"_linha_arquivo": [3], "_motivos": ["m"], "_sugestoes": [""]})
    gravado = pq.read_table(destino)
    assert gravado.column("tipo").to_pylist() == ["b"]
    assert gravado.schema.field("_linha_arquivo").type == pa.int64()
    assert gravado.column_names[-3:] == ["_linha_arquivo", "_motivos", "_sugestoes"]
    assert pd.read_parquet(destino).shape == (1, 7)


def test_parquet_gravacao_e_deterministica(tmp_path):
    origem = _parquet(tmp_path)
    a, b = tmp_path / "a.parquet", tmp_path / "b.parquet"
    gravar_selecao(ler_bruto(origem), [0, 1], a)
    gravar_selecao(ler_bruto(origem), [0, 1], b)
    assert a.read_bytes() == b.read_bytes()


def test_correcao_compativel(tmp_path):
    bruta = ler_bruto(_parquet(tmp_path))
    assert correcao_compativel(bruta, "tipo", "b")
    assert not correcao_compativel(bruta, "id", "nao numero")
    csv = ler_bruto(_grava(tmp_path / "t.csv", b"id\n1\n"))
    assert correcao_compativel(csv, "id", "qualquer")


def test_csv_vazio_mantem_separador_codificacao_e_fim_de_linha(tmp_path):
    dados = "\ufeffid;cidade\r\n1;São Paulo\r\n".encode("utf-8")
    origem = _grava(tmp_path / "t.csv", dados)
    destino = tmp_path / "saida.csv"
    gravar_selecao(ler_bruto(origem), [], destino)
    assert destino.read_bytes() == "\ufeffid;cidade\r\n".encode("utf-8")


def test_parquet_vazio_tem_schema_original_e_zero_linhas(tmp_path):
    origem = _parquet(tmp_path)
    destino = tmp_path / "vazio.parquet"
    gravar_selecao(ler_bruto(origem), [], destino)
    gravado = pq.read_table(destino)
    assert gravado.num_rows == 0
    assert gravado.schema.equals(pq.read_table(origem).schema, check_metadata=True)
    assert list(pd.read_parquet(destino).columns) == ["id", "tipo", "quando", "valor"]
