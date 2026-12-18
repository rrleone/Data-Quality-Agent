import json
from pathlib import Path
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[2]
HISTORY_DIR = PROJECT_DIR / "data" / "saida_teste" / "historico"
LIMITE_LEGADO_BYTES = 50 * 1024 * 1024


def _ler_arquivo(caminho: Path) -> dict | None:
    try:
        if caminho.stat().st_size > LIMITE_LEGADO_BYTES:
            return None
        with caminho.open("r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            return None
        return dados
    except (OSError, json.JSONDecodeError):
        return None


def _arquivos_historico():
    if not HISTORY_DIR.exists():
        return []
    return sorted(HISTORY_DIR.glob("*.json"))


def listar_execucoes() -> list[dict[str, Any]]:
    execucoes = []

    for arquivo in _arquivos_historico():
        dados = _ler_arquivo(arquivo)
        if not dados:
            continue

        metadados = dados.get("metadados_execucao", {})
        execution_id = metadados.get("execution_id")
        if not execution_id:
            continue

        resumo = dados.get("resultados_consolidados", {}).get("resumo", {})

        execucoes.append({
            "execution_id": execution_id,
            "data_inicio": metadados.get("data_inicio"),
            "data_fim": metadados.get("data_fim"),
            "duracao_segundos": metadados.get("duracao_segundos", 0),
            "status": metadados.get("status", dados.get("status")),
            "total_arquivos_processados": metadados.get(
                "total_arquivos_processados", 0
            ),
            "arquivos_processados": (
                metadados.get("arquivos_processados", [])
                if isinstance(metadados.get("arquivos_processados", []), list)
                else []
            ),
            "total_ocorrencias": resumo.get("total_ocorrencias", 0),
            "total_violacoes": resumo.get("total_violacoes", 0),
            "total_alertas": resumo.get("total_alertas", 0),
            "total_observacoes": resumo.get("total_observacoes", 0),
            "total_regras_violadas": resumo.get("total_regras_violadas", 0),
            "total_tabelas_com_violacoes": resumo.get(
                "total_tabelas_com_violacoes", 0
            ),
            "total_tabelas_com_alertas": resumo.get(
                "total_tabelas_com_alertas", 0
            ),
            "total_tabelas_com_observacoes": resumo.get(
                "total_tabelas_com_observacoes", 0
            ),
        })

    # Evita duplicar registros caso existam arquivos de resumo e relatórios legados.
    unicos = {}
    for item in execucoes:
        unicos[item["execution_id"]] = item

    resultado = list(unicos.values())
    resultado.sort(
        key=lambda item: item.get("data_inicio") or "",
        reverse=True,
    )
    return resultado


def obter_execucao(execution_id: str) -> dict[str, Any]:
    if not execution_id or not isinstance(execution_id, str):
        raise ValueError("Informe um execution_id válido.")

    for arquivo in _arquivos_historico():
        dados = _ler_arquivo(arquivo)
        if dados and dados.get("metadados_execucao", {}).get("execution_id") == execution_id:
            return dados

    raise FileNotFoundError(f"Execução não encontrada: {execution_id}")


def comparar_execucoes(
    execution_id_1: str,
    execution_id_2: str,
) -> dict[str, Any]:
    execucao_1 = obter_execucao(execution_id_1)
    execucao_2 = obter_execucao(execution_id_2)

    meta_1 = execucao_1["metadados_execucao"]
    meta_2 = execucao_2["metadados_execucao"]
    resumo_1 = execucao_1.get("resultados_consolidados", {}).get("resumo", {})
    resumo_2 = execucao_2.get("resultados_consolidados", {}).get("resumo", {})

    indicadores = [
        "total_ocorrencias",
        "total_regras_violadas",
        "total_tabelas_com_violacoes",
    ]
    comparacao = {}

    for indicador in indicadores:
        valor_1 = resumo_1.get(indicador, 0)
        valor_2 = resumo_2.get(indicador, 0)
        comparacao[indicador] = {
            "execucao_1": valor_1,
            "execucao_2": valor_2,
            "diferenca": valor_2 - valor_1,
        }

    duracao_1 = meta_1.get("duracao_segundos", 0)
    duracao_2 = meta_2.get("duracao_segundos", 0)
    comparacao["duracao_segundos"] = {
        "execucao_1": duracao_1,
        "execucao_2": duracao_2,
        "diferenca": round(duracao_2 - duracao_1, 4),
    }

    return {
        "execucao_1": execution_id_1,
        "execucao_2": execution_id_2,
        "comparacao": comparacao,
    }
