---
dataset:
  id: hc-ressarcimento
  fonte: "ans"
  titulo: "Ressarcimento ao SUS: percentual histórico de cobrança (HC)"
  resumo: "Percentual histórico de cobrança (%HC) de cada operadora em cada mês, usado no ressarcimento ao SUS."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/hc_ressarcimento_sus/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "anual por arquivo: o arquivo do ano em curso é regerado no ano (HC_2026 em 06/12/2026, com meses até 2026-11) e o do ano anterior é fechado em janeiro"
  cobertura: {inicio: "2018-01", fim: em-curso}
  unidade: "o percentual de HC de uma operadora num mês"
  granularidade: {espacial: "operadora", temporal: "mês"}
  formato_bruto: "um CSV por ano (`HC_<AAAA>.csv`); ASCII, ponto e vírgula, código e competência entre aspas duplas, vírgula decimal, CRLF"
  lake: {estado: convertido, particoes: [ano], chave: [codigo_operadora, competencia], colunas: 3}
  unidades_de_medida: {percentual_hc: "%"}
  dados_pessoais: nenhum
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Ressarcimento ao SUS: percentual histórico de cobrança (HC)

## Resumo

Para cobrar o ressarcimento dos atendimentos de beneficiários de planos de saúde feitos no Sistema Único de Saúde (SUS), a ANS calcula o **percentual histórico de cobrança** (%HC) de cada operadora, com base no histórico individual dela (INC 5/2011 da DIOPE e da DIDES). Este conjunto traz esse percentual por operadora e mês, para as operadoras não odontológicas: três colunas e cerca de 33 mil linhas por ano.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/hc-ressarcimento` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/hc_ressarcimento_sus/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | anual por arquivo: o arquivo do ano em curso é regerado no ano (HC_2026 em 06/12/2026, com meses até 2026-11) e o do ano anterior é fechado em janeiro |
| Cobertura | 2018-01 a em-curso |
| Unidade (uma linha) | o percentual de HC de uma operadora num mês |
| Granularidade | espacial: operadora; temporal: mês |
| Formato bruto | um CSV por ano (`HC_<AAAA>.csv`); ASCII, ponto e vírgula, código e competência entre aspas duplas, vírgula decimal, CRLF |
| Estado no lake | convertido |
| Partições | `ano` |
| Chave | `codigo_operadora`, `competencia` |
| Colunas | 3 |
| Unidades de medida | `percentual_hc`: % |
| Dados pessoais | nenhum |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/hc_ressarcimento_sus/HC_<AAAA>.csv`, um arquivo por ano; em 26/12/2026 a listagem ia de `HC_2018.csv` a `HC_2026.csv`. O catálogo lê a listagem, então `HC_2027.csv` aparece sozinho quando a ANS o publicar. A pasta traz também `DICIONARIO_HC.ods`, que o fetcher não baixa. A pasta `dados_ressarcimento_SUS_operadora_planos_saude/` (o ZIP `ressarc_SUS_operadora_plano.zip`, 419 MB) é outro conjunto do ressarcimento e **não** faz parte desta versão.
- **No bruto:** `hc-ressarcimento/hc-ressarcimento_<AAAA>@<AAAAMMDD>.csv`; o carimbo é o `Last-Modified`.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`. Os arquivos de anos fechados não mudam; o do ano em curso é regerado várias vezes.

## Conteúdo

- Uma linha por operadora e mês. Cobertura real: 2018-01 a 2026-11 (os nove arquivos de 26/12/2026: 309.890 linhas, todas convertidas; a chave `codigo_operadora` e `competencia` não repete).
- `percentual_hc` vai de 0,00 a 100,00; vem com duas casas e vírgula decimal.
- Cada arquivo traz só os meses do ano do seu nome (`HC_2018.csv` tem 201801 a 201812).

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `codigo_operadora` | `CD_OPERADORA` | texto | Registro da operadora na ANS, 6 dígitos com zeros à esquerda, como texto (a fonte omite o zero à esquerda em alguns registros: `05193`). Operadoras não odontológicas. | — | 2018 a 2026 |
| `competencia` | `COMPETENCIA` | data | Mês de referência (`AAAAMM` na fonte), como o primeiro dia do mês. | — | 2018 a 2026 |
| `percentual_hc` | `PORCENTAGEM_HC` | decimal | Percentual histórico de cobrança (%HC) da operadora no mês, calculado conforme a INC 5/2011 da DIOPE e da DIDES, com base no histórico individual da operadora; vírgula decimal na fonte. | % | 2018 a 2026 |

## No lake

- Dataset `hc-ressarcimento`, particionado por `ano=` (do nome do arquivo bruto), um Parquet por arquivo.
- Tipos pelo contrato (`contratos/hc-ressarcimento.columns.toml`): `codigo_operadora` texto de 6 dígitos (a fonte omite o zero à esquerda em alguns registros, como `05193`, e o contrato o completa: `005193`); `competencia` data do primeiro dia do mês (a fonte escreve `AAAAMM`); `percentual_hc` `decimal(5,2)`.
- A codificação é detectada por arquivo (a fonte é ASCII).

## Cuidados de uso

- **Operadoras não odontológicas:** o dicionário da ANS diz que o conjunto filtra as odontológicas.
- **Ano em curso incompleto:** o arquivo do ano em curso só vai até o último mês calculado (2026-11 em 26/12/2026); compare anos fechados.
- **Código com zeros:** junte com os demais conjuntos pelo `codigo_operadora` de 6 dígitos; sem o contrato, `05193` e `005193` não casariam.
- **Não é o valor cobrado:** é um percentual de referência da operadora, não o valor ressarcido.

## Exemplos

```python
import polars as pl

hc = pl.scan_parquet("lake/ans/hc-ressarcimento/**/*.parquet", hive_partitioning=True)
media_por_ano = (
    hc.group_by("ano")
    .agg(pl.col("percentual_hc").cast(pl.Float64).mean().alias("hc_medio"))
    .sort("ano")
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/hc_ressarcimento_sus/
- Dicionário de dados: `DICIONARIO_HC.ods`, na mesma pasta.
