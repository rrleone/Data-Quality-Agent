import io
import json
import shutil
import uuid

import zipfile

from datetime import datetime
from pathlib import Path
from typing import Any

from services import modo


PROJECT_DIR = Path(__file__).resolve().parents[2]

TEMP_DIR = PROJECT_DIR / "data" / "execucoes_temporarias"
HISTORY_DIR = PROJECT_DIR / "data" / "saida_teste" / "historico"
REPORTS_HISTORY_DIR = PROJECT_DIR / "data" / "relatorios_historico"


def registrar_metadados(
    resultado: dict[str, Any],
    execution_id: str,
    data_inicio: datetime,
    data_fim: datetime,
    duracao_segundos: float,
    arquivos_processados: list[str],
) -> dict[str, Any]:
    modo.exigir_escrita("registrar o histórico")
    if not isinstance(resultado, dict):
        raise ValueError("O resultado deve ser um dicionário.")

    if not execution_id:
        raise ValueError("O execution_id é obrigatório.")

    if not isinstance(arquivos_processados, list):
        raise ValueError("arquivos_processados deve ser uma lista.")

    resultado["metadados_execucao"] = {
        "execution_id": execution_id,
        "data_inicio": data_inicio.isoformat(),
        "data_fim": data_fim.isoformat(),
        "duracao_segundos": round(duracao_segundos, 4),
        "arquivos_processados": arquivos_processados,
        "total_arquivos_processados": len(arquivos_processados),
        "status": resultado.get("status", "indefinido"),
    }

    return resultado


def _salvar_json_atomico(caminho: Path, conteudo: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name("." + caminho.name + ".tmp")

    try:
        with temporario.open("w", encoding="utf-8") as arquivo:
            json.dump(
                conteudo,
                arquivo,
                ensure_ascii=False,
                indent=2,
                default=str,
            )

        temporario.replace(caminho)

    finally:
        if temporario.exists():
            temporario.unlink()


def salvar_relatorios(
    resultado: dict[str, Any],
    execution_id: str,
) -> tuple[Path, Path]:
    modo.exigir_escrita("salvar relatórios")
    if not isinstance(resultado, dict):
        raise ValueError("O resultado deve ser um dicionário.")

    try:
        uuid.UUID(execution_id)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("execution_id inválido.")

    REPORTS_HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    nome_zip = f"relatorio_data_quality_{execution_id}.zip"
    zip_file = REPORTS_HISTORY_DIR / nome_zip
    zip_temp = REPORTS_HISTORY_DIR / f".{nome_zip}.tmp"

    if zip_file.exists():
        raise FileExistsError(
            f"Já existe um relatório permanente para a execução {execution_id}."
        )

    arquivo_permanente_criado = False

    try:
        # O JSON completo é serializado diretamente dentro do ZIP.
        # Não é criada uma segunda cópia descompactada em disco.
        with zipfile.ZipFile(
            zip_temp,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
            allowZip64=True,
        ) as pacote:
            with pacote.open(
                "relatorio_data_quality.json",
                mode="w",
                force_zip64=True,
            ) as destino_binario:
                with io.TextIOWrapper(
                    destino_binario,
                    encoding="utf-8",
                ) as destino_texto:
                    json.dump(
                        resultado,
                        destino_texto,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )

        # A publicação do ZIP ocorre por substituição atômica.
        zip_temp.replace(zip_file)
        arquivo_permanente_criado = True

        resumo = resultado.get(
            "resultados_consolidados", {}
        ).get("resumo", {})

        metadados = resultado.get("metadados_execucao", {})

        registro = {
            "status": resultado.get("status", "indefinido"),
            "metadados_execucao": metadados,
            "resultados_consolidados": {
                "resumo": resumo,
            },
        }

        HISTORY_DIR.mkdir(parents=True, exist_ok=True)

        summary_file = (
            HISTORY_DIR / f"resumo_execucao_{execution_id}.json"
        )

        _salvar_json_atomico(summary_file, registro)

        return zip_file, summary_file

    except Exception:
        if zip_temp.exists():
            zip_temp.unlink()

        # Evita deixar um ZIP sem registro de histórico caso
        # a gravação do resumo apresente falha.
        if arquivo_permanente_criado and zip_file.exists():
            zip_file.unlink()

        raise


def limpar_execucao(execution_id: str) -> bool:
    modo.exigir_escrita("apagar execuções")
    try:
        uuid.UUID(execution_id)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("execution_id inválido.")

    pasta = (TEMP_DIR / execution_id).resolve()
    raiz = TEMP_DIR.resolve()

    if pasta.parent != raiz:
        raise ValueError("Caminho de execução inválido.")

    if not pasta.exists():
        return False

    # Remove exclusivamente a pasta temporária.
    # Os relatórios permanentes ficam em REPORTS_HISTORY_DIR.
    shutil.rmtree(pasta)

    return True
