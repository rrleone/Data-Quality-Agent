"""Vocabulário da interface (ESPECIFICACAO.md, seção 4): nomes do motor -> nomes na tela.

Só rótulos. Nomes técnicos (regra, coluna) continuam visíveis nas tabelas de detalhe.
"""
from __future__ import annotations

from ui import formato

SEVERIDADE = {"violacao": "erro", "alerta": "alerta", "observacao": "observação"}
SEVERIDADE_PLURAL = {"violacao": "Erros", "alerta": "Alertas", "observacao": "Observações"}
SEVERIDADE_EFEITO = {
    "violacao": "reprovam",
    "alerta": "ficam nos prontos, marcados",
    "observacao": "não reprovam",
}
SEVERIDADE_CLASSE = {"violacao": "dqa-erro", "alerta": "dqa-alerta", "observacao": "dqa-observacao"}

DIMENSAO = {
    "validade": "Validade",
    "integridade_referencial": "Integridade (FK)",
    "completude": "Completude",
    "unicidade": "Unicidade",
    "chave_primaria": "Chave duplicada",
    "consistencia": "Consistência",
    "outras": "Outras",
}

DESTINO = {
    "quarentena": "quarentena",
    "corrigido": "corrigido nos dados prontos",
    "dados prontos": "dados prontos",
    "dados prontos (alerta marcado)": "dados prontos, alerta marcado",
    "não tratada": "não tratada nesta versão",
}

SITUACAO = {"aprovada": "Aprovada", "vazia": "Vazia", "reprovada": "Reprovada"}

INVARIANTE = {
    1: "dados prontos + quarentena = entrada",
    2: "arquivos de entrada intactos",
    3: "duas execuções idênticas",
    4: "dados prontos aprovados nas próprias regras",
    5: "toda ocorrência tratada e auditada",
}

CASCATA_CLASSE = {
    "coluna_comum": "coluna comum",
    "fk_do_proprio_pai": "pai aponta para registro que não existe",
    "chave_referenciada": "chave que as filhas usam",
    "mista": "mais de uma causa",
}

TRATAMENTO = {"aplicar_padronizacao": "Correção", "cascata_quarentena": "Em cascata"}


def dimensao(chave: str | None) -> str:
    return DIMENSAO.get(chave or "outras", str(chave))


# Regras do motor em linguagem de leigo (o nome técnico fica na dica da tela).
# Regras definidas nas próprias regras aprovadas (entre tabelas) caem no padrão: "_" vira espaço.
REGRA = {
    "regex": "formato inválido",
    "valor_nulo": "campo obrigatório vazio",
    "campo_obrigatorio": "campo obrigatório vazio",
    "valor_duplicado": "valor repetido",
    "pk_duplicada": "chave repetida",
    "abaixo_do_minimo": "abaixo do mínimo",
    "acima_do_maximo": "acima do máximo",
    "fora_do_dominio": "fora dos valores permitidos",
    "uf_invalida": "UF inválida",
    "data_invalida": "data inválida",
    "tipo_invalido": "tipo de dado inválido",
    "cpf": "CPF inválido",
    "cnpj": "CNPJ inválido",
    "referencia_nao_encontrada": "referência inexistente",
    "padronizacao": "grafia fora do padrão",
    "valores_nulos_identificados": "coluna com valores vazios",
    "regra_nao_aplicada": "regra não aplicada",
}


def regra(nome: str | None) -> str:
    if not nome:
        return "—"
    return REGRA.get(str(nome), str(nome).replace("_", " "))


MAGNITUDE = ("abaixo_do_minimo", "acima_do_maximo")   # regras em que o valor é uma quantidade, não um id


def valor(conteudo, regra: str | None = None) -> str:
    """Valor da ocorrência como texto; vazio (nulo ou só espaços) aparece como "(vazio)".

    Decimal sai no padrão brasileiro (1.820,5); inteiro só ganha milhar nas regras de magnitude (num valor repetido
    ele pode ser um id); texto e códigos como "007" ficam como vieram.
    """
    if conteudo is None or not str(conteudo).strip():
        return "(vazio)"
    if isinstance(conteudo, float) or (regra in MAGNITUDE and isinstance(conteudo, int)
                                        and not isinstance(conteudo, bool)):
        return formato.numero(conteudo)
    return str(conteudo)


# Propriedades de uma coluna no YAML das regras, para a lista de diferenças da tela Regras.
PROPRIEDADE = {
    "tipo": "tipo", "obrigatorio": "obrigatório", "unico": "único", "dominio": "valores permitidos",
    "min": "mínimo", "max": "máximo", "padronizacao": "padronizar grafia", "formatos": "formatos de data",
    "formato": "formato", "regex": "formato (expressão)", "tamanho_min": "tamanho mínimo",
    "tamanho_max": "tamanho máximo", "severidade": "severidade",
}
TRATAMENTO_CHAVE = {"aplicar_padronizacao": "correção", "cascata_quarentena": "em cascata",
                    "cascata": "modo da cascata"}


def propriedade(chave: str) -> str:
    return PROPRIEDADE.get(chave, str(chave).replace("_", " "))


def valor_regra(conteudo) -> str:
    """Valor de uma propriedade em português: sim/não, lista separada por vírgula, "não definido"."""
    if conteudo is None:
        return "não definido"
    if conteudo is True:
        return "sim"
    if conteudo is False:
        return "não"
    if isinstance(conteudo, (list, tuple)):
        return ", ".join(valor_regra(i) for i in conteudo)
    return str(conteudo)


def severidade_regra(nome: str | None) -> str:
    return SEVERIDADE.get(nome or "violacao", str(nome))
