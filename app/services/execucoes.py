"""Execuções do app: cada uma numa pasta data/execucoes/<id>/.

    execucao.json            id, data, conjunto, origem, regras usadas, totais, status
    entrada/                 arquivos enviados, byte a byte (só na análise)
    contrato_sugerido.yaml   sugestão de regras do motor (nunca aplicada)
    relatorio.json           relatório completo do motor
    regras.yaml              regras aprovadas usadas (só na execução com regras)
    saida/                   clean/, quarantine/, report/ do tratamento
    invariantes.json         os 5 invariantes do tratamento

Fluxo: `nova_analise` grava a entrada e roda o motor sem regras. `executar_com_regras`
cria outra execução, com `origem` apontando para a análise, lê a entrada dela (sem
copiar), roda o motor com as regras, o tratamento e os invariantes. As execuções
antigas (data/saida_teste/historico) continuam listadas, marcadas como legado.

Aqui não há regra de qualidade: tudo vem de src/ (pipeline, tratamento, invariantes).
"""
from __future__ import annotations

import shutil
import uuid
from functools import lru_cache
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ui import formato
from src.contract.contrato import config_tratamento
from src.contract.sugestao_contrato import salvar_contrato_sugerido
from src.monitoring import execution_history
from src.monitoring import historical_report_reader as leitor
from src.orchestration.data_quality_pipeline import DataQualityPipeline
from src.servico.entrada import EXTENSOES, nome_arquivo_seguro  # noqa: F401  (reexportados para o app)
from src.servico.erros import ErroEntrada, ErroExecucao
from src.treatment.exportacao import arquivos_da_pasta
from src.treatment.exportacao import tratar as _tratar
from src.treatment.invariantes import checar

from services import caminhos, criterios, modo



# ErroEntrada, ErroExecucao e nome_arquivo_seguro moram em src/servico/ (a CLI e a API usam as mesmas).


def _conjunto(nome: str) -> str:
    try:
        return caminhos.nome_conjunto(nome)
    except ValueError as erro:
        raise ErroEntrada(str(erro)) from erro


def _id_valido(execucao_id: str) -> str:
    try:
        return str(uuid.UUID(str(execucao_id)))
    except (ValueError, TypeError, AttributeError) as erro:
        raise ErroExecucao(f"Execução inválida: {execucao_id!r}.") from erro


def pasta(execucao_id: str) -> Path:
    return caminhos.pasta_execucoes() / _id_valido(execucao_id)


# ---------------------------------------------------------------- leitura

def carregar(execucao_id: str) -> dict[str, Any]:
    arquivo = pasta(execucao_id) / "execucao.json"
    if not arquivo.is_file():
        raise ErroExecucao(f"A execução {execucao_id} não existe mais.")
    return caminhos.ler_json(arquivo)


def relatorio(execucao_id: str) -> dict[str, Any]:
    return caminhos.ler_json(pasta(execucao_id) / "relatorio.json")


def _mensagem_origem(origem: str) -> str:
    return (f"A análise de origem {origem} não existe mais: "
            "carregue os arquivos de novo na Análise.")


def pasta_entrada(execucao_id: str) -> Path:
    """Pasta com os arquivos de entrada; a execução com regras usa a da sua origem."""
    meta = carregar(execucao_id)
    dona = meta.get("origem") or meta["id"]
    entrada = caminhos.pasta_execucoes() / _id_valido(dona) / "entrada"
    if not entrada.is_dir():
        raise ErroExecucao(_mensagem_origem(dona))
    return entrada


def arquivos_entrada(execucao_id: str) -> list[Path]:
    return arquivos_da_pasta(pasta_entrada(execucao_id), ignorar=frozenset())


# ---------------------------------------------------------------- escrita

def tratar(*args, **kwargs):
    """Tratamento (grava clean/, quarantine/ e report/); recusado em modo vitrine."""
    modo.exigir_escrita("tratar os dados")
    return _tratar(*args, **kwargs)


def _agora() -> str:
    return datetime.now().astimezone().isoformat()


def _totais_relatorio(resultado: dict[str, Any]) -> dict[str, Any]:
    tabelas = resultado.get("perfilamento", {}).get("tabelas", {})
    consolidados = resultado.get("resultados_consolidados", {})
    resumo = consolidados.get("resumo", {})
    aprovacao = consolidados.get("aprovacao_tabelas", {})
    return {
        "tabelas": len(tabelas),
        "linhas": sum(int(t.get("resumo", {}).get("total_linhas", 0)) for t in tabelas.values()),
        "violacoes": resumo.get("total_violacoes", 0),
        "alertas": resumo.get("total_alertas", 0),
        "observacoes": criterios.contar_observacoes(consolidados.get("detalhes", [])),
        "criterio_observacoes": criterios.CRITERIO_OBSERVACOES,
        "tabelas_aprovadas": sum(1 for t in aprovacao.values() if t.get("aprovado")),
    }


def _gravar_relatorio(destino: Path, resultado: dict[str, Any]) -> None:
    caminhos.gravar_json(destino / "relatorio.json", resultado)
    salvar_contrato_sugerido(resultado.get("contrato_sugerido", {}),
                             destino / "contrato_sugerido.yaml")


def nova_analise(arquivos: list[tuple[str, bytes]], conjunto: str) -> str:
    """Grava os arquivos enviados e roda o motor sem regras. Devolve o id da execução."""
    modo.exigir_escrita("analisar arquivos novos")
    conjunto = _conjunto(conjunto)
    if not arquivos:
        raise ErroEntrada("Selecione pelo menos um arquivo.")

    nomes, tabelas = [], {}
    for nome, _ in arquivos:
        seguro = nome_arquivo_seguro(nome)
        tabela = Path(seguro).stem
        if tabela in tabelas:
            raise ErroEntrada(
                f"Os arquivos '{tabelas[tabela]}' e '{seguro}' dariam a mesma tabela '{tabela}'.")
        tabelas[tabela] = seguro
        nomes.append(seguro)

    execucao_id = str(uuid.uuid4())
    destino = pasta(execucao_id)
    entrada = destino / "entrada"
    try:
        entrada.mkdir(parents=True)
        for nome, (_, conteudo) in zip(nomes, arquivos):
            (entrada / nome).write_bytes(conteudo)
        meta = {
            "id": execucao_id, "criada_em": _agora(), "conjunto": conjunto, "origem": None,
            "regras": None, "arquivos": sorted(nomes), "status": "em_execucao", "totais": {},
        }
        caminhos.gravar_json(destino / "execucao.json", meta)

        resultado = DataQualityPipeline().run(
            file_paths=arquivos_da_pasta(entrada, ignorar=frozenset()), interpret_with_ai=False)
        _gravar_relatorio(destino, resultado)
        meta.update(status="analisada", concluida_em=_agora(), totais=_totais_relatorio(resultado))
        caminhos.gravar_json(destino / "execucao.json", meta)
    except Exception as erro:
        shutil.rmtree(destino, ignore_errors=True)
        raise ErroExecucao(f"A análise não pôde ser concluída: {erro}") from erro
    return execucao_id


def executar_com_regras(id_origem: str, texto_regras: str, *, versao: int | None = None,
                        conjunto: str | None = None) -> str:
    """Nova execução com as regras aprovadas: motor + tratamento + invariantes."""
    modo.exigir_escrita("executar com as regras")
    try:
        meta_origem = carregar(id_origem)
    except ErroExecucao as erro:
        raise ErroExecucao(_mensagem_origem(id_origem)) from erro
    raiz = meta_origem.get("origem") or meta_origem["id"]
    arquivos = arquivos_entrada(id_origem)
    conjunto = _conjunto(conjunto or meta_origem["conjunto"])

    contrato = yaml.safe_load(texto_regras) or {}
    if not isinstance(contrato, dict):
        raise ErroExecucao("As regras devem ser um mapa (chave: valor) na raiz.")

    execucao_id = str(uuid.uuid4())
    destino = pasta(execucao_id)
    nome_regras = f"{conjunto} v{versao}" if versao is not None else conjunto
    try:
        destino.mkdir(parents=True)
        caminhos.gravar_texto_atomico(destino / "regras.yaml", texto_regras)
        meta = {
            "id": execucao_id, "criada_em": _agora(), "conjunto": conjunto, "origem": raiz,
            "regras": {"conjunto": conjunto, "versao": versao},
            "arquivos": [a.name for a in arquivos], "status": "em_execucao", "totais": {},
        }
        caminhos.gravar_json(destino / "execucao.json", meta)

        resultado = DataQualityPipeline().run(
            file_paths=arquivos, interpret_with_ai=False, contrato=contrato)
        _gravar_relatorio(destino, resultado)

        resumo = tratar(arquivos, resultado, destino / "saida", conjunto=conjunto,
                        config=config_tratamento(contrato), contrato_nome=nome_regras)
        checagens = checar(arquivos, destino / "saida", resultado, contrato, conjunto=conjunto)
        caminhos.gravar_json(destino / "invariantes.json",
                             [asdict(c) | {"nome": c.nome} for c in checagens])

        meta.update(
            status="tratada", concluida_em=_agora(),
            totais=_totais_relatorio(resultado) | resumo["totais"] | {
                "invariantes_ok": all(c.status == "ok" for c in checagens)},
        )
        caminhos.gravar_json(destino / "execucao.json", meta)
    except Exception as erro:
        shutil.rmtree(destino, ignore_errors=True)
        raise ErroExecucao(f"A execução com as regras não pôde ser concluída: {erro}") from erro
    return execucao_id


# ---------------------------------------------------------------- listagem

def _data(texto: str | None) -> datetime:
    try:
        data = datetime.fromisoformat(str(texto))
        return data if data.tzinfo else data.astimezone()
    except (TypeError, ValueError):
        return datetime.min.astimezone()


def _observacoes_nova(meta: dict[str, Any]) -> int:
    """Contagem gravada; execução gravada antes do critério é recontada do relatório."""
    t = meta.get("totais", {})
    if t.get("criterio_observacoes") == criterios.CRITERIO_OBSERVACOES:
        return t.get("observacoes", 0)
    try:
        detalhes = relatorio(meta["id"]).get("resultados_consolidados", {}).get("detalhes", [])
    except (OSError, ValueError):
        return t.get("observacoes", 0)
    return criterios.contar_observacoes(detalhes)


@lru_cache(maxsize=256)
def _observacoes_zip(execucao_id: str, _zip: str, _mtime: int) -> int:
    detalhes = leitor._iterar_itens(execucao_id, "resultados_consolidados.detalhes.item")
    return criterios.contar_observacoes(detalhes)


def observacoes_legado(execucao_id: str) -> int | None:
    """Observações com linha de uma execução antiga, lidas do ZIP (None se o ZIP não existe).

    Cache por caminho e data do ZIP: a primeira listagem lê os ZIPs, as seguintes não.
    """
    try:
        zip_path = leitor._resolver_zip(execucao_id)
        return _observacoes_zip(execucao_id, str(zip_path), zip_path.stat().st_mtime_ns)
    except (FileNotFoundError, ValueError):
        return None


def _linha_nova(meta: dict[str, Any]) -> dict[str, Any]:
    t = meta.get("totais", {})
    regras = meta.get("regras")
    clean, entrada = t.get("clean"), t.get("entrada")
    return {
        "id": meta["id"], "data": meta.get("criada_em"), "conjunto": meta.get("conjunto"),
        "regras": (f"{regras['conjunto']} v{regras['versao']}" if regras and regras.get("versao")
                   else regras["conjunto"] if regras else None),
        "ocorrencias": t.get("violacoes", 0) + t.get("alertas", 0),
        "observacoes": _observacoes_nova(meta),
        "pct_prontos": formato.pct_truncado(clean, entrada) if entrada else None,
        "status": meta.get("status"), "legado": False,
    }


def _linha_legado(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["execution_id"], "data": item.get("data_inicio"), "conjunto": None,
        "regras": None,
        "ocorrencias": item.get("total_violacoes", 0) + item.get("total_alertas", 0),
        "observacoes": None,  # não calculadas na versão anterior: a tela mostra "—"
        "pct_prontos": None,
        "status": item.get("status"), "legado": True,
    }


def _novas() -> list[dict[str, Any]]:
    """Só as execuções novas (concluídas), da mais recente para a mais antiga."""
    linhas = []
    raiz = caminhos.pasta_execucoes()
    if raiz.is_dir():
        for arquivo in raiz.glob("*/execucao.json"):
            try:
                meta = caminhos.ler_json(arquivo)
            except (OSError, ValueError):
                continue
            if meta.get("status") in ("analisada", "tratada"):
                linhas.append(_linha_nova(meta))
    return sorted(linhas, key=lambda l: _data(l["data"]), reverse=True)


def listar() -> list[dict[str, Any]]:
    """Execuções novas e antigas, da mais recente para a mais antiga."""
    linhas = _novas()
    novos = {l["id"] for l in linhas}
    linhas += [_linha_legado(i) for i in execution_history.listar_execucoes()
               if i["execution_id"] not in novos]
    return sorted(linhas, key=lambda l: _data(l["data"]), reverse=True)


def ultima() -> dict[str, Any] | None:
    """A execução nova mais recente (as antigas não têm os dados que a Início mostra)."""
    return next(iter(_novas()), None)


def ultima_analise() -> dict[str, Any] | None:
    """A análise (execução sem regras) mais recente: base da tela Regras.

    Em modo vitrine a execução exibida é a mais recente, com ou sem regras (a vitrine guarda só uma, já tratada)."""
    if modo.e_vitrine():
        return ultima()
    return next((l for l in _novas() if l["regras"] is None), None)


def texto_regras(execucao_id: str) -> str | None:
    """As regras aplicadas na execução (regras.yaml); None se a execução não tem."""
    arquivo = pasta(execucao_id) / "regras.yaml"
    return arquivo.read_text(encoding="utf-8") if arquivo.is_file() else None


def e_legado(execucao_id: str) -> bool:
    return not (pasta(execucao_id) / "execucao.json").is_file()
