---
dataset:
  id: icb-beneficiarios
  fonte: "ans"
  titulo: "Informações consolidadas de beneficiários (ICB)"
  resumo: "Beneficiários de planos de saúde por operadora, município de residência, sexo, faixa etária, plano e vínculo, por competência mensal e UF."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/informacoes_consolidadas_de_beneficiarios-024/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "mensal, com defasagem de cerca de dois meses (a competência M sai por volta do dia 7 de M+2); a ANS também regera competências antigas"
  cobertura: {inicio: "2021-05", fim: em-curso}
  unidade: "beneficiários de uma operadora, num município, sexo, faixa etária, plano e vínculo, numa competência (as colunas de quantidade são contagens)"
  granularidade: {espacial: "município de residência do beneficiário", temporal: "mês"}
  formato_bruto: "um ZIP por competência e UF (28 por mês, com `XX` para a UF não identificada), com um CSV dentro; UTF-8, ponto e vírgula, textos entre aspas duplas, inteiros sem aspas, LF"
  lake: {estado: convertido, particoes: [ano, mes], chave: [competencia, codigo_operadora, sigla_uf, codigo_municipio_ibge_6_digitos, sexo, faixa_etaria, faixa_etaria_reajuste, codigo_plano, tipo_vigencia_plano, tipo_contratacao_plano, segmentacao_plano, abrangencia_geografica_plano, cobertura_assistencial, tipo_vinculo], colunas: 24}
  unidades_de_medida: {quantidade_beneficiarios_ativos: "beneficiários", quantidade_beneficiarios_aderidos: "beneficiários", quantidade_beneficiarios_cancelados: "beneficiários"}
  dados_pessoais: nenhum
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Informações consolidadas de beneficiários (ICB)

## Resumo

Quantos beneficiários cada operadora de planos de saúde tinha, em cada competência, por município de residência, sexo, faixa etária, plano e vínculo (titular ou dependente), com as adesões e os cancelamentos do mês. É o retrato mensal do Sistema de Informações de Beneficiários (SIB) que a ANS publica já agregado: não há registro individual. Serve para medir a cobertura da saúde suplementar por município, a carteira de uma operadora e a composição por faixa etária e tipo de contratação.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/icb-beneficiarios` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/informacoes_consolidadas_de_beneficiarios-024/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | mensal, com defasagem de cerca de dois meses (a competência M sai por volta do dia 7 de M+2); a ANS também regera competências antigas |
| Cobertura | 2021-05 a em-curso |
| Unidade (uma linha) | beneficiários de uma operadora, num município, sexo, faixa etária, plano e vínculo, numa competência (as colunas de quantidade são contagens) |
| Granularidade | espacial: município de residência do beneficiário; temporal: mês |
| Formato bruto | um ZIP por competência e UF (28 por mês, com `XX` para a UF não identificada), com um CSV dentro; UTF-8, ponto e vírgula, textos entre aspas duplas, inteiros sem aspas, LF |
| Estado no lake | convertido |
| Partições | `ano`, `mes` |
| Chave | `competencia`, `codigo_operadora`, `sigla_uf`, `codigo_municipio_ibge_6_digitos`, `sexo`, `faixa_etaria`, `faixa_etaria_reajuste`, `codigo_plano`, `tipo_vigencia_plano`, `tipo_contratacao_plano`, `segmentacao_plano`, `abrangencia_geografica_plano`, `cobertura_assistencial`, `tipo_vinculo` |
| Colunas | 24 |
| Unidades de medida | `quantidade_beneficiarios_ativos`: beneficiários; `quantidade_beneficiarios_aderidos`: beneficiários; `quantidade_beneficiarios_cancelados`: beneficiários |
| Dados pessoais | nenhum |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/informacoes_consolidadas_de_beneficiarios-024/`, uma pasta por competência (`AAAAMM/`) com um ZIP por UF (`pda-024-icb-<UF>-AAAA_MM.zip`). Em 26/12/2026 a listagem ia de `202105/` a `202610/` (66 competências, 1.848 ZIPs); a pasta `dicionario/` traz só o dicionário de dados. O servidor é um índice Apache estático: o catálogo do fetcher **é** a listagem, então a competência nova entra sozinha, sem ano nem mês final no código.
- **No bruto:** `icb-beneficiarios/icb-beneficiarios_<AAAA-MM>-<uf>@<AAAAMMDD>.zip` (por exemplo `icb-beneficiarios_2026-10-sp@20261207.zip`); o carimbo é o `Last-Modified` da fonte. Uma versão nova do ZIP vira um arquivo novo ao lado e nada se apaga. No lake, o mês é um Parquet só.
- **Frescor:** `HEAD` com `ETag` (tamanho e data de modificação) e `Last-Modified`; o ZIP que não mudou não é baixado de novo. A fonte aceita `Range`, e o download interrompido é retomado de onde parou. O `sync` completo faz um `HEAD` por ZIP, com poucas conexões e espaço entre as requisições.
- **Alarme:** `quantilica ans discover` acusa competência que a ANS já devia ter publicado, mês com UFs a menos que os demais, mês inteiro que a listagem não traz entre o primeiro e o último, pasta nova e nome fora do padrão `pda-024-icb-<UF>-AAAA_MM.zip`.

## Conteúdo

- Uma linha por combinação de operadora, município, sexo, faixa etária, faixa etária de reajuste, plano, vigência, tipo de contratação, segmentação, abrangência, cobertura e vínculo, com os beneficiários ativos, aderidos e cancelados da competência.
- A UF do ZIP (`sigla_uf_arquivo`) é a **UF de residência do beneficiário**, não a da operadora. O arquivo `XX` reúne os beneficiários sem município identificado (`codigo_municipio_ibge_6_digitos = -1`, `nome_municipio = Não Identificado`).
- Cobertura verificada em 26/12/2026: duas competências completas, 2021-05 (28 ZIPs, 13.015.503 linhas, Parquet de 134 MB) e 2026-10 (28 ZIPs, 15.832.329 linhas, 158 MB). As linhas do Parquet do mês são a soma das linhas dos 28 ZIPs; a chave declarada não repete; a coluna `_origem` devolve as linhas de cada ZIP; o esquema é o mesmo nas duas competências (22 colunas na fonte). A segunda rodada pulou os dois meses em 1 s, e a regravação do ZIP de uma UF (carimbo novo, só a `DT_CARGA` mudou) refez só o mês dela, decodificando só esse ZIP.
- Eras: nenhuma quebra de esquema entre 2021-05 e 2026-10.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `competencia` | `ID_CMPT_MOVEL` | data | Competência dos dados (`AAAA-MM` na fonte), como o primeiro dia do mês. Coincide com as partições `ano` e `mes`. | — | 2021-05 a 2026-10 |
| `codigo_operadora` | `CD_OPERADORA` | texto | Registro da operadora de plano de saúde na ANS, 6 dígitos com zeros à esquerda, como texto. Liga ao `registro_operadora` de `operadoras-ativas` e de `operadoras-canceladas`. | — | 2021-05 a 2026-10 |
| `razao_social_operadora` | `NM_RAZAO_SOCIAL` | texto | Razão social da operadora. | — | 2021-05 a 2026-10 |
| `cnpj_operadora` | `NR_CNPJ` | texto | CNPJ da operadora, 14 dígitos sem máscara, como texto. | — | 2021-05 a 2026-10 |
| `modalidade_operadora` | `MODALIDADE_OPERADORA` | texto | Modalidade da operadora, pelo estatuto jurídico (por exemplo `COOPERATIVA MÉDICA`, `MEDICINA DE GRUPO`, `AUTOGESTÃO`, `SEGURADORA ESPECIALIZADA EM SAÚDE`), em maiúsculas como a fonte publica. | — | 2021-05 a 2026-10 |
| `sigla_uf` | `SG_UF` | texto | Sigla da UF de residência do beneficiário. `XX` é o arquivo dos beneficiários sem UF identificada. É a mesma UF da coluna de membro `sigla_uf_arquivo`. | — | 2021-05 a 2026-10 |
| `codigo_municipio_ibge_6_digitos` | `CD_MUNICIPIO` | texto | Código IBGE do município de residência do beneficiário, 6 dígitos (sem o dígito verificador), como texto; `-1` quando o município não foi identificado (arquivo `XX`). Liga ao `codigo_municipio_ibge_6_digitos` de `ibge-referencia/municipios`. | — | 2021-05 a 2026-10 |
| `nome_municipio` | `NM_MUNICIPIO` | texto | Nome do município de residência do beneficiário (`Não Identificado` quando o código é `-1`). | — | 2021-05 a 2026-10 |
| `sexo` | `TP_SEXO` | texto | Sexo do beneficiário informado pela operadora ao SIB: `M` (masculino) ou `F` (feminino). | — | 2021-05 a 2026-10 |
| `faixa_etaria` | `DE_FAIXA_ETARIA` | texto | Faixa etária do beneficiário (`Menos de 1 ano`, `1 a 4 anos`, `5 a 9 anos`... `80 anos ou mais`; 19 faixas). | — | 2021-05 a 2026-10 |
| `faixa_etaria_reajuste` | `DE_FAIXA_ETARIA_REAJ` | texto | Faixa etária usada no reajuste do plano, a das dez faixas da Lei 9.656/1998 (`0 a 18 anos`... `59 anos ou mais`). | — | 2021-05 a 2026-10 |
| `codigo_plano` | `CD_PLANO` | texto | Código do plano registrado ou cadastrado na ANS em que o beneficiário tem vínculo (texto livre de até 30 caracteres; `-1` quando não identificado). Com a operadora e a vigência, é a chave do cadastro de planos. | — | 2021-05 a 2026-10 |
| `tipo_vigencia_plano` | `TP_VIGENCIA_PLANO` | texto | Início da vigência do plano: `A` (anterior à Lei 9.656/1998) ou `P` (posterior, ou plano adaptado). | — | 2021-05 a 2026-10 |
| `tipo_contratacao_plano` | `DE_CONTRATACAO_PLANO` | texto | Tipo de contratação do plano (`Individual ou Familiar`, `Coletivo Empresarial`, `Coletivo por Adesão`, combinações e `Não Identificado`). | — | 2021-05 a 2026-10 |
| `segmentacao_plano` | `DE_SEGMENTACAO_PLANO` | texto | Segmentação assistencial do plano (`Ambulatorial`, `Hospitalar com obstetrícia`, `Odontológico`, `Referência`, combinações; 11 valores). | — | 2021-05 a 2026-10 |
| `abrangencia_geografica_plano` | `DE_ABRG_GEOGRAFICA_PLANO` | texto | Abrangência geográfica do plano (`Nacional`, `Grupo de estados`, `Estadual`, `Grupo de municípios`, `Municipal`, `Outras` e `Não Identificado`). | — | 2021-05 a 2026-10 |
| `cobertura_assistencial` | `COBERTURA_ASSIST_PLAN` | texto | Tipo de cobertura: `Médico-hospitalar` (com ou sem cobertura odontológica) ou `Odontológico` (exclusivamente). | — | 2021-05 a 2026-10 |
| `tipo_vinculo` | `TIPO_VINCULO` | texto | Vínculo do beneficiário com o plano: `Titular`, `Dependente` ou `Não Informado`. | — | 2021-05 a 2026-10 |
| `quantidade_beneficiarios_ativos` | `QT_BENEFICIARIO_ATIVO` | inteiro | Beneficiários ativos na competência, na combinação de colunas da linha. | beneficiários | 2021-05 a 2026-10 |
| `quantidade_beneficiarios_aderidos` | `QT_BENEFICIARIO_ADERIDO` | inteiro | Beneficiários que aderiram ao plano na competência. | beneficiários | 2021-05 a 2026-10 |
| `quantidade_beneficiarios_cancelados` | `QT_BENEFICIARIO_CANCELADO` | inteiro | Beneficiários cujo vínculo foi cancelado na competência. | beneficiários | 2021-05 a 2026-10 |
| `data_carga` | `DT_CARGA` | data | Data em que a ANS carregou a tabela (`AAAA-MM-DD`). Muda quando a ANS regera a competência. | — | 2021-05 a 2026-10 |
| `sigla_uf_arquivo` | `sigla_uf_arquivo` | texto | UF do ZIP de origem da linha (`AC`... `TO` e `XX` para os beneficiários sem UF identificada), gravada pelo conversor: é a coluna de membro do grupo do mês e vale o mesmo que `sigla_uf`. | — | 2021-05 a 2026-10 |

## No lake

- Dataset `icb-beneficiarios`, particionado por `ano=AAAA/mes=MM`, **um Parquet por mês** (`icb-beneficiarios_AAAA-MM.parquet`) com as 28 UFs do mês, como manda a regra de agrupamento de partições (as partições não temporais, como a UF, se juntam no mesmo período; a granularidade mensal fica). São 66 arquivos para as 66 competências de dezembro/2026, em vez de 1.848.
- **Origem de cada linha (`_origem` é a 24ª coluna do esquema):** a coluna `_origem` traz o nome do ZIP sem o carimbo (`icb-beneficiarios_2026-10-sp`), a coluna `sigla_uf_arquivo` traz a UF do ZIP (a coluna de membro do grupo, igual à `sigla_uf` do CSV) e o rodapé do Parquet (`quantilica.members`) traz, por ZIP, o nome com carimbo, o `sha256`, as linhas, a versão do contrato e do conversor e a data da conversão. As linhas do mês saem ordenadas por UF.
- **Grupo completo ou nada.** O mês só é gravado com as 28 UFs no bruto. Com menos (um ZIP que não chegou ou não abre), o mês **não** é gravado: sem isso o Parquet teria menos beneficiários que o mês e ninguém saberia. O conversor devolve um erro com as UFs que faltam. Se o lake já tem o mês completo e um ZIP some do bruto, o Parquet fica como está (nada é apagado nem regravado) e o erro diz o que sumiu. Quando a UF atrasada chega, o mês se completa e o grupo é gravado.
- **Série contínua.** Um mês que não tem **nenhum** ZIP no bruto não deixa nada para o conversor recusar, e o lake sairia com um buraco sem sinal. Por isso o conversor confere a série inteira que o bruto mostra (não só o que mudou): todo mês entre o primeiro e o último tem de existir, e o mês ausente é erro do dataset, com a lista ("meses inteiros ausentes do bruto: 2025-09 a 2026-01"). Os demais meses seguem convertidos, e o mês que o lake já publicou e o bruto deixou de trazer também é acusado (o bruto sozinho não prova que faltam meses depois do último). Um mês que a ANS nunca publicou só é aceito se estiver declarado, com o motivo, em `LACUNAS_DECLARADAS` (`fontes.py`); não há como desligar a conferência. Em 27/12/2026 a série vai de 2021-05 a 2026-10, sem lacuna. A mesma regra vale para as demonstrações contábeis (por trimestre), o NIP e o ressarcimento (por ano) e o `benef-regiao` (por trimestre, só dentro do bruto), e o `discover` acusa o período que a própria listagem não traz (`LACUNA`).
- **Regravação.** Um ZIP novo ou regravado de uma UF (carimbo novo) refaz o Parquet do mês inteiro, e só dele: só o ZIP que mudou é decodificado, as outras UFs vêm do arquivo atual. A segunda rodada sem ZIP novo pula todos os meses.
- A coluna `ID_CMPT_MOVEL` vira `competencia`, uma **data** (o primeiro dia do mês), como no glossário da norma do lake; `ano` e `mes` são as partições e valem o mesmo.
- Tipos pelo contrato (`contratos/icb-beneficiarios.columns.toml`): quantidades `int32`, `competencia` e `data_carga` datas, `cnpj_operadora` 14 dígitos e `codigo_operadora` 6 dígitos como texto (zeros à esquerda completados), demais colunas texto. Uma coluna nova na fonte derruba a conversão do mês até entrar no contrato.
- O CSV é lido como texto, em fluxo, com aspas duplas fixas: nomes como `Santa Bárbara d'Oeste` mantêm o apóstrofo. O CSV de uma UF é extraído para a pasta de trabalho (`QUANTILICA_LAKE_SCRATCH`, ou o próprio lake), tipado e apagado antes do próximo.
- A chave declarada (competência, UF, operadora, município, sexo, faixas, plano, vigência, contratação, segmentação, abrangência, cobertura e vínculo) não repete nos meses verificados.

## Cuidados de uso

- **Contagens, não pessoas:** cada linha é uma célula de contagem; em cruzamentos finos (município pequeno, uma operadora, uma faixa etária) as células têm 1 beneficiário. Não há identificação individual, mas não some as linhas de competências diferentes: cada competência é um retrato do mês.
- **UF de residência:** `sigla_uf` e `sigla_uf_arquivo` são as do beneficiário. A operadora pode ser de outra UF.
- **Município:** `codigo_municipio_ibge_6_digitos` é o código do IBGE sem o dígito verificador; junte com `ibge-referencia/municipios.codigo_municipio_ibge_6_digitos`. O código `-1` (arquivo `XX`) não tem município.
- **Plano:** `codigo_plano` é texto livre de até 30 caracteres (`-1` quando não identificado, e valores como `T001SS 04, 14 - 2`); o mesmo plano pode aparecer com mais de uma grafia.
- **Regeração:** a ANS regera competências antigas (a pasta `202105/` tinha `Last-Modified` de 03/06/2026); `data_carga` mostra quando. O lake guarda a versão vigente de cada ZIP.
- **Defasagem:** o último mês disponível em 26/12/2026 era 2026-10.

## Exemplos

```python
import polars as pl

icb = pl.scan_parquet("lake/ans/icb-beneficiarios/**/*.parquet", hive_partitioning=True)
cobertura = (
    icb.filter((pl.col("ano") == 2026) & (pl.col("mes") == "10"))
    .group_by("sigla_uf", "cobertura_assistencial")
    .agg(pl.col("quantidade_beneficiarios_ativos").sum().alias("beneficiarios"))
    .sort("sigla_uf", "cobertura_assistencial")
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/
- Dicionário de dados: `informacoes_consolidadas_de_beneficiarios-024/dicionario/` (planilha publicada pela ANS).
