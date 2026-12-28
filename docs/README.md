# Agência Nacional de Saúde Suplementar (`ans`)

O `ans-fetcher` coleta os **dados abertos da ANS** (saúde suplementar: operadoras, beneficiários, demonstrações contábeis, ressarcimento ao SUS e demandas dos consumidores) e os converte para o lake em Parquet. A fonte é um índice de arquivos (Apache) em `https://dadosabertos.ans.gov.br/FTP/PDA/`, sem catálogo à parte nem API: cada conjunto é uma pasta, e a listagem da pasta é o catálogo.

## Datasets

| Dataset | O que é | Origem (pasta do PDA) | Cobertura (26/12/2026) | Partição no lake | Página |
|---|---|---|---|---|---|
| `icb-beneficiarios` | Beneficiários por operadora, município, sexo, faixa etária e plano | `informacoes_consolidadas_de_beneficiarios-024/AAAAMM/pda-024-icb-<UF>-AAAA_MM.zip` | 2021-05 a 2026-10 (66 competências, 1.848 ZIPs) | `ano=/mes=` (um Parquet por mês, 28 UFs) | [icb-beneficiarios](datasets/icb-beneficiarios.md) |
| `operadoras-ativas` | Cadastro das operadoras com registro ativo (Cadop) | `operadoras_de_plano_de_saude_ativas/Relatorio_cadop.csv` | retrato diário (1.098 operadoras) | nenhuma | [operadoras-ativas](datasets/operadoras-ativas.md) |
| `operadoras-canceladas` | Cadastro das operadoras com registro cancelado (Cadop) | `operadoras_de_plano_de_saude_canceladas/Relatorio_cadop_canceladas.csv` | retrato diário (3.090 registros) | nenhuma | [operadoras-canceladas](datasets/operadoras-canceladas.md) |
| `demonstracoes-contabeis` | Saldo de cada conta do Plano de Contas por operadora e trimestre | `demonstracoes_contabeis/AAAA/<ZIP do trimestre>` | 2001-T1 a 2026-T3 (103 ZIPs) | `ano=/trimestre=` | [demonstracoes-contabeis](datasets/demonstracoes-contabeis.md) |
| `hc-ressarcimento` | Percentual histórico de cobrança do ressarcimento ao SUS | `hc_ressarcimento_sus/HC_AAAA.csv` | 2018-01 a 2026-11 (9 arquivos) | `ano=` | [hc-ressarcimento](datasets/hc-ressarcimento.md) |
| `nip` | Demandas dos consumidores (NIP) | `demandas_dos_consumidores_nip/pda-013-demandas_dos_consumidores_nip-AAAA.csv` | 2011 a 2026 (16 arquivos) | `ano=` | [nip](datasets/nip.md) |
| `benef-regiao` | Beneficiários por região geográfica | `dados_de_beneficiarios_por_regiao_geografica/benef_regiao_geog.zip` (guardado como `benef-regiao_<dia>_<hora da listagem>@<carimbo>.zip`) | 2025-12 a 2026-09 (4 trimestres no ZIP) | `ano=/mes=` | [benef-regiao](datasets/benef-regiao.md) |

**Fica de fora desta versão** (existe na fonte e não é coletado):

- O **TISS** (`TISS/`): 16.203 arquivos e ~201 GB em 2026, em ZIPs por modalidade, ano e UF; pede particionamento próprio e leitura em fluxo.
- O **SIB** individual (`sib_ativo_<UF>.zip` e `sib_inativo_<UF>.zip`, até 3 GB por UF, retrato completo) e a RPC/NTRP.
- Os demais conjuntos do PDA (cerca de 45 pastas de indicadores, painéis, glossários e cadastros). O `quantilica ans discover` avisa quando a ANS cria uma pasta nova.
- O ZIP `ressarc_SUS_operadora_plano.zip` (419 MB) de `dados_ressarcimento_SUS_operadora_planos_saude/`, que é outro conjunto do ressarcimento ao SUS, e o das reclamações (`demandas_dos_consumidores_reclamacao_beneficiarios/`).
- Os dicionários de dados (`.ods`, `.pdf`) de cada pasta: servem de referência para estas páginas e não são baixados.

## Como a fonte publica

- **Endereços:** índice Apache estático (`Apache/2.4`), sem proteção contra robôs nem limite de taxa observado. O `sync` mantém poucas conexões e espaço entre as requisições, porque o ICB tem 1.848 ZIPs e o `HEAD` de frescor passa por todos.
- **HTTP (sondagem de 26/12/2026):** `HEAD` responde 200 com `ETag` (tamanho e data de modificação em hexadecimal), `Last-Modified` e `Content-Length`; `Accept-Ranges: bytes`, e o download interrompido é retomado por `Range`. A listagem arredonda o tamanho (`21M`): o tamanho exato vem do `HEAD`.
- **Catálogo = listagem:** o fetcher lê as pastas (o ICB e as demonstrações têm subpastas por período) e **não** fixa ano nem mês final; o período novo aparece quando a ANS o publica. Um nome de arquivo que nenhum padrão reconhece nunca vira entrada com período chutado: vai para o log e para o `discover`.
- **Regravação em massa:** a ANS regrava arquivos antigos sem aviso. Em 07/12/2026, 60 das 66 competências do ICB (as de 2021-11 a 2026-10, cerca de 24 GB) e os 16 CSV do NIP (cerca de 1,4 GB) ganharam a mesma data de modificação; as seis competências mais antigas do ICB foram regravadas uma por mês, de junho a novembro de 2026. Cada regravação é uma versão nova no bruto (o `ETag` muda); o lake lê só a vigente. A medida está no README do pacote.
- **Cadência:** o ICB sai com defasagem de cerca de dois meses (a competência M por volta do dia 7 de M+2); as demonstrações, de 70 a 80 dias depois do fim do trimestre; o NIP e o ressarcimento têm um arquivo por ano, regerado ao longo do ano; a Cadop é regerada todo dia por volta das 06:30; o ZIP regional, a cada trimestre.
- **Formato:** tudo em UTF-8, ponto e vírgula, na maior parte com aspas duplas nos textos. Exceções: as demonstrações contábeis (Latin-1 de 2007 a 2021-T3 e em um arquivo de 2022) e o ZIP regional (ASCII, sem aspas).
- **Dados pessoais:** nenhum conjunto traz registro individual identificado. A Cadop traz nome, telefone, fax e e-mail do representante legal da operadora (e um CPF em um campo de cargo, em um registro); o NIP traz idade, sexo, UF e município de domicílio do beneficiário (a data de nascimento não é publicada). O lake os espelha como a fonte publica, com as colunas marcadas no contrato (`Dado pessoal`) e listadas em `dados_pessoais` de cada página.
- **Licença:** a ANS não declara uma licença no servidor; vale a LAI e o Decreto 8.777/2016.

## Quebras que valem para mais de um conjunto

- **Código da operadora:** o registro na ANS tem 6 dígitos (`000027`), mas a fonte o escreve sem os zeros à esquerda em alguns arquivos (`27`, `05193`). O contrato de cada dataset completa os zeros, e `registro_operadora` (ou `codigo_operadora`) liga todos os conjuntos. O CNPJ tem sempre 14 dígitos como texto.
- **Município:** o ICB e o NIP trazem o código do IBGE de **6 dígitos** (sem o dígito verificador). A junção é com `ibge-referencia/municipios.codigo_municipio_ibge_6_digitos`.
- **Nomes de modalidade:** a grafia muda entre conjuntos (`MEDICINA DE GRUPO` no ICB, `Medicina de Grupo` na Cadop e no NIP).
- **Particionamento:** o `LakeWriter` só particiona pelo nome do arquivo bruto (ou do membro do ZIP), não pelas linhas; as partições de cada dataset vêm do nome (`ano`, `mes`, `trimestre`). Pela regra de agrupamento, o que não é tempo (a UF) não vira partição: as 28 UFs do mês do ICB vão num só Parquet, com a UF na coluna `sigla_uf_arquivo`, o ZIP de origem de cada linha em `_origem` e a proveniência por ZIP no rodapé.
- **Eras:** só as demonstrações contábeis têm quebra de esquema (5 colunas até 2021-T3 e 6 desde 2021-T4, mais duas codificações (UTF-8 e Latin-1) e três formatos de data); ver a página do dataset.
