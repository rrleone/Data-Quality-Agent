"""Leitura "bruta" e escrita fiel de tabelas para o tratamento (Etapa 3).

CSV: os campos são lidos como texto, exatamente como estão no arquivo, e gravados
com o mesmo separador, codificação (inclusive BOM), aspas e fim de linha. Assim o
clean não ganha ".0", não muda formato de data e não perde zeros à esquerda.

Parquet: a tabela Arrow é filtrada por posição, com o mesmo schema, tipos e
metadados, e gravada com a mesma compressão.

Excel (.xlsx): cada aba com dados é uma tabela (primeira linha = cabeçalho). Os valores das
células são lidos como estão (texto, número, data, booleano) e gravados numa pasta de trabalho
nova, uma aba por tabela. A gravação é determinística (metadados e relógio do zip fixos), então
duas execuções geram o mesmo arquivo byte a byte. Formatação de células (cores, formatos de
número, larguras) não é preservada. Acima de 1.048.575 linhas de dados por aba (limite do
Excel) o tratamento grava Parquet e avisa. O .xls antigo é lido, mas não é tratado.
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.ingestion.detector_csv import decodificar as _decodificar
from src.ingestion.detector_csv import detectar_separador

import pyarrow as pa
import pyarrow.parquet as pq

FORMATOS = {".csv": "csv", ".parquet": "parquet", ".xlsx": "xlsx"}
# Limite do Excel: 1.048.576 linhas por aba, uma delas é o cabeçalho.
LIMITE_LINHAS_XLSX = 1_048_575
DATA_FIXA = datetime(2000, 1, 1)
DATA_FIXA_ZIP = (1980, 1, 1, 0, 0, 0)
SEPARADORES = (",", ";", "\t", "|")
BOM = b"\xef\xbb\xbf"


class ErroFormato(ValueError):
    """Arquivo que o tratamento não sabe ler ou gravar fielmente."""


@dataclass
class TabelaBruta:
    caminho: Path
    formato: str
    # CSV
    codificacao: str = "utf-8"
    separador: str = ","
    fim_de_linha: str = "\n"
    cabecalho: list[str] = field(default_factory=list)
    registros: list[list[Any]] = field(default_factory=list)
    # Excel
    aba: str | None = None
    # Parquet
    tabela: pa.Table | None = None
    compressao: str = "snappy"

    def __len__(self) -> int:
        if self.formato == "parquet":
            return self.tabela.num_rows
        return len(self.registros)

    @property
    def colunas(self) -> list[str]:
        if self.formato == "parquet":
            return list(self.tabela.column_names)
        return list(self.cabecalho)


def formato_de(caminho: Path) -> str | None:
    return FORMATOS.get(Path(caminho).suffix.lower())


def _ler_csv(caminho: Path) -> TabelaBruta:
    dados = caminho.read_bytes()
    texto, codificacao = _decodificar(dados)
    fim_de_linha = "\r\n" if "\r\n" in texto else "\n"
    separador = detectar_separador(texto[:256 * 1024].lstrip("\ufeff"), len(texto) > 256 * 1024)
    linhas = [r for r in csv.reader(io.StringIO(texto, newline=""), delimiter=separador,
                                    quotechar='"') if r]
    if not linhas:
        raise ErroFormato(f"{caminho.name}: arquivo CSV vazio.")
    cabecalho, registros = linhas[0], linhas[1:]
    for indice, registro in enumerate(registros):
        if len(registro) != len(cabecalho):
            raise ErroFormato(
                f"{caminho.name}: o registro {indice + 1} tem {len(registro)} campos e o "
                f"cabeçalho tem {len(cabecalho)}; o tratamento não grava o arquivo."
            )
    return TabelaBruta(caminho=caminho, formato="csv", codificacao=codificacao,
                       separador=separador, fim_de_linha=fim_de_linha,
                       cabecalho=cabecalho, registros=registros)


def _ler_parquet(caminho: Path) -> TabelaBruta:
    arquivo = pq.ParquetFile(caminho)
    compressao = "snappy"
    metadados = arquivo.metadata
    if metadados.num_row_groups and metadados.num_columns:
        compressao = metadados.row_group(0).column(0).compression.lower()
    return TabelaBruta(caminho=caminho, formato="parquet",
                       tabela=arquivo.read(), compressao=compressao)


def _nomes_de_colunas(cabecalho: list[Any]) -> list[str]:
    """Mesmos nomes que o pandas dá às colunas (vazio => Unnamed: i; repetido => nome.1)."""
    nomes, vistos = [], {}
    for i, valor in enumerate(cabecalho):
        nome = f"Unnamed: {i}" if valor is None or str(valor).strip() == "" else str(valor)
        if nome in vistos:
            vistos[nome] += 1
            nome = f"{nome}.{vistos[nome]}"
        else:
            vistos[nome] = 0
        nomes.append(nome)
    return nomes


def _ler_xlsx(caminho: Path, aba: str | None) -> TabelaBruta:
    import openpyxl

    try:
        pasta = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    except Exception as erro:
        raise ErroFormato(f"{caminho.name}: nao foi possivel abrir o Excel: {erro}") from erro
    try:
        if aba is not None and aba not in pasta.sheetnames:
            raise ErroFormato(f"{caminho.name}: aba {aba!r} nao existe.")
        planilha = pasta[aba] if aba is not None else pasta.worksheets[0]
        linhas = [list(r) for r in planilha.iter_rows(values_only=True)]
    finally:
        pasta.close()
    while linhas and all(v is None for v in linhas[-1]):
        linhas.pop()
    if not linhas:
        raise ErroFormato(f"{caminho.name}: aba vazia.")
    largura = max(len(r) for r in linhas)
    linhas = [r + [None] * (largura - len(r)) for r in linhas]
    return TabelaBruta(caminho=caminho, formato="xlsx", aba=aba or planilha.title,
                       cabecalho=_nomes_de_colunas(linhas[0]), registros=linhas[1:])


def ler_bruto(caminho: str | Path, aba: str | None = None) -> TabelaBruta:
    caminho = Path(caminho)
    formato = formato_de(caminho)
    if formato == "csv":
        return _ler_csv(caminho)
    if formato == "parquet":
        return _ler_parquet(caminho)
    if formato == "xlsx":
        return _ler_xlsx(caminho, aba)
    raise ErroFormato(f"{caminho.name}: formato {caminho.suffix} nao suportado no tratamento.")


def correcao_compativel(bruta: TabelaBruta, coluna: str, valor: Any) -> bool:
    """A correção cabe no tipo da coluna sem conversão com perda?"""
    if bruta.formato != "parquet":  # CSV e Excel guardam o valor como está
        return True
    tipo = bruta.tabela.schema.field(coluna).type
    try:
        pa.array([valor], type=tipo)
    except (pa.ArrowInvalid, pa.ArrowTypeError, TypeError, ValueError, OverflowError):
        return False
    return True


def _gravar_csv(bruta: TabelaBruta, posicoes: list[int], destino: Path,
                correcoes: dict[tuple[int, str], Any], extras: dict[str, list[Any]]) -> None:
    indices = {c: i for i, c in enumerate(bruta.cabecalho)}
    with destino.open("w", encoding=bruta.codificacao, newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=bruta.separador, quotechar='"',
                              quoting=csv.QUOTE_MINIMAL, lineterminator=bruta.fim_de_linha)
        escritor.writerow(bruta.cabecalho + list(extras))
        for n, posicao in enumerate(posicoes):
            registro = list(bruta.registros[posicao])
            for (p, coluna), valor in correcoes.items():
                if p == posicao:
                    registro[indices[coluna]] = "" if valor is None else str(valor)
            registro += ["" if v[n] is None else str(v[n]) for v in extras.values()]
            escritor.writerow(registro)


def _metadados_pandas(schema: pa.Schema, linhas: int) -> pa.Schema:
    """Ajusta um RangeIndex salvo pelo pandas ao novo número de linhas."""
    metadados = dict(schema.metadata or {})
    bruto = metadados.get(b"pandas")
    if not bruto:
        return schema
    pandas_meta = json.loads(bruto)
    mudou = False
    for indice in pandas_meta.get("index_columns", []):
        if isinstance(indice, dict) and indice.get("kind") == "range":
            indice.update({"start": 0, "stop": linhas, "step": 1})
            mudou = True
    if not mudou:
        return schema
    metadados[b"pandas"] = json.dumps(pandas_meta).encode()
    return schema.with_metadata(metadados)


def _gravar_parquet(bruta: TabelaBruta, posicoes: list[int], destino: Path,
                    correcoes: dict[tuple[int, str], Any], extras: dict[str, list[Any]]) -> None:
    tabela = bruta.tabela
    por_coluna: dict[str, dict[int, Any]] = {}
    for (posicao, coluna), valor in correcoes.items():
        por_coluna.setdefault(coluna, {})[posicao] = valor
    for coluna in sorted(por_coluna):
        indice = tabela.schema.get_field_index(coluna)
        campo = tabela.schema.field(indice)
        valores = tabela.column(indice).to_pylist()
        for posicao, valor in por_coluna[coluna].items():
            valores[posicao] = valor
        tabela = tabela.set_column(indice, campo, pa.array(valores, type=campo.type))
    tabela = tabela.take(pa.array(posicoes, type=pa.int64()))
    for nome, valores in extras.items():
        tipo = pa.int64() if nome == "_linha_arquivo" else pa.string()
        tabela = tabela.append_column(pa.field(nome, tipo), pa.array(valores, type=tipo))
    tabela = tabela.replace_schema_metadata(
        _metadados_pandas(bruta.tabela.schema, len(posicoes)).metadata)
    pq.write_table(tabela, destino, compression=bruta.compressao)


def linhas_selecionadas(
    bruta: TabelaBruta,
    posicoes: list[int],
    correcoes: dict[tuple[int, str], Any] | None = None,
    extras: dict[str, list[Any]] | None = None,
) -> tuple[list[str], list[list[Any]]]:
    """Cabeçalho e linhas (com correções e colunas extras no fim) de uma tabela Excel."""
    correcoes = correcoes or {}
    extras = extras or {}
    indices = {c: i for i, c in enumerate(bruta.cabecalho)}
    por_posicao: dict[int, list[tuple[str, Any]]] = {}
    for (posicao, coluna), valor in correcoes.items():
        por_posicao.setdefault(posicao, []).append((coluna, valor))
    saida = []
    for n, posicao in enumerate(posicoes):
        registro = list(bruta.registros[posicao])
        for coluna, valor in por_posicao.get(posicao, ()):
            registro[indices[coluna]] = valor
        saida.append(registro + [v[n] for v in extras.values()])
    return bruta.cabecalho + list(extras), saida


def _celula(planilha, valor):
    from openpyxl.cell import WriteOnlyCell

    if isinstance(valor, str) and valor[:1] in ("=",):
        celula = WriteOnlyCell(planilha, value=valor)
        celula.data_type = "s"  # texto que começa com "=" não vira fórmula
        return celula
    return valor


def gravar_xlsx(itens: list[tuple[str, list[str], list[list[Any]]]], destino: str | Path) -> None:
    """Grava uma pasta de trabalho com uma aba por item (título, cabeçalho, linhas).

    Determinística: datas de criação/modificação fixas e relógio do zip fixo.
    """
    import openpyxl

    pasta = openpyxl.Workbook(write_only=True)
    pasta.properties.created = pasta.properties.modified = DATA_FIXA
    pasta.properties.creator = "DQA"
    for titulo, cabecalho, linhas in itens:
        planilha = pasta.create_sheet(titulo)
        planilha.append(cabecalho)
        for linha in linhas:
            planilha.append([_celula(planilha, v) for v in linha])
    memoria = io.BytesIO()
    pasta.save(memoria)
    memoria.seek(0)
    with zipfile.ZipFile(memoria) as origem, zipfile.ZipFile(
            destino, "w", zipfile.ZIP_DEFLATED) as saida:
        for nome in sorted(origem.namelist()):
            info = zipfile.ZipInfo(nome, DATA_FIXA_ZIP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            dados = origem.read(nome)
            if nome == "docProps/core.xml":  # o openpyxl regrava "modified" com a hora atual
                dados = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                               rb"\g<1>2000-01-01T00:00:00\g<2>", dados)
            saida.writestr(info, dados)


def gravar_parquet_de_linhas(cabecalho: list[str], linhas: list[list[Any]], destino: str | Path) -> None:
    """Parquet de uma tabela vinda do Excel; coluna com tipos misturados vira texto."""
    colunas = []
    for i, nome in enumerate(cabecalho):
        valores = [r[i] for r in linhas]
        try:
            colunas.append(pa.array(valores))
        except (pa.ArrowInvalid, pa.ArrowTypeError, TypeError, ValueError, OverflowError):
            colunas.append(pa.array([None if v is None else str(v) for v in valores], type=pa.string()))
    pq.write_table(pa.table(colunas, names=[str(c) for c in cabecalho]), destino, compression="snappy")


def gravar_selecao(
    bruta: TabelaBruta,
    posicoes: list[int],
    destino: str | Path,
    correcoes: dict[tuple[int, str], Any] | None = None,
    extras: dict[str, list[Any]] | None = None,
) -> None:
    """Grava as linhas `posicoes` (na ordem dada), com correções e colunas extras no fim."""
    destino = Path(destino)
    correcoes = correcoes or {}
    extras = extras or {}
    for nome, valores in extras.items():
        if len(valores) != len(posicoes):
            raise ValueError(f"A coluna extra {nome} tem {len(valores)} valores para "
                             f"{len(posicoes)} linhas.")
    if bruta.formato == "parquet":
        _gravar_parquet(bruta, posicoes, destino, correcoes, extras)
    elif bruta.formato == "xlsx":  # uma tabela por arquivo; o tratamento junta as abas
        cabecalho, linhas = linhas_selecionadas(bruta, posicoes, correcoes, extras)
        gravar_xlsx([(bruta.aba, cabecalho, linhas)], destino)
    else:
        _gravar_csv(bruta, posicoes, destino, correcoes, extras)
