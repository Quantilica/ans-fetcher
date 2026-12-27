---
dataset:
  id: benef-regiao
  fonte: "ans"
  titulo: "Beneficiários por região geográfica"
  resumo: "Contagens de beneficiários de planos de saúde por competência trimestral, UF, capital, região metropolitana, tipo de contratação, segmentação, modalidade e faixa etária."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "trimestral: o ZIP traz um CSV por trimestre (quatro em 26/12/2026, de 2025-12 a 2026-09) e foi regerado em 07/12/2026"
  cobertura: {inicio: "2025-12", fim: em-curso}
  unidade: "beneficiários numa combinação de competência, UF, capital, região metropolitana, plano, modalidade e faixa etária (as colunas de quantidade são contagens)"
  granularidade: {espacial: "UF, capital e região metropolitana", temporal: "trimestre"}
  formato_bruto: "um ZIP (`benef_regiao_geog.zip`) com um CSV por trimestre (`tb_br_<AAMM>.csv`); ASCII, ponto e vírgula, sem aspas, CRLF; códigos numéricos com zeros à esquerda"
  lake: {estado: convertido, particoes: [ano, mes], chave: [competencia, codigo_sexo, tipo_vigencia_plano, sigla_uf, codigo_capital, codigo_regiao_metropolitana, codigo_abrangencia, codigo_contratacao, codigo_segmentacao, codigo_modalidade, codigo_faixa_etaria], colunas: 14}
  unidades_de_medida: {beneficiarios_total: "beneficiários", beneficiarios_medico_hospitalar: "beneficiários", beneficiarios_odontologico: "beneficiários"}
  dados_pessoais: nenhum
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Beneficiários por região geográfica

## Resumo

Contagens de beneficiários de planos de saúde cruzadas por trimestre, UF, capital, região metropolitana, abrangência e tipo de contratação do plano, segmentação, modalidade da operadora e faixa etária, em códigos numéricos (cujo significado está na coluna `Descrição` abaixo). É a visão regional do SIB com menos detalhe que o `icb-beneficiarios` (sem operadora nem município), mas com capital e região metropolitana.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/benef-regiao` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | trimestral: o ZIP traz um CSV por trimestre (quatro em 26/12/2026, de 2025-12 a 2026-09) e foi regerado em 07/12/2026 |
| Cobertura | 2025-12 a em-curso |
| Unidade (uma linha) | beneficiários numa combinação de competência, UF, capital, região metropolitana, plano, modalidade e faixa etária (as colunas de quantidade são contagens) |
| Granularidade | espacial: UF, capital e região metropolitana; temporal: trimestre |
| Formato bruto | um ZIP (`benef_regiao_geog.zip`) com um CSV por trimestre (`tb_br_<AAMM>.csv`); ASCII, ponto e vírgula, sem aspas, CRLF; códigos numéricos com zeros à esquerda |
| Estado no lake | convertido |
| Partições | `ano`, `mes` |
| Chave | `competencia`, `codigo_sexo`, `tipo_vigencia_plano`, `sigla_uf`, `codigo_capital`, `codigo_regiao_metropolitana`, `codigo_abrangencia`, `codigo_contratacao`, `codigo_segmentacao`, `codigo_modalidade`, `codigo_faixa_etaria` |
| Colunas | 14 |
| Unidades de medida | `beneficiarios_total`: beneficiários; `beneficiarios_medico_hospitalar`: beneficiários; `beneficiarios_odontologico`: beneficiários |
| Dados pessoais | nenhum |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/benef_regiao_geog.zip` (21,7 MB em 26/12/2026; `Last-Modified` 07/12/2026), com quatro CSVs de ~33 MB (`tb_br_2512.csv`, `tb_br_2603.csv`, `tb_br_2606.csv` e `tb_br_2609.csv`). O nome é fixo. A pasta traz também o dicionário (`.pdf`), que o fetcher não baixa.
- **No bruto:** `benef-regiao/benef-regiao_<AAAA-MM-DD>_<HHMM>@<AAAAMMDD>.zip` (por exemplo, `benef-regiao_2026-12-07_0922@20261207.zip`). O nome lógico leva o **dia e a hora (minuto) do ZIP na listagem do servidor** (a coluna de modificação do índice, na hora local do servidor); o carimbo depois do `@` é o dia do `Last-Modified` do `HEAD` (UTC). Cada ZIP que a ANS regrava tem outro dia ou outra hora, então vira um arquivo bruto novo e o anterior fica guardado, mesmo que a regravação seja do mesmo dia (custo: uma cópia de cerca de 21 MB por regravação, também quando o conteúdo é idêntico). O nome vem só da listagem, nunca do `HEAD`, para que o mesmo ZIP no servidor dê sempre o mesmo nome (um `sync` seguinte não baixa uma cópia). Uma listagem sem dia e hora legíveis para o ZIP (campo vazio, só a data, outro formato) é erro de listagem (`listing-error`): o nome não é chutado. O dia vai no token de partição (`2026-12-07`) e a hora e o minuto no `slug` (`0922`) da norma de identificadores, em largura fixa, então a ordem alfabética dos nomes é a cronológica. Só duas regravações dentro do mesmo minuto da listagem dariam o mesmo nome; não se espera isso da fonte.
- **Nome antigo:** até a v0.2.0 o bruto era `benef-regiao@<AAAAMMDD>.zip`, um nome lógico só. O conversor ainda o aceita, com aviso, como o ZIP mais antigo; a regra de renomeação do pacote (`quantilica.renomeacoes`) leva o ZIP já guardado (`benef-regiao@20261207.zip`) a `benef-regiao_2026-12-07_0922@20261207.zip` (o dia e a hora são os que a listagem mostrava, `2026-12-07 09:22`). O `discover -o <bruto>` acusa o ZIP com o nome antigo (`AVISO`). Enquanto o bruto não for renomeado, o `discover` lista o nome novo como ainda não coletado, e um `sync` baixaria uma cópia do mesmo ZIP: renomeie antes.
- **Atualização de um acervo anterior a esta versão:** renomeie o ZIP guardado (`benef-regiao@20261207.zip`) para o nome com a data e a hora **antes** da primeira coleta com a versão nova, e só depois de atualizar o conversor. Nas duas inversões o efeito é este: se a coleta vier antes da renomeação, o `sync` baixa uma segunda cópia do mesmo ZIP com o nome novo, e o arquivo antigo permanece com o nome antigo (o conversor usa o datado e trata o antigo como superado, sem perda, mas com 21 MB a mais); se o bruto for renomeado enquanto o conversor ainda é o da versão anterior, ele grava ao lado de cada `benef-regiao.parquet` um Parquet avulso com o nome do ZIP, que duplicaria as linhas, e o conversor novo o acusa como erro (com o caminho do arquivo) até que o avulso seja removido e a conversão rode de novo.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`; o ZIP novo é baixado por inteiro, e um ZIP já baixado não é baixado de novo.
- **Janela do ZIP:** o ZIP traz só os quatro trimestres mais recentes. Como cada ZIP recebido fica guardado, o bruto acumula as janelas, e o conversor varre **todos** os ZIPs vigentes (um por nome lógico): cada trimestre é convertido do ZIP mais novo, pela ordem do **nome** (dia e hora da listagem; o nome antigo, sem data, é o mais antigo), que o contém. O lake acumula o histórico (o trimestre que um ZIP novo deixa de trazer continua no lake, com origem no ZIP anterior), e o lake reconstruído do zero fica igual ao lake atualizado a cada ZIP novo (os testes conferem os dois caminhos, com a auditoria do lake a cada build). O ZIP que não fornece nenhum trimestre (a ANS regravou a mesma janela sob outra data) fica no bruto e aparece como superado no inventário, sem erro.
- **Premissa da ordem:** o ZIP de nome mais novo é o de conteúdo mais novo: a data da listagem cresce com a publicação, e a janela só anda para a frente. Se a ANS repuser um ZIP antigo com data nova, ou a data da listagem andar para trás, os trimestres em comum passam a vir desse ZIP e podem regredir a uma versão anterior a uma retificação. Isso não é erro (pode ser a correção certa): o conversor devolve um aviso e o `discover -o <bruto>` acusa (`AVISO`: o ZIP "traz até" um trimestre anterior ao do ZIP de data anterior). O aviso dura enquanto o ZIP reposto ainda é a origem de algum desses trimestres: um ZIP posterior, com a janela certa, os assume e o aviso some. Quem opera decide se mantém ou remove o ZIP reposto.
- **Trimestre sem ZIP:** o trimestre que o lake já tem e que nenhum ZIP guardado traz (um ZIP foi removido do bruto, ou um arquivo foi sobrescrito sem o trimestre) é erro do dataset, com a causa, antes da auditoria: o lake não se publica por cima do que já estava nele. Só o trimestre que algum ZIP ainda traz, mesmo de versão mais antiga, não é erro.
- **Hora do nome e arquivo baixado:** o nome vem da listagem e o conteúdo, do download. Se a ANS regravar o ZIP entre as duas leituras, o conteúdo novo cairia sob o nome do ZIP anterior. Depois do download, o minuto do `Last-Modified` gravado no manifesto tem de coincidir com o `HHMM` do nome (as horas podem diferir pelo fuso, até 14 horas, com a virada de dia correspondente); se não, a entrada falha no `sync` e o arquivo recém-gravado é removido, para a coleta seguinte lê-lo sob o nome certo. O conversor repete a conferência (erro do dataset) e o `discover -o` a acusa (`AVISO`). Manifesto sem `Last-Modified` dá só aviso; ZIP sem manifesto e ZIP com o nome antigo ficam fora da conferência. Se o fuso do servidor mudar, a hora da listagem muda sem o arquivo mudar: custa uma cópia.

## Conteúdo

- Uma linha por combinação de dimensões, com os beneficiários totais, os de plano médico-hospitalar e os de plano exclusivamente odontológico (`beneficiarios_total = beneficiarios_medico_hospitalar + beneficiarios_odontologico` em todas as linhas verificadas).
- Verificado em 26/12/2026: os quatro trimestres do ZIP, 2.690.410 linhas (de 672.007 a 673.198 por trimestre), todas convertidas, sem repetição da chave declarada e sem valor nulo.
- Os códigos seguem o dicionário da ANS (2017): sexo (`M` e `F`; `0` não informado), vigência (`A` e `P`), abrangência 1 a 6, contratação 1 a 4, segmentação em dois dígitos, modalidade 21 a 29 e 55, faixa etária de `00` a `27` e `99` (inconsistente). A coluna `Descrição` traz a tabela de cada um. Os trimestres verificados só trazem as modalidades 22 a 28.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `competencia` | `ID_CMPT` | data | Competência do trimestre (`AAAA-MM` na fonte), como o primeiro dia do mês. Coincide com as partições `ano` e `mes`, que vêm do nome do membro do ZIP. | — | 2025-12 a 2026-09 |
| `codigo_sexo` | `SEXO` | texto | Sexo do beneficiário: `M` (masculino) ou `F` (feminino); o dicionário da fonte também prevê `0` (não informado). | — | 2025-12 a 2026-09 |
| `tipo_vigencia_plano` | `TP_VIGENCI` | texto | Época do contrato: `A` (anterior à Lei 9.656/1998) ou `P` (posterior). | — | 2025-12 a 2026-09 |
| `sigla_uf` | `SG_UF` | texto | Sigla da UF (inclui `EX` exterior e `XX` não identificado). | — | 2025-12 a 2026-09 |
| `codigo_capital` | `CD_CAPITAL` | texto | Código IBGE (6 dígitos, sem o dígito verificador) da capital, como texto; `000000` quando o beneficiário não é da capital. | — | 2025-12 a 2026-09 |
| `codigo_regiao_metropolitana` | `CD_RM` | texto | Código da região metropolitana (5 caracteres), como texto; `00000` quando não é de região metropolitana e `XXXXX` quando não se identifica. | — | 2025-12 a 2026-09 |
| `codigo_abrangencia` | `CD_ABRG` | texto | Abrangência do plano: 1 nacional, 2 grupo de estados, 3 estadual, 4 grupo de municípios, 5 municipal, 6 outra, 0 não informado. | — | 2025-12 a 2026-09 |
| `codigo_contratacao` | `CD_CONTR` | texto | Tipo de contratação: 1 individual ou familiar, 2 coletivo empresarial, 3 coletivo por adesão, 4 coletivo não identificado, 0 não informado. | — | 2025-12 a 2026-09 |
| `codigo_segmentacao` | `CD_SEGMENT` | texto | Segmentação do plano, em dois dígitos: 01 e 08 ambulatorial; 02, 03, 09, 10, 11 e 15 hospitalar; 06, 07, 12, 13 e 14 hospitalar e ambulatorial; 05 referência; 04 odontológico; 99 informado incorretamente; 00 não informado. | — | 2025-12 a 2026-09 |
| `codigo_modalidade` | `MODALIDADE` | texto | Modalidade da operadora: 24 autogestão, 22 cooperativa médica, 27 filantropia, 25 e -1 medicina de grupo, 28 e 29 seguradora especializada em saúde, 23 cooperativa odontológica, 26 odontologia de grupo, 21 administradora, 55 administradora de benefícios. | — | 2025-12 a 2026-09 |
| `codigo_faixa_etaria` | `CD_FAIXA_E` | texto | Faixa etária, em dois dígitos: 00 até 1 ano, 01 de 1 a 4 anos, 02 de 5 a 9... até 26 e 27 (80 anos ou mais); 99 inconsistente. Os códigos 04 a 25 agrupam de dois em dois. | — | 2025-12 a 2026-09 |
| `beneficiarios_total` | `NR_BENEF_T` | inteiro | Quantidade total de beneficiários da combinação de colunas da linha. | beneficiários | 2025-12 a 2026-09 |
| `beneficiarios_medico_hospitalar` | `NR_BENEF_M` | inteiro | Beneficiários de plano médico-hospitalar. | beneficiários | 2025-12 a 2026-09 |
| `beneficiarios_odontologico` | `NR_BENEF_O` | inteiro | Beneficiários de plano exclusivamente odontológico. | beneficiários | 2025-12 a 2026-09 |

## No lake

- Dataset `benef-regiao`, particionado por `ano=AAAA/mes=MM` (o mês do trimestre: `tb_br_2512.csv` é `ano=2025/mes=12`), um Parquet por trimestre. As partições vêm do **nome do membro do ZIP**, lido um membro por vez; cada trimestre é um período próprio, então não há o que agrupar. A coluna `competencia` (do `ID_CMPT` do CSV) é uma data, o primeiro dia do mês, e vale o mesmo que `ano` e `mes`.
- Tipos pelo contrato (`contratos/benef-regiao.columns.toml`): quantidades `int32`; todos os códigos como texto, para não perder os zeros à esquerda (`000000` é "não é capital", `00000` é "não é região metropolitana").
- Um membro do ZIP mais novo (pela ordem do nome) que não seja `tb_br_<AAMM>.csv` é erro do dataset: o trimestre dele ficaria fora do lake sem sinal. O ZIP real traz só os quatro CSVs trimestrais, sem arquivo de documentação. Um ZIP cujo nome não é `benef-regiao_AAAA-MM-DD_HHMM` (nem o nome antigo) também é erro, e ele não é convertido.
- O Parquet continua em `ano=AAAA/mes=MM/benef-regiao.parquet`: o nome do ZIP não entra no caminho, e o rodapé (`quantilica.origin_file`) diz de qual ZIP veio o trimestre. Se o ZIP de um trimestre passa a ter outro nome (o bruto foi renomeado, ou um ZIP mais novo regravou o mesmo conteúdo), a conversão seguinte reconverte esse trimestre sozinha para o rodapé citar o ZIP vigente; não é preciso reconstruir o dataset. Todo outro Parquet em `ano=*/mes=*` do dataset (por exemplo, um com o nome do ZIP) é erro do dataset: o conversor acusa o caminho e não apaga o que não gravou; remova o arquivo avulso e converta de novo.
- **Um ZIP, vários Parquets, saídas declaradas.** Todos os Parquets de um ZIP têm o mesmo bruto de origem; sem aviso, a auditoria do lake leria uma origem em vários lugares como versão duplicada. Cada Parquet declara no rodapé (`quantilica.origin_outputs`) as saídas do seu ZIP (um `ano=AAAA/mes=MM/benef-regiao` por membro `tb_br_<AAMM>.csv`), e a auditoria confere cada Parquet contra elas. A declaração é a união dos membros do ZIP, também dos trimestres que um ZIP mais novo assumiu, para que ela não mude a cada ZIP novo e o lake não seja reconvertido à toa.

## Cuidados de uso

- **Códigos, não rótulos:** o lake guarda os códigos como a fonte publica; a tradução está no contrato e no dicionário da ANS.
- **Sentinelas:** `XX` (UF não identificada) e `XXXXX` (região metropolitana não identificada) ficam como vieram.
- **Dupla contagem entre trimestres:** cada trimestre é um retrato; não some `beneficiarios_total` de competências diferentes.
- **Não substitui o `icb-beneficiarios`:** sem operadora nem município; use este conjunto para capital e região metropolitana.

## Exemplos

```python
import polars as pl

regiao = pl.scan_parquet("lake/ans/benef-regiao/**/*.parquet", hive_partitioning=True)
por_uf = (
    regiao.filter((pl.col("ano") == 2026) & (pl.col("mes") == "09"))
    .group_by("sigla_uf")
    .agg(pl.col("beneficiarios_total").sum().alias("beneficiarios"))
    .sort("beneficiarios", descending=True)
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/
- Dicionário de dados: `dicionario_de_dados_beneficiarios_por_regiao_geografica.pdf`, na mesma pasta.
