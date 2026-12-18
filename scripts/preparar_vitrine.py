"""Copia uma execução já feita para vitrine/execucoes/<id>/ (modo vitrine), SEM clean/ e SEM entrada/.

    .venv/bin/python scripts/preparar_vitrine.py --execucao <id> [--origem data/execucoes] [--destino vitrine/execucoes]

Fica de fora o que não se publica: os dados prontos (saida/clean) e os arquivos de entrada. Relatório,
regras, invariantes, quarentena e auditoria vão. A origem não é alterada e um destino existente nunca é
sobrescrito. Caminhos absolutos da máquina nos JSON da cópia viram caminho relativo à pasta da execução (reescrita
estrutural: json.load, só o valor que é caminho absoluto; nunca regex no texto). Sobrou caminho da máquina em
qualquer texto: a cópia é apagada e o script recusa. Informa o tamanho final.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

RAIZ = Path(__file__).resolve().parents[1]
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
OMITIR = ("entrada", "saida/clean")
RESIDUO = re.compile(r"/Users/|/Volumes/|/home/[^/\s]+/|(?<![A-Za-z0-9])[A-Za-z]:\\{1,2}[A-Za-z0-9_]")   # caminho de máquina que não pode sobrar em texto
TEXTOS = (".json", ".yaml", ".yml", ".csv", ".md", ".txt")


def _e_caminho_absoluto(valor: object) -> bool:
    """Valor de JSON que é, inteiro, um caminho absoluto (POSIX ou Windows). Uma linha só, sem URL."""
    if not isinstance(valor, str) or not valor or "\n" in valor or len(valor) > 1024:
        return False
    return (PurePosixPath(valor).is_absolute() and valor != "/") or (PureWindowsPath(valor).is_absolute() and ":" in valor[:3])


def _relativo(valor: str, copia: Path) -> str:
    """Caminho relativo à pasta da execução: o arquivo de mesmo nome dentro da cópia, se houver um só; senão o nome."""
    nome = (PureWindowsPath(valor) if ":" in valor[:3] else PurePosixPath(valor)).name
    achados = [p for p in copia.rglob(nome) if p.is_file()] if nome else []
    return achados[0].relative_to(copia).as_posix() if len(achados) == 1 else nome


def _reescrever(obj: object, copia: Path, trilha: str, feitos: list[str]) -> object:
    if isinstance(obj, dict):
        return {k: _reescrever(v, copia, f"{trilha}.{k}" if trilha else k, feitos) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_reescrever(v, copia, f"{trilha}[{i}]", feitos) for i, v in enumerate(obj)]
    if _e_caminho_absoluto(obj):
        feitos.append(trilha)
        return _relativo(obj, copia)
    return obj


def reescrever_caminhos(copia: Path) -> list[str]:
    """Reescreve, SÓ na cópia, os campos de JSON que são caminho absoluto. Devolve 'arquivo:campo' de cada um.
    Arquivo sem caminho absoluto não é tocado (continua byte a byte igual)."""
    feitos: list[str] = []
    for arquivo in sorted(copia.rglob("*.json")):
        texto = arquivo.read_text(encoding="utf-8")
        local: list[str] = []
        novo = _reescrever(json.loads(texto), copia, "", local)
        if not local:
            continue
        final = "\n" if texto.endswith("\n") else ""
        arquivo.write_text(json.dumps(novo, ensure_ascii=False, indent=2) + final, encoding="utf-8")
        feitos += [f"{arquivo.relative_to(copia).as_posix()}:{c}" for c in local]
    return feitos


def achar_residuos(copia: Path) -> list[str]:
    """Arquivos de texto da cópia que ainda citam caminho da máquina (só nomes, nunca o conteúdo)."""
    achados = []
    for arquivo in sorted(copia.rglob("*")):
        if arquivo.is_file() and arquivo.suffix.lower() in TEXTOS:
            try:
                if RESIDUO.search(arquivo.read_text(encoding="utf-8")):
                    achados.append(arquivo.relative_to(copia).as_posix())
            except UnicodeDecodeError:
                continue
    return achados


def tamanho_legivel(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    for unidade, base in (("KB", 1024), ("MB", 1024 ** 2), ("GB", 1024 ** 3)):
        if n < base * 1024 or unidade == "GB":
            return f"{n / base:.1f}".replace(".", ",") + f" {unidade}"
    raise AssertionError  # pragma: no cover


def preparar(execucao_id: str, origem: Path, destino: Path) -> dict:
    if not UUID.match(execucao_id or ""):
        raise ValueError(f"Identificador de execução inválido: {execucao_id!r}")
    pasta = Path(origem) / execucao_id
    meta_arquivo = pasta / "execucao.json"
    if not meta_arquivo.is_file():
        raise FileNotFoundError(f"Execução não encontrada: {pasta}")
    status = json.loads(meta_arquivo.read_text(encoding="utf-8")).get("status")
    if status not in ("analisada", "tratada"):
        raise ValueError(f"A execução está '{status}': só se publica execução concluída.")
    copia = Path(destino) / execucao_id
    if copia.exists():
        raise FileExistsError(f"O destino já existe e não é sobrescrito: {copia}")
    omitidos = [o for o in OMITIR if (pasta / o).exists()]
    ignorar = {str(pasta / o) for o in OMITIR}

    def _ignorar(diretorio: str, nomes: list[str]) -> list[str]:
        return [n for n in nomes if str(Path(diretorio) / n) in ignorar]

    shutil.copytree(pasta, copia, ignore=_ignorar)
    reescritos = reescrever_caminhos(copia)
    sobras = achar_residuos(copia)
    if sobras:
        shutil.rmtree(copia)
        raise ValueError("Sobrou caminho da máquina em texto da cópia (a cópia foi apagada): " + ", ".join(sobras))
    total = sum(p.stat().st_size for p in copia.rglob("*") if p.is_file())
    return {"id": execucao_id, "destino": str(copia), "bytes": total, "omitidos": sorted(omitidos),
            "campos_reescritos": reescritos}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--execucao", required=True, help="id (uuid) da execução")
    ap.add_argument("--origem", type=Path, default=RAIZ / "data" / "execucoes")
    ap.add_argument("--destino", type=Path, default=RAIZ / "vitrine" / "execucoes")
    a = ap.parse_args(argv)
    try:
        r = preparar(a.execucao, a.origem, a.destino)
    except (ValueError, FileNotFoundError, FileExistsError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    destino = Path(r["destino"])
    mostrado = destino.relative_to(RAIZ).as_posix() if destino.is_relative_to(RAIZ) else destino.name
    print(f"copiada para {mostrado}\nomitidos: {', '.join(r['omitidos']) or 'nada'}\n"
          f"caminhos reescritos: {', '.join(r['campos_reescritos']) or 'nenhum'}\n"
          f"tamanho final: {tamanho_legivel(r['bytes'])} ({r['bytes']} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
