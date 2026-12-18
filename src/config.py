
from pathlib import Path

from dotenv import load_dotenv


# Diretório raiz do projeto
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Arquivo de configuração local
ENV_FILE = PROJECT_ROOT / ".env"


def load_environment() -> None:
    """
    Carrega as variáveis de ambiente do arquivo .env
    localizado na raiz do projeto.
    """

    load_dotenv(
        dotenv_path=ENV_FILE,
        override=False
    )


# Carregamento inicial das configurações
load_environment()
