from __future__ import annotations

import json
import sqlite3
import uuid
import zipfile
import zlib

from decimal import Decimal
from pathlib import Path
from typing import Any

import ijson

from services import modo


PROJECT_DIR = Path(__file__).resolve().parents[2]
INDEX_DIR = PROJECT_DIR / "data" / "relatorios_historico" / "indices"

JSON_MEMBER = "relatorio_data_quality.json"
PAGE_SIZE_MAX = 500
BATCH_SIZE = 1000
ANCHOR_INTERVAL = 500
COMPRESSION_LEVEL = 6


def _validar_execution_id(execution_id: str) -> str:
    try:
        return str(uuid.UUID(str(execution_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("execution_id inválido.") from exc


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


def _normalizar_valores(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        if valor == valor.to_integral_value():
            return int(valor)
        return float(valor)

    if isinstance(valor, dict):
        return {
            chave: _normalizar_valores(conteudo)
            for chave, conteudo in valor.items()
        }

    if isinstance(valor, list):
        return [_normalizar_valores(item) for item in valor]

    return valor


def _serializar_registro(registro: dict[str, Any]) -> bytes:
    conteudo = json.dumps(
        _normalizar_valores(registro),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return zlib.compress(conteudo, level=COMPRESSION_LEVEL)


def _desserializar_registro(conteudo: bytes) -> dict[str, Any]:
    return json.loads(zlib.decompress(conteudo).decode("utf-8"))


def _resolver_caminho_indice(
    execution_id: str,
    diretorio_indices: Path | None = None,
) -> Path:
    execution_id = _validar_execution_id(execution_id)
    diretorio = Path(diretorio_indices or INDEX_DIR)

    return diretorio / f"diagnosticos_{execution_id}.sqlite"


def _listar_tabelas_zip(zip_path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(zip_path, mode="r") as pacote:
            with pacote.open(JSON_MEMBER, mode="r") as membro:
                nomes = [
                    str(nome)
                    for nome, _ in ijson.kvitems(
                        membro, "perfilamento.tabelas"
                    )
                ]
    except KeyError as exc:
        raise ValueError(
            f"O ZIP não contém o arquivo obrigatório {JSON_MEMBER}."
        ) from exc

    return sorted(set(nomes), key=str.casefold)


def _registrar_ancora(
    lote: list[tuple],
    *,
    tabela: str,
    tipo: str,
    classificacao: str,
    severidade: str,
    posicao: int,
    ordem: int,
) -> None:
    if posicao % ANCHOR_INTERVAL == 0:
        lote.append(
            (
                tabela,
                tipo,
                classificacao,
                severidade,
                posicao,
                ordem,
            )
        )


def _gravar_lote(
    conexao: sqlite3.Connection,
    lote: list[tuple],
    ancora_lote: list[tuple],
) -> None:
    if lote:
        conexao.executemany(
            """
            INSERT INTO diagnosticos (
                tabela,
                ordem,
                classificacao,
                severidade,
                registro_comprimido
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            lote,
        )
        lote.clear()

    if ancora_lote:
        conexao.executemany(
            """
            INSERT INTO page_anchors (
                tabela,
                tipo_filtro,
                classificacao,
                severidade,
                posicao,
                ordem
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ancora_lote,
        )
        ancora_lote.clear()


def criar_indice_diagnosticos(
    zip_path: Path,
    execution_id: str,
    diretorio_indices: Path | None = None,
) -> Path:
    """Cria índice SQLite comprimido com pontos de referência."""
    modo.exigir_escrita("criar índices")
    execution_id = _validar_execution_id(execution_id)
    zip_path = Path(zip_path)

    if not zip_path.is_file():
        raise FileNotFoundError(f"Relatório ZIP não encontrado: {zip_path}")

    destino = _resolver_caminho_indice(
        execution_id, diretorio_indices
    )
    destino.parent.mkdir(parents=True, exist_ok=True)

    temporario = destino.with_name("." + destino.name + ".tmp")

    if destino.exists():
        raise FileExistsError(
            f"Já existe um índice para a execução {execution_id}."
        )

    try:
        tabelas = _listar_tabelas_zip(zip_path)

        with sqlite3.connect(temporario) as conexao:
            conexao.execute("PRAGMA journal_mode=DELETE")
            conexao.execute("PRAGMA synchronous=FULL")

            conexao.execute(
                """
                CREATE TABLE diagnosticos (
                    tabela TEXT NOT NULL,
                    ordem INTEGER NOT NULL,
                    classificacao TEXT,
                    severidade TEXT,
                    registro_comprimido BLOB NOT NULL,
                    PRIMARY KEY (tabela, ordem)
                )
                """
            )

            conexao.execute(
                """
                CREATE INDEX idx_diagnosticos_filtros
                ON diagnosticos (
                    tabela,
                    classificacao,
                    severidade,
                    ordem
                )
                """
            )

            conexao.execute(
                """
                CREATE TABLE page_anchors (
                    tabela TEXT NOT NULL,
                    tipo_filtro TEXT NOT NULL,
                    classificacao TEXT NOT NULL,
                    severidade TEXT NOT NULL,
                    posicao INTEGER NOT NULL,
                    ordem INTEGER NOT NULL,
                    PRIMARY KEY (
                        tabela,
                        tipo_filtro,
                        classificacao,
                        severidade,
                        posicao
                    )
                )
                """
            )

            conexao.execute(
                """
                CREATE INDEX idx_page_anchors_busca
                ON page_anchors (
                    tabela,
                    tipo_filtro,
                    classificacao,
                    severidade,
                    posicao
                )
                """
            )

            conexao.execute(
                """
                CREATE TABLE metadados (
                    chave TEXT PRIMARY KEY,
                    valor TEXT NOT NULL
                )
                """
            )

            conexao.executemany(
                "INSERT INTO metadados (chave, valor) VALUES (?, ?)",
                [
                    ("execution_id", execution_id),
                    ("versao_indice", "2"),
                    ("intervalo_ancoras", str(ANCHOR_INTERVAL)),
                ],
            )

            total_diagnosticos = 0

            for nome_tabela in tabelas:
                prefixo = (
                    "diagnosticos_automaticos.tabelas."
                    f"{nome_tabela}.diagnosticos.item"
                )

                lote = []
                ancora_lote = []

                contagem_total = 0
                contagem_classificacao: dict[str, int] = {}
                contagem_severidade: dict[str, int] = {}
                contagem_combinacao: dict[tuple[str, str], int] = {}

                with zipfile.ZipFile(zip_path, mode="r") as pacote:
                    with pacote.open(JSON_MEMBER, mode="r") as membro:
                        registros = ijson.items(membro, prefixo)

                        for registro in registros:
                            if not isinstance(registro, dict):
                                continue

                            contagem_total += 1
                            total_diagnosticos += 1

                            classificacao = str(
                                registro.get("classificacao") or ""
                            ).strip().casefold()

                            severidade = str(
                                registro.get("severidade") or ""
                            ).strip().casefold()

                            lote.append(
                                (
                                    nome_tabela,
                                    contagem_total,
                                    classificacao,
                                    severidade,
                                    _serializar_registro(registro),
                                )
                            )

                            posicao_total = contagem_total - 1

                            _registrar_ancora(
                                ancora_lote,
                                tabela=nome_tabela,
                                tipo="todos",
                                classificacao="",
                                severidade="",
                                posicao=posicao_total,
                                ordem=contagem_total,
                            )

                            contagem_classificacao[classificacao] = (
                                contagem_classificacao.get(
                                    classificacao, 0
                                ) + 1
                            )

                            posicao_classificacao = (
                                contagem_classificacao[classificacao] - 1
                            )

                            _registrar_ancora(
                                ancora_lote,
                                tabela=nome_tabela,
                                tipo="classificacao",
                                classificacao=classificacao,
                                severidade="",
                                posicao=posicao_classificacao,
                                ordem=contagem_total,
                            )

                            contagem_severidade[severidade] = (
                                contagem_severidade.get(severidade, 0) + 1
                            )

                            posicao_severidade = (
                                contagem_severidade[severidade] - 1
                            )

                            _registrar_ancora(
                                ancora_lote,
                                tabela=nome_tabela,
                                tipo="severidade",
                                classificacao="",
                                severidade=severidade,
                                posicao=posicao_severidade,
                                ordem=contagem_total,
                            )

                            chave = (classificacao, severidade)

                            contagem_combinacao[chave] = (
                                contagem_combinacao.get(chave, 0) + 1
                            )

                            posicao_combinacao = (
                                contagem_combinacao[chave] - 1
                            )

                            _registrar_ancora(
                                ancora_lote,
                                tabela=nome_tabela,
                                tipo="combinado",
                                classificacao=classificacao,
                                severidade=severidade,
                                posicao=posicao_combinacao,
                                ordem=contagem_total,
                            )

                            if len(lote) >= BATCH_SIZE:
                                _gravar_lote(
                                    conexao, lote, ancora_lote
                                )

                _gravar_lote(conexao, lote, ancora_lote)

            conexao.execute(
                """
                INSERT INTO metadados (chave, valor)
                VALUES (?, ?)
                """,
                ("total_diagnosticos", str(total_diagnosticos)),
            )

        temporario.replace(destino)
        return destino

    except Exception:
        if temporario.exists():
            temporario.unlink()
        raise


def _obter_ancora(
    conexao: sqlite3.Connection,
    *,
    tabela: str,
    tipo_filtro: str,
    classificacao: str,
    severidade: str,
    offset: int,
) -> tuple[int, int] | None:
    return conexao.execute(
        """
        SELECT posicao, ordem
        FROM page_anchors
        WHERE tabela = ?
          AND tipo_filtro = ?
          AND classificacao = ?
          AND severidade = ?
          AND posicao <= ?
        ORDER BY posicao DESC
        LIMIT 1
        """,
        (
            tabela,
            tipo_filtro,
            classificacao,
            severidade,
            offset,
        ),
    ).fetchone()


def consultar_indice_diagnosticos(
    execution_id: str,
    *,
    tabela: str | None = None,
    classificacao: str | None = None,
    severidade: str | None = None,
    page: int = 1,
    page_size: int = 50,
    diretorio_indices: Path | None = None,
) -> dict[str, Any]:
    """Consulta diagnósticos com compressão e paginação por âncoras."""
    execution_id = _validar_execution_id(execution_id)
    page, page_size = _validar_paginacao(page, page_size)

    caminho = _resolver_caminho_indice(
        execution_id, diretorio_indices
    )

    if not caminho.is_file():
        raise FileNotFoundError(
            f"Índice não encontrado para a execução {execution_id}."
        )

    filtros = []
    parametros: list[Any] = []

    if tabela is not None:
        if not isinstance(tabela, str) or not tabela.strip():
            raise ValueError("tabela inválida.")
        tabela = tabela.strip()
        filtros.append("tabela = ?")
        parametros.append(tabela)

    if classificacao is not None:
        if not isinstance(classificacao, str):
            raise ValueError("classificacao inválida.")
        classificacao = classificacao.strip().casefold()
        filtros.append("classificacao = ?")
        parametros.append(classificacao)

    if severidade is not None:
        if not isinstance(severidade, str):
            raise ValueError("severidade inválida.")
        severidade = severidade.strip().casefold()
        filtros.append("severidade = ?")
        parametros.append(severidade)

    offset = (page - 1) * page_size
    deslocamento = offset

    usar_ancora = tabela is not None

    if usar_ancora:
        if classificacao is not None and severidade is not None:
            tipo_filtro = "combinado"
            chave_classificacao = classificacao
            chave_severidade = severidade
        elif classificacao is not None:
            tipo_filtro = "classificacao"
            chave_classificacao = classificacao
            chave_severidade = ""
        elif severidade is not None:
            tipo_filtro = "severidade"
            chave_classificacao = ""
            chave_severidade = severidade
        else:
            tipo_filtro = "todos"
            chave_classificacao = ""
            chave_severidade = ""

    where = " WHERE " + " AND ".join(filtros) if filtros else ""

    with sqlite3.connect(caminho) as conexao:
        if usar_ancora:
            ancora = _obter_ancora(
                conexao,
                tabela=tabela,
                tipo_filtro=tipo_filtro,
                classificacao=chave_classificacao,
                severidade=chave_severidade,
                offset=offset,
            )

            if ancora is not None:
                posicao_ancora, ordem_ancora = ancora
                deslocamento = offset - posicao_ancora

                filtros.append("ordem >= ?")
                parametros.append(ordem_ancora)

                where = " WHERE " + " AND ".join(filtros)

        sql = (
            "SELECT registro_comprimido, tabela "
            "FROM diagnosticos"
            + where
            + " ORDER BY tabela, ordem LIMIT ? OFFSET ?"
        )

        parametros.extend([page_size + 1, deslocamento])
        linhas = conexao.execute(sql, parametros).fetchall()

    has_next = len(linhas) > page_size
    itens = []

    for registro_comprimido, nome_tabela in linhas[:page_size]:
        registro = _desserializar_registro(registro_comprimido)
        registro.setdefault("tabela", nome_tabela)
        itens.append(registro)

    return {
        "items": itens,
        "page": page,
        "page_size": page_size,
        "has_previous": page > 1,
        "has_next": has_next,
    }