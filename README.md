# DQA · Data Quality Agent

Agente que lê tabelas (CSV, XLS, XLSX e Parquet), faz o perfil dos dados, valida regras de qualidade, separa os registros com problema e exporta os dados limpos com relatório e trilha de auditoria. Cada ocorrência informa tabela, linha, coluna, valor, regra e severidade. O arquivo original nunca é alterado e nenhuma linha some sem registro: entrada = prontos + quarentena. O agente é **determinístico**: as regras decidem, e a mesma entrada com as mesmas regras dá o mesmo resultado. A interpretação por IA é opcional e vem desligada.

O DQA · Data Quality Agent é o primeiro da cadeia do AI Data Ecosystem (DQA → DCA → DIA → DSA, com o DOA coordenando): ele garante que o dado é confiável antes de os agentes seguintes o usarem.

## Links rápidos

**Vitrine:** [Data Quality Agent](https://data-quality-agent-renatoleone.streamlit.app) · **Filme:** [Data Quality Agent em vídeo](https://youtu.be/eRg7CVpkWsM) · **Código:** [Data Quality Agent no GitHub](https://github.com/rrleone/Data-Quality-Agent) · **Ecossistema:** [AI Data Ecosystem](https://www.renatoleone.com.br/projetos)

## Filme

[![Filme do Data Quality Agent: demonstração da versão 3](imagens/filme_capa.jpg)](https://youtu.be/eRg7CVpkWsM)

Cerca de 2 minutos, só legendas, sobre uma execução já feita com dados públicos da Olist.

## Telas

Quatro das sete telas da interface, como aparecem na vitrine: Início, Ocorrências, Regras e Sobre.

![Tela Início: título, os indicadores de recall e precisão e o resumo de como o agente funciona](imagens/inicio.png)

![Tela Ocorrências: a lista de ocorrências, cada uma com tabela, linha, coluna, valor, regra e severidade](imagens/ocorrencias.png)

![Tela Regras: a sugestão automática de regras e as regras aplicadas](imagens/regras.png)

![Tela Sobre: o que o agente faz de diferente e as dimensões de qualidade que ele verifica](imagens/sobre.png)

*Telas da vitrine [Data Quality Agent](https://data-quality-agent-renatoleone.streamlit.app), que mostra uma execução já feita sobre dados públicos da Olist (Kaggle): 8 tabelas, 550.759 linhas, 3 formatos (CSV, Parquet e Excel).*

## Como funciona

1. **Lê e faz o perfil.** Lê CSV, XLS, XLSX e Parquet (no CSV, encoding, separador e decimal são detectados; no Excel, cada aba vira uma tabela) e descreve cada coluna.
2. **Valida com regras aprovadas.** As regras vêm de um contrato de dados aprovado por uma pessoa. Sem contrato, o agente só sugere regras; nada é aplicado sem aprovação.
3. **Separa.** Erro vai para a quarentena; alerta fica nos dados prontos, marcado na auditoria; observação só informa. Correção automática só com mapeamento explícito, com o valor antes e depois. Nenhum valor é inventado.
4. **Entrega.** `clean/` (dados prontos), `quarantine/` (linhas originais com os motivos) e `report/` (relatório e auditoria). A entrada nunca é alterada.
5. **Por que é um agente.** Ele se chama “agente” porque faz o caminho inteiro sozinho, do arquivo bruto ao relatório auditado.

## Como medimos

- **Conjuntos sintéticos com erros plantados e gabarito.** O gabarito diz quais linhas e colunas têm erro de verdade. **Recall** = erros plantados que o agente apontou; **precisão** = do que o agente apontou, quanto é erro de verdade. Os percentuais são truncados em uma casa, sempre com a fração ao lado.
- **Três rótulos de medição, usados em todo número publicado:**
  - **teste em holdout:** conjunto separado antes, não usado em nenhum ajuste, medido uma vez;
  - **re-teste após ajuste do agente:** o mesmo conjunto depois de uma correção desenhada vendo o erro; não é prova independente;
  - **holdout usado no desenvolvimento:** conjunto que já orientou ajustes; serve de regressão, não de prova.
- **Dados reais (Olist):** sem gabarito. Mostra volume, formatos e tempo, **não mede acerto**.
- **Escala:** dados sintéticos, uma tabela de 6 colunas, Apple M1 com 8 GB, medido em 17/12/2026. 10 milhões de linhas em 536,8 s (8,9 min) de ponta a ponta, sendo 173,2 s de leitura e motor; os 5 invariantes do tratamento levaram 341,2 s. Pico de memória: 3,6 GB. Uma repetição nos 10 milhões.
- **O que não foi medido.** Não há medição em produção. Não há medição de acerto em dados reais. Tabelas largas e várias tabelas relacionadas ainda não foram medidas em desempenho.

### Resultados

| Medição | Recall | Precisão | Rótulo |
|---|---|---|---|
| Escola, regras de negócio escritas só a partir do texto de regras | recall 90,9% (432/475) | precisão 14,9% (432/2.882) | teste em holdout |
| Escola, mesma medição depois de corrigir o defeito que ela revelou | recall 90,9% (432/475) | precisão 97,2% (432/444) | re-teste após ajuste do agente |
| Escola, sugestão de contrato aceita sem revisão | recall 53,0% (252/475) | precisão 87,5% (252/288) | teste em holdout |
| Clínica, sem regras (o agente só sugere) | recall 30,2% (114/377) | precisão 100% (114/114) | teste em holdout |
| Clínica, sugestão de contrato aceita sem revisão | recall 92,8% (350/377) | precisão 100% (350/350) | holdout usado no desenvolvimento |
| Clínica, regras de negócio escritas à mão | recall 99,7% (376/377) | precisão 100% (376/376) | holdout usado no desenvolvimento |

**Ressalvas.** A precisão de 14,9% (432/2.882) da escola, em teste em holdout, veio de um defeito do leitor de números do CSV brasileiro, que rejeitava uma coluna inteira (2.438 falsos positivos). A precisão de 97,2% (432/444) é um re-teste após ajuste do agente, não uma prova independente. A precisão da sugestão varia muito com os dados: 87,5% (252/288) na escola (teste em holdout), 100% (350/350) na clínica (holdout usado no desenvolvimento) e 47,6% (204/428) em um conjunto de desenvolvimento. **As sugestões devem ser revisadas por uma pessoa antes de virarem contrato**: nada é aplicado sem aprovação.

## Tecnologias

- **Python**: linguagem do projeto.
- **pandas** e **pyarrow**: leitura, perfil e gravação das tabelas (CSV, Excel e Parquet, com **openpyxl** e **xlrd** no Excel).
- **PyYAML**: contrato de dados e configuração.
- **Streamlit**: interface.
- **FastAPI** e **uvicorn**: API HTTP.
- **google-genai** e **groq**: provedores da interpretação por IA, que é opcional e vem desligada.
- **pytest**: testes.
- **Docker**: imagem da API (`Dockerfile` e `docker-compose.yml`).
- **playwright**: capturas de tela (`requirements-dev.txt`).

## Como rodar

Aqui rodam só os testes desta cópia; para ver o agente funcionando, use a vitrine [Data Quality Agent](https://data-quality-agent-renatoleone.streamlit.app).

```
pip install -r requirements.txt
pytest
```

### O que está neste repositório e o que não está

Este é o repositório **público e parcial** do projeto. Ele mostra a interface, a API, a linha de comando, a leitura de arquivos, o tratamento (dados prontos, quarentena e auditoria) e os scripts do método de medição.

**O motor de detecção e o motor de sugestão de contrato são privados e não estão aqui.** Por isso o código deste repositório **não roda sozinho**: a interface e a camada de serviço dependem do motor. A forma de ver o agente funcionando é a vitrine do topo. O que você lê aqui serve para avaliar a arquitetura, a organização do código e o método de medição.

Os conjuntos de teste, seus gabaritos e os geradores também são privados: publicá-los tiraria o valor das medições, porque quem os conhece pode ajustar o agente a eles. Os scripts do método estão em `scripts/` (`score.py`, `rodar_agente.py`, `checar_tratamento.py`, `capturar_telas.py`, `preparar_vitrine.py`) e esperam os conjuntos de teste e o motor.

### Testes

Esta cópia traz **148 testes** (13 arquivos), sem o motor: **145 passam** e **3 são pulados**, porque precisam do Playwright e do navegador Chromium (`requirements-dev.txt`). Eles cobrem leitura de CSV, tratamento, histórico, log, placar e preparo da vitrine, entre outros. **A suíte completa, com 1.744 testes passando (medido em 18/12/2026), fica no repositório privado**, porque a maior parte depende do motor e dos conjuntos de teste.

### Estrutura

| Pasta | Conteúdo |
|---|---|
| `app/` | Interface em Streamlit (7 telas: Início, Análise, Regras, Ocorrências, Entrega, Histórico e Sobre) |
| `src/api/` | API HTTP (FastAPI), com token opcional |
| `src/cli/` | Linha de comando: `analisar`, `tratar`, `checar` e `contrato validar` |
| `src/servico/` | Camada de serviço entre a interface e o motor |
| `src/ingestion/` | Leitura de CSV (encoding, separador e decimal detectados), Excel e Parquet |
| `src/treatment/` | Tratamento: `clean/`, `quarantine/`, auditoria e invariantes |
| `src/monitoring/` | Log, histórico de execuções e agendamento |
| `scripts/` | Método de medição e preparo da vitrine |
| `imagens/` | Capa do filme e as 4 telas deste README |
| `tests/` | Testes que não dependem do motor |

## Evolução do projeto

- **V1:** [Data Quality Agent V1](https://github.com/rrleone/Data-Quality-Agent-V1), repositório público arquivado, sem licença declarada no repositório (conferido em 17/12/2026).
- **V2:** pipeline de várias tabelas relacionadas (perfil, validação de relacionamentos e consolidação de ocorrências), histórico de execuções, monitoramento de pasta e agendamento.
- **V3 (esta):** contrato de dados aprovado por uma pessoa, tratamento com quarentena e trilha de auditoria, sugestão de contrato, interface em Streamlit, API, linha de comando, Docker e medição com gabarito.

## Contexto no AI Data Ecosystem

O DQA · Data Quality Agent é o primeiro agente do AI Data Ecosystem, um conjunto de agentes de dados e IA. A cadeia é DQA → DCA → DIA → DSA, com o DOA coordenando: o DQA entrega dado confiável (dados prontos, quarentena, relatório e `execucao.json` com `run_id` e `versao_esquema`) para os agentes seguintes.

| Agente | Papel | Situação |
|---|---|---|
| **DQA** · Data Quality Agent | Detectar, tratar, isolar e explicar erros nos dados | Concluído em 18/12/2026 |
| **DCA** · Data Catalog Agent | Memória do ecossistema: significado dos dados, métricas oficiais, LGPD e `run_id` | A construir |
| **DIA** · Data Intelligence Agent | Responder perguntas de negócio em linguagem natural, com SQL, gráficos e avisos | Prova de conceito |
| **DSA** · Data Storytelling Agent | Explicar por que um indicador mudou, para quem decide | Fase 2 |
| **DOA** · Data Orchestration Agent | Coordenar a execução e as aprovações humanas | Script na Fase 1 |

## Licença e créditos

O código deste repositório é licenciado sob a **PolyForm Noncommercial License 1.0.0** (texto em `LICENSE`): uso, estudo e modificação para fins não comerciais. Uso comercial exige autorização do autor. Em resumo: aberto para leitura, não código aberto no sentido estrito. A licença cobre só o que está aqui; o motor privado não é licenciado.

Os exemplos de dados reais vêm do *Brazilian E-Commerce Public Dataset by Olist* (Kaggle), **CC BY-NC-SA 4.0**. O relatório e a quarentena da vitrine derivam desses dados e seguem a mesma licença.

## Autor

**Renato Leone**<br>
Dados | IA | BI

- [Portfólio](https://www.renatoleone.com.br) · [Todos os projetos](https://www.renatoleone.com.br/projetos)
- [LinkedIn](https://www.linkedin.com/in/rrleone)
- [GitHub](https://github.com/rrleone)
- [E-mail](mailto:rleone@renatoleone.com.br)

---

<div align="center">

**DQA · DATA QUALITY AGENT · AI DATA ECOSYSTEM**

**RENATO LEONE · DADOS | IA | BI**

</div>
