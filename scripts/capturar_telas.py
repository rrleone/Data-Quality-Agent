"""Capturas e medições das telas do app (Playwright, gratuito). Feito para ser reaproveitado pelo gravar_demo.py (6C).

Funções independentes (importe o módulo e use as que precisar):
    preparar_dados(destino, ids)            copia execuções existentes de data/execucoes para uma raiz de teste
    subir_app(dados, porta)                 context manager: sobe o Streamlit e espera ficar pronto
    abrir_tela(pagina, url, tela)           abre uma tela e espera o Streamlit terminar de desenhar
    fazer_upload(pagina, arquivos)          envia arquivos ao uploader da Análise
    capturar(pagina, caminho)               grava a captura (PNG) da página inteira
    medir(pagina, tela, esperado)           medições por getBoundingClientRect: transbordo, uma linha, textos no DOM

Uso (grava tudo fora do projeto; nada em data/ nem benchmarks/):
    .venv/bin/python scripts/capturar_telas.py --saida <pasta> [--porta 8765]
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
def subir_app(dados: Path, porta: int = 8765, espera_s: int = 60) -> Iterator[str]:
    """Sobe `streamlit run app/app.py` sobre a raiz de dados dada e devolve a URL base."""
    env = {**os.environ, "DQA_DADOS": str(dados)}
    log = open(dados / "streamlit.log", "w", encoding="utf-8")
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
            raise RuntimeError("o Streamlit não ficou pronto: veja streamlit.log")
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


def abrir_tela(pagina, base: str, tela: str, espera_ms: int = 800) -> None:
    pagina.goto(f"{base}/{URLS[tela]}")
    pagina.wait_for_selector('[data-testid="stSidebar"]', timeout=30000)
    pagina.wait_for_function(
        "() => { const m = document.querySelector('[data-testid=\"stMain\"]'); return m && m.innerText.trim().length > 20; }",
        timeout=30000)
    pagina.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
    pagina.wait_for_timeout(espera_ms)   # fontes e CSS assentam


def ir_para(pagina, tela: str, espera_ms: int = 800) -> None:
    """Navega pela barra lateral (mantém a sessão do Streamlit; goto a perderia)."""
    pagina.locator('[data-testid="stSidebar"] a', has_text=ROTULOS[tela]).first.click()
    pagina.wait_for_timeout(espera_ms)
    pagina.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
    pagina.wait_for_timeout(espera_ms)


def abrir_execucao(pagina, indice: int = 0) -> None:
    """No Histórico, abre uma execução (vai para as Ocorrências, com a execução na sessão)."""
    pagina.get_by_role("button", name="Abrir").nth(indice).click()
    pagina.wait_for_timeout(2500)


def fazer_upload(pagina, arquivos: list[Path], espera_ms: int = 3000) -> None:
    pagina.set_input_files('input[type="file"]', [str(a) for a in arquivos])
    pagina.wait_for_timeout(espera_ms)


def capturar(pagina, caminho: Path) -> Path:
    esperar_estavel(pagina)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    pagina.screenshot(path=str(caminho), full_page=True)
    return caminho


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


def rodar_matriz(base: str, saida: Path, resolucoes=RESOLUCOES, telas=TELAS, esquema: str = "dark") -> list[dict]:
    from playwright.sync_api import sync_playwright
    import pandas as pd

    material = saida / "_upload"
    material.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(material / "t_parquet.parquet")
    pd.DataFrame({"a": [1, 2]}).to_csv(material / "t_csv.csv", index=False)
    pd.DataFrame({"a": [1, 2]}).to_excel(material / "t_xlsx.xlsx", index=False)
    linhas: list[dict] = []
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        for largura, altura in resolucoes:
            pagina = navegador.new_page(viewport={"width": largura, "height": altura}, color_scheme=esquema)
            for tela in telas:
                upload = tela == "analise"
                if tela in ("inicio", "analise", "historico"):
                    abrir_tela(pagina, base, tela)
                elif tela == "ocorrencias":
                    abrir_execucao(pagina)          # a partir do Histórico
                else:
                    ir_para(pagina, tela)
                if upload:
                    fazer_upload(pagina, sorted(material.glob("t_*")))
                caminho = capturar(pagina, saida / ("" if esquema == "dark" else "claro") / f"{largura}x{altura}" / f"{tela}.png")
                for m in medir(pagina, tela, esperado_da_tela(tela, upload)):
                    linhas.append({"tela": tela, "resolucao": f"{largura}x{altura}", "esquema": esquema, "captura": str(caminho), **m})
            pagina.close()
        navegador.close()
    return linhas


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--saida", required=True, help="pasta das capturas (fora do projeto)")
    a.add_argument("--porta", type=int, default=8765)
    a.add_argument("--esquema", choices=("dark", "light"), default="dark", help="esquema de cores do navegador")
    a.add_argument("--resolucao", default=None, help="uma só resolução, ex.: 1440x780 (padrão: as três)")
    a.add_argument("--execucoes", default=None, help="ids de execuções a copiar, separados por vírgula")
    a.add_argument("--dados", default=None, help="raiz de dados pronta (padrão: cópia de data/execucoes)")
    args = a.parse_args(argv)
    saida = Path(args.saida).resolve()
    if saida == RAIZ or RAIZ in saida.parents:
        raise SystemExit("A pasta de saída deve ficar fora do projeto.")
    saida.mkdir(parents=True, exist_ok=True)
    dados = Path(args.dados) if args.dados else saida / "_dados"
    if not args.dados:
        shutil.rmtree(dados, ignore_errors=True)
        dados.mkdir(parents=True)
        print("execuções copiadas:", preparar_dados(dados, args.execucoes.split(',') if args.execucoes else None), flush=True)
    with subir_app(dados, args.porta) as base:
        res = (tuple(int(x) for x in args.resolucao.split("x")),) if args.resolucao else RESOLUCOES
        linhas = rodar_matriz(base, saida, res, esquema=args.esquema)
    (saida / f"medicoes_{args.esquema}.json").write_text(json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    falhas = [m for m in linhas if not m["ok"]]
    for m in falhas:
        print(f"FALHOU {m['resolucao']} {m['tela']}: {m['medida']} {m['detalhe']}")
    print(f"{len(linhas) - len(falhas)}/{len(linhas)} medições ok; capturas em {saida}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
