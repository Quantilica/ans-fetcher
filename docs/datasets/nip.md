---
dataset:
  id: nip
  fonte: "ans"
  titulo: "Demandas dos consumidores (NIP)"
  resumo: "Demandas de consumidores registradas na ANS e tratadas pela Notificação de Intermediação Preliminar (NIP), uma linha por demanda, com operadora, assunto, situação e dados do beneficiário."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/demandas_dos_consumidores_nip/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "um CSV por ano, regerado ao longo do ano (os de 2011 a 2026 tinham `Last-Modified` de 07/12/2026)"
  cobertura: {inicio: "2011-01", fim: em-curso}
  unidade: "uma demanda de consumidor registrada na ANS"
  granularidade: {espacial: "município de domicílio do beneficiário e do atendimento", temporal: "dia da abertura da demanda"}
  formato_bruto: "um CSV por ano (`pda-013-demandas_dos_consumidores_nip-<AAAA>.csv`); UTF-8, ponto e vírgula, textos entre aspas, números sem aspas, LF; o mesmo cabeçalho de 27 colunas nos 16 anos"
  lake: {estado: convertido, particoes: [ano], chave: [numero_demanda], colunas: 27}
  unidades_de_medida: {ano_abertura_demanda: "ano", mes_abertura_demanda: "mês", idade_beneficiario: "anos"}
  dados_pessoais:
    - {coluna: idade_beneficiario, categoria: "idade do beneficiário na abertura da demanda (a ANS a calcula da data de nascimento, que não publica)"}
    - {coluna: sexo_beneficiario, categoria: "sexo do beneficiário (quase-identificador)"}
    - {coluna: uf_beneficiario, categoria: "UF de domicílio do beneficiário (quase-identificador)"}
    - {coluna: municipio_beneficiario, categoria: "município de domicílio do beneficiário (quase-identificador)"}
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Demandas dos consumidores (NIP)

## Resumo

Cada vez que um consumidor aciona a ANS contra a negativa de cobertura ou o atendimento de uma operadora, a demanda entra na Notificação de Intermediação Preliminar (NIP). Este conjunto traz uma linha por demanda: quando foi aberta, por qual canal, o assunto na árvore temática da ANS, a operadora, o plano, a idade, o sexo e o domicílio do beneficiário, onde ele precisou de atendimento, como a demanda terminou e, quando houve, o auto de infração e a resposta do beneficiário. Serve para medir reclamações por operadora, assunto e região.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/nip` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/demandas_dos_consumidores_nip/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | um CSV por ano, regerado ao longo do ano (os de 2011 a 2026 tinham `Last-Modified` de 07/12/2026) |
| Cobertura | 2011-01 a em-curso |
| Unidade (uma linha) | uma demanda de consumidor registrada na ANS |
| Granularidade | espacial: município de domicílio do beneficiário e do atendimento; temporal: dia da abertura da demanda |
| Formato bruto | um CSV por ano (`pda-013-demandas_dos_consumidores_nip-<AAAA>.csv`); UTF-8, ponto e vírgula, textos entre aspas, números sem aspas, LF; o mesmo cabeçalho de 27 colunas nos 16 anos |
| Estado no lake | convertido |
| Partições | `ano` |
| Chave | `numero_demanda` |
| Colunas | 27 |
| Unidades de medida | `ano_abertura_demanda`: ano; `mes_abertura_demanda`: mês; `idade_beneficiario`: anos |
| Dados pessoais | `idade_beneficiario` (idade do beneficiário na abertura da demanda (a ANS a calcula da data de nascimento, que não publica)); `sexo_beneficiario` (sexo do beneficiário (quase-identificador)); `uf_beneficiario` (UF de domicílio do beneficiário (quase-identificador)); `municipio_beneficiario` (município de domicílio do beneficiário (quase-identificador)) |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/demandas_dos_consumidores_nip/pda-013-demandas_dos_consumidores_nip-<AAAA>.csv`. Em 26/12/2026 a listagem ia de 2011 a 2026 (16 arquivos, de 11 MB a 193 MB). O catálogo lê a listagem: o arquivo de 2027 aparece sozinho. A pasta traz também o dicionário (`dicionario-pda-013-demandas_consumidores_nip.ods`), que o fetcher não baixa. O conjunto de reclamações (`demandas_dos_consumidores_reclamacao_beneficiarios/`) é outro e não faz parte desta versão.
- **No bruto:** `nip/nip_<AAAA>@<AAAAMMDD>.csv`; o carimbo é o `Last-Modified`.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`. O arquivo do ano em curso (183 MB em 26/12/2026) é regerado inteiro: cada versão nova é baixada por inteiro, com retomada por `Range` se a conexão cair. Em 07/12/2026 a ANS regravou os 16 arquivos de uma vez (cerca de 1,4 GB): cada regravação é uma versão nova no bruto. O `discover` acusa o arquivo do ano corrente sem regravação há mais de 45 dias.

## Conteúdo

- Uma linha por demanda (`numero_demanda`, único). Verificados em 26/12/2026: 2011 (29.190 linhas) e 2026 (350.064 linhas, até 29/11/2026), 379.254 linhas, todas convertidas, sem repetição de `numero_demanda`.
- O cabeçalho é o mesmo nos 16 anos (conferido pelos primeiros 4 KB de cada arquivo); o que muda é o preenchimento: `natureza_nip` é vazio em 2011, `tipo_plano_contratado` e `tipos_coberturas_contratadas` ficam vazios em parte das demandas, `municipio_local_atendimento` só existe quando houve atendimento.
- **Valores absurdos da fonte:** `idade_beneficiario` vai de `-1` a `1826` (12 linhas acima de 110 anos nos dois arquivos verificados: 942, 1815, 1826...), erro de cálculo da ANS que o lake mantém como veio.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `numero_demanda` | `NR_DEMANDA` | inteiro | Identificador único da demanda na ANS. É a chave do dataset. | — | 2011 a 2026 |
| `data_abertura_demanda` | `DT_ABERTURA_DEMANDA` | data | Data em que a demanda foi registrada na ANS. | — | 2011 a 2026 |
| `ano_abertura_demanda` | `ANO_REFERENCIA` | inteiro | Ano em que a demanda foi registrada na ANS: é o ano de `data_abertura_demanda` (e o do arquivo). A fonte o chama `ANO_REFERENCIA`. | ano | 2011 a 2026 |
| `mes_abertura_demanda` | `MES_REFERENCIA` | inteiro | Mês, de 1 a 12, em que a demanda foi registrada na ANS: é o mês de `data_abertura_demanda`. A fonte o chama `MES_REFERENCIA`. | mês | 2011 a 2026 |
| `situacao_demanda` | `SITUACAO_DEMANDA` | texto | Último evento realizado na demanda (cerca de 40 valores, que mudam ao longo dos anos). | — | 2011 a 2026 |
| `forma_contato_ans` | `FORMA_CONTATO_ANS` | texto | Meio pelo qual a demanda chegou à ANS (`Telefone`, `Site`, `E-Mail`, `Carta/Ofício`...). | — | 2011 a 2026 |
| `assunto` | `ASSUNTO` | texto | Classificação da demanda na árvore temática da ANS (eixo >> tema >> subtema >> divisão), concatenada. | — | 2011 a 2026 |
| `registro_operadora` | `REGISTRO_OPERADORA` | texto | Registro da operadora na ANS, 6 dígitos com zeros à esquerda, como texto; nulo em uma parte pequena das demandas. | — | 2011 a 2026 |
| `razao_social_operadora` | `RAZÃO_SOCIAL_OPERADORA` / `RAZAO_SOCIAL_OPERADORA` / `RAZÃO SOCIAL_OPERADORA` | texto | Razão social da operadora. | — | 2011 a 2026 |
| `modalidade_operadora` | `MODALIDADE_OPERADORA` | texto | Modalidade da operadora (`Medicina de Grupo`, `Cooperativa Médica`, `Autogestão`...). | — | 2011 a 2026 |
| `tipo_plano_contratado` | `TIPO_PLANO_CONTRATADO` | texto | Tipo de plano contratado pelo beneficiário (`Individual ou Familiar`, `Coletivo Empresarial`, `Coletivo por Adesão`). | — | 2011 a 2026 |
| `epoca_adesao_plano` | `EPOCA_ADESAO_PLANO` | texto | Se o plano foi contratado antes ou depois de 1999 (`ANTERIOR A 1999`, `POSTERIOR A 1999`; `-` quando não se sabe). | — | 2011 a 2026 |
| `tipos_coberturas_contratadas` | `TIPOS_COBERTURAS_CONTRATADAS` | texto | Cobertura contratada pelo beneficiário (segmentação do plano, por exemplo `Ambulatorial + Hospitalar c/ Obstetrícia (A) + (H) + (OB)`). | — | 2011 a 2026 |
| `idade_beneficiario` | `IDADE_BENEFICIARIO` | inteiro | Dado pessoal: idade do beneficiário na abertura da demanda, calculada pela ANS a partir da data de nascimento (que não é publicada); `-1` e nulo quando não se sabe. | anos | 2011 a 2026 |
| `sexo_beneficiario` | `SEXO_BENEFICIARIO` | texto | Dado pessoal possível (quase-identificador do beneficiário): sexo do beneficiário (`F`, `M`; `S` aparece em 2026). | — | 2011 a 2026 |
| `uf_beneficiario` | `UF_BENEFICIARIO` | texto | Dado pessoal possível (quase-identificador do beneficiário): sigla da UF de domicílio do beneficiário. | — | 2011 a 2026 |
| `municipio_beneficiario` | `MUNICIPIO_BENEFICIARIO` | texto | Dado pessoal possível (quase-identificador do beneficiário): nome do município de domicílio do beneficiário, em maiúsculas e sem acento. | — | 2011 a 2026 |
| `uf_local_atendimento` | `UF_LOCAL_ATENDIMENTO` | texto | Sigla da UF onde o consumidor precisou de atendimento; nulo na maior parte das demandas. | — | 2011 a 2026 |
| `municipio_local_atendimento` | `MUNICIPIO_LOCAL_ATENDIMENTO` | texto | Nome do município onde o consumidor precisou de atendimento (a fonte o preenche com espaços até 100 caracteres; o contrato os apara). | — | 2011 a 2026 |
| `codigo_municipio_local_atendimento_ibge_6_digitos` | `CD_MUNICIPIO_LOCAL_ATENDIMENTO` | texto | Código IBGE do município do atendimento, 6 dígitos (sem o dígito verificador), como texto. | — | 2011 a 2026 |
| `classificacao_nip` | `CLASSIFICACAO_NIP` | texto | Classificação atribuída à demanda na fase pré-processual (`INATIVA`, `RVE`, `NA`, `NP`, `NÚCLEO`, `EM ANDAMENTO`, `EXCEÇÃO`). | — | 2011 a 2026 |
| `natureza_nip` | `NATUREZA_NIP` | texto | Natureza da demanda NIP: `Assistencial` ou `Não Assistencial`; nulo nos anos em que a coluna não era preenchida. | — | 2011 a 2026 |
| `situacao_nip` | `SITUACAO_NIP` | texto | Situação atual da demanda NIP (por exemplo `Finalizada - NIP Assistencial Inativa`, `Em Cobrança`). | — | 2011 a 2026 |
| `data_auto` | `DT_AUTO` | data | Data da lavratura do auto de infração; nulo quando não houve auto. | — | 2011 a 2026 |
| `status_auto` | `STATUS_AUTO` | texto | Status do auto de infração (`Finalizado`, `Anulado`, `Vinculado`...); nulo quando não houve auto. | — | 2011 a 2026 |
| `numero_processo` | `NR_PROCESSO` | texto | Número do processo administrativo (17 dígitos), como texto; nulo quando não há processo. | — | 2011 a 2026 |
| `resposta_beneficiario` | `RESPOSTA_BENEFICIARIO` | texto | Se o beneficiário respondeu que a demanda foi resolvida (`Sim, resolvido`, `Não resolvido`, `Ausência de resposta`...); nulo quando não houve consulta. | — | 2011 a 2026 |

## No lake

- Dataset `nip`, particionado por `ano=` (do nome do arquivo bruto), um Parquet por ano. As colunas `ano_abertura_demanda` e `mes_abertura_demanda` (`ANO_REFERENCIA` e `MES_REFERENCIA` na fonte) são o ano e o mês de `data_abertura_demanda` em todas as linhas medidas, e o ano repete a partição `ano=`.
- Tipos pelo contrato (`contratos/nip.columns.toml`): `numero_demanda` `int64`; datas como data; idade e mês `int32`; `registro_operadora` texto de 6 dígitos (a fonte omite o zero à esquerda em algumas linhas); `codigo_municipio_local_atendimento_ibge_6_digitos` texto de 6 dígitos; o resto texto aparado (`municipio_local_atendimento` vem da fonte preenchido com espaços até 100 caracteres).
- **Dado pessoal:** a fonte publica a idade, o sexo, a UF e o município de domicílio do beneficiário em cada demanda. O lake os espelha como vieram e os marca no contrato. A data de nascimento **não** é publicada (a ANS publica a idade calculada).

## Cuidados de uso

- **Quase-identificadores:** idade, sexo e município de domicílio, combinados com a data de abertura e a operadora, podem identificar um beneficiário em municípios pequenos. Quem exibir esses dados deve decidir à parte o que mostrar.
- **Demanda, não pessoa:** a mesma pessoa pode abrir mais de uma demanda.
- **Situações mudam:** `situacao_demanda` tem 31 valores em 2011 e 43 em 2026, e `situacao_nip` mudou de vocabulário; agrupe só depois de conferir os valores do ano.
- **Operadora nula:** `registro_operadora` é nulo em 11 demandas de 2026 e 1 de 2011.
- **Ano em curso:** o arquivo de 2026 só vai até a data da última carga; compare meses fechados.
- **Código do município:** o de atendimento tem 6 dígitos (sem o dígito verificador); o do domicílio é só o nome (`municipio_beneficiario`), em maiúsculas e sem acento.

## Exemplos

```python
import polars as pl

nip = pl.scan_parquet("lake/ans/nip/**/*.parquet", hive_partitioning=True)
por_operadora = (
    nip.filter(pl.col("ano") == 2026)
    .group_by("registro_operadora")
    .agg(pl.len().alias("demandas"))
    .sort("demandas", descending=True)
    .head(10)
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/demandas_dos_consumidores_nip/
- Dicionário de dados: `dicionario-pda-013-demandas_consumidores_nip.ods`, na mesma pasta.
