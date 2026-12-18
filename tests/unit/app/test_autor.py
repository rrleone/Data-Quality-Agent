"""Dados do autor da tela Sobre (app/config/autor.yaml)."""
from services import autor


def test_arquivo_do_projeto_tem_bio_e_os_quatro_contatos():
    dados = autor.carregar()
    assert dados["nome"] == "Renato Leone"
    for campo in ("bio", "linkedin", "github", "email", "site"):
        assert autor.preenchido(dados[campo]), campo
    assert dados["linkedin"] == "https://www.linkedin.com/in/rrleone"
    assert dados["github"] == "https://github.com/rrleone"
    assert [c for c, _ in autor.contatos(dados)] == ["linkedin", "email", "site", "github"]


def test_campos_preenchidos(tmp_path):
    arquivo = tmp_path / "autor.yaml"
    arquivo.write_text("bio: Dez anos com dados.\nemail: voce@exemplo.com\n", encoding="utf-8")
    dados = autor.carregar(arquivo)
    assert autor.preenchido(dados["bio"]) and autor.preenchido(dados["email"])
    assert dados["linkedin"] == "[LINKEDIN]" and dados["github"] == "[GITHUB]"


def test_arquivo_ausente_usa_marcadores(tmp_path):
    dados = autor.carregar(tmp_path / "nao_existe.yaml")
    assert dados["site"] == "[SITE]"


def test_preenchido():
    assert not autor.preenchido("")
    assert not autor.preenchido("  [SITE] ")
    assert autor.preenchido("https://exemplo.com")


def test_contatos_so_os_preenchidos():
    dados = {"linkedin": "[LINKEDIN]", "email": "voce@exemplo.com", "site": "", "bio": "[SUA BIO]"}
    assert autor.contatos(dados) == [("email", "voce@exemplo.com")]


def test_contatos_nenhum_preenchido_some_a_linha():
    dados = {"linkedin": "[LINKEDIN]", "email": "[E-MAIL]", "site": "  "}
    assert autor.contatos(dados) == []


def test_bio_so_se_preenchida():
    assert autor.bio({"bio": "[SUA BIO: anos]"}) is None
    assert autor.bio({"bio": ""}) is None
    assert autor.bio({"bio": " Dez anos com dados. "}) == "Dez anos com dados."


def test_github_so_aparece_com_o_campo_preenchido():
    base = {"linkedin": "[LINKEDIN]", "email": "[E-MAIL]", "site": "[SITE]"}
    assert autor.contatos({**base, "github": "[GITHUB]"}) == []
    assert autor.contatos({**base, "github": ""}) == []
    assert autor.contatos({**base, "github": "https://github.com/x"}) == [("github", "https://github.com/x")]
    assert autor.contatos(base) == []  # campo ausente também some
