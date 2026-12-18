
from __future__ import annotations

import os
import sqlite3
import uuid
import zipfile

from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

import ijson

from services.diagnostics_index_service import (
    consultar_indice_diagnosticos,
)


PROJECT_DIR = Path(__file__).resolve().parents[2]
REPORTS_HISTORY_DIR = PROJECT_DIR / "data" / "relatorios_historico"
TEMP_DIR = PROJECT_DIR / "data" / "execucoes_temporarias"

JSON_MEMBER = "relatorio_data_quality.json"
DIMENSOES_SUPORTADAS = {
    "completude",
    "consistencia",
    "unicidade",
    "validade",
}
PAGE_SIZE_MAX = 500


def _validar_execution_id(execution_id: str) -> str:
    try:
        return str(uuid.UUID(str(execution_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("execution_id inválido.") from exc


def _pasta_execucoes() -> Path:
    """Execuções do app novo (app/services/caminhos.py): data/execucoes/<id>/."""
    return Path(os.environ.get("DQA_DADOS") or PROJECT_DIR / "data") / "execucoes"


def _resolver_zip(execution_id: str) -> Path:
    """Fonte do relatório: relatorio.json da execução nova, ZIP permanente ou ZIP legado."""
    execution_id = _validar_execution_id(execution_id)

    nova = _pasta_execucoes() / execution_id / "relatorio.json"
    if nova.is_file():
        return nova

    permanente = (
        REPORTS_HISTORY_DIR
        / f"relatorio_data_quality_{execution_id}.zip"
    )
    legado = TEMP_DIR / execution_id / "relatorio_data_quality.zip"

    if permanente.is_file():
        return permanente
    if legado.is_file():
        return legado

    raise FileNotFoundError(
        f"Relatório não encontrado para a execução {execution_id}."
    )


def _abrir_membro(zip_path: Path):
    if zip_path.suffix == ".json":
        arquivo = zip_path.open("rb")
        return arquivo, arquivo

    pacote = zipfile.ZipFile(zip_path, mode="r")
    try:
        membro = pacote.open(JSON_MEMBER, mode="r")
    except KeyError:
        pacote.close()
        raise ValueError(
            f"O ZIP não contém o arquivo obrigatório {JSON_MEMBER}."
        )
    return pacote, membro


def _validar_paginacao(page: int, page_size: int) -> tuple[int, int]:
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ValueError("page deve ser um inteiro maior ou igual a 1.")

    if (
        isinstance(page_size, bool)
        or not isinstance(page_size, int)
        or page_size < 1
        or page_size > PAGE_SIZE_MAX
    ):
        raise ValueError(
            f"page_size deve ser um inteiro entre 1 e {PAGE_SIZE_MAX}."
        )

    return page, page_size


def _normalizar_valores_numericos(valor: Any) -> Any:
    """Converte Decimal do ijson para tipos numéricos nativos recursivamente."""
    if isinstance(valor, Decimal):
        if valor == valor.to_integral_value():
            return int(valor)
        return float(valor)

    if isinstance(valor, dict):
        return {
            chave: _normalizar_valores_numericos(conteudo)
            for chave, conteudo in valor.items()
        }

    if isinstance(valor, list):
        return [
            _normalizar_valores_numericos(item)
            for item in valor
        ]

    return valor


def _normalizar_texto(valor: Any) -> str:
    if valor is None:
        return ""
    return str(valor).strip().casefold()


def _corresponde(
    registro: dict[str, Any],
    filtros: dict[str, str | None],
) -> bool:
    for campo, esperado in filtros.items():
        if esperado is None:
            continue

        if _normalizar_texto(registro.get(campo)) != _normalizar_texto(
            esperado
        ):
            return False

    return True


def _paginar_iteravel(
    registros: Iterable[dict[str, Any]],
    *,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    page, page_size = _validar_paginacao(page, page_size)
    inicio = (page - 1) * page_size
    fim_com_sentinela = inicio + page_size + 1

    selecionados: list[dict[str, Any]] = []
    encontrados = 0

    for registro in registros:
        if not isinstance(registro, dict):
            continue

        if encontrados >= fim_com_sentinela:
            break

        if encontrados >= inicio:
            selecionados.append(registro)

        encontrados += 1

    has_next = len(selecionados) > page_size

    itens = [
        _normalizar_valores_numericos(item)
        for item in selecionados[:page_size]
    ]

    return {
        "items": itens,
        "page": page,
        "page_size": page_size,
        "has_previous": page > 1,
        "has_next": has_next,
    }


def _iterar_itens(
    execution_id: str,
    prefixo: str,
) -> Iterable[dict[str, Any]]:
    zip_path = _resolver_zip(execution_id)
    pacote, membro = _abrir_membro(zip_path)

    try:
        yield from ijson.items(membro, prefixo)
    finally:
        membro.close()
        pacote.close()


def listar_tabelas(execution_id: str) -> list[str]:
    """Lista as tabelas usando as chaves do objeto perfilamento.tabelas."""
    zip_path = _resolver_zip(execution_id)
    pacote, membro = _abrir_membro(zip_path)

    try:
        nomes = [
            str(nome)
            for nome, _ in ijson.kvitems(membro, "perfilamento.tabelas")
        ]
    finally:
        membro.close()
        pacote.close()

    return sorted(set(nomes), key=str.casefold)


def consultar_ocorrencias(
    execution_id: str,
    *,
    tabela: str | None = None,
    dimensao: str | None = None,
    coluna: str | None = None,
    classificacao: str | None = None,
    regra: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Consulta ocorrências consolidadas sem carregar o relatório inteiro."""
    _validar_paginacao(page, page_size)

    filtros = {
        "tabela": tabela,
        "dimensao": dimensao,
        "coluna": coluna,
        "classificacao": classificacao,
        "regra": regra,
    }

    def registros_filtrados():
        for registro in _iterar_itens(
            execution_id, "resultados_consolidados.detalhes.item"
        ):
            if isinstance(registro, dict) and _corresponde(registro, filtros):
                yield registro

    return _paginar_iteravel(
        registros_filtrados(), page=page, page_size=page_size
    )


def consultar_evidencias(
    execution_id: str,
    *,
    tabela: str,
    dimensao: str,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Consulta detalhes brutos de uma dimensão para uma tabela."""
    _validar_paginacao(page, page_size)

    if not isinstance(tabela, str) or not tabela.strip():
        raise ValueError("tabela deve ser informada.")

    if not isinstance(dimensao, str):
        raise ValueError("dimensao inválida.")

    dimensao_normalizada = dimensao.strip().casefold()

    if dimensao_normalizada not in DIMENSOES_SUPORTADAS:
        raise ValueError(
            "dimensao deve ser completude, consistencia, unicidade ou validade."
        )

    tabela_normalizada = tabela.strip()

    if "." in tabela_normalizada:
        raise ValueError(
            "Nome de tabela com ponto não é suportado neste caminho de consulta."
        )

    prefixo = (
        f"regras_qualidade.{tabela_normalizada}."
        f"{dimensao_normalizada}.detalhes.item"
    )

    registros = _iterar_itens(execution_id, prefixo)

    resultado = _paginar_iteravel(
        registros, page=page, page_size=page_size
    )

    if dimensao_normalizada == "consistencia":
        comparacoes = _iterar_itens(
            execution_id,
            f"regras_qualidade.{tabela_normalizada}."
            "consistencia.comparacoes.item",
        )

        resultado["comparacoes"] = _paginar_iteravel(
            comparacoes, page=page, page_size=page_size
        )["items"]

    return resultado


def consultar_diagnosticos(
    execution_id: str,
    *,
    tabela: str | None = None,
    classificacao: str | None = None,
    severidade: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Consulta diagnósticos via SQLite V2, com fallback para o ZIP."""
    execution_id = _validar_execution_id(execution_id)
    _validar_paginacao(page, page_size)

    if tabela is not None and (
        not isinstance(tabela, str) or not tabela.strip() or "." in tabela
    ):
        raise ValueError("tabela inválida.")

    # O SQLite otimizado possui âncoras para consultas por tabela.
    # Índices V1 ou incompatíveis devem recorrer ao ZIP.
    if tabela is not None:
        try:
            return consultar_indice_diagnosticos(
                execution_id,
                tabela=tabela.strip(),
                classificacao=classificacao,
                severidade=severidade,
                page=page,
                page_size=page_size,
            )
        except (FileNotFoundError, sqlite3.Error):
            pass

    # Sem tabela ou sem índice V2 compatível, utiliza o ZIP oficial.
    tabelas = [tabela.strip()] if tabela else listar_tabelas(execution_id)

    filtros = {
        "classificacao": classificacao,
        "severidade": severidade,
    }

    def registros_filtrados():
        for nome_tabela in tabelas:
            prefixo = (
                "diagnosticos_automaticos.tabelas."
                f"{nome_tabela}.diagnosticos.item"
            )

            for registro in _iterar_itens(execution_id, prefixo):
                if not isinstance(registro, dict):
                    continue

                registro_com_tabela = dict(registro)
                registro_com_tabela.setdefault("tabela", nome_tabela)

                if _corresponde(registro_com_tabela, filtros):
                    yield registro_com_tabela

    return _paginar_iteravel(
        registros_filtrados(), page=page, page_size=page_size
    )
