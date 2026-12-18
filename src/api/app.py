"""Aplicação FastAPI. A execução roda fora da requisição (executor), o estado fica em execucao.json."""
from __future__ import annotations

import re
import secrets
import shutil
import tempfile
import uuid
import zipfile
from contextlib import asynccontextmanager
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException as HTTPExceptionStarlette

from src.api import estado, trabalho
from src.api.config import Config
from src.servico.execucao import VERSAO_ESQUEMA
from src.servico import EXTENSOES, ErroEntrada, nome_arquivo_seguro, validar_contrato_arquivo

CONJUNTO = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
BOOLEANOS = {"true": True, "1": True, "false": False, "0": False}
CODIGOS_HTTP = {404: "nao_encontrado", 405: "metodo_nao_permitido"}
BLOCO = 1024 * 1024


class ErroApi(Exception):
    def __init__(self, status: int, codigo: str, mensagem: str):
        super().__init__(mensagem)
        self.status, self.codigo, self.mensagem = status, codigo, mensagem


def _resposta_erro(status: int, codigo: str, mensagem: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"erro": {"codigo": codigo, "mensagem": mensagem}}, status_code=status, headers=headers)


class _ExecutorPreguicoso:
    """Processos separados (spawn): criados só no primeiro job."""

    def __init__(self, workers: int):
        self._workers, self._pool = workers, None

    def submit(self, fn, *args, **kwargs):
        if self._pool is None:
            from concurrent.futures import ProcessPoolExecutor
            self._pool = ProcessPoolExecutor(max_workers=self._workers, mp_context=get_context("spawn"))
        return self._pool.submit(fn, *args, **kwargs)

    def shutdown(self, *args, **kwargs):
        if self._pool is not None:
            self._pool.shutdown(*args, **kwargs)


def _booleano(nome: str, bruto: str | None, padrao: bool) -> bool:
    if bruto is None or bruto == "":
        return padrao
    try:
        return BOOLEANOS[bruto.strip().lower()]
    except KeyError:
        raise ErroApi(422, "parametro_invalido", f"'{nome}' deve ser true ou false (recebi {bruto!r}).") from None


def criar_app(config: Config | None = None, executor: Any = None) -> FastAPI:
    config = config or Config.from_env()
    raiz = config.pasta_execucoes
    proprio = executor is None
    pool = _ExecutorPreguicoso(config.workers) if proprio else executor

    @asynccontextmanager
    async def ciclo(_: FastAPI):
        if raiz.is_dir():
            estado.marcar_interrompidas(raiz)
        yield
        if proprio:
            pool.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="Data Quality Agent", version="1", lifespan=ciclo)
    if raiz.is_dir():   # também fora do ciclo de vida (TestClient sem `with`)
        estado.marcar_interrompidas(raiz)

    @app.middleware("http")
    async def limite_da_requisicao(request: Request, chamar):
        tamanho = request.headers.get("content-length")
        if request.method == "POST" and tamanho and tamanho.isdigit() and int(tamanho) > config.max_requisicao:
            return _resposta_erro(413, "requisicao_grande",
                                  f"A requisição passa do limite de {config.max_requisicao // 2**20} MB.")
        return await chamar(request)

    token = (config.token or "").strip().encode("utf-8")
    if config.token and not token:
        raise ValueError("DQA_TOKEN só tem espaços: defina um token de verdade ou deixe a variável vazia.")

    if token:
        # Middleware (e não dependência) para recusar antes de o corpo do upload ser lido. Só /saude fica aberta.
        @app.middleware("http")
        async def exigir_token(request: Request, chamar):
            if request.url.path == "/saude":
                return await chamar(request)
            partes = request.headers.get("authorization", "").split(" ", 1)
            enviado = partes[1].encode("utf-8") if len(partes) == 2 and partes[0].lower() == "bearer" else b""
            if not (secrets.compare_digest(enviado, token) and enviado):
                return _resposta_erro(401, "nao_autorizado", "Token ausente ou inválido.",
                                      {"WWW-Authenticate": "Bearer"})
            return await chamar(request)

    @app.exception_handler(ErroApi)
    async def _(_: Request, erro: ErroApi):
        return _resposta_erro(erro.status, erro.codigo, erro.mensagem)

    @app.exception_handler(HTTPExceptionStarlette)
    async def _http(_: Request, erro: HTTPExceptionStarlette):
        return _resposta_erro(erro.status_code, CODIGOS_HTTP.get(erro.status_code, "erro_http"), str(erro.detail))

    @app.exception_handler(RequestValidationError)
    async def _validacao(_: Request, erro: RequestValidationError):
        campos = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in erro.errors())
        return _resposta_erro(422, "parametro_invalido", campos or "Parâmetros inválidos.")

    @app.exception_handler(Exception)
    async def _interno(_: Request, erro: Exception):
        return _resposta_erro(500, "erro_interno", "Erro interno da API.")

    def pasta_de(execucao_id: str) -> Path:
        if not estado.id_valido(execucao_id) or not (raiz / execucao_id / "execucao.json").is_file():
            raise ErroApi(404, "execucao_nao_encontrada", "Execução não encontrada.")
        return raiz / execucao_id

    def concluida(execucao_id: str) -> tuple[Path, dict]:
        pasta = pasta_de(execucao_id)
        dados = estado.ler(pasta)
        if dados is None:
            raise ErroApi(404, "execucao_nao_encontrada", "Execução não encontrada.")
        if dados["estado"] != "concluida":
            raise ErroApi(409, "resultado_indisponivel",
                          f"A execução está '{dados['estado']}': não há resultado para entregar.")
        return pasta, dados

    @app.get("/saude")
    def saude():
        return {"status": "ok"}

    @app.post("/v1/execucoes", status_code=202)
    async def criar(
        arquivos: list[UploadFile] | None = File(default=None),
        contrato: UploadFile | None = File(default=None),
        conjunto: str | None = Form(default=None),
        tratar: str | None = Form(default=None),
        invariantes: str | None = Form(default=None),
    ):
        arquivos = [a for a in (arquivos or []) if a.filename]
        if not arquivos:
            raise ErroApi(400, "sem_arquivos", "Envie ao menos um arquivo no campo 'arquivos'.")
        nomes, tabelas = [], set()
        for a in arquivos:
            if Path(str(a.filename).strip().replace("\\", "/")).suffix.lower() not in EXTENSOES:
                raise ErroApi(415, "formato_nao_suportado",
                              f"Arquivo '{a.filename}': use CSV, Parquet, XLS ou XLSX.")
            try:
                nome = nome_arquivo_seguro(a.filename)
            except ErroEntrada as erro:
                raise ErroApi(400, "nome_invalido", str(erro)) from None
            if Path(nome).stem.lower() in tabelas:
                raise ErroApi(400, "tabela_repetida", f"Dois arquivos para a mesma tabela: '{nome}'.")
            tabelas.add(Path(nome).stem.lower())
            nomes.append(nome)

        conjunto = (conjunto or "").strip() or "execucao"
        if not CONJUNTO.match(conjunto):
            raise ErroApi(422, "parametro_invalido", "'conjunto' aceita letras, números, '_', '-' e '.' (até 80).")
        texto_contrato = None
        if contrato is not None and contrato.filename:
            bruto = await contrato.read(config.max_contrato + 1)
            if len(bruto) > config.max_contrato:
                raise ErroApi(413, "contrato_grande", f"O contrato passa de {config.max_contrato // 2**20} MB.")
            try:
                dados_contrato = yaml.safe_load(bruto.decode("utf-8"))
                if not isinstance(dados_contrato, dict):
                    raise ErroEntrada("O contrato deve ser um mapeamento YAML.")
                validar_contrato_arquivo(dados_contrato)
            except (yaml.YAMLError, UnicodeDecodeError, ErroEntrada) as erro:
                raise ErroApi(422, "contrato_invalido", f"Contrato inválido: {erro}") from None
            texto_contrato = bruto
        fazer_tratar = _booleano("tratar", tratar, texto_contrato is not None)
        if fazer_tratar and texto_contrato is None:
            raise ErroApi(422, "parametro_invalido", "'tratar' exige o campo 'contrato'.")
        com_invariantes = _booleano("invariantes", invariantes, True)

        execucao_id = str(uuid.uuid4())
        pasta = raiz / execucao_id
        (pasta / "entrada").mkdir(parents=True)
        try:
            total = 0
            for a, nome in zip(arquivos, nomes):
                tamanho = 0
                with open(pasta / "entrada" / nome, "wb") as saida:
                    while bloco := await a.read(BLOCO):
                        tamanho += len(bloco)
                        total += len(bloco)
                        if tamanho > config.max_arquivo:
                            raise ErroApi(413, "arquivo_grande",
                                          f"'{nome}' passa do limite de {config.max_arquivo // 2**20} MB.")
                        if total > config.max_requisicao:
                            raise ErroApi(413, "requisicao_grande",
                                          f"A requisição passa do limite de {config.max_requisicao // 2**20} MB.")
                        saida.write(bloco)
            if texto_contrato is not None:
                (pasta / "contrato.yaml").write_bytes(texto_contrato)
        except BaseException:
            shutil.rmtree(pasta, ignore_errors=True)
            raise
        dados = {"id": execucao_id, "run_id": execucao_id, "versao_esquema": VERSAO_ESQUEMA, "estado": "em_fila", "criada_em": estado.agora(), "iniciada_em": None,
                 "concluida_em": None, "conjunto": conjunto, "tratar": fazer_tratar,
                 "invariantes": com_invariantes, "arquivos": sorted(nomes), "erro": None, "resumo": None}
        estado.gravar(pasta, dados)
        try:
            futuro = pool.submit(trabalho.executar_job, str(pasta))
        except Exception as erro:  # noqa: BLE001
            estado.marcar_erro(pasta, "execucao_falhou", f"Não foi possível iniciar a execução: {erro}")
        else:
            def ao_terminar(f, pasta=pasta):
                if f.cancelled() or f.exception() is not None:   # o processo morreu antes de gravar o estado
                    estado.marcar_erro(pasta, "execucao_falhou", "O processo da execução terminou de forma inesperada.",
                                       so_se_aberta=True)
            futuro.add_done_callback(ao_terminar)
        return JSONResponse({"id": execucao_id, "estado": "em_fila"}, status_code=202,
                            headers={"Location": f"/v1/execucoes/{execucao_id}"})

    @app.get("/v1/execucoes/{execucao_id}")
    def consultar(execucao_id: str):
        dados = estado.ler(pasta_de(execucao_id))
        if dados is None:
            raise ErroApi(404, "execucao_nao_encontrada", "Execução não encontrada.")
        return dados

    @app.get("/v1/execucoes/{execucao_id}/relatorio")
    def relatorio(execucao_id: str):
        pasta, _ = concluida(execucao_id)
        return FileResponse(pasta / "resultado" / "relatorio.json", media_type="application/json")

    @app.get("/v1/execucoes/{execucao_id}/invariantes")
    def invariantes_(execucao_id: str):
        _, dados = concluida(execucao_id)
        lista = (dados.get("resumo") or {}).get("invariantes")
        if lista is None:
            raise ErroApi(404, "sem_invariantes", "Esta execução não rodou os invariantes.")
        return lista

    @app.get("/v1/execucoes/{execucao_id}/download")
    def download(execucao_id: str):
        pasta, _ = concluida(execucao_id)
        origem = pasta / "resultado"
        arquivo = tempfile.NamedTemporaryFile(prefix="dqa_", suffix=".zip", delete=False)
        arquivo.close()
        with zipfile.ZipFile(arquivo.name, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(origem.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(origem).as_posix())
        return FileResponse(arquivo.name, media_type="application/zip", filename=f"execucao_{execucao_id}.zip",
                            background=BackgroundTask(Path(arquivo.name).unlink, missing_ok=True))

    return app
