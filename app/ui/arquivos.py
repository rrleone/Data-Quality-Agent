"""Lista própria dos arquivos enviados na Análise (o uploader do Streamlit pagina os seus chips)."""
from __future__ import annotations

from pathlib import Path

from ui import componentes as c
from ui import formato


def tamanho(bytes_: int) -> str:
    """Tamanho legível: bytes, KB, MB ou GB (base 1.000)."""
    return formato.tamanho(bytes_)


ROTULOS = {".csv": "CSV", ".parquet": "Parquet", ".xlsx": "XLSX", ".xls": "XLS"}


def formato_do_arquivo(nome: str) -> str:
    """Etiqueta do formato pela extensão (igual para todos; o ícone do chip do Streamlit não é confiável)."""
    return ROTULOS.get(Path(nome).suffix.lower(), "—")


def linhas(enviados) -> list[list[str]]:
    return [[a.name, formato_do_arquivo(a.name), tamanho(a.size)] for a in enviados]


def tabela(enviados) -> str:
    """HTML da tabela "Arquivos enviados"; vazio quando não há arquivos."""
    if not enviados:
        return ""
    return c.tabela_html([("Arquivo", False), ("Formato", False), ("Tamanho", False)], linhas(enviados),
                         titulo=f"Arquivos enviados ({c.num(len(enviados))})",
                         classe="dqa-arquivos", texto_direita={2})

