# DQA · Data Quality Agent

Agente que lê tabelas (CSV, XLS, XLSX e Parquet), faz o perfil dos dados, valida regras de qualidade, separa os registros com problema e exporta os dados limpos com relatório e trilha de auditoria. Cada ocorrência informa tabela, linha, coluna, valor, regra e severidade. O arquivo original nunca é alterado e nenhuma linha some sem registro: entrada = prontos + quarentena. Rodar duas vezes sobre a mesma entrada dá o mesmo resultado. O agente é **determinístico**: as regras decidem; mesma entrada e mesmas regras, mesmo resultado. A interpretação por IA é opcional e vem desligada.

**Vitrine (telas com execuções já feitas, sem upload):** https://data-quality-agent-renatoleone.streamlit.app

---

## O que está neste repositório e o que não está

Este é o repositório **público e parcial** do projeto. Ele mostra a interface, a API, a linha de comando, a leitura de arquivos, o tratamento (dados prontos, quarentena e auditoria) e os scripts do método de medição.

**O motor de detecção e o motor de sugestão de contrato são privados e não estão aqui.** Por isso o código deste repositório **não roda sozinho**: a interface e a camada de serviço dependem do motor. A forma de ver o agente funcionando é a vitrine acima. O que você lê aqui serve para avaliar a arquitetura, a organização do código e o método de medição.

Os conjuntos de teste, seus gabaritos e os geradores também são privados: publicá-los tiraria o valor das medições, porque quem os conhece pode ajustar o agente a eles.

## Como os números são medidos

- **Conjuntos sintéticos com erros plantados e gabarito.** O gabarito diz quais linhas e colunas têm erro de verdade. **Recall** = erros plantados que o agente apontou; **precisão** = do que o agente apontou, quanto é erro de verdade. Os percentuais são truncados em uma casa, sempre com a fração ao lado.
- **Três rótulos de medição, usados em todo número publicado:**
  - **teste em holdout:** conjunto separado antes, não usado em nenhum ajuste, medido uma vez;
  - **re-teste após ajuste do agente:** o mesmo conjunto depois de uma correção desenhada vendo o erro; não é prova independente;
  - **holdout usado no desenvolvimento:** conjunto que já orientou ajustes; serve de regressão, não de prova.
- **Dados reais (Olist):** sem gabarito. Mostra volume, formatos e tempo, **não mede acerto**.
- **Escala:** dados sintéticos, uma tabela de 6 colunas, Apple M1 com 8 GB, medido em 17/12/2026. 10 milhões de linhas em 536,8 s (8,9 min) de ponta a ponta, sendo 173,2 s de leitura e motor; os 5 invariantes do tratamento levaram 341,2 s. Pico de memória: 3,6 GB. Uma repetição nos 10 milhões.
- **Não há medição em produção.**
- Os scripts do método estão em `scripts/` (`score.py`, `rodar_agente.py`, `checar_tratamento.py`, `capturar_telas.py`, `preparar_vitrine.py`). Eles esperam os conjuntos de teste e o motor, que não estão aqui.

### Resultados

| Medição | Recall | Precisão | Rótulo |
|---|---|---|---|
| Escola, regras de negócio escritas só a partir do texto de regras | recall 90,9% (432/475) | precisão 14,9% (432/2.882) | teste em holdout |
| Escola, mesma medição depois de corrigir o defeito que ela revelou | recall 90,9% (432/475) | precisão 97,2% (432/444) | re-teste após ajuste do agente |
| Escola, sugestão de contrato aceita sem revisão | recall 53,0% (252/475) | precisão 87,5% (252/288) | teste em holdout |
| Clínica, sem regras (o agente só sugere) | recall 30,2% (114/377) | precisão 100% (114/114) | teste em holdout |
| Clínica, sugestão de contrato aceita sem revisão | recall 92,8% (350/377) | precisão 100% (350/350) | holdout usado no desenvolvimento |
| Clínica, regras de negócio escritas à mão | recall 99,7% (376/377) | precisão 100% (376/376) | holdout usado no desenvolvimento |

**Ressalvas.** A precisão de 14,9% (432/2.882) da escola, em teste em holdout, veio de um defeito do leitor de números do CSV brasileiro, que rejeitava uma coluna inteira (2.438 falsos positivos). A precisão de 97,2% (432/444) é um re-teste após ajuste do agente, não uma prova independente. A precisão da sugestão varia muito com os dados: 87,5% (252/288) na escola (teste em holdout), 100% (350/350) na clínica (holdout usado no desenvolvimento) e 47,6% (204/428) em um conjunto de desenvolvimento. **As sugestões devem ser revisadas por uma pessoa antes de virarem contrato**: nada é aplicado sem aprovação.

## Testes

Esta cópia traz **127 testes** (13 arquivos) que passam sozinhos, sem o motor: leitura de CSV, tratamento, histórico, log, placar e preparo da vitrine, entre outros. Para rodá-los: `pytest` na raiz, com o `requirements.txt` e o `pytest` instalados. **A suíte completa, com 1.581 testes passando (medido em 17/12/2026), fica no repositório privado**, porque a maior parte depende do motor e dos conjuntos de teste.

## Estrutura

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
| `tests/` | Os 127 testes que passam sem o motor |

## Evolução

- **V1:** [repositório anterior](https://github.com/rrleone/Data-Quality-Agent-V1), código público, sem licença declarada no repositório (conferido em 17/12/2026).
- **V2:** pipeline de várias tabelas relacionadas (perfil, validação de relacionamentos e consolidação de ocorrências), histórico de execuções, monitoramento de pasta e agendamento.
- **V3 (esta):** contrato de dados aprovado por uma pessoa, tratamento com quarentena e trilha de auditoria, sugestão de contrato, interface em Streamlit, API, linha de comando, Docker e medição com gabarito. A interpretação por IA é opcional e vem desligada.

## Dados reais: crédito

Os exemplos de dados reais vêm do *Brazilian E-Commerce Public Dataset by Olist* (Kaggle), **CC BY-NC-SA 4.0**. O relatório e a quarentena da vitrine derivam desses dados e seguem a mesma licença.

## Licença

O código deste repositório é licenciado sob a **PolyForm Noncommercial License 1.0.0** (texto em `LICENSE`): uso, estudo e modificação para fins não comerciais. Uso comercial exige autorização do autor. Em resumo: aberto para leitura, não código aberto no sentido estrito. A licença cobre só o que está aqui; o motor privado não é licenciado.

## Autor

**Renato Leone** · Analista de Dados e BI · IA aplicada a dados

- **Portfólio:** [renatoleone.com.br](https://www.renatoleone.com.br)
- **LinkedIn:** [linkedin.com/in/rrleone](https://www.linkedin.com/in/rrleone)
- **GitHub:** [github.com/rrleone](https://github.com/rrleone)
- **E-mail:** [rleone@renatoleone.com.br](mailto:rleone@renatoleone.com.br)
