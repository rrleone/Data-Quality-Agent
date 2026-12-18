"""Checa os 5 invariantes do tratamento e compara o resumo com a referência.

Uso:
    python scripts/checar_tratamento.py --entrada benchmarks/csv_8 --tratamento saida/csv_8 \\
        --contrato contratos/csv_8.yaml --relatorio relatorios/csv_8_atual.json \\
        --referencia relatorios/tratamento_csv_8.json [--gravar-referencia]

Codigos de saida:
    0  invariantes ok e contagens iguais a referencia
    1  algum invariante quebrado (nunca grava a referencia)
    3  AVISO: contagens diferentes da referencia, ou referencia ausente
"""
import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.contract.contrato import carregar_contrato  # noqa: E402
from src.treatment.exportacao import arquivos_da_pasta, gravar_json  # noqa: E402
from src.treatment.invariantes import checar  # noqa: E402

CAMPOS_TABELA = ("entrada", "clean", "quarantine", "quarantine_por_motivo", "cascata",
                 "correcoes", "correcoes_por_regra", "alertas_nao_corrigidos")


def referencia_de(resumo: dict) -> dict:
    """Só as contagens (sem hashes nem caminhos): é o que a referência versiona."""
    return {
        "conjunto": resumo["conjunto"],
        "config": resumo["config"],
        "nao_tratadas": [n["arquivo"] for n in resumo.get("nao_tratadas", [])],
        "tabelas_vazias": resumo.get("tabelas_vazias", []),
        "tabelas": {nome: {c: t[c] for c in CAMPOS_TABELA}
                    for nome, t in sorted(resumo["tabelas"].items())},
        "totais": resumo["totais"],
    }


def diferencas(antes, depois, caminho: str = "") -> list[str]:
    if isinstance(antes, dict) and isinstance(depois, dict):
        saida = []
        for chave in sorted(set(antes) | set(depois), key=str):
            saida += diferencas(antes.get(chave), depois.get(chave),
                                f"{caminho}.{chave}" if caminho else str(chave))
        return saida
    return [] if antes == depois else [f"{caminho}: {antes} -> {depois}"]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--entrada", required=True, help="pasta com as tabelas de entrada")
    p.add_argument("--tratamento", required=True, help="pasta do tratamento (ex.: saida/csv_8)")
    p.add_argument("--contrato", required=True)
    p.add_argument("--relatorio", required=True, help="relatorio JSON usado no tratamento")
    p.add_argument("--referencia", required=True, help="relatorios/tratamento_<conjunto>.json")
    p.add_argument("--gravar-referencia", action="store_true",
                   help="grava a referencia com as contagens atuais (so se os invariantes passarem)")
    p.add_argument("--ignorar", default="gabarito.csv")
    a = p.parse_args()

    ignorar = frozenset(n.strip() for n in a.ignorar.split(",") if n.strip())
    arquivos = arquivos_da_pasta(a.entrada, ignorar)
    destino = Path(a.tratamento)
    resultado = json.loads(Path(a.relatorio).read_text(encoding="utf-8"))
    resumo_arquivo = destino / "report" / "resumo_tratamento.json"
    if not resumo_arquivo.exists():
        print(f"FALHA: {resumo_arquivo} nao existe (rode o agente com --tratar).")
        return 1
    resumo = json.loads(resumo_arquivo.read_text(encoding="utf-8"))

    checagens = checar(arquivos, destino, resultado, carregar_contrato(a.contrato),
                       conjunto=resumo["conjunto"])
    print(f"INVARIANTES  {destino}")
    for c in checagens:
        print(f"  [{c.status:^13}] {c.numero}. {c.nome}")
        for d in c.detalhes:
            print(f"                  {d}")
    if any(c.status == "falha" for c in checagens):
        print("FALHA: invariante quebrado.")
        return 1

    vazias = resumo.get("tabelas_vazias", [])
    print(f"Tabelas vazias no clean: {', '.join(vazias) if vazias else 'nenhuma'}")

    atual = referencia_de(resumo)
    t = atual["totais"]
    print(f"Tratamento: entrada {t['entrada']} | clean {t['clean']} | quarantine "
          f"{t['quarantine']} (cascata {t['cascata']}) | correcoes {t['correcoes']}")

    referencia = Path(a.referencia)
    if a.gravar_referencia:
        gravar_json(atual, referencia)
        print(f"Referencia gravada: {referencia}")
        return 0
    if not referencia.exists():
        print(f"AVISO: referencia {referencia} nao existe; grave com --gravar-referencia "
              "depois de conferir o resumo.")
        return 3
    mudancas = diferencas(json.loads(referencia.read_text(encoding="utf-8")), atual)
    if mudancas:
        print("AVISO: o tratamento mudou em relacao a referencia:")
        for m in mudancas:
            print(f"  {m}")
        return 3
    print("OK: tratamento igual a referencia.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
