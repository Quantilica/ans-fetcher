# ans-fetcher

[![CI](https://github.com/Quantilica/ans-fetcher/actions/workflows/test.yml/badge.svg)](https://github.com/Quantilica/ans-fetcher/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

Coletor e conversor Lake Hive para dados abertos de **Agência Nacional de Saúde Suplementar** (`ans`), parte do ecossistema [Quantilica](https://quantilica.com).

## Instalação

### Via CLI Quantilica (recomendado)

```bash
quantilica install ans
```

Para instalar com suporte à conversão Parquet Lake:

```bash
quantilica install ans --extra analysis
```

### Como biblioteca Python

```bash
uv add ans-fetcher --index https://index.quantilica.com/simple/
```

Com o extra de análise analítica:

```bash
uv add 'ans-fetcher[analysis]' --index https://index.quantilica.com/simple/
```

### Verificar a procedência

Os wheels e sdists das releases têm atestação de build (SLSA, assinada pelo workflow de release deste repositório). Para conferir um arquivo baixado:

```bash
gh attestation verify <arquivo>.whl --repo Quantilica/ans-fetcher
```

## Uso via CLI

```bash
# Listar o catálogo (lido da listagem do servidor da ANS)
quantilica ans list

# Verificar o que mudou na fonte (HEAD com ETag; nada é baixado)
quantilica ans check operadoras-ativas hc-ressarcimento -o /data/ans

# Sincronizar para o diretório bruto: tudo, ou só um grupo/dataset (ou apelido)
quantilica ans sync -o /data/ans
quantilica ans sync nip operadoras-ativas -o /data/ans
quantilica ans sync cadop -o /data/ans

# Alarme de mudança: período novo, pasta nova, nome diferente, mês incompleto, atraso
quantilica ans discover -o /data/ans
quantilica ans discover --json --fail-on-change

# Converter o bruto para o Universal Hive Parquet Lake
quantilica ans convert -i /data/ans -o /data/lake
quantilica ans convert -i /data/ans -o /data/lake --dataset nip
```

## O que coleta

Os [dados abertos da ANS](https://dadosabertos.ans.gov.br/FTP/PDA/) são um índice de pastas (Apache), sem API. Esta versão cobre sete conjuntos:

| Dataset (`sync` e `--dataset`) | O que é | Partição no lake |
|---|---|---|
| `icb-beneficiarios` | Informações consolidadas de beneficiários: um ZIP por competência mensal e UF (28 por mês, 1.848 em dezembro/2026) | `competencia=`/`uf=` |
| `operadoras-ativas`, `operadoras-canceladas` | Cadop: cadastro das operadoras com registro ativo e cancelado (arquivos regerados todo dia) | nenhuma (retrato) |
| `demonstracoes-contabeis` | Saldo de cada conta do Plano de Contas por operadora e trimestre, de 2001 em diante (duas eras de esquema) | `ano=`/`trimestre=` |
| `hc-ressarcimento` | Percentual histórico de cobrança do ressarcimento ao SUS, um CSV por ano | `ano=` |
| `nip` | Demandas dos consumidores (NIP), um CSV por ano desde 2011 | `ano=` |
| `benef-regiao` | Beneficiários por região geográfica, um CSV por trimestre dentro de um ZIP | `competencia=` |

Apelidos de grupo: `icb`, `cadop`, `operadoras`, `contabeis`, `ressarcimento`, `beneficiarios` e `regiao`.

O catálogo **não fixa ano nem mês final**: lê a listagem do servidor, então o arquivo de 2027 aparece no dia em que a ANS o publicar. Um nome de arquivo que nenhum padrão reconhece nunca vira entrada com período chutado: vai para o log e para o `discover`. Ficam de fora desta versão o TISS (~200 GB), o SIB individual e a RPC/NTRP. Detalhes de cada conjunto, com o dicionário das variáveis e os cuidados de uso, em [`docs/`](docs/README.md).

### Dados pessoais

A Cadop traz o nome, o telefone, o fax e o e-mail do representante legal das operadoras, e o NIP traz idade, sexo, UF e município de domicílio do beneficiário. O fetcher e o lake os espelham como a fonte publica, com as colunas marcadas como `Dado pessoal` no contrato de colunas e na página do dataset; quem exibir esses dados decide à parte o que mostrar.

## Estrutura do pacote

O pacote nasce com o kit do fetcher: a casca da CLI (`cli.py`), o `convert` do plugin e os testes de molde (`tests/test_kit.py`) vêm de `quantilica-core` (`quantilica.core.standalone`, `quantilica.core.lazy_convert` e `quantilica.core.testing`) e não são copiados para o repositório. O que é da fonte fica aqui: `fontes.py` (endereços, padrões de nome e as pastas conhecidas do servidor), `listagem.py` (a leitura do índice Apache), `discover.py` (o catálogo lido da listagem, o relógio de atraso e o relatório do `discover`), `catalog.py` (os grupos), `plugin.py` (`FetcherInfo`, política de frescor, cortesia com o host e o comando `discover`), `storage.py` (nome dos arquivos brutos), `lake.py` (os sete datasets, o conversor e o inventário do bruto) e `contratos/<dataset_id>.columns.toml` (o contrato de colunas tipado de cada dataset, que dá o nome, o tipo e a descrição de cada coluna do Parquet).

## Dados e documentação

A pasta [`docs/`](docs/README.md) documenta a fonte e cada dataset (`docs/datasets/<dataset_id>.md`, com o esquema de referência do lake). O `<dataset_id>` é o mesmo nome do grupo do catálogo, da pasta dos arquivos baixados e da pasta no lake. O teste de documentação do kit (`tests/test_kit.py`, via `assert_fetcher_docs`) verifica as páginas e os identificadores.

Os arquivos baixados ficam em `<saida>/<dataset_id>/<dataset_id>_<token>[_<slug>]@<carimbo>.<ext>` (por exemplo, `icb-beneficiarios/icb-beneficiarios_2026-10-sp@20261207.zip` ou `demonstracoes-contabeis/demonstracoes-contabeis_2026-T3@20261208.zip`). O `DataRepository` de `storage.py` herda essa convenção de `quantilica.core.storage.ConventionalDataRepository`: o prefixo do arquivo é sempre a pasta, o trimestre é `T3` (sem zero), a UF vem em minúsculas ao final e o id da entrada é o nome sem o carimbo e sem a extensão. O teste `tests/test_catalog.py` confere isso para cada entrada do catálogo.

## Licença

Distribuído sob licença MIT. Consulte [LICENSE](LICENSE) para mais detalhes.
