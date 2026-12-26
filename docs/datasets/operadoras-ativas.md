---
dataset:
  id: operadoras-ativas
  fonte: "ans"
  titulo: "Operadoras de planos de saúde ativas (Cadop)"
  resumo: "Cadastro das operadoras de planos de saúde com registro ativo na ANS: razão social, modalidade, endereço da sede e contato, uma linha por operadora."
  orgao: "Agência Nacional de Saúde Suplementar (ANS)"
  pagina_oficial: "https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_ativas/"
  licenca: "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016"
  periodicidade: "diária: o arquivo é regerado todo dia por volta das 06:30, no mesmo nome"
  cobertura: {inicio: "1998-12", fim: em-curso}
  unidade: "uma operadora com registro ativo na ANS"
  granularidade: {espacial: "operadora (endereço da sede)", temporal: "retrato do dia da coleta (a data de registro mais antiga é de 1998-12)"}
  formato_bruto: "um CSV (`Relatorio_cadop.csv`); UTF-8, ponto e vírgula, textos entre aspas duplas, valores vazios sem aspas, LF"
  lake: {estado: convertido, particoes: [], chave: [registro_operadora], colunas: 20}
  unidades_de_medida: {regiao_comercializacao: "região (1 a 6)"}
  dados_pessoais:
    - {coluna: telefone, categoria: "telefone de contato da operadora (pode ser o de uma pessoa)"}
    - {coluna: fax, categoria: "fax de contato da operadora (pode ser o de uma pessoa)"}
    - {coluna: endereco_eletronico, categoria: "e-mail de contato da operadora (parte dos endereços é de uma pessoa)"}
    - {coluna: representante, categoria: "nome do representante legal (pessoa física)"}
    - {coluna: cargo_representante, categoria: "cargo do representante; em um registro de 26/12/2026 a fonte pôs um CPF no lugar do cargo"}
  eras:
    []
  revisado_em: 2026-12-26
  versao_fetcher: 0.1.0
---

# Operadoras de planos de saúde ativas (Cadop)

## Resumo

O Cadastro de Operadoras (Cadop) da ANS lista as operadoras de planos privados de assistência à saúde com registro ativo: o número do registro, o CNPJ, a razão social, a modalidade (cooperativa médica, medicina de grupo, autogestão, administradora de benefícios...), o endereço da sede, os contatos e o representante legal. O `registro_operadora` é a chave que liga a operadora a todos os demais conjuntos da ANS (`icb-beneficiarios`, `demonstracoes-contabeis`, `hc-ressarcimento`, `nip`).

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `ans/operadoras-ativas` |
| Órgão | Agência Nacional de Saúde Suplementar (ANS) |
| Página oficial | https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_ativas/ |
| Licença | Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016 |
| Periodicidade | diária: o arquivo é regerado todo dia por volta das 06:30, no mesmo nome |
| Cobertura | 1998-12 a em-curso |
| Unidade (uma linha) | uma operadora com registro ativo na ANS |
| Granularidade | espacial: operadora (endereço da sede); temporal: retrato do dia da coleta (a data de registro mais antiga é de 1998-12) |
| Formato bruto | um CSV (`Relatorio_cadop.csv`); UTF-8, ponto e vírgula, textos entre aspas duplas, valores vazios sem aspas, LF |
| Estado no lake | convertido |
| Partições | — |
| Chave | `registro_operadora` |
| Colunas | 20 |
| Unidades de medida | `regiao_comercializacao`: região (1 a 6) |
| Dados pessoais | `telefone` (telefone de contato da operadora (pode ser o de uma pessoa)); `fax` (fax de contato da operadora (pode ser o de uma pessoa)); `endereco_eletronico` (e-mail de contato da operadora (parte dos endereços é de uma pessoa)); `representante` (nome do representante legal (pessoa física)); `cargo_representante` (cargo do representante; em um registro de 26/12/2026 a fonte pôs um CPF no lugar do cargo) |
| Eras | nenhuma |
| Revisado em | 2026-12-26 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_ativas/Relatorio_cadop.csv` (344.378 bytes em 26/12/2026; `Last-Modified` 25/12/2026 09:30 UTC). O nome é fixo: a ANS regera o arquivo no lugar, todo dia. A pasta traz também o dicionário (`dicionario_de_dados_das_operadoras_ativas.ods`), que o fetcher não baixa.
- **No bruto:** `operadoras-ativas/operadoras-ativas@<AAAAMMDD>.csv`; o carimbo é o `Last-Modified`. Cada regeração com `ETag` novo vira um arquivo novo ao lado (nada se apaga); o lake lê só o mais recente.
- **Frescor:** `HEAD` com `ETag` e `Last-Modified`. Como a fonte regera todo dia, o `sync` diário baixa um arquivo de ~340 KB por dia; o `LakeWriter` compara o `sha256` e só reconverte se os bytes mudaram.

## Conteúdo

- Uma linha por operadora ativa: 1.098 linhas em 26/12/2026, todas convertidas (o `registro_operadora` e o CNPJ não repetem).
- Os contatos (`telefone`, `fax`, `endereco_eletronico`) são os da operadora, mas parte dos registros traz o nome do representante legal ou de um contador no e-mail, e `cargo_representante` pode trazer um documento de pessoa física em vez do cargo (um registro em 26/12/2026).
- Os valores vazios da fonte (`;;`) viram nulo no lake; `regiao_comercializacao` fica nulo em 35 operadoras.

## Variáveis

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `registro_operadora` | `REGISTRO_OPERADORA` | texto | Registro da operadora na ANS, 6 dígitos com zeros à esquerda, como texto. É a chave do dataset. | — | — |
| `cnpj` | `CNPJ` | texto | CNPJ da operadora, 14 dígitos sem máscara, como texto. | — | — |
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
| `ddd` | `DDD` | texto | DDD do telefone da operadora, como texto. | — | — |
| `telefone` | `TELEFONE` | texto | Dado pessoal possível: telefone de contato da operadora, informado ao cadastro; pode ser o de uma pessoa (o representante). Como a fonte publica, em texto livre. | — | — |
| `fax` | `FAX` | texto | Dado pessoal possível: fax de contato da operadora (texto livre, em geral o mesmo do telefone). | — | — |
| `endereco_eletronico` | `ENDERECO_ELETRONICO` | texto | Dado pessoal possível: e-mail de contato da operadora; parte dos endereços é de uma pessoa (o nome do representante ou de um contador, ou um provedor gratuito). | — | — |
| `representante` | `REPRESENTANTE` | texto | Dado pessoal: nome do representante legal da operadora (pessoa física), como a fonte publica. | — | — |
| `cargo_representante` | `CARGO_REPRESENTANTE` | texto | Dado pessoal possível: cargo do representante legal da operadora (`SÓCIO ADMINISTRADOR`, `DIRETOR`...). Em um registro de dezembro/2026 a fonte preencheu o campo com um CPF formatado em vez do cargo; o lake o espelha como veio. | — | — |
| `regiao_comercializacao` | `REGIAO_DE_COMERCIALIZACAO` | inteiro | Região de comercialização da operadora, de 1 a 6 (Anexo I da RN 209/2009 da ANS); nulo quando a fonte não informa. | região | — |
| `data_registro_ans` | `DATA_REGISTRO_ANS` | data | Data do registro da operadora na ANS (`AAAA-MM-DD`). | — | — |

## No lake

- Dataset `operadoras-ativas`, **sem partição**: um Parquet (`operadoras-ativas.parquet`) com o retrato mais recente. Quem precisa do histórico lê o bruto, que guarda uma versão por dia coletada.
- Tipos pelo contrato (`contratos/operadoras-ativas.columns.toml`): `registro_operadora` (6 dígitos) e `cnpj` (14 dígitos) como texto com os zeros à esquerda; `data_registro_ans` data; `regiao_comercializacao` inteiro; o resto texto, com os espaços das pontas aparados.
- **CEP:** 8 dígitos como texto, com os zeros à esquerda. A fonte perde o zero inicial em alguns registros (`9318000`, 7 dígitos: vira `09318000`) e trunca outros (`4735`, `42600`): menos de 7 dígitos vira nulo, não é completado com zeros, e a contagem fica em `quantilica.cast_nulls` do rodapé. Em 26/12/2026, nos cancelados, 3.085 dos 3.090 CEPs tinham 8 dígitos depois da limpeza, dois foram repostos e cinco ficaram nulos (quatro truncados e um vazio na fonte); nos ativos, todos já tinham 8 dígitos.
- **Dado pessoal:** a fonte publica o nome do representante legal, o telefone, o fax e o e-mail de contato, e o lake os espelha como vieram: coleta e converte como a fonte publica, com as colunas marcadas no contrato. As fixtures dos testes são sintéticas.

## Cuidados de uso

- **Retrato do dia:** o dataset é o cadastro vigente na data do arquivo, não uma série. Uma operadora cancelada sai daqui e entra em `operadoras-canceladas`.
- **Contatos de pessoa:** quem exibir o cadastro em uma página ou API deve decidir à parte o que mostrar do representante e dos contatos; o lake guarda tudo.
- **Texto livre:** `numero` traz `s/n`, `0000` e complementos; `ddd` e `telefone` não seguem uma máscara; `bairro` e `cidade` não são normalizados (`Além Paraíba`, `ALÉM PARAÍBA`).
- **Modalidade:** o texto da `modalidade` muda de grafia entre conjuntos (aqui `Medicina de Grupo`; no `icb-beneficiarios`, `MEDICINA DE GRUPO`).

## Exemplos

```python
import polars as pl

ativas = pl.read_parquet("lake/ans/operadoras-ativas/operadoras-ativas.parquet")
por_modalidade = (
    ativas.group_by("modalidade")
    .agg(pl.len().alias("operadoras"))
    .sort("operadoras", descending=True)
)
```

## Referências

- Dados abertos da ANS: https://dadosabertos.ans.gov.br/FTP/PDA/operadoras_de_plano_de_saude_ativas/
- Dicionário de dados: `dicionario_de_dados_das_operadoras_ativas.ods`, na mesma pasta.
