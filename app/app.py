"""Data Quality Agent: ponto de entrada do app.

Rodar a partir da raiz do repositório:  .venv/bin/streamlit run app/app.py

Tema e fontes em .streamlit/config.toml; estilo em app/ui/estilo.css; telas em app/telas/.
As telas só falam com o motor por app/services/.
"""
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
for pasta in (APP_DIR.parent, APP_DIR):
    if str(pasta) not in sys.path:
        sys.path.insert(0, str(pasta))

import streamlit as st  # noqa: E402

from services import modo  # noqa: E402
from ui import componentes, navegacao  # noqa: E402

st.set_page_config(
    page_title="Data Quality Agent",
    page_icon=str(componentes.ASSETS / "simbolo_dqa.png"),
    layout="wide",
    initial_sidebar_state="expanded",
)
componentes.aplicar_estilo()
try:
    modo.validar()
except modo.ErroModo as erro:   # falha explícita: nada do app é montado com um modo desconhecido
    st.error(str(erro))
    st.stop()
if modo.e_vitrine():
    componentes.faixa_modo()

paginas = navegacao.paginas()
atual = st.navigation(list(paginas.values()), position="hidden")
navegacao.menu_lateral(atual, paginas)
atual.run()
