"""Capturas e medições das telas do app (Playwright, gratuito). Feito para ser reaproveitado pelo gravar_demo.py (6C).

Funções independentes (importe o módulo e use as que precisar):
    preparar_dados(destino, ids)            copia execuções existentes de data/execucoes para uma raiz de teste
    subir_app(dados, porta)                 context manager: sobe o Streamlit e espera ficar pronto
    abrir_tela(pagina, url, tela)           abre uma tela e espera o Streamlit terminar de desenhar
    fazer_upload(pagina, arquivos)          envia arquivos ao uploader da Análise
    capturar(pagina, caminho)               grava a captura (PNG) do viewport e, ao lado, o texto visível (.txt)
    escopo(pagina)                          a página, ou o iframe, que contém o app (vitrine no Community Cloud)
    verificar_acordado(pagina)              para com mensagem clara se o app estiver hibernando (não clica em nada)
    medir(pagina, tela, esperado)           medições por getBoundingClientRect: transbordo, uma linha, textos no DOM

Uso (grava tudo fora do projeto; nada em data/ nem benchmarks/; o streamlit.log vai para a pasta de saída):
    .venv/bin/python scripts/capturar_telas.py --saida <pasta> [--porta 8765]            sobe o app local (com upload)
    .venv/bin/python scripts/capturar_telas.py --saida <pasta> --url <endereço>          captura um app já no ar (sem upload)
Instalação: `pip install -r requirements-dev.txt` e `python -m playwright install chromium`.
Sai com código 1 se alguma medição falhar.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Iterator

RAIZ = Path(__file__).resolve().parents[1]
RESOLUCOES = ((1280, 1024), (1440, 780), (1920, 1080))
TELAS = ("inicio", "analise", "historico", "ocorrencias", "regras", "entrega", "sobre")
ROTULOS = {"inicio": "Início", "analise": "Análise", "regras": "Regras", "ocorrencias": "Ocorrências",
           "entrega": "Entrega", "historico": "Histórico", "sobre": "Sobre"}
URLS = {"inicio": "", **{t: t for t in TELAS if t != "inicio"}}


# ---------------------------------------------------------------- dados e servidor
def preparar_dados(destino: Path, ids: list[str] | None = None) -> list[str]:
    """Copia execuções de data/execucoes (e as regras) para `destino`. Sem `ids`: a mais recente tratada e a
    mais recente só analisada. O app roda sobre a cópia, nunca sobre data/."""
    origem = RAIZ / "data" / "execucoes"
    if ids is None:
        achadas: dict[str, tuple[float, str]] = {}
        for pasta in origem.iterdir():
            try:
                meta = json.loads((pasta / "execucao.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if meta.get("status") in ("tratada", "analisada"):
                atual = achadas.get(meta["status"])
                if atual is None or pasta.stat().st_mtime > atual[0]:
                    achadas[meta["status"]] = (pasta.stat().st_mtime, pasta.name)
        ids = [nome for _, nome in achadas.values()]
    for i in ids:
        shutil.copytree(origem / i, destino / "execucoes" / i)
    if (RAIZ / "data" / "regras").is_dir():
        shutil.copytree(RAIZ / "data" / "regras", destino / "regras", dirs_exist_ok=True)
    return ids


@contextlib.contextmanager
def subir_app(dados: Path, porta: int = 8765, espera_s: int = 60, log_dir: Path | None = None) -> Iterator[str]:
    """Sobe `streamlit run app/app.py` sobre a raiz de dados dada e devolve a URL base.

    O streamlit.log vai para `log_dir` (ou para uma pasta temporária): nunca para a pasta de dados nem para dentro do projeto.
    """
    pasta_log = Path(log_dir) if log_dir else Path(tempfile.mkdtemp(prefix="dqa_captura_"))
    pasta_log = pasta_log.resolve()
    if pasta_log == RAIZ or RAIZ in pasta_log.parents:
        raise ValueError("a pasta do log deve ficar fora do projeto")
    pasta_log.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "DQA_DADOS": str(dados)}
    log = open(pasta_log / "streamlit.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(RAIZ / "app" / "app.py"), "--server.port", str(porta),
         "--server.headless", "true", "--browser.gatherUsageStats", "false"],
        cwd=RAIZ, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://localhost:{porta}"
    try:
        limite = time.time() + espera_s
        while time.time() < limite:
            with contextlib.suppress(OSError):
                if urllib.request.urlopen(f"{base}/_stcore/health", timeout=2).status == 200:
                    break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"o Streamlit não ficou pronto: veja {pasta_log / 'streamlit.log'}")
        yield base
    finally:
        proc.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=10)
        proc.kill()
        log.close()


# ---------------------------------------------------------------- página
ESTAVEL = "() => !document.querySelector('[data-stale=\"true\"], [data-testid=\"stStatusWidget\"]')"


def esperar_estavel(pagina, espera_ms: int = 1200) -> None:
    """Espera o Streamlit terminar de redesenhar (sem elementos esmaecidos) para a captura não pegar a transição."""
    pagina.wait_for_function(ESTAVEL, timeout=60000)
    pagina.wait_for_timeout(espera_ms)
    pagina.wait_for_function(ESTAVEL, timeout=60000)


SELETOR_APP = '[data-testid="stMain"]'
SONO = ("gone to sleep", "get this app back up")   # página "Zzzz" do Streamlit Community Cloud (app hibernando)


class AppDormindo(RuntimeError):
    """O app no ar está hibernando: o script não o acorda."""


def escopo(pagina, espera_ms: int = 30000):
    """A página, ou o iframe, que contém o app. Localmente é a própria página; no Community Cloud pode ser um iframe."""
    limite = time.time() + espera_ms / 1000
    while True:
        if pagina.locator(SELETOR_APP).count():
            return pagina
        for quadro in pagina.frames:
            if quadro is not pagina.main_frame and quadro.locator(SELETOR_APP).count():
                return quadro
        if time.time() >= limite:
            break
        time.sleep(0.25)
    raise RuntimeError("não achei o app (stMain) na página nem em iframes; quadros vistos: "
                       + ", ".join(q.url for q in pagina.frames))


def verificar_acordado(pagina, espera_ms: int = 15000) -> None:
    """Espera o app aparecer; se aparecer a página de "app dormindo", para com uma mensagem clara. Não clica em nada."""
    limite = time.time() + espera_ms / 1000
    while True:
        if any(m in pagina.inner_text("body").lower() for m in SONO):
            raise AppDormindo('A vitrine está hibernando (página "This app has gone to sleep"). Acorde-a no navegador '
                              "e rode de novo; o script não clica em nada.")
        if pagina.locator(SELETOR_APP).count() or any(
                q is not pagina.main_frame and q.locator(SELETOR_APP).count() for q in pagina.frames):
            return
        if time.time() >= limite:
            return
        time.sleep(0.5)


def abrir_tela(pagina, base: str, tela: str, espera_ms: int = 800) -> None:
    pagina.goto(f"{base}/{URLS[tela]}")
    verificar_acordado(pagina)
    e = escopo(pagina)
    e.wait_for_selector('[data-testid="stSidebar"]', timeout=30000)
    e.wait_for_function(
        "() => { const m = document.querySelector('[data-testid=\"stMain\"]'); return m && m.innerText.trim().length > 20; }",
        timeout=30000)
    e.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
    e.wait_for_timeout(espera_ms)   # fontes e CSS assentam


def ir_para(pagina, tela: str, espera_ms: int = 800) -> None:
    """Navega pela barra lateral (mantém a sessão do Streamlit; goto a perderia)."""
    e = escopo(pagina)
    e.locator('[data-testid="stSidebar"] a', has_text=ROTULOS[tela]).first.click()
    e.wait_for_timeout(espera_ms)
    e.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
    e.wait_for_timeout(espera_ms)


def abrir_execucao(pagina, indice: int = 0) -> None:
    """No Histórico, abre uma execução (vai para as Ocorrências, com a execução na sessão)."""
    e = escopo(pagina)
    e.get_by_role("button", name="Abrir").nth(indice).click()
    e.wait_for_timeout(2500)


def fazer_upload(pagina, arquivos: list[Path], espera_ms: int = 3000) -> None:
    e = escopo(pagina)
    if not e.locator('input[type="file"]').count():
        raise RuntimeError("campo de upload não encontrado na tela Análise")
    e.set_input_files('input[type="file"]', [str(a) for a in arquivos])
    e.wait_for_timeout(espera_ms)


# a barra lateral e o conteúdo principal, para conferir por grep o que cada imagem mostra
JS_TEXTO_TELA = """() => ['[data-testid="stSidebar"]', '[data-testid="stMain"]']
  .map(s => document.querySelector(s)).filter(Boolean).map(e => e.innerText).join('\\n\\n')"""


def capturar(pagina, caminho: Path, pagina_inteira: bool = False) -> Path:
    """PNG do viewport (largura e altura exatas da janela) e, ao lado, o .txt com o texto visível (menu e conteúdo)."""
    e = escopo(pagina)
    esperar_estavel(e)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = e.evaluate(JS_TEXTO_TELA)
    pagina.screenshot(path=str(caminho), full_page=pagina_inteira)
    caminho.with_suffix(".txt").write_text(texto, encoding="utf-8")
    return caminho


def visitar(pagina, base: str, tela: str, com_upload: bool, material: list[Path]) -> bool:
    """Abre a tela como a matriz faz. O upload (tela Análise) só acontece com `com_upload`; devolve se houve upload."""
    if tela in ("inicio", "analise", "historico"):
        abrir_tela(pagina, base, tela)
    elif tela == "ocorrencias":
        abrir_execucao(pagina)          # a partir do Histórico
    else:
        ir_para(pagina, tela)
    if tela == "analise" and com_upload:
        fazer_upload(pagina, material)
        return True
    return False


# ---------------------------------------------------------------- medições
JS_TRANSBORDO = """() => {
  const doc = document.documentElement;
  const horizontal = doc.scrollWidth > window.innerWidth + 1;
  const cortados = [...document.querySelectorAll('[data-testid="stMain"] *')].filter(e => {
    const cs = getComputedStyle(e);
    return e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && cs.overflow !== 'visible'
      && cs.textOverflow !== 'ellipsis' && e.clientWidth > 0 && e.tagName !== 'TEXTAREA' && e.tagName !== 'INPUT' && !/material/i.test(cs.fontFamily) && !/ icon$/.test(e.textContent || '');
  }).map(e => (e.className || e.tagName) + ': ' + (e.textContent || '').slice(0, 40));
  return {horizontal, cortados: cortados.slice(0, 5)};
}"""

# painéis com rolagem interna escondem coluna (o item "nada cortado" só olha folhas)
JS_ROLAGEM = """(seletor) => [...document.querySelectorAll(seletor)].filter(e => e.scrollWidth > e.clientWidth + 1)
  .map(e => (e.className || e.tagName) + ': ' + e.scrollWidth + ' > ' + e.clientWidth)"""

# distância (px) entre o elemento e o fim do bloco anterior
JS_RESPIRO = """(seletor) => [...document.querySelectorAll(seletor)].map(e => {
  const topo = e.getBoundingClientRect().top; let n = e;
  while (n && n.getAttribute && n.getAttribute('data-testid') !== 'stMain') {
    let p = n.previousElementSibling;
    while (p && p.getBoundingClientRect().height === 0) p = p.previousElementSibling;
    if (p) { const fundo = Math.max(p.getBoundingClientRect().bottom, ...[...p.querySelectorAll('*')].map(x => x.getBoundingClientRect().bottom));
      return Math.round(topo - fundo); }
    n = n.parentElement;
  }
  return null; })"""

JS_LINHAS = """([seletor, contem]) => [...document.querySelectorAll(seletor)].filter(e => (e.textContent || '').includes(contem)).map(e => {
  const cs = getComputedStyle(e); const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.3;
  const r = e.getBoundingClientRect();
  return {texto: (e.textContent || '').trim().slice(0, 70), linhas: Math.round(r.height / lh), largura: Math.round(r.width)};
})"""

# o texto das telas, sem os editores de YAML (o contrato é dado em formato de máquina, com ponto decimal)
JS_TEXTO = """() => { const m = document.querySelector('[data-testid="stMain"]');
  const ed = [...m.querySelectorAll('textarea, pre, code')]; const antes = ed.map(e => e.style.display);
  ed.forEach(e => e.style.display = 'none'); const t = m.innerText;   // innerText respeita o que está oculto
  ed.forEach((e, i) => e.style.display = antes[i]); return t; }"""


def medir(pagina, tela: str, esperado: dict | None = None) -> list[dict]:
    """Medições da tela aberta. Devolve uma lista de {"medida", "ok", "detalhe"}."""
    esperado = esperado or {}
    r: list[dict] = []

    def add(medida: str, ok: bool, detalhe: str = "") -> None:
        r.append({"medida": medida, "ok": bool(ok), "detalhe": detalhe})

    luz = pagina.evaluate("""() => { const c = getComputedStyle(document.querySelector('[data-testid="stApp"]')).backgroundColor
      .match(/\\d+/g).map(Number); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }""")
    add("tema escuro (fundo)", luz < 60, f"luminância {luz:.0f}")
    t = pagina.evaluate(JS_TRANSBORDO)
    add("sem rolagem horizontal", not t["horizontal"])
    add("nada cortado", not t["cortados"], "; ".join(t["cortados"]))
    texto = pagina.evaluate(JS_TEXTO)
    for trecho in esperado.get("texto", []):
        add(f"no DOM: {trecho!r}", trecho.lower() in texto.lower())
    for padrao in esperado.get("sem", []):
        achou = re.search(padrao, texto)
        add(f"ausente: /{padrao}/", not achou, achou.group(0) if achou else "")
    for seletor in esperado.get("sem_rolagem", []):
        rolando = pagina.evaluate(JS_ROLAGEM, seletor)
        add(f"sem rolagem interna: {seletor}", not rolando, "; ".join(rolando))
    for seletor, minimo in esperado.get("respiro_acima", []):
        folgas = pagina.evaluate(JS_RESPIRO, seletor)
        add(f"respiro acima de {seletor} >= {minimo}px", bool(folgas) and all(f is not None and f >= minimo for f in folgas),
            f"{folgas}")
    for seletor, contem, maximo in esperado.get("ate_linhas", []):
        medidas = pagina.evaluate(JS_LINHAS, [seletor, contem])
        add(f"até {maximo} linhas: {seletor} {contem!r}", bool(medidas) and all(m["linhas"] <= maximo for m in medidas),
            "; ".join(f"{m['linhas']} linha(s) em {m['largura']}px: {m['texto']}" for m in medidas))
    for seletor, contem in esperado.get("uma_linha", []):
        medidas = pagina.evaluate(JS_LINHAS, [seletor, contem])
        add(f"uma linha: {seletor} {contem!r}", bool(medidas) and all(m["linhas"] <= 1 for m in medidas),
            "; ".join(f"{m['linhas']} linha(s) em {m['largura']}px: {m['texto']}" for m in medidas if m["linhas"] > 1)
            or f"{len(medidas)} elemento(s)")
    return r


def esperado_da_tela(tela: str, com_upload: bool = False) -> dict:
    """O que cada tela deve mostrar depois das correções da interface."""
    # "4.0" da licença CC BY-NC-SA do crédito não é número formatado em inglês
    comum = {"sem": [r"(?<!SA )(?<!SA\u00a0)\b\d+\.0\b", r"\b1 (regras|tabelas|linhas|erros|alertas|ocorrências)\b"]}
    if tela == "inicio":
        comum |= {"texto": ["autoverificação"], "uma_linha": [(".dqa-evidencia-frase", "autoverificação")],
                  "respiro_acima": [(".dqa-demonstracao", 12)]}
    if tela == "analise" and com_upload:
        comum |= {"texto": ["Formato", "Parquet", "CSV", "XLSX"], "sem": comum["sem"] + [r"\d\.\dKB"]}
    if tela == "regras":
        comum |= {"texto": ["Suspeito", "fora do domínio"], "sem_rolagem": [".dqa-conjunto-pequeno"],
                  "ate_linhas": [(".dqa-conjunto-pequeno", "gerada pelo perfil", 2)]}
    if tela == "entrega":
        comum |= {"texto": ["Dados prontos"], "sem_rolagem": [".dqa-painel-tabela"]}
    if tela == "sobre":
        comum |= {"texto": ["com autoverificação"], "uma_linha": [(".dqa-diferencial-valor", "8,9")]}
    return comum


def rodar_matriz(base: str, saida: Path, resolucoes=RESOLUCOES, telas=TELAS, esquema: str = "dark",
                 com_upload: bool = True, pagina_inteira: bool = False, info: dict | None = None) -> list[dict]:
    from playwright.sync_api import sync_playwright

    material: list[Path] = []
    if com_upload:
        import pandas as pd

        pasta = saida / "_upload"
        pasta.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"a": [1, 2, 3]}).to_parquet(pasta / "t_parquet.parquet")
        pd.DataFrame({"a": [1, 2]}).to_csv(pasta / "t_csv.csv", index=False)
        pd.DataFrame({"a": [1, 2]}).to_excel(pasta / "t_xlsx.xlsx", index=False)
        material = sorted(pasta.glob("t_*"))
    linhas: list[dict] = []
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        for largura, altura in resolucoes:
            pagina = navegador.new_page(viewport={"width": largura, "height": altura}, color_scheme=esquema)
            for tela in telas:
                upload = visitar(pagina, base, tela, com_upload, material)
                if info is not None:
                    info["escopo"] = getattr(escopo(pagina), "url", None)
                caminho = capturar(pagina, saida / ("" if esquema == "dark" else "claro") / f"{largura}x{altura}" / f"{tela}.png",
                                   pagina_inteira=pagina_inteira)
                for m in medir(escopo(pagina), tela, esperado_da_tela(tela, upload)):
                    linhas.append({"tela": tela, "resolucao": f"{largura}x{altura}", "esquema": esquema, "captura": str(caminho), **m})
            pagina.close()
        navegador.close()
    return linhas


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--saida", required=True, help="pasta das capturas (fora do projeto)")
    a.add_argument("--url", default=None, help="captura um app já no ar (sem subir app local e sem upload)")
    a.add_argument("--porta", type=int, default=None, help="porta do app local (padrão 8765; não vale com --url)")
    a.add_argument("--esquema", choices=("dark", "light"), default="dark", help="esquema de cores do navegador")
    a.add_argument("--resolucao", default=None, help="uma só resolução, ex.: 1440x780 (padrão: as três)")
    a.add_argument("--execucoes", default=None, help="ids de execuções a copiar, separados por vírgula")
    a.add_argument("--dados", default=None, help="raiz de dados pronta (padrão: cópia de data/execucoes)")
    a.add_argument("--pagina-inteira", action="store_true", help="imagem da página inteira (padrão: só o viewport)")
    args = a.parse_args(argv)
    if args.url and (args.porta is not None or args.dados or args.execucoes):
        a.error("--url não combina com --porta, --dados nem --execucoes (o app já está no ar)")
    saida = Path(args.saida).resolve()
    if saida == RAIZ or RAIZ in saida.parents:
        raise SystemExit("A pasta de saída deve ficar fora do projeto.")
    saida.mkdir(parents=True, exist_ok=True)
    res = (tuple(int(x) for x in args.resolucao.split("x")),) if args.resolucao else RESOLUCOES
    info: dict = {}
    log: Path | None = None
    if args.url:
        base = args.url.rstrip("/")
        linhas = rodar_matriz(base, saida, res, esquema=args.esquema, com_upload=False,
                              pagina_inteira=args.pagina_inteira, info=info)
    else:
        porta = args.porta or 8765
        dados = Path(args.dados) if args.dados else saida / "_dados"
        if not args.dados:
            shutil.rmtree(dados, ignore_errors=True)
            dados.mkdir(parents=True)
            print("execuções copiadas:", preparar_dados(dados, args.execucoes.split(',') if args.execucoes else None), flush=True)
        log = saida / "streamlit.log"
        print(f"log do Streamlit: {log}", flush=True)
        with subir_app(dados, porta, log_dir=saida) as base:
            linhas = rodar_matriz(base, saida, res, esquema=args.esquema, com_upload=True,
                                  pagina_inteira=args.pagina_inteira, info=info)
    (saida / f"medicoes_{args.esquema}.json").write_text(json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    imagens = sorted({m["captura"] for m in linhas})
    resumo = {"url": base, "log": str(log) if log else None, "escopo": info.get("escopo"), "esquema": args.esquema,
              "resolucoes": [f"{w}x{h}" for w, h in res], "pagina_inteira": args.pagina_inteira, "imagens": imagens,
              "textos": [str(Path(i).with_suffix(".txt")) for i in imagens]}
    (saida / "resumo_captura.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    falhas = [m for m in linhas if not m["ok"]]
    for m in falhas:
        print(f"FALHOU {m['resolucao']} {m['tela']}: {m['medida']} {m['detalhe']}")
    print(f"{len(linhas) - len(falhas)}/{len(linhas)} medições ok; capturas em {saida}; resumo em {saida / 'resumo_captura.json'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
