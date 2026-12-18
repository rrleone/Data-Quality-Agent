"""Camada de serviço (Etapa 6D): o único caminho que a CLI, a API e a interface chamam.

`executar` lê os arquivos, roda o motor (com o contrato, se houver), grava o relatório e a sugestão e, com
`tratar=True`, grava clean/quarantine/report e confere os 5 invariantes. Layout de saída único, o mesmo de
data/execucoes/<id>/ da interface:

    execucao.json            id, datas, conjunto, arquivos, status, totais
    relatorio.json           relatório completo do motor (+ metadados_execucao)
    contrato_sugerido.yaml   sugestão do motor (nunca aplicada)
    regras.yaml              o contrato usado (só com contrato)
    saida/                   clean/, quarantine/, report/ (só com tratar)
    invariantes.json         os 5 invariantes (só com tratar e invariantes)

Aqui não há regra de qualidade: tudo vem do pipeline, do tratamento e dos invariantes. A pasta de destino tem
que ser nova (ou vazia): duas execuções nunca escrevem no mesmo lugar. Erros de entrada saem antes de gravar
qualquer coisa; falha do motor apaga o que foi gravado.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

from src.contract.contrato import ErroContrato, carregar_contrato, config_tratamento, validar_contrato
from src.monitoring.contexto import com_run_id
from src.monitoring.logger import configure_logger
from src.contract.sugestao_contrato import salvar_contrato_sugerido
from src.ingestion.data_loader import DataLoader
from src.orchestration.data_quality_pipeline import DataQualityPipeline
from src.servico.entrada import id_valido
from src.servico.erros import ErroEntrada, ErroExecucao
from src.treatment import exportacao
from src.treatment.invariantes import Checagem, checar

VERSAO_ESQUEMA = "1"   # versão do formato de execucao.json e do resumo (CLI --json e API)
IGNORAR_PADRAO: tuple[str, ...] = ()   # o serviço não ignora nada; o rodar_agente.py passa ("gabarito.csv",)


@dataclass
class Resultado:
    relatorio: dict[str, Any]
    metadados: dict[str, Any]
    invariantes: list[Checagem] | None = None
    resumo_tratamento: dict[str, Any] | None = None
    saida: Path | None = None
    conjunto: str = ""
    totais: dict[str, Any] = field(default_factory=dict)

    @property
    def codigo_saida(self) -> int:
        """0 sucesso; 1 invariante quebrado; 3 algum arquivo não foi tratado. (2 e 4 saem como exceção.)"""
        if self.invariantes and any(c.status == "falha" for c in self.invariantes):
            return 1
        if self.resumo_tratamento and self.resumo_tratamento.get("nao_tratadas"):
            return 3
        return 0


# ---------------------------------------------------------------- entrada
def _arquivos(entrada: str | Path | Sequence[str | Path], ignorar: Iterable[str]) -> tuple[list[Path], str]:
    """Arquivos a ler e o nome padrão do conjunto."""
    if isinstance(entrada, (str, Path)):
        pasta = Path(entrada)
        if not pasta.is_dir():
            raise ErroEntrada(f"Pasta de entrada não encontrada: {pasta}")
        arquivos = exportacao.arquivos_da_pasta(pasta, frozenset(ignorar))
        if not arquivos:
            raise ErroEntrada(f"Nenhum arquivo suportado em: {pasta}")
        return arquivos, pasta.resolve().name
    arquivos = [Path(a) for a in entrada]
    if not arquivos:
        raise ErroEntrada("Nenhum arquivo informado.")
    for arquivo in arquivos:
        if not arquivo.is_file():
            raise ErroEntrada(f"Arquivo de entrada não encontrado: {arquivo}")
        if arquivo.suffix.lower() not in DataLoader.SUPPORTED_EXTENSIONS:
            raise ErroEntrada(f"Formato não suportado: {arquivo.name}")
    return sorted(arquivos), arquivos[0].resolve().parent.name


def _contrato(contrato: dict[str, Any] | str | Path | None) -> tuple[dict | None, str | None, str | None]:
    """(contrato, texto gravado em regras.yaml, nome do arquivo). Contrato inválido é erro de entrada."""
    if contrato is None:
        return None, None, None
    try:
        if isinstance(contrato, (str, Path)):
            caminho = Path(contrato)
            if not caminho.is_file():
                raise ErroEntrada(f"O contrato não foi encontrado: {caminho}")
            dados = carregar_contrato(caminho)
            texto, nome = caminho.read_text(encoding="utf-8"), str(contrato)
        else:
            dados = contrato
            texto, nome = yaml.safe_dump(dados, sort_keys=False, allow_unicode=True), None
        validar_contrato(dados)
        config_tratamento(dados)
    except ErroContrato as erro:
        raise ErroEntrada(f"O contrato é inválido: {erro}") from erro
    return dados, texto, nome


def _destino(saida: str | Path) -> tuple[Path, bool]:
    destino = Path(saida)
    if destino.exists():
        if not destino.is_dir() or any(destino.iterdir()):
            raise ErroEntrada(f"O destino {destino} já tem conteúdo: use uma pasta nova.")
        return destino, False
    return destino, True


# ---------------------------------------------------------------- gravação
def _gravar_texto(caminho: Path, texto: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=caminho.parent, prefix=f".{caminho.name}.",
                                     suffix=".tmp", delete=False) as arquivo:
        arquivo.write(texto)
        temporario = Path(arquivo.name)
    os.replace(temporario, caminho)


def _gravar_json(caminho: Path, dados: Any) -> None:
    _gravar_texto(caminho, json.dumps(dados, ensure_ascii=False, indent=2, default=str))


def _cronometrar_leitura(pipeline: Any) -> list[float]:
    """Cronometra o `load_multiple` do loader que o próprio pipeline já tem (sem mudar a construção). Soma em [0]."""
    gasto = [0.0]
    loader = getattr(pipeline, "data_loader", None)
    original = getattr(loader, "load_multiple", None)
    if original is None:
        return gasto

    def medido(*args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            gasto[0] += time.perf_counter() - t0
    loader.load_multiple = medido
    return gasto


def _etapa(log: Any, tempos: dict[str, float], nome: str, segundos: float) -> None:
    tempos[nome] = round(segundos, 3)
    log.info("Serviço: etapa concluída | etapa=%s | duração=%.3fs", nome, segundos)


def _agora() -> str:
    return datetime.now().astimezone().isoformat()


def _totais(resultado: dict[str, Any]) -> dict[str, Any]:
    tabelas = resultado.get("perfilamento", {}).get("tabelas", {})
    consolidados = resultado.get("resultados_consolidados", {})
    resumo = consolidados.get("resumo", {})
    aprovacao = consolidados.get("aprovacao_tabelas", {})
    return {
        "tabelas": len(tabelas),
        "linhas": sum(int(t.get("resumo", {}).get("total_linhas", 0)) for t in tabelas.values()),
        "violacoes": resumo.get("total_violacoes", 0),
        "alertas": resumo.get("total_alertas", 0),
        "tabelas_aprovadas": sum(1 for t in aprovacao.values() if t.get("aprovado")),
    }


def _limpar(destino: Path, criado: bool) -> None:
    if criado:
        shutil.rmtree(destino, ignore_errors=True)
        return
    for item in destino.iterdir():
        shutil.rmtree(item, ignore_errors=True) if item.is_dir() else item.unlink(missing_ok=True)


# ---------------------------------------------------------------- serviço
def executar(
    entrada: str | Path | Sequence[str | Path],
    *,
    saida: str | Path,
    contrato: dict[str, Any] | str | Path | None = None,
    tratar: bool = False,
    invariantes: bool = True,
    conjunto: str | None = None,
    ignorar: Iterable[str] = IGNORAR_PADRAO,
    execucao_id: str | None = None,
) -> Resultado:
    """Roda o agente. Levanta ErroEntrada (nada gravado) ou ErroExecucao (o que foi gravado é apagado).

    Todo log emitido durante a execução (pipeline, tratamento) leva o run_id (ContextVar)."""
    if execucao_id is not None and not id_valido(execucao_id):
        raise ErroEntrada("O execucao_id deve ser um uuid canônico (minúsculo, com hífens).")
    execucao_id = execucao_id or str(uuid.uuid4())
    with com_run_id(execucao_id):
        return _executar(entrada, saida=saida, contrato=contrato, tratar=tratar, invariantes=invariantes,
                         conjunto=conjunto, ignorar=ignorar, execucao_id=execucao_id)


def _executar(
    entrada: str | Path | Sequence[str | Path],
    *,
    saida: str | Path,
    contrato: dict[str, Any] | str | Path | None = None,
    tratar: bool = False,
    invariantes: bool = True,
    conjunto: str | None = None,
    ignorar: Iterable[str] = IGNORAR_PADRAO,
    execucao_id: str | None = None,
) -> Resultado:
    """Roda o agente. Levanta ErroEntrada (nada gravado) ou ErroExecucao (o que foi gravado é apagado)."""
    arquivos, conjunto_padrao = _arquivos(entrada, ignorar)
    dados_contrato, texto_contrato, nome_contrato = _contrato(contrato)
    if tratar and dados_contrato is None:
        raise ErroEntrada("O tratamento exige um contrato aprovado (sem contrato o agente só sugere).")
    conjunto = (conjunto or conjunto_padrao).strip()
    if not conjunto:
        raise ErroEntrada("O nome do conjunto está vazio.")
    destino, criado = _destino(saida)
    try:
        destino.mkdir(parents=True, exist_ok=not criado)
    except FileExistsError as erro:   # outra execução criou a pasta entre a checagem e agora
        raise ErroEntrada(f"O destino {destino} já tem conteúdo: use uma pasta nova.") from erro

    execucao_id = execucao_id or str(uuid.uuid4())
    inicio_relogio, inicio = _agora(), time.perf_counter()
    meta: dict[str, Any] = {
        "id": execucao_id, "run_id": execucao_id, "versao_esquema": VERSAO_ESQUEMA, "criada_em": inicio_relogio, "conjunto": conjunto, "origem": None,
        "regras": {"conjunto": conjunto, "versao": None} if dados_contrato is not None else None,
        "arquivos": sorted(a.name for a in arquivos), "status": "em_execucao", "totais": {},
    }
    log = configure_logger()
    log.info("Serviço: execução iniciada | conjunto=%s | arquivos=%d | contrato=%s | tratar=%s",
             conjunto, len(arquivos), dados_contrato is not None, tratar)
    try:
        _gravar_json(destino / "execucao.json", meta)
        if texto_contrato is not None:
            _gravar_texto(destino / "regras.yaml", texto_contrato)

        pipeline = DataQualityPipeline()
        gasto_leitura = _cronometrar_leitura(pipeline)
        t0 = time.perf_counter()
        relatorio = pipeline.run(
            file_paths=arquivos, interpret_with_ai=False, contrato=dados_contrato, execution_id=execucao_id)
        total_motor = time.perf_counter() - t0
        tempos: dict[str, float] = {}
        _etapa(log, tempos, "leitura", gasto_leitura[0])
        _etapa(log, tempos, "motor", max(total_motor - gasto_leitura[0], 0.0))   # perfil, regras, consolidação
        metadados = {
            "execution_id": execucao_id, "data_inicio": inicio_relogio, "data_fim": _agora(),
            "duracao_segundos": round(time.perf_counter() - inicio, 4),
            "arquivos_processados": [a.name for a in arquivos], "total_arquivos_processados": len(arquivos),
            "status": relatorio.get("status", "indefinido"), "contrato": nome_contrato,
        }
        relatorio["metadados_execucao"] = metadados
        _gravar_json(destino / "relatorio.json", relatorio)
        salvar_contrato_sugerido(relatorio.get("contrato_sugerido", {}), destino / "contrato_sugerido.yaml")

        resumo = checagens = None
        if tratar:
            t0 = time.perf_counter()
            resumo = exportacao.tratar(arquivos, relatorio, destino / "saida", conjunto=conjunto,
                                       config=config_tratamento(dados_contrato), contrato_nome=nome_contrato)
            _etapa(log, tempos, "tratamento", time.perf_counter() - t0)
            if invariantes:
                t0 = time.perf_counter()
                checagens = checar(arquivos, destino / "saida", relatorio, dados_contrato, conjunto=conjunto)
                _etapa(log, tempos, "invariantes", time.perf_counter() - t0)
                _gravar_json(destino / "invariantes.json", [asdict(c) | {"nome": c.nome} for c in checagens])

        totais = _totais(relatorio)
        if resumo is not None:
            totais |= resumo["totais"]
        if checagens is not None:
            totais["invariantes_ok"] = all(c.status == "ok" for c in checagens)
        tempos["total"] = round(time.perf_counter() - inicio, 3)
        # tempos_s só no execucao.json (campo opcional: versao_esquema segue "1")
        meta.update(status="tratada" if tratar else "analisada", concluida_em=_agora(), totais=totais,
                    tempos_s=tempos)
        _gravar_json(destino / "execucao.json", meta)
        log.info("Serviço: execução concluída | status=%s | duração=%.3fs", meta["status"],
                 time.perf_counter() - inicio)
    except ErroEntrada as erro:
        log.error("Serviço: execução falhou | tipo=entrada | %s", erro)
        _limpar(destino, criado)
        raise
    except Exception as erro:
        log.error("Serviço: execução falhou | tipo=%s | duração=%.3fs", type(erro).__name__,
                  time.perf_counter() - inicio)
        _limpar(destino, criado)
        raise ErroExecucao(f"A execução não pôde ser concluída: {erro}") from erro
    return Resultado(relatorio=relatorio, metadados=metadados, invariantes=checagens,
                     resumo_tratamento=resumo, saida=destino, conjunto=conjunto, totais=totais)
