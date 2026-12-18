"""Textos da seção Cascata da Entrega (funções puras, sem Streamlit)."""
from __future__ import annotations

from ui import componentes as c
from ui import vocabulario as v

LEGENDA = ("«Só esta origem»: filhas que só esta linha prende. «No total»: inclui as filhas que "
           "outra linha em quarentena também prende.")


def aviso_pai_fora(n: int) -> str | None:
    """Cascata pela chave: filhas que ficam nos dados prontos com o pai em quarentena."""
    if not n:
        return None
    return (f"{c.num(n)} {'linha ficou' if n == 1 else 'linhas ficaram'} nos dados prontos com o pai em "
            "quarentena (marcadas como pai_em_quarentena na auditoria). Uma junção interna com a tabela pai "
            + ("a perde." if n == 1 else "as perde."))


def frase(resumo: dict) -> str:
    unicas = resumo["linhas_unicas_em_cascata"]
    if not unicas:
        return "Nenhuma linha foi para a quarentena por cascata."
    por = {k: x["linhas"] for k, x in resumo["por_classe"].items()}
    partes = []
    if por.get("coluna_comum"):
        partes.append(f"{c.num(por['coluna_comum'])} porque o pai tem erro numa coluna comum "
                      "(nome, e-mail, data)")
    if por.get("fk_do_proprio_pai"):
        partes.append(f"{c.num(por['fk_do_proprio_pai'])} porque o pai aponta para um registro que não existe")
    if por.get("chave_referenciada"):
        partes.append(f"{c.num(por['chave_referenciada'])} porque o pai tem erro na chave que as filhas "
                      "usam (por exemplo, id repetido)")
    if por.get("mista"):
        partes.append(f"{c.num(por['mista'])} com mais de uma causa")
    return (f"{c.num(unicas)} das {c.num(resumo['quarentena_total'])} linhas em quarentena vieram por "
            "cascata, isto é, são filhas de uma linha que já estava em quarentena. "
            + "; ".join(partes) + ".")


def linhas_origens(origens: list[dict]) -> list[list]:
    return [[f"{o['tabela']}, linha {o['_linha_arquivo']}",
             f"{o['coluna_principal']} ({v.regra(o['regra_principal'])})",
             v.CASCATA_CLASSE.get(o["classe"], o["classe"]),
             o["exclusivos"], o["filhos"], " · ".join(f"{n['tabela']} {c.num(n['linhas'])}" for n in o["arvore"])] for o in origens]


def celula_tabelas(texto: str) -> str:
    """Célula "Tabelas atingidas" em HTML: cada "tabela N" não quebra no meio, a linha quebra entre elas."""
    return " · ".join(f'<span class="dqa-nowrap">{c.esc(parte)}</span>' for parte in texto.split(" · "))
