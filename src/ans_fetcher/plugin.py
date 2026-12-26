"""Plugin do ans-fetcher para a CLI ``quantilica`` (``sync``, ``check``, ``list``,
``discover``, ``convert`` e ``pipeline``)."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from quantilica.cli.sdk import FetcherApp, default_client, make_resolve_groups
from quantilica.core.http import HostPolicy, HttpClient
from quantilica.core.lazy_convert import lazy_lake_convert
from quantilica.core.logging import configure_cli_logging
from quantilica.core.registry import FetcherInfo
from quantilica.core.sync import FreshnessPolicy

from . import catalog, discover
from .catalog import GROUP_ALIASES, GROUPS
from .storage import DataRepository

#: O servidor é um Apache estático, sem proteção contra robôs (sondagem de 26/12/2026),
#: mas o ICB tem 1.848 ZIPs e o ``HEAD`` de frescor passa por todos: poucas conexões,
# com : espaço entre as requisições. Sem ``deadline``: o ZIP de beneficiários por região
# e o : CSV do NIP (190 MB) levam minutos numa linha lenta, e a retomada por ``Range`` é
# do : cliente do core.
ANS_HOST = "dadosabertos.ans.gov.br"
ANS_HOST_POLICY = HostPolicy(min_interval=0.25, max_concurrency=2, backoff_base=5.0)


def make_client() -> HttpClient:
    """``default_client()`` do ecossistema, com a política de cortesia do host."""
    client = default_client()
    client.host_policies[ANS_HOST] = ANS_HOST_POLICY
    return client


resolve_groups = make_resolve_groups(GROUPS, GROUP_ALIASES)


def path_builder(
    output_dir: Path, entry: dict[str, Any], last_modified: dt.date | None
) -> Path:
    """Build local storage path for a dataset entry."""
    return DataRepository(output_dir).path_for_entry(entry, last_modified=last_modified)


def list_datasets(group: str | None = None) -> list[dict[str, Any]]:
    """Entradas do catálogo, lidas da listagem do servidor pelo cliente do ``fetcher``.

    O catálogo não fixa ano nem mês final: cada chamada lê a listagem (uma requisição
    por pasta, com a política de taxa do cliente), e uma listagem que não pode ser lida
    é erro, não catálogo vazio.
    """
    client = fetcher.client
    if not isinstance(client, HttpClient):
        raise TypeError("o catálogo da ANS lê a listagem por HTTP")
    return catalog.list_datasets(group, client=client)


fetcher = FetcherApp(
    name="ans",
    help="Coletor e conversor Lake Hive dos dados abertos da ANS (saúde suplementar)",
    info=FetcherInfo(
        id="ans",
        nome="Agência Nacional de Saúde Suplementar",
        orgao="Agência Nacional de Saúde Suplementar (ANS)",
        licenca=(
            "Sem licença declarada; dados públicos pela Lei 12.527/2011 "
            "(LAI) e Decreto 8.777/2016"
        ),
        homepage="https://dadosabertos.ans.gov.br/FTP/PDA/",
        cadencia="monthly",
        dominio="saude",
    ),
    client=make_client(),
    groups_dict=GROUPS,
    aliases_dict=GROUP_ALIASES,
    list_datasets=list_datasets,
    path_builder=path_builder,
    # Sondagem de 26/12/2026: Apache estático, ``HEAD`` com ``ETag`` (tamanho-mtime) e
    # ``Last-Modified``, ``Accept-Ranges: bytes`` e ``Range`` com 206. Um arquivo
    # regerado (a Cadop, todo dia às 06:30) muda de ``ETag`` e de ``Last-Modified``:
    # versão nova.
    freshness_policy=FreshnessPolicy.HEAD_OR_MANIFEST,
    # Sem default_output: a saída padrão (/data/<id>) é a do SDK.
)


def _out(texto: str) -> None:
    sys.stdout.write(texto + "\n")


def _imprimir(relatorio: discover.DiscoverReport) -> None:
    _out(f"{relatorio.known} arquivo(s) na listagem dos sete conjuntos.")
    for pasta in relatorio.pastas_novas:
        _out(f"PASTA NOVA       {pasta}")
    for pasta in relatorio.pastas_ausentes:
        _out(f"PASTA AUSENTE    {pasta}")
    for caminho in relatorio.nao_reconhecidos:
        _out(f"NOME DIFERENTE   {caminho}")
    for texto in relatorio.repetidos:
        _out(f"REPETIDO         {texto}")
    for item in relatorio.incompletas:
        _out(
            f"INCOMPLETA       icb-beneficiarios {item['competencia']}: "
            f"faltam {item['faltam'] or '-'}, a mais {item['a_mais'] or '-'}"
        )
    for item in relatorio.atrasos:
        _out(
            f"ATRASO           {item['group']}: esperado {item['esperado']}, "
            f"último na listagem {item['ultimo'] or 'nenhum'}"
        )
    for item in relatorio.novas:
        _out(f"NOVO             {item['group']} {item['id']}")
    for grupo in relatorio.sem_bruto:
        _out(f"(sem bruto local de {grupo}: nada a comparar)")
    if not relatorio.has_changes:
        _out("Sem novidades em relação ao que o código conhece.")


def discover_cmd(
    output: Annotated[
        Path | None,
        typer.Option(
            "-o",
            "--output",
            help="Bruto local; com ele, o que ainda não foi coletado aparece como NOVO",
        ),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Saída em JSON")] = False,
    fail_on_change: Annotated[
        bool,
        typer.Option(
            "--fail-on-change", help="Sai com código 1 se houver novidade ou alarme"
        ),
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", help="Logs detalhados")] = False,
) -> None:
    """Período novo, pasta nova, nome diferente, mês incompleto e atraso da ANS."""
    configure_cli_logging(verbose=verbose)
    client = fetcher.client
    if not isinstance(client, HttpClient):
        raise TypeError("o catálogo da ANS lê a listagem por HTTP")
    try:
        relatorio = discover.discover(client, output=output)
    except discover.DescobertaError as exc:
        _out(f"Não consegui ler a listagem da ANS: {exc}")
        raise typer.Exit(2) from None
    if as_json:
        _out(json.dumps(relatorio.to_dict(), ensure_ascii=False, indent=2))
    else:
        _imprimir(relatorio)
    if fail_on_change and relatorio.has_changes:
        raise typer.Exit(1)


convert = lazy_lake_convert(
    "ans_fetcher",
    install_name="ans",
    doc="Converte o bruto de ans para o lake Hive (Parquet).",
)


fetcher.attach_command(discover_cmd, name="discover")
fetcher.command_convert(convert)
fetcher.command_pipeline(convert)


app = fetcher.app
