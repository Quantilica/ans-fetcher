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
  lake: {estado: convertido, particoes: [competencia, uf], chave: [competencia, codigo_operadora, sigla_uf, codigo_municipio_ibge_6_digitos, sexo, faixa_etaria, faixa_etaria_reajuste, codigo_plano, tipo_vigencia_plano, tipo_contratacao_plano, segmentacao_plano, abrangencia_geografica_plano, cobertura_assistencial, tipo_vinculo], colunas: 21}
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
| Partições | `competencia`, `uf` |
| Chave | `competencia`, `codigo_operadora`, `sigla_uf`, `codigo_municipio_ibge_6_digitos`, `sexo`, `faixa_etaria`, `faixa_etaria_reajuste`, `codigo_plano`, `tipo_vigencia_plano`, `tipo_contratacao_plano`, `segmentacao_plano`, `abrangencia_geografica_plano`, `cobertura_assistencial`, `tipo_vinculo` |
| Colunas | 21 |
| Unidades de medida | `quantidade_beneficiarios_ativos`: beneficiários; `quantidade_beneficiarios_aderidos`: beneficiários; `quantidade_beneficiarios_cancelados`: beneficiários |
| Dados pessoais | nenhum |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/informacoes_consolidadas_de_beneficiarios-024/`, uma pasta por competência (`AAAAMM/`) com um ZIP por UF (`pda-024-icb-<UF>-AAAA_MM.zip`). Em 26/12/2026 a listagem ia de `202105/` a `202610/` (66 competências, 1.848 ZIPs); a pasta `dicionario/` traz só o dicionário de dados. O servidor é um índice Apache estático: o catálogo do fetcher **é** a listagem, então a competência nova entra sozinha, sem ano nem mês final no código.
- **No bruto:** `icb-beneficiarios/icb-beneficiarios_<AAAA-MM>-<uf>@<AAAAMMDD>.zip` (por exemplo `icb-beneficiarios_2026-10-sp@20261207.zip`); o carimbo é o `Last-Modified` da fonte. Uma versão nova do ZIP vira um arquivo novo ao lado e nada se apaga.
- **Frescor:** `HEAD` com `ETag` (tamanho e data de modificação) e `Last-Modified`; o ZIP que não mudou não é baixado de novo. A fonte aceita `Range`, e o download interrompido é retomado de onde parou. O `sync` completo faz um `HEAD` por ZIP, com poucas conexões e espaço entre as requisições.
- **Alarme:** `quantilica ans discover` acusa competência que a ANS já devia ter publicado, mês com UFs a menos que os demais, pasta nova e nome fora do padrão `pda-024-icb-<UF>-AAAA_MM.zip`.

## Conteúdo

- Uma linha por combinação de operadora, município, sexo, faixa etária, faixa etária de reajuste, plano, vigência, tipo de contratação, segmentação, abrangência, cobertura e vínculo, com os beneficiários ativos, aderidos e cancelados da competência.
- A UF do arquivo (`uf=`) é a **UF de residência do beneficiário**, não a da operadora. O arquivo `XX` reúne os beneficiários sem município identificado (`codigo_municipio_ibge_6_digitos = -1`, `nome_municipio = Não Identificado`).
- Cobertura verificada em 26/12/2026: três competências (2021-05, 2023-01 e 2026-10) de duas UFs pequenas (AC e AP) e o arquivo `XX` de 2026-10, em 7 ZIPs e 141.185 linhas, todas convertidas; o esquema é o mesmo nas três competências (22 colunas na fonte).
- Eras: nenhuma quebra de esquema entre 2021-05 e 2026-10.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `competencia` | `ID_CMPT_MOVEL` | texto | Competência dos dados, no formato `AAAA-MM`. É a chave de partição `competencia`: como o valor é igual ao da partição, o Parquet não o repete. | — | — |
| `codigo_operadora` | `CD_OPERADORA` | texto | Registro da operadora de plano de saúde na ANS, 6 dígitos com zeros à esquerda, como texto. Liga ao `registro_operadora` de `operadoras-ativas` e de `operadoras-canceladas`. | — | — |
| `razao_social_operadora` | `NM_RAZAO_SOCIAL` | texto | Razão social da operadora. | — | — |
| `cnpj_operadora` | `NR_CNPJ` | texto | CNPJ da operadora, 14 dígitos sem máscara, como texto. | — | — |
| `modalidade_operadora` | `MODALIDADE_OPERADORA` | texto | Modalidade da operadora, pelo estatuto jurídico (por exemplo `COOPERATIVA MÉDICA`, `MEDICINA DE GRUPO`, `AUTOGESTÃO`, `SEGURADORA ESPECIALIZADA EM SAÚDE`), em maiúsculas como a fonte publica. | — | — |
| `sigla_uf` | `SG_UF` | texto | Sigla da UF de residência do beneficiário. `XX` é o arquivo dos beneficiários sem UF identificada. Repete a partição `uf`. | — | — |
| `codigo_municipio_ibge_6_digitos` | `CD_MUNICIPIO` | texto | Código IBGE do município de residência do beneficiário, 6 dígitos (sem o dígito verificador), como texto; `-1` quando o município não foi identificado (arquivo `XX`). Liga ao `codigo_municipio_ibge_6_digitos` de `ibge-referencia/municipios`. | — | — |
| `nome_municipio` | `NM_MUNICIPIO` | texto | Nome do município de residência do beneficiário (`Não Identificado` quando o código é `-1`). | — | — |
| `sexo` | `TP_SEXO` | texto | Sexo do beneficiário informado pela operadora ao SIB: `M` (masculino) ou `F` (feminino). | — | — |
| `faixa_etaria` | `DE_FAIXA_ETARIA` | texto | Faixa etária do beneficiário (`Menos de 1 ano`, `1 a 4 anos`, `5 a 9 anos`... `80 anos ou mais`; 19 faixas). | — | — |
| `faixa_etaria_reajuste` | `DE_FAIXA_ETARIA_REAJ` | texto | Faixa etária usada no reajuste do plano, a das dez faixas da Lei 9.656/1998 (`0 a 18 anos`... `59 anos ou mais`). | — | — |
| `codigo_plano` | `CD_PLANO` | texto | Código do plano registrado ou cadastrado na ANS em que o beneficiário tem vínculo (texto livre de até 30 caracteres; `-1` quando não identificado). Com a operadora e a vigência, é a chave do cadastro de planos. | — | — |
| `tipo_vigencia_plano` | `TP_VIGENCIA_PLANO` | texto | Início da vigência do plano: `A` (anterior à Lei 9.656/1998) ou `P` (posterior, ou plano adaptado). | — | — |
| `tipo_contratacao_plano` | `DE_CONTRATACAO_PLANO` | texto | Tipo de contratação do plano (`Individual ou Familiar`, `Coletivo Empresarial`, `Coletivo por Adesão`, combinações e `Não Identificado`). | — | — |
| `segmentacao_plano` | `DE_SEGMENTACAO_PLANO` | texto | Segmentação assistencial do plano (`Ambulatorial`, `Hospitalar com obstetrícia`, `Odontológico`, `Referência`, combinações; 11 valores). | — | — |
| `abrangencia_geografica_plano` | `DE_ABRG_GEOGRAFICA_PLANO` | texto | Abrangência geográfica do plano (`Nacional`, `Grupo de estados`, `Estadual`, `Grupo de municípios`, `Municipal`, `Outras` e `Não Identificado`). | — | — |
| `cobertura_assistencial` | `COBERTURA_ASSIST_PLAN` | texto | Tipo de cobertura: `Médico-hospitalar` (com ou sem cobertura odontológica) ou `Odontológico` (exclusivamente). | — | — |
| `tipo_vinculo` | `TIPO_VINCULO` | texto | Vínculo do beneficiário com o plano: `Titular`, `Dependente` ou `Não Informado`. | — | — |
| `quantidade_beneficiarios_ativos` | `QT_BENEFICIARIO_ATIVO` | inteiro | Beneficiários ativos na competência, na combinação de colunas da linha. | beneficiários | — |
| `quantidade_beneficiarios_aderidos` | `QT_BENEFICIARIO_ADERIDO` | inteiro | Beneficiários que aderiram ao plano na competência. | beneficiários | — |
| `quantidade_beneficiarios_cancelados` | `QT_BENEFICIARIO_CANCELADO` | inteiro | Beneficiários cujo vínculo foi cancelado na competência. | beneficiários | — |
| `data_carga` | `DT_CARGA` | data | Data em que a ANS carregou a tabela (`AAAA-MM-DD`). Muda quando a ANS regera a competência. | — | — |

## No lake

- Dataset `icb-beneficiarios`, particionado por `competencia=AAAA-MM/uf=<UF>` (texto), um Parquet por ZIP. A partição vem do **nome do arquivo bruto**; o `LakeWriter` não particiona por valor de linha.
- A coluna `ID_CMPT_MOVEL` vira `competencia` no contrato e, como o valor é o da partição, o Parquet não a repete (a chave de partição a fornece). `sigla_uf` fica no Parquet e repete a partição `uf`.
- Tipos pelo contrato (`contratos/icb-beneficiarios.columns.toml`): quantidades `int32`, `data_carga` data, `cnpj_operadora` 14 dígitos e `codigo_operadora` 6 dígitos como texto (zeros à esquerda completados), demais colunas texto. Uma coluna nova na fonte derruba a conversão do arquivo até entrar no contrato.
- O CSV é lido com aspas duplas fixas: nomes como `Santa Bárbara d'Oeste` mantêm o apóstrofo.
- A chave declarada (competência, UF, operadora, município, sexo, faixas, plano, vigência, contratação, segmentação, abrangência, cobertura e vínculo) não repete na amostra verificada.

## Cuidados de uso

- **Contagens, não pessoas:** cada linha é uma célula de contagem; em cruzamentos finos (município pequeno, uma operadora, uma faixa etária) as células têm 1 beneficiário. Não há identificação individual, mas não some as linhas de competências diferentes: cada competência é um retrato do mês.
- **UF de residência:** `uf` e `sigla_uf` são as do beneficiário. A operadora pode ser de outra UF.
- **Município:** `codigo_municipio_ibge_6_digitos` é o código do IBGE sem o dígito verificador; junte com `ibge-referencia/municipios.codigo_municipio_ibge_6_digitos`. O código `-1` (arquivo `XX`) não tem município.
- **Plano:** `codigo_plano` é texto livre de até 30 caracteres (`-1` quando não identificado, e valores como `T001SS 04, 14 - 2`); o mesmo plano pode aparecer com mais de uma grafia.
- **Regeração:** a ANS regera competências antigas (a pasta `202105/` tinha `Last-Modified` de 03/06/2026); `data_carga` mostra quando. O lake guarda a versão vigente de cada ZIP.
- **Defasagem:** o último mês disponível em 26/12/2026 era 2026-10.

## Exemplos

```python
import polars as pl

icb = pl.scan_parquet("lake/ans/icb-beneficiarios/**/*.parquet", hive_partitioning=True)
cobertura = (
    icb.filter(pl.col("competencia") == "2026-10")
    .group_by("uf", "cobertura_assistencial")
    .agg(pl.col("quantidade_beneficiarios_ativos").sum().alias("beneficiarios"))
    .sort("uf", "cobertura_assistencial")
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/
- Dicionário de dados: `informacoes_consolidadas_de_beneficiarios-024/dicionario/` (planilha publicada pela ANS).
