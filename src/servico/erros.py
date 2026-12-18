"""Erros da camada de serviço. A CLI mapeia: ErroEntrada -> exit 2, ErroExecucao -> exit 4."""


class ErroEntrada(ValueError):
    """Arquivos, contrato, destino ou nome recusados antes de gravar qualquer coisa."""


class ErroExecucao(RuntimeError):
    """Falha ao executar ou ao localizar uma execução."""
