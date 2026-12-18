"""Frases curtas das telas com número (plural certo, padrão brasileiro). Funções puras, testadas sem Streamlit."""
from __future__ import annotations

from ui import formato as f

# Frases fixas do teste do leitor (6C 5a-5). Sem número: os números ficam em app/config/evidencias.yaml.
DETERMINISMO = ("Determinístico: as regras decidem e o mesmo dado, com as mesmas regras, dá sempre o mesmo resultado. "
                "A IA é opcional e vem desligada.")
LEGENDA_LEITURA = ("Recall: % dos erros plantados que o DQA encontra. Precisão: % do que ele aponta que é mesmo erro "
                   "plantado. Percentuais truncados, nunca arredondados para cima.")
NOTA_CONJUNTOS = ("Os números de acerto vêm de conjuntos com erros plantados e gabarito. A Olist é dado real, sem "
                  "gabarito: mostra volume e formatos, não acerto. Não há medição em produção.")
OCORRENCIA = ("Ocorrência: uma regra violada numa linha (erros + alertas). Uma linha pode ter várias; a quarentena "
              "conta linhas, não ocorrências.")
OBSERVACAO = "Observação: aviso que só informa. Não reprova a tabela nem manda linha para a quarentena."
OBSERVACAO_CURTA = "só informam, não reprovam a tabela"


def status_regras(tabelas: int, entre: int) -> str:
    return f"{f.contar(tabelas, 'tabela')} · {f.contar(entre, 'regra entre tabelas', 'regras entre tabelas')}"


def evidencia_chave(linhas, repetidas: int, nulos: int) -> str:
    quantas = f.contar(linhas, "linha") if isinstance(linhas, int) else f"{linhas if linhas is not None else '?'} linhas"
    return f"{quantas}, {f.contar(repetidas, 'repetida')}, {f.contar(nulos, 'nula')}"


def titulo_analise(tabelas: int, linhas: int) -> str:
    return f"{f.contar(tabelas, 'tabela carregada', 'tabelas carregadas')} · {f.contar(linhas, 'linha')}"


def orfas(n: int) -> str:
    return f.contar(n, "referência órfã", "referências órfãs")


def total_ocorrencias(n: int) -> str:
    return f.contar(n, "ocorrência")


def linhas_prontas(prontos: int, aprovadas: int, tratadas: int) -> str:
    return (f"{f.contar(prontos, 'linha')} · "
            f"{f.fracao(aprovadas, tratadas, 'tabela aprovada', 'tabelas aprovadas')} após o tratamento")


def linhas_analisadas(n: int) -> str:
    return f.contar(n, "linha analisada", "linhas analisadas")


def correcoes_aplicadas(n: int) -> str:
    return "correção aplicada" if n == 1 else "correções aplicadas"


def pct_das_linhas(pct, linhas: int) -> str:
    return (f"{f.percentual(pct)} da {f.numero(linhas)} linha" if linhas == 1
            else f"{f.percentual(pct)} das {f.numero(linhas)} linhas")


def suspeitos(pares: list[tuple[str, int | None]], limite: int = 5) -> str:
    """'6 valores fora do domínio: a (625), b (609) e mais 1' (valor e quantas vezes apareceu)."""
    def um(valor, freq) -> str:
        return f"{valor} ({f.numero(freq)})" if freq is not None else str(valor)
    itens = [um(valor, freq) for valor, freq in pares[:limite]]
    resto = len(pares) - len(itens)
    if resto > 0:
        lista = ", ".join(itens) + f" e mais {f.numero(resto)}"
    elif len(itens) > 1:
        lista = ", ".join(itens[:-1]) + " e " + itens[-1]
    else:
        lista = itens[0]
    return f"{f.contar(len(pares), 'valor', 'valores')} fora do domínio: {lista}"
