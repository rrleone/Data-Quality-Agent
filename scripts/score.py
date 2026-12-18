"""Placar do Data Quality Agent contra um gabarito.

Uso:
    python scripts/score.py --gabarito benchmarks/csv_8/gabarito.csv --relatorio relatorios/csv_8_baseline.json
    python scripts/score.py ... --ignorar-regras cpf,cnpj      (regras desligadas neste benchmark)
    python scripts/score.py ... --baseline relatorios/placar_csv_8.json   (falha se o recall cair)

Como compara:
- Um erro do gabarito conta como DETECTADO quando o relatorio aponta a mesma
  tabela + linha + coluna. O relatorio usa "registro" = linha do gabarito + 1.
- Um nulo conta como PARCIAL quando o relatorio so traz a contagem da coluna, sem a linha.
- Apontamentos com linha que nao estao no gabarito contam como FALSO POSITIVO.
- Ocorrencias classificadas como "observacao" ficam FORA do placar: nao contam
  como deteccao nem como falso positivo. Sao contadas por regra e gravadas em
  "observacoes_por_regra"; se a contagem mudar em relacao ao baseline, o script
  imprime AVISO e sai com codigo 3 (regressao continua saindo com codigo 1).
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict

CODIGO_REGRESSAO = 1
CODIGO_AVISO = 3


def carregar_gabarito(caminho):
    with open(caminho, encoding="utf-8-sig") as f:
        return [dict(r, linha=int(r["linha"])) for r in csv.DictReader(f)]


def carregar_deteccoes(caminho, ignorar):
    with open(caminho, encoding="utf-8-sig") as f:
        rel = json.load(f)
    celulas, agregados, observacoes = {}, set(), Counter()
    for d in rel.get("resultados_consolidados", {}).get("detalhes", []):
        if d.get("regra") in ignorar:
            continue
        tabela, coluna = d.get("tabela"), d.get("coluna")
        if d.get("classificacao") == "observacao" and d.get("registro") is not None:
            observacoes[str(d.get("regra"))] += 1
            continue
        if d.get("registro") is None:
            agregados.add((tabela, coluna))
        else:
            celulas[(tabela, int(d["registro"]) - 1, coluna)] = d
    return celulas, agregados, dict(sorted(observacoes.items()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--gabarito", required=True)
    p.add_argument("--relatorio", required=True)
    p.add_argument("--ignorar-regras", default="", help="ex.: cpf,cnpj")
    p.add_argument("--baseline", help="placar anterior (JSON) para comparar")
    p.add_argument("--salvar", help="onde salvar o placar desta execucao (JSON)")
    a = p.parse_args()

    ignorar = {r.strip() for r in a.ignorar_regras.split(",") if r.strip()}
    gabarito = carregar_gabarito(a.gabarito)
    celulas, agregados, observacoes = carregar_deteccoes(a.relatorio, ignorar)

    por_cat = defaultdict(lambda: {"esperado": 0, "detectado": 0, "parcial": 0})
    faltando, acertos = [], set()
    for g in gabarito:
        chave = (g["tabela"], g["linha"], g["coluna"])
        c = por_cat[g["categoria"]]
        c["esperado"] += 1
        if chave in celulas:
            c["detectado"] += 1
            acertos.add(chave)
        elif g["categoria"] == "nulo" and (g["tabela"], g["coluna"]) in agregados:
            c["parcial"] += 1
        else:
            faltando.append(g)

    falsos = [k for k in celulas if k not in acertos]
    total = len(gabarito)
    det = sum(c["detectado"] for c in por_cat.values())
    par = sum(c["parcial"] for c in por_cat.values())
    apontados = len(celulas)
    precisao = det / apontados if apontados else 0.0

    print(f"\nPLACAR  {a.relatorio}")
    print(f"{'categoria':<14}{'esperado':>9}{'detect.':>9}{'parcial':>9}{'recall':>9}")
    for nome, c in sorted(por_cat.items()):
        r = c["detectado"] / c["esperado"]
        print(f"{nome:<14}{c['esperado']:>9}{c['detectado']:>9}{c['parcial']:>9}{r:>9.0%}")
    print("-" * 50)
    print(f"{'TOTAL':<14}{total:>9}{det:>9}{par:>9}{det / total:>9.0%}")
    print(f"\nRecall: {det}/{total} = {det / total:.0%}  (com parciais: {(det + par) / total:.0%})")
    print(f"Precisao: {det}/{apontados} = {precisao:.0%}   Falsos positivos: {len(falsos)}"
          + (f"   (regras ignoradas: {', '.join(sorted(ignorar))})" if ignorar else ""))

    if faltando:
        print("\nNao detectados:")
        for g in faltando:
            print(f"  {g['tabela']:<13} linha {g['linha']:<4} {g['coluna']:<16} {g['tipo']}")
    if falsos:
        print(f"\nFalsos positivos (primeiros 10 de {len(falsos)}):")
        for t, l, c in falsos[:10]:
            print(f"  {t:<13} linha {l:<4} {c:<16} regra={celulas[(t, l, c)].get('regra')}")

    print(f"\nObservacoes com linha (fora do placar): {sum(observacoes.values())}")
    for regra, n in observacoes.items():
        print(f"  {regra:<40}{n:>6}")

    placar = {"recall": det / total, "precisao": precisao, "detectados": det, "parciais": par,
              "falsos_positivos": len(falsos), "total": total,
              "por_categoria": {k: v for k, v in por_cat.items()},
              "observacoes_por_regra": observacoes}
    if a.salvar:
        with open(a.salvar, "w", encoding="utf-8") as f:
            json.dump(placar, f, indent=2, ensure_ascii=False)

    if a.baseline:
        with open(a.baseline, encoding="utf-8") as f:
            base = json.load(f)
        piorou = [k for k, v in placar["por_categoria"].items()
                  if v["detectado"] < base["por_categoria"].get(k, {}).get("detectado", 0)]
        if placar["recall"] < base["recall"] or placar["precisao"] < base["precisao"] or piorou:
            print(f"\nREGRESSAO: recall {base['recall']:.0%} -> {placar['recall']:.0%}, "
                  f"precisao {base['precisao']:.0%} -> {placar['precisao']:.0%}, "
                  f"categorias que pioraram: {piorou or 'nenhuma'}")
            sys.exit(CODIGO_REGRESSAO)
        print(f"\nOK: recall {base['recall']:.0%} -> {placar['recall']:.0%}, "
              f"precisao {base['precisao']:.0%} -> {placar['precisao']:.0%}")
        base_obs = base.get("observacoes_por_regra", {})
        mudancas = [f"{r} {base_obs.get(r, 0)} -> {observacoes.get(r, 0)}"
                    for r in sorted(set(base_obs) | set(observacoes))
                    if base_obs.get(r, 0) != observacoes.get(r, 0)]
        if mudancas:
            print("AVISO: observacoes mudaram em relacao ao baseline: " + "; ".join(mudancas))
            sys.exit(CODIGO_AVISO)


if __name__ == "__main__":
    main()
