"""Camada de serviço do DQA (Etapa 6D): CLI, API e interface chamam `executar`."""
from src.servico.entrada import EXTENSOES, nome_arquivo_seguro
from src.servico.erros import ErroEntrada, ErroExecucao
from src.servico.execucao import Resultado, executar
from src.servico.resumo import resumir
from src.servico.verificacao import conferir_tratamento, validar_contrato_arquivo

__all__ = ["EXTENSOES", "ErroEntrada", "ErroExecucao", "Resultado", "conferir_tratamento", "executar",
           "nome_arquivo_seguro", "resumir", "validar_contrato_arquivo"]
