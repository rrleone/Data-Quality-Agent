"""Tratamento dos dados (Etapa 3): com as regras aprovadas, separa dados prontos e quarentena.

    politica.py     relatório com regras -> plano (quarentena, correções, cascata); sem E/S
    formato.py      leitura bruta e escrita fiel das tabelas (CSV e Parquet)
    exportacao.py   grava clean/, quarantine/ e report/ (auditoria.csv, resumo_tratamento.json, cascata.json)
    cascata.py      aviso de cascata: quem arrasta quem (só leitura sobre o plano)
    invariantes.py  os 5 invariantes do tratamento (entrada = clean + quarentena, entrada
                    intacta, determinismo, clean aprovado nas regras, tudo auditado)

Os arquivos de entrada só são lidos; nada é inventado nem substituído por média ou zero.
"""
