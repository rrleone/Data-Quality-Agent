
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.ingestion.detector_csv import ler_csv


@dataclass(frozen=True)
class Fonte:
    """De onde vem uma tabela: um arquivo e, se for Excel, uma aba."""

    caminho: Path
    nome: str
    aba: str | None = None


MOTIVO_ABA_VAZIA = "aba vazia (sem linhas de dados)"


class DataLoader:
    """Carrega arquivos CSV, Excel e Parquet em DataFrames."""

    SUPPORTED_EXTENSIONS = {
        ".csv",
        ".xlsx",
        ".xls",
        ".parquet",
    }

    def __init__(self) -> None:
        # O que foi detectado em cada CSV lido (codificação, separador, decimal), por tabela.
        self.deteccoes: dict[str, dict[str, Any]] = {}
        # Origem de cada tabela da última carga (nome -> Fonte) e abas de Excel ignoradas.
        self.fontes: dict[str, Fonte] = {}
        self.abas_ignoradas: list[dict[str, str]] = []

    def load_file(self, file_path: str | Path, aba: str | None = None) -> pd.DataFrame:
        """Carrega um arquivo individual (em Excel, a aba pedida; padrão: a primeira)."""

        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Arquivo não encontrado: {path}"
            )

        if not path.is_file():
            raise ValueError(
                f"O caminho informado não é um arquivo: {path}"
            )

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Formato não suportado: {extension}"
            )

        try:
            if extension == ".csv":
                dataframe, deteccao = ler_csv(path)
                self.deteccoes[path.stem] = deteccao.como_dict()

            elif extension == ".xlsx":
                dataframe = pd.read_excel(
                    path,
                    sheet_name=aba if aba is not None else 0,
                    engine="openpyxl"
                )

            elif extension == ".xls":
                dataframe = pd.read_excel(
                    path,
                    sheet_name=aba if aba is not None else 0,
                    engine="xlrd"
                )

            else:
                dataframe = pd.read_parquet(
                    path,
                    engine="pyarrow"
                )

        except (ImportError, ModuleNotFoundError):
            raise

        except Exception as erro:
            raise ValueError(
                f"Não foi possível carregar o arquivo "
                f"'{path.name}': {erro}"
            ) from erro

        return dataframe

    def load_multiple(
        self,
        file_paths: list[str | Path | Fonte],
    ) -> dict[str, pd.DataFrame]:
        """Carrega vários arquivos e identifica cada tabela pelo nome.

        CSV e Parquet: uma tabela por arquivo (nome = nome do arquivo). Excel: uma tabela por
        aba com dados (a primeira linha é o cabeçalho); abas vazias são ignoradas e listadas
        em `abas_ignoradas`. Com mais de uma aba o nome é `arquivo_aba`; com uma só, o nome
        do arquivo. Um `Fonte` explícito lê exatamente aquela aba com aquele nome.
        """

        if not isinstance(file_paths, list):
            raise TypeError(
                "Os caminhos devem ser fornecidos em uma lista."
            )

        tabelas: dict[str, pd.DataFrame] = {}
        self.fontes = {}
        self.abas_ignoradas = []

        for item in file_paths:
            if isinstance(item, Fonte):
                pares = [(item, self.load_file(item.caminho, aba=item.aba))]
            else:
                path = Path(item)
                if path.stem in tabelas:  # falha antes de ler o arquivo, como sempre
                    raise ValueError(f"Nome de tabela duplicado: {path.stem}")
                if path.suffix.lower() in self.EXCEL:
                    pares = self._carregar_excel(path)
                else:
                    pares = [(Fonte(path, path.stem), self.load_file(path))]

            for fonte, dataframe in pares:
                if fonte.nome in tabelas:
                    raise ValueError(
                        f"Nome de tabela duplicado: {fonte.nome}"
                    )
                tabelas[fonte.nome] = dataframe
                self.fontes[fonte.nome] = fonte

        return tabelas

    EXCEL = {".xlsx", ".xls"}

    def _carregar_excel(self, path: Path) -> list[tuple[Fonte, pd.DataFrame]]:
        if not path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {path}")
        motor = "openpyxl" if path.suffix.lower() == ".xlsx" else "xlrd"
        try:
            abas = pd.read_excel(path, sheet_name=None, engine=motor)
        except (ImportError, ModuleNotFoundError):
            raise
        except Exception as erro:
            raise ValueError(
                f"Não foi possível carregar o arquivo '{path.name}': {erro}"
            ) from erro
        com_dados = {nome: df for nome, df in abas.items() if len(df) > 0}
        for nome in abas:
            if nome not in com_dados:
                self.abas_ignoradas.append(
                    {"arquivo": path.name, "aba": nome, "motivo": MOTIVO_ABA_VAZIA})
        unica = len(com_dados) == 1
        return [(Fonte(path, path.stem if unica else f"{path.stem}_{nome}", nome), df)
                for nome, df in com_dados.items()]
