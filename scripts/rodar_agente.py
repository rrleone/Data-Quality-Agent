"""Roda o Data Quality Agent sobre uma pasta de arquivos, sem a interface.

Uso:
    python scripts/rodar_agente.py --entrada benchmarks/csv_8 --saida relatorios/csv_8_atual.json
    python scripts/rodar_agente.py ... --contrato contratos/csv_8.yaml   (aplica o contrato aprovado)
    python scripts/rodar_agente.py ... --contrato contratos/csv_8.yaml --tratar   (gera clean/quarantine)

Le todos os arquivos suportados da pasta (CSV, XLS, XLSX, Parquet), em ordem
alfabetica, executa o DataQualityPipeline sem interpretacao por IA e grava o
relatorio completo em JSON, no mesmo formato usado pela interface.
Grava tambem a sugestao de contrato (nunca aplicada) em
<report>/contrato_sugerido.yaml; padrao: relatorios/<pasta de entrada>/report/.
Com --tratar (exige --contrato) grava o tratamento em <saida-tratamento>/<pasta de entrada>/:
clean/, quarantine/ e report/ (auditoria.csv, resumo_tratamento.json).
Nao grava nada em data/ (diferente do fluxo do Streamlit). Nao roda os invariantes
(use scripts/checar_tratamento.py ou python -m src.cli tratar).

Desde a Etapa 6D este script e um invólucro fino sobre src/servico (a mesma camada da CLI e da API):
mesmas flags e mesmas saidas, nos mesmos caminhos de antes. O servico grava numa pasta temporaria e o
script copia: o relatorio para --saida, a sugestao para --report e so clean/, quarantine/ e report/ para
o destino do tratamento (o resto do destino nao e tocado).
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.ingestion.data_loader import DataLoader  # noqa: E402
from src.servico import ErroEntrada, ErroExecucao, executar  # noqa: E402

PASTAS_TRATAMENTO = ("clean", "quarantine", "report")


def listar_arquivos(pasta: Path, ignorar: set[str]) -> list[Path]:
    if not pasta.is_dir():
        raise SystemExit(f"Pasta de entrada nao encontrada: {pasta}")
    arquivos = sorted(
        p for p in pasta.iterdir()
        if p.is_file()
        and p.suffix.lower() in DataLoader.SUPPORTED_EXTENSIONS
        and p.name not in ignorar
    )
    if not arquivos:
        raise SystemExit(f"Nenhum arquivo suportado em: {pasta}")
    return arquivos


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--entrada", required=True, help="pasta com as tabelas")
    p.add_argument("--saida", required=True, help="caminho do relatorio JSON")
    p.add_argument("--ignorar", default="gabarito.csv",
                   help="nomes de arquivo a ignorar, separados por virgula")
    p.add_argument("--contrato", default=None,
                   help="contrato de dados aprovado (YAML); sem ele o agente so sugere")
    p.add_argument("--report", default=None,
                   help="pasta da sugestao de contrato (padrao: relatorios/<entrada>/report)")
    p.add_argument("--tratar", action="store_true",
                   help="gera clean/, quarantine/ e report/ (exige --contrato)")
    p.add_argument("--saida-tratamento", default=str(RAIZ / "saida"),
                   help="pasta raiz do tratamento (padrao: saida/); grava em <pasta>/<entrada>/")
    a = p.parse_args()

    ignorar = {n.strip() for n in a.ignorar.split(",") if n.strip()}
    arquivos = listar_arquivos(Path(a.entrada), ignorar)
    conjunto = Path(a.entrada).name or Path(a.entrada).resolve().name
    tratar = bool(a.tratar and a.contrato)

    with tempfile.TemporaryDirectory(prefix="dqa_rodar_agente_") as temporaria:
        execucao = Path(temporaria) / "execucao"
        try:
            resultado = executar(arquivos, saida=execucao, contrato=a.contrato, tratar=tratar,
                                 invariantes=False, conjunto=conjunto)
        except (ErroEntrada, ErroExecucao) as erro:
            raise SystemExit(str(erro))

        saida = Path(a.saida)
        saida.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(execucao / "relatorio.json", saida)
        pasta_report = Path(a.report) if a.report else RAIZ / "relatorios" / Path(a.entrada).name / "report"
        pasta_report.mkdir(parents=True, exist_ok=True)
        sugestao = pasta_report / "contrato_sugerido.yaml"
        shutil.copyfile(execucao / "contrato_sugerido.yaml", sugestao)

        detalhes = resultado.relatorio.get("resultados_consolidados", {}).get("detalhes", [])
        print(f"{len(arquivos)} arquivos | {len(detalhes)} ocorrencias | "
              f"{resultado.metadados['duracao_segundos']:.2f}s | relatorio: {saida} | sugestao: {sugestao}")

        if a.tratar:
            if a.contrato is None:
                print("AVISO: --tratar sem --contrato. Sem contrato nao ha tratamento: "
                      "clean/ e quarantine/ nao foram gerados.")
                return
            destino = Path(a.saida_tratamento) / conjunto
            destino.mkdir(parents=True, exist_ok=True)
            for pasta in PASTAS_TRATAMENTO:      # recria so estas tres; o resto do destino nao e tocado
                shutil.rmtree(destino / pasta, ignore_errors=True)
                shutil.copytree(execucao / "saida" / pasta, destino / pasta)
            t = resultado.resumo_tratamento["totais"]
            print(f"tratamento: entrada {t['entrada']} | clean {t['clean']} | "
                  f"quarantine {t['quarantine']} (cascata {t['cascata']}) | "
                  f"correcoes {t['correcoes']} | saida: {destino}")
            for item in resultado.resumo_tratamento["nao_tratadas"]:
                print(f"AVISO: {item['arquivo']} nao tratado: {item['motivo']}")


if __name__ == "__main__":
    main()
