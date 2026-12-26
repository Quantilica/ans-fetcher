---
dataset:
  id: operadoras-canceladas
  fonte: "ans"
  titulo: "Operadoras de planos de saúde canceladas (Cadop)"
  resumo: "Cadastro das operadoras de planos de saúde cujo registro na ANS foi cancelado, com a data e o motivo do cancelamento, uma linha por registro."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_canceladas/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "diária: o arquivo é regerado todo dia por volta das 06:30, no mesmo nome"
  cobertura: {inicio: "1998-11", fim: em-curso}
  unidade: "um registro de operadora cancelado na ANS"
  granularidade: {espacial: "operadora (endereço da sede)", temporal: "retrato do dia da coleta (o cancelamento mais antigo é de 1999-09)"}
  formato_bruto: "um CSV (`Relatorio_cadop_canceladas.csv`); UTF-8, ponto e vírgula, textos entre aspas duplas, valores vazios sem aspas, LF"
  lake: {estado: convertido, particoes: [], chave: [registro_operadora], colunas: 22}
  unidades_de_medida: {regiao_comercializacao: "região (1 a 6)"}
  dados_pessoais:
    - {coluna: telefone, categoria: "telefone de contato da operadora (pode ser o de uma pessoa)"}
    - {coluna: fax, categoria: "fax de contato da operadora (pode ser o de uma pessoa)"}
    - {coluna: endereco_eletronico, categoria: "e-mail de contato da operadora (parte dos endereços é de uma pessoa)"}
    - {coluna: representante, categoria: "nome do representante legal (pessoa física)"}
    - {coluna: cargo_representante, categoria: "cargo do representante legal"}
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Operadoras de planos de saúde canceladas (Cadop)

## Resumo

A outra metade do Cadastro de Operadoras da ANS: os registros de operadoras de planos de saúde que foram cancelados (por pedido da própria operadora, liquidação, cisão, incorporação e outros motivos), com a data do registro, a data do cancelamento e o motivo. Tem as mesmas colunas de `operadoras-ativas` mais `data_descredenciamento` e `motivo_descredenciamento`. Serve para ligar a uma operadora que já não existe os números históricos dos demais conjuntos (`demonstracoes-contabeis`, `nip`, `hc-ressarcimento`).

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/operadoras-canceladas` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_canceladas/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | diária: o arquivo é regerado todo dia por volta das 06:30, no mesmo nome |
| Cobertura | 1998-11 a em-curso |
| Unidade (uma linha) | um registro de operadora cancelado na ANS |
| Granularidade | espacial: operadora (endereço da sede); temporal: retrato do dia da coleta (o cancelamento mais antigo é de 1999-09) |
| Formato bruto | um CSV (`Relatorio_cadop_canceladas.csv`); UTF-8, ponto e vírgula, textos entre aspas duplas, valores vazios sem aspas, LF |
| Estado no lake | convertido |
| Partições | — |
| Chave | `registro_operadora` |
| Colunas | 22 |
| Unidades de medida | `regiao_comercializacao`: região (1 a 6) |
| Dados pessoais | `telefone` (telefone de contato da operadora (pode ser o de uma pessoa)); `fax` (fax de contato da operadora (pode ser o de uma pessoa)); `endereco_eletronico` (e-mail de contato da operadora (parte dos endereços é de uma pessoa)); `representante` (nome do representante legal (pessoa física)); `cargo_representante` (cargo do representante legal) |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_canceladas/Relatorio_cadop_canceladas.csv` (1.041.291 bytes em 26/12/2026; `Last-Modified` 25/12/2026 09:30 UTC). O nome é fixo e a ANS regera o arquivo no lugar, todo dia. A pasta traz também o dicionário (`.ods` e `.pdf`), que o fetcher não baixa.
- **No bruto:** `operadoras-canceladas/operadoras-canceladas@<AAAAMMDD>.csv`, com uma versão nova ao lado a cada regeração; o lake lê só a mais recente.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`; ~1 MB por dia no `sync` diário, e o `LakeWriter` só reconverte se os bytes mudaram.

## Conteúdo

- Uma linha por registro cancelado: 3.090 linhas em 26/12/2026, todas convertidas. O `registro_operadora` não repete; o CNPJ repete (3.049 CNPJs distintos), porque uma pessoa jurídica pode ter tido mais de um registro.
- Os campos de contato e de representante são os do último cadastro da operadora e vêm bem menos preenchidos que no cadastro ativo (`representante` nulo em 191 registros, `regiao_comercializacao` em 1.614, `endereco_eletronico` em 533).
- Há lixo de digitação nos registros antigos: `ddd` com `.`, `numero` com espaços, `cargo_representante` com caracteres de substituição (`¿TITULAR`) que a própria fonte grava assim.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `registro_operadora` | `REGISTRO_OPERADORA` | texto | Registro da operadora na ANS, 6 dígitos com zeros à esquerda, como texto. É a chave do dataset. | — | — |
| `cnpj` | `CNPJ` | texto | CNPJ da operadora, 14 dígitos sem máscara, como texto. Pode repetir: uma pessoa jurídica pode ter tido mais de um registro. | — | — |
| `razao_social` | `RAZAO_SOCIAL` | texto | Razão social da operadora. | — | — |
| `nome_fantasia` | `NOME_FANTASIA` | texto | Nome fantasia da operadora; nulo quando a fonte não informa. | — | — |
| `modalidade` | `MODALIDADE` | texto | Modalidade da operadora, pelo estatuto jurídico (por exemplo `Medicina de Grupo`, `Cooperativa Médica`, `Administradora de Benefícios`). | — | — |
| `logradouro` | `LOGRADOURO` | texto | Logradouro do endereço da sede. | — | — |
| `numero` | `NUMERO` | texto | Número do endereço da sede (texto: `s/n`, `0000` e complementos aparecem aqui). | — | — |
| `complemento` | `COMPLEMENTO` | texto | Complemento do endereço da sede. | — | — |
| `bairro` | `BAIRRO` | texto | Bairro do endereço da sede. | — | — |
| `cidade` | `CIDADE` | texto | Cidade do endereço da sede. | — | — |
| `sigla_uf` | `UF` | texto | Sigla da UF do endereço da sede. | — | — |
| `cep` | `CEP` | texto | CEP do endereço da sede, 8 dígitos sem máscara, como texto, com os zeros à esquerda (a fonte perde o zero inicial em alguns registros: `9318000` vira `09318000`). Um valor com menos de 7 dígitos (`4735`, `42600`) é um CEP truncado pela fonte: vira nulo, não é completado com zeros, e a contagem fica em `quantilica.cast_nulls` do rodapé. | — | — |
| `ddd` | `DDD` | texto | DDD do telefone da operadora, como texto. A fonte traz valores sem dígitos (`.`) em registros antigos. | — | — |
| `telefone` | `TELEFONE` | texto | Dado pessoal possível: telefone de contato da operadora, informado ao cadastro; pode ser o de uma pessoa (o representante). Como a fonte publica, em texto livre. | — | — |
| `fax` | `FAX` | texto | Dado pessoal possível: fax de contato da operadora (texto livre, em geral o mesmo do telefone). | — | — |
| `endereco_eletronico` | `ENDERECO_ELETRONICO` | texto | Dado pessoal possível: e-mail de contato da operadora; parte dos endereços é de uma pessoa (o nome do representante ou de um contador, ou um provedor gratuito). | — | — |
| `representante` | `REPRESENTANTE` | texto | Dado pessoal: nome do representante legal da operadora (pessoa física), como a fonte publica. | — | — |
| `cargo_representante` | `CARGO_REPRESENTANTE` | texto | Dado pessoal possível: cargo do representante legal da operadora (`SÓCIO ADMINISTRADOR`, `DIRETOR`...). Em um registro de dezembro/2026 a fonte preencheu o campo com um CPF formatado em vez do cargo; o lake o espelha como veio. | — | — |
| `regiao_comercializacao` | `REGIAO_DE_COMERCIALIZACAO` | inteiro | Região de comercialização da operadora, de 1 a 6 (Anexo I da RN 209/2009 da ANS); nulo quando a fonte não informa. | região | — |
| `data_registro_ans` | `DATA_REGISTRO_ANS` | data | Data do registro da operadora na ANS (`AAAA-MM-DD`). | — | — |
| `data_descredenciamento` | `DATA_DESCREDENCIAMENTO` | data | Data do cancelamento do registro da operadora (`AAAA-MM-DD`). | — | — |
| `motivo_descredenciamento` | `MOTIVO_DO_DESCREDENCIAMENTO` | texto | Motivo do cancelamento do registro (21 valores em dezembro/2026, como `Pedido de cancelamento`). | — | — |

## No lake

- Dataset `operadoras-canceladas`, **sem partição**: um Parquet com o retrato mais recente.
- Tipos pelo contrato (`contratos/operadoras-canceladas.columns.toml`): como em `operadoras-ativas`, mais `data_descredenciamento` (data) e `motivo_descredenciamento` (texto).
- **CEP:** 8 dígitos como texto, com os zeros à esquerda. A fonte perde o zero inicial em alguns registros (`9318000`, 7 dígitos: vira `09318000`) e trunca outros (`4735`, `42600`): menos de 7 dígitos vira nulo, não é completado com zeros, e a contagem fica em `quantilica.cast_nulls` do rodapé. Em 26/12/2026, nos cancelados, 3.085 dos 3.090 CEPs tinham 8 dígitos depois da limpeza, dois foram repostos e cinco ficaram nulos (quatro truncados e um vazio na fonte); nos ativos, todos já tinham 8 dígitos.
- **Dado pessoal:** os mesmos campos de `operadoras-ativas`, espelhados como a fonte publica e marcados no contrato.

## Cuidados de uso

- **Registro, não operadora:** o mesmo CNPJ pode ter mais de uma linha (registros sucessivos); a chave é `registro_operadora`.
- **Sem histórico de mudanças:** é o estado atual de cada registro cancelado; o bruto guarda uma versão por dia coletada.
- **Ativas × canceladas:** os dois conjuntos não se sobrepõem em um mesmo dia; ao juntar, use `registro_operadora` (texto de 6 dígitos).
- **Contatos de pessoa:** mesma observação de `operadoras-ativas`: o lake guarda tudo, e quem exibir decide à parte.

## Exemplos

```python
import polars as pl

canceladas = pl.read_parquet(
    "lake/ans/operadoras-canceladas/operadoras-canceladas.parquet"
)
por_ano = (
    canceladas.group_by(pl.col("data_descredenciamento").dt.year().alias("ano"))
    .agg(pl.len().alias("cancelamentos"))
    .sort("ano")
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_canceladas/
- Dicionário de dados: `Dicionario_de_dados_das_operadoras_canceladas.ods`, na mesma pasta.
