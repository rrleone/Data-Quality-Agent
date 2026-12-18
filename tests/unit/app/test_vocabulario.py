"""Vocabulário da interface: nome técnico da regra -> linguagem de leigo."""
from __future__ import annotations

from ui import vocabulario as v


def test_regras_conhecidas_em_linguagem_de_leigo():
    assert v.regra("regex") == "formato inválido"
    assert v.regra("valor_nulo") == "campo obrigatório vazio"
    assert v.regra("valor_duplicado") == "valor repetido"
    assert v.regra("referencia_nao_encontrada") == "referência inexistente"


def test_regra_desconhecida_vira_texto_legivel():
    assert v.regra("pagamento_apos_entrega") == "pagamento apos entrega"
    assert v.regra(None) == "—"


def test_valor_vazio():
    assert v.valor(None) == "(vazio)"
    assert v.valor("") == "(vazio)"
    assert v.valor("   ") == "(vazio)"
    assert v.valor(0) == "0"
    assert v.valor(" x ") == " x "


# ---- 6 interface (a): números do valor da ocorrência no padrão brasileiro
def test_valor_float_vem_em_formato_brasileiro_sempre():
    assert v.valor(1820.0) == "1.820"
    assert v.valor(1820.5) == "1.820,5"
    assert v.valor(-181.26, "abaixo_do_minimo") == "-181,26"
    assert v.valor(2.5, "valor_duplicado") == "2,5"


def test_valor_inteiro_so_ganha_milhar_nas_regras_de_magnitude():
    assert v.valor(12345, "acima_do_maximo") == "12.345"
    assert v.valor(-12345, "abaixo_do_minimo") == "-12.345"
    assert v.valor(12345, "valor_duplicado") == "12345"      # pode ser um id
    assert v.valor(12345) == "12345"


def test_valor_texto_e_codigo_ficam_como_vieram():
    assert v.valor("007", "acima_do_maximo") == "007"
    assert v.valor("1820.0", "acima_do_maximo") == "1820.0"
    assert v.valor(True) == "True"
    assert v.valor(None) == "(vazio)" and v.valor("  ") == "(vazio)"
