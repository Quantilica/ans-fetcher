# Changelog

Todas as alterações notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [0.1.0] - 2026-12-26

### Adicionado
- Versão inicial do pacote `ans-fetcher` (`quantilica ans`): os dados abertos da ANS (saúde suplementar) em sete datasets: `icb-beneficiarios`, `operadoras-ativas`, `operadoras-canceladas`, `demonstracoes-contabeis`, `hc-ressarcimento`, `nip` e `benef-regiao`. TISS, SIB individual e RPC/NTRP ficam para uma versão futura.
- Catálogo lido da listagem do servidor (índice Apache), sem ano nem mês final no código: o ICB (uma pasta por competência, um ZIP por UF), as demonstrações contábeis (uma pasta por ano, seis grafias de nome de ZIP entre 2001 e 2026), o NIP e o ressarcimento (um CSV por ano) aparecem no dia em que a ANS os publica. Nome de arquivo que nenhum padrão reconhece nunca vira entrada com período chutado. `list`, `check` e `sync` pelo SDK `FetcherApp`, com frescor por `HEAD` (`ETag`/`Last-Modified`), retomada por `Range` e poucas conexões no host da ANS.
- Comando `quantilica ans discover`: compara a listagem com o que o código conhece e acusa pasta nova na raiz do servidor, nome de arquivo fora do padrão, mês do ICB com UFs a menos, período que a ANS já devia ter publicado (pelo relógio) e, com `-o`, o que ainda não foi coletado. `--json` e `--fail-on-change`.
- Conversor do lake (`AnsLakeConverter`, sobre o `SpecLakeConverter`, com `inventory()`) com os sete datasets tipados por contrato de colunas (`contratos/*.columns.toml`): `icb-beneficiarios` por `competencia=`/`uf=`, `demonstracoes-contabeis` por `ano=`/`trimestre=` (duas eras de esquema, UTF-8 e Latin-1 detectados por arquivo, três formatos de data, registro da operadora completado a 6 dígitos), `hc-ressarcimento` e `nip` por `ano=`, `benef-regiao` por `competencia=` (um membro do ZIP por trimestre) e a Cadop como retrato, sem partição.
- Dado pessoal: a Cadop (representante, telefone, fax e e-mail) e o NIP (idade, sexo e domicílio do beneficiário) são espelhados como a fonte publica, com as colunas marcadas como `Dado pessoal` no contrato e na página do dataset; um teste confere as duas marcações e varre as fixtures.
- Documentação por dataset (`docs/`) com o esquema de referência do lake e a tabela de variáveis, e testes (catálogo, `discover` com o relógio na virada de 2026 para 2027, sync com servidor falso incluindo 304 e retomada por `Range`, lake tipado com fixtures sintéticas por era, inventário e o kit do fetcher).
- **Limites conhecidos:** a Cadop é regerada todo dia e cada regeração com `ETag` novo vira um arquivo bruto novo; o `sync` completo faz um `HEAD` por ZIP do ICB (1.848 em dezembro/2026); o `sync` não filtra por período dentro de um grupo; o ZIP regional traz só os trimestres recentes e o lake mantém os já convertidos; os dicionários de dados da ANS não são baixados.
