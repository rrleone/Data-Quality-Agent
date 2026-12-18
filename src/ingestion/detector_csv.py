"""Leitura de CSV com detecção automática de codificação, separador e decimal (Etapa 5).

- Codificação: BOM => UTF-8 com BOM; UTF-8 válido => UTF-8; senão Windows-1252/Latin-1.
- Separador: entre `, ; tab |`, o que dá o mesmo número de campos (>= 2) em mais linhas da
  amostra; `csv.Sniffer` só como reserva. Uma coluna só => vírgula.
- Decimal com vírgula: só em arquivo cujo separador NÃO é vírgula e só em coluna de texto. A decisão é
  por coluna e vale a convenção dominante (Etapa 6): com >= 75% das LINHAS não nulas na gramática
  brasileira ("1.234,56", "10,5", "1.234") e com evidência de vírgula decimal, a coluna adota a convenção;
  os valores que não a seguem ficam como texto (`ForaDaConvencao`) e cada um vira `tipo_invalido` sozinho
  no contrato numérico. "1.234,56" vira 1234.56. Abaixo do limiar a coluna fica como texto, como o pandas leria.
- Evidência de vírgula decimal: vírgula com número de casas diferente de 3 ("10,5") ou milhar com vírgula
  ("1.234,56"). Coluna cuja única vírgula tem 3 casas ("1,234", "2,500") pode ser milhar americano: fica como
  texto e entra em `colunas_formato_ambiguo`.
- Formato ambíguo: coluna numérica só com "1.234", "2.500" (milhar de três casas, sem vírgula): vale o ponto
  decimal, como o pandas lê, e a coluna sai em `colunas_formato_ambiguo`.
A mesma função (`adota_convencao_br`) decide aqui e na conversão do contrato (`_numeros`).
Nada disso altera o arquivo de origem.
"""
from __future__ import annotations

import codecs
import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

SEPARADORES = (",", ";", "\t", "|")
TAMANHO_AMOSTRA = 256 * 1024
LIMIAR_CONVENCAO_BR = 0.75   # fração mínima dos valores distintos na gramática brasileira (Etapa 6)
BOM = b"\xef\xbb\xbf"

_ROTULOS_CODIFICACAO = {"utf-8": "UTF-8", "utf-8-sig": "UTF-8 com BOM",
                        "cp1252": "Latin-1", "latin-1": "Latin-1"}
_ROTULOS_SEPARADOR = {"\t": "tab"}

# Gramática brasileira: vírgula decimal e ponto de milhar ("12,5", "1.234,56", "1.234").
_GRAMATICA_BR = re.compile(r"-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?")
_MILHAR_SEM_VIRGULA = re.compile(r"-?\d{1,3}(?:\.\d{3})+")


class ForaDaConvencao(str):
    """Valor de texto que não segue a convenção brasileira numa coluna que a adotou: no contrato numérico
    vira `tipo_invalido`, sem arrastar os demais valores da coluna."""


def segue_convencao_br(textos: pd.Series) -> pd.Series:
    return textos.str.fullmatch(_GRAMATICA_BR).fillna(False).astype(bool)


def classificar_convencao_br(textos: pd.Series) -> str:
    """"adota", "ambigua" ou "nao" para as LINHAS não nulas de uma coluna de texto (já aparadas).

    Adota: >= LIMIAR_CONVENCAO_BR das linhas na gramática brasileira e evidência de vírgula decimal (vírgula
    com número de casas diferente de 3, ou milhar com vírgula). Ambígua: o limiar vale, mas as únicas vírgulas
    têm 3 casas ("1,234"). Nada disso muda a decisão por valor distinto: o limiar é medido nas linhas."""
    if textos.empty:
        return "nao"
    segue = segue_convencao_br(textos)
    if segue.mean() < LIMIAR_CONVENCAO_BR:
        return "nao"
    seguem = pd.Series(textos[segue].unique())
    com_virgula = seguem[seguem.str.contains(",", regex=False)]
    if com_virgula.empty:
        return "nao"
    casas = com_virgula.str.extract(r",(\d+)$")[0].str.len()
    return "adota" if ((casas != 3) | com_virgula.str.contains(".", regex=False)).any() else "ambigua"


def adota_convencao_br(textos: pd.Series) -> bool:
    return classificar_convencao_br(textos) == "adota"


def numero_br(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", "."))


@dataclass
class Deteccao:
    codificacao: str
    separador: str
    colunas_decimal_virgula: list[str] = field(default_factory=list)
    colunas_formato_ambiguo: list[str] = field(default_factory=list)

    @property
    def rotulo_codificacao(self) -> str:
        return _ROTULOS_CODIFICACAO.get(self.codificacao, self.codificacao)

    @property
    def rotulo_separador(self) -> str:
        return _ROTULOS_SEPARADOR.get(self.separador, self.separador)

    @property
    def resumo(self) -> str:
        decimal = "vírgula" if self.colunas_decimal_virgula else "ponto"
        return (f"{self.rotulo_codificacao} · separador {self.rotulo_separador} · "
                f"decimal com {decimal}")

    def como_dict(self) -> dict:
        return {"codificacao": self.rotulo_codificacao, "separador": self.separador,
                "decimal": "vírgula" if self.colunas_decimal_virgula else "ponto",
                "colunas_decimal_virgula": list(self.colunas_decimal_virgula),
                "colunas_formato_ambiguo": list(self.colunas_formato_ambiguo),
                "resumo": self.resumo}


# ---------------------------------------------------------------- codificação
def _decodifica_tudo(caminho: Path, codificacao: str) -> bool:
    decodificador = codecs.getincrementaldecoder(codificacao)(errors="strict")
    try:
        with caminho.open("rb") as arquivo:
            for bloco in iter(lambda: arquivo.read(8 << 20), b""):
                decodificador.decode(bloco)
        decodificador.decode(b"", final=True)
        return True
    except UnicodeDecodeError:
        return False


def detectar_codificacao(caminho: str | Path) -> str:
    caminho = Path(caminho)
    with caminho.open("rb") as arquivo:
        inicio = arquivo.read(3)
    if inicio == BOM:
        return "utf-8-sig"
    if _decodifica_tudo(caminho, "utf-8"):
        return "utf-8"
    return "cp1252" if _decodifica_tudo(caminho, "cp1252") else "latin-1"


def decodificar(dados: bytes) -> tuple[str, str]:
    """Texto e nome da codificação para bytes já em memória (mesma regra do arquivo)."""
    if dados.startswith(BOM):
        return dados.decode("utf-8-sig"), "utf-8-sig"
    for codificacao in ("utf-8", "cp1252"):
        try:
            return dados.decode(codificacao), codificacao
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1"), "latin-1"


# ---------------------------------------------------------------- separador
def detectar_separador(amostra: str, truncada: bool = False) -> str:
    melhor, melhor_chave = None, None
    for ordem, candidato in enumerate(SEPARADORES):
        try:
            registros = [r for r in csv.reader(io.StringIO(amostra, newline=""),
                                               delimiter=candidato, quotechar='"') if r]
        except csv.Error:
            continue
        if truncada and len(registros) > 1:
            registros = registros[:-1]  # a última linha pode ter sido cortada
        if not registros or len(registros[0]) < 2:
            continue
        largura = len(registros[0])
        resto = registros[1:]
        consistencia = (sum(len(r) == largura for r in resto) / len(resto)) if resto else 1.0
        chave = (round(consistencia, 3), largura, -ordem)
        if melhor_chave is None or chave > melhor_chave:
            melhor, melhor_chave = candidato, chave
    if melhor is not None and melhor_chave[0] >= 0.5:
        return melhor
    try:
        return csv.Sniffer().sniff(amostra, delimiters="".join(SEPARADORES)).delimiter
    except csv.Error:
        return melhor or ","


def _amostra(caminho: Path, codificacao: str) -> tuple[str, bool]:
    with caminho.open("rb") as arquivo:
        bruto = arquivo.read(TAMANHO_AMOSTRA)
        truncada = bool(arquivo.read(1))
    texto = codecs.getincrementaldecoder(codificacao)(errors="replace").decode(bruto)
    return texto, truncada


# ---------------------------------------------------------------- decimal com vírgula
def _normaliza_coluna(serie: pd.Series) -> tuple[pd.Series | None, bool]:
    """(série convertida, ambígua): numérica ou mista (com `ForaDaConvencao`) se a coluna de texto adota a
    convenção brasileira; senão None, e `ambígua` diz se o motivo foi só a vírgula de três casas."""
    textos = serie.dropna().astype(str).str.strip()
    estado = classificar_convencao_br(textos)
    if estado != "adota":
        return None, estado == "ambigua"
    unicos = pd.Series(textos.unique())
    seguem = set(unicos[segue_convencao_br(unicos)])

    def converter(valor):
        if not isinstance(valor, str):
            return valor
        texto = valor.strip()
        return numero_br(texto) if texto in seguem else ForaDaConvencao(valor)

    convertida = serie.map(converter)
    if len(seguem) == len(unicos):
        return pd.to_numeric(convertida, errors="raise"), False
    return convertida.astype(object), False  # mistura: números convertidos e fora da convenção, como texto


def _colunas_ambiguas(caminho: Path, codificacao: str, separador: str, colunas: list[str]) -> list[str]:
    """Colunas lidas como número só com "1.234", "2.500" (milhar de três casas, sem vírgula): ponto decimal."""
    if not colunas:
        return []
    cruas = pd.read_csv(caminho, encoding=codificacao, sep=separador, dtype=str, usecols=colunas)
    ambiguas = []
    for coluna in colunas:
        unicos = pd.Series(cruas[coluna].dropna().astype(str).str.strip().unique())
        if not unicos.empty and unicos.str.fullmatch(_MILHAR_SEM_VIRGULA).all():
            ambiguas.append(str(coluna))
    return ambiguas


def ler_csv(caminho: str | Path) -> tuple[pd.DataFrame, Deteccao]:
    caminho = Path(caminho)
    codificacao = detectar_codificacao(caminho)
    amostra, truncada = _amostra(caminho, codificacao)
    separador = detectar_separador(amostra.lstrip("﻿"), truncada)
    df = pd.read_csv(caminho, encoding=codificacao, sep=separador)
    deteccao = Deteccao(codificacao, separador)
    if separador != ",":
        for coluna in [c for c in df.columns if pd.api.types.is_string_dtype(df[c])]:
            convertida, ambigua = _normaliza_coluna(df[coluna])
            if convertida is not None:
                df[coluna] = convertida
                deteccao.colunas_decimal_virgula.append(str(coluna))
            elif ambigua:
                deteccao.colunas_formato_ambiguo.append(str(coluna))
        numericas = [c for c in df.columns if pd.api.types.is_float_dtype(df[c])]
        deteccao.colunas_formato_ambiguo += _colunas_ambiguas(caminho, codificacao, separador, numericas)
    return df, deteccao


def detectar_csv(caminho: str | Path) -> Deteccao:
    return ler_csv(caminho)[1]
