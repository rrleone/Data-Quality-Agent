"""API HTTP do DQA: só chama src/servico (nada de app/)."""
from src.api.app import criar_app
from src.api.config import Config

__all__ = ["Config", "criar_app"]
