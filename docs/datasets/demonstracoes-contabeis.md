---
dataset:
  id: demonstracoes-contabeis
  fonte: "ans"
  titulo: "Demonstrações contábeis das operadoras (DIOPS)"
  resumo: "Saldo de cada conta do Plano de Contas por operadora e trimestre, das demonstrações contábeis que as operadoras enviam à ANS."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/demonstracoes_contabeis/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "trimestral, cerca de 70 a 80 dias depois do fim do trimestre (1T2026 em 09/06/2026, 3T2026 em 08/12/2026)"
  cobertura: {inicio: "2001-01", fim: em-curso}
  unidade: "o saldo de uma conta contábil de uma operadora num trimestre"
  granularidade: {espacial: "operadora", temporal: "trimestre"}
  formato_bruto: "um ZIP por trimestre com um CSV (`<n>T<AAAA>.csv`); ponto e vírgula, vírgula decimal; codificação, aspas, formato de data e número de colunas variam por arquivo (ver as eras)"
  lake: {estado: convertido, particoes: [ano, trimestre], chave: [competencia, registro_operadora, codigo_conta_contabil], colunas: 7}
  unidades_de_medida: {saldo_inicial: "R$", saldo_final: "R$"}
  dados_pessoais: nenhum
  eras:
    - {desde: "2001-01", mudanca: "5 colunas (`DATA`, `REG_ANS`, `CD_CONTA_CONTABIL`, `DESCRICAO`, `VL_SALDO_FINAL`), UTF-8, data `AAAA-MM-DD`, arquivo `<n>T<AAAA>.zip`"}
    - {desde: "2007-01", mudanca: "Latin-1 (ISO-8859-1) e data `DD/MM/AAAA`, com o nome do ZIP `<AAAA>_<n>_trimestre.zip`; o cabeçalho passa a vir entre aspas na maioria dos arquivos; os ZIPs de 2017-T1 e T2 trazem o registro sem zeros à esquerda (`27` em vez de `000027`) e o de 2017-T3 traz uma 6ª coluna, `DT_CARGA`"}
    - {desde: "2021-10", mudanca: "6 colunas: entra `VL_SALDO_INICIAL` (o saldo no começo do trimestre); a codificação volta a ser UTF-8 na maioria dos arquivos (2022-T2 segue em Latin-1) e a data aparece como `AAAA-MM-DD`, `AAAA/MM/DD` e `DD/MM/AAAA`, em arquivos diferentes"}
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Demonstrações contábeis das operadoras (DIOPS)

## Resumo

As operadoras de planos de saúde enviam à ANS, todo trimestre, o balancete do Documento de Informações Periódicas das Operadoras (DIOPS). Este conjunto traz o **saldo de cada conta contábil** do Plano de Contas da ANS por operadora e trimestre: ativo, passivo, receitas, despesas com eventos, despesas administrativas e as contas analíticas de cada uma. Serve para acompanhar a saúde financeira de uma operadora (sinistralidade, resultado, patrimônio) e para comparar operadoras.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/demonstracoes-contabeis` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/demonstracoes_contabeis/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | trimestral, cerca de 70 a 80 dias depois do fim do trimestre (1T2026 em 09/06/2026, 3T2026 em 08/12/2026) |
| Cobertura | 2001-01 a em-curso |
| Unidade (uma linha) | o saldo de uma conta contábil de uma operadora num trimestre |
| Granularidade | espacial: operadora; temporal: trimestre |
| Formato bruto | um ZIP por trimestre com um CSV (`<n>T<AAAA>.csv`); ponto e vírgula, vírgula decimal; codificação, aspas, formato de data e número de colunas variam por arquivo (ver as eras) |
| Estado no lake | convertido |
| Partições | `ano`, `trimestre` |
| Chave | `competencia`, `registro_operadora`, `codigo_conta_contabil` |
| Colunas | 7 |
| Unidades de medida | `saldo_inicial`: R$; `saldo_final`: R$ |
| Dados pessoais | nenhum |
| Eras | 2001-01: 5 colunas (`DATA`, `REG_ANS`, `CD_CONTA_CONTABIL`, `DESCRICAO`, `VL_SALDO_FINAL`), UTF-8, data `AAAA-MM-DD`, arquivo `<n>T<AAAA>.zip`; 2007-01: Latin-1 (ISO-8859-1) e data `DD/MM/AAAA`, com o nome do ZIP `<AAAA>_<n>_trimestre.zip`; o cabeçalho passa a vir entre aspas na maioria dos arquivos; os ZIPs de 2017-T1 e T2 trazem o registro sem zeros à esquerda (`27` em vez de `000027`) e o de 2017-T3 traz uma 6ª coluna, `DT_CARGA`; 2021-10: 6 colunas: entra `VL_SALDO_INICIAL` (o saldo no começo do trimestre); a codificação volta a ser UTF-8 na maioria dos arquivos (2022-T2 segue em Latin-1) e a data aparece como `AAAA-MM-DD`, `AAAA/MM/DD` e `DD/MM/AAAA`, em arquivos diferentes |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/demonstracoes_contabeis/<AAAA>/<ZIP>`, uma pasta por ano com um ZIP por trimestre. Em 26/12/2026 a listagem ia de `2001/1T2001.zip` a `2026/3T2026.zip` (103 ZIPs; o `4T2026` deve sair a partir de março de 2027, e o `discover` só o cobra depois de 5 de abril). O servidor é um índice Apache: o catálogo é a listagem, sem ano final no código.
- **Os nomes dos ZIPs têm seis grafias:** `1T2001.zip` (2001 a 2006 e 2014 em diante), `2007_1_trimestre.zip` (2007 a 2010), `20120614_2011_1_trimestre.zip` (2011), `20130416_1T2012.zip` (2012), `2013-1t.zip` (2013) e `3-Trimestre.zip` (um só, em 2017). O fetcher reconhece as seis grafias e **nunca** chuta um período: um nome fora do padrão vai para o log e para o `quantilica ans discover`.
- **No bruto:** `demonstracoes-contabeis/demonstracoes-contabeis_<AAAA>-T<n>@<AAAAMMDD>.zip` (por exemplo `demonstracoes-contabeis_2026-T3@20261208.zip`); o carimbo é o `Last-Modified`.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`. Os trimestres antigos não mudam de conteúdo, mas a ANS regera os arquivos (os ZIPs de 2001 a 2006 têm `Last-Modified` de 03/03/2026 e os de 2007 a 2019, de 18/06/2020); um ZIP regerado vira versão nova ao lado.

## Conteúdo

- Uma linha por operadora, conta contábil e trimestre. Os 12 trimestres verificados têm de 141 mil (2001-T1) a 959 mil linhas (2023-T4), de 781 a 2.114 operadoras por trimestre.
- Cobertura verificada em 26/12/2026: 12 trimestres de todas as eras (2001-T1, 2007-T1, 2011-T1, 2013-T1, 2017-T3, 2019-T1, 2021-T3, 2021-T4, 2022-T1, 2022-T2, 2023-T4 e 2026-T3), 7.759.511 linhas, todas convertidas, com a soma de `saldo_final` igual à do bruto em cada arquivo e `(registro_operadora, codigo_conta_contabil)` sem repetição em cada trimestre.
- **Duas eras de esquema, duas codificações e três formatos de data:** ver o cabeçalho (`eras`) e "No lake". A fonte não traz o trimestre numa coluna: `competencia` é o primeiro dia do trimestre e o trimestre também é a partição.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `competencia` | `DATA` | data | Competência do trimestre dos dados (DIOPS) da operadora, como o primeiro dia do trimestre (1º de janeiro, abril, julho ou outubro). A fonte a escreve de três jeitos (`AAAA-MM-DD`, `DD/MM/AAAA` e `AAAA/MM/DD`, com e sem aspas); o contrato lê os três. O ZIP de `2018-T2` termina com 155.525 linhas inteiramente vazias (`;;;;`): a fonte as publica assim e o conversor as grava como linhas nulas, então só nesse trimestre a coluna tem nulos. `obrigatoria` exige a coluna no arquivo, não valor em cada linha. | — | — |
| `registro_operadora` | `REG_ANS` | texto | Registro da operadora na ANS, 6 dígitos com zeros à esquerda, como texto. A fonte o escreve sem os zeros (`27`) em alguns trimestres (2017) e com eles (`000027`) nos demais; o contrato completa os zeros. | — | — |
| `codigo_conta_contabil` | `CD_CONTA_CONTABIL` | texto | Código de até 9 dígitos da conta contábil do Plano de Contas em vigor (o plano de contas muda de composição ao longo dos anos), como texto. | — | — |
| `descricao_conta` | `DESCRICAO` | texto | Descrição da conta contábil. O texto de uma mesma conta varia de trimestre em trimestre (maiúsculas, espaços no fim, grafia). | — | — |
| `saldo_inicial` | `VL_SALDO_INICIAL` | decimal | Saldo inicial da conta no trimestre, em reais. Só existe a partir de `2021-T4`; antes, a coluna não está no arquivo e fica fora do Parquet (listada em `quantilica.missing_columns`). | R$ | — |
| `saldo_final` | `VL_SALDO_FINAL` | decimal | Saldo final da conta no trimestre, em reais (negativo para saldo credor ou dedutivo, com vírgula decimal). | R$ | — |
| `data_hora_carga` | `DT_CARGA` | data e hora | Instante em que a ANS carregou o arquivo (`DD/MM/AAAA HH:MM:SS`). Só o ZIP de `2017-T3` traz esta coluna; nos demais, ela não existe. | — | — |

## No lake

- Dataset `demonstracoes-contabeis`, particionado por `ano=AAAA/trimestre=T1..T4` (do nome do arquivo bruto), um Parquet por ZIP.
- **Conversor para as duas eras:** o contrato declara as seis colunas; a coluna que o arquivo não traz (`saldo_inicial` antes de 2021-T4, `data_hora_carga` em todos, menos em 2017-T3) fica fora do Parquet daquele trimestre e é listada em `quantilica.missing_columns` no rodapé. O `saldo_inicial` não é preenchido com `0` nem nulo: não existe.
- **Codificação por arquivo:** o conversor detecta UTF-8 ou Latin-1 em cada ZIP e confere que não sobra caractere de substituição (`APLICAÇÕES FINANCEIRAS` sai igual nos 12 trimestres verificados).
- **Datas:** o contrato lê os três formatos (`AAAA-MM-DD`, `AAAA/MM/DD`, `DD/MM/AAAA`); `competencia` confere com o trimestre do nome do arquivo nos 12 verificados. Valores: `decimal(18,2)`, com vírgula decimal e sinal.
- **Conferência da partição:** depois da conversão, `competencia` tem de ser o 1º dia do trimestre da partição. Uma grafia de data lida com o dia e o mês trocados dá uma data válida e errada; o arquivo que viola falha e o Parquet dele é apagado.
- **Linhas vazias em 2018-T2:** o CSV do ZIP de `2018-T2` termina com 155.525 linhas inteiramente vazias (`;;;;`, de 581.942 a 737.466), ao lado das 581.940 linhas de dados. O lake espelha a fonte: elas entram como linhas com todas as colunas nulas (737.465 linhas no total), e só nesse trimestre `competencia`, `registro_operadora`, `codigo_conta_contabil`, `descricao_conta` e `saldo_final` têm nulos. `obrigatoria` no contrato exige a coluna no arquivo, não valor em cada linha, por isso a conversão não acusa. Para análise, filtre `registro_operadora IS NOT NULL`.
- **Registro:** `registro_operadora` tem sempre 6 dígitos (o contrato completa `27` para `000027`).
- Uma coluna nova na fonte derruba a conversão do arquivo até entrar no contrato.

## Cuidados de uso

- **Plano de Contas muda:** o código e o texto de uma conta mudam entre eras (o Plano de Contas da ANS foi revisto); não junte `descricao_conta` entre trimestres distantes sem conferir o código.
- **Contas sintéticas e analíticas juntas:** o mesmo arquivo traz o total (`1 ATIVO`) e os níveis abaixo; somar todas as contas conta várias vezes.
- **Saldo inicial só desde 2021-T4:** antes, a coluna não existe (não é zero).
- **Descrições instáveis:** o mesmo código aparece em maiúsculas num trimestre e com iniciais maiúsculas em outro, com espaço no fim (o contrato apara as pontas, mas não uniformiza a caixa).
- **Valores negativos:** saldos credores e contas dedutivas vêm com sinal negativo.
- **Republicações:** os ZIPs de 2011 e 2012 têm a data da republicação no nome (14/06/2012 e 16/04/2013); vale o conteúdo vigente.

## Exemplos

```python
import polars as pl

dc = pl.scan_parquet(
    "lake/ans/demonstracoes-contabeis/**/*.parquet", hive_partitioning=True
)
ativo_total = (
    dc.filter((pl.col("ano") == 2026) & (pl.col("codigo_conta_contabil") == "1"))
    .select("registro_operadora", "trimestre", "saldo_final")
    .sort("saldo_final", descending=True)
    .head(10)
    .collect()
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/demonstracoes_contabeis/
- Dicionário de dados: `dicionario_demonstracoes_contabeis.ods`, na mesma pasta.
