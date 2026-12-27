"""Plugin do ans-fetcher para a CLI ``quantilica`` (``sync``, ``check``, ``list``,
``discover``, ``convert`` e ``pipeline``)."""

from __future__ import annotations

import datetime as dt
import json
import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any

import typer
from quantilica.cli.sdk import (
    CheckPlan,
    CheckPlanItem,
    FetcherApp,
    default_client,
    make_resolve_groups,
)
from quantilica.core.exceptions import FetchError
from quantilica.core.http import HostPolicy, HttpClient
from quantilica.core.lazy_convert import lazy_lake_convert
from quantilica.core.logging import configure_cli_logging
from quantilica.core.manifests import manifest_sidecar_path
from quantilica.core.registry import FetcherInfo
from quantilica.core.sync import FreshnessPolicy

from . import catalog, discover, regiao
from .catalog import GROUP_ALIASES, GROUPS
from .fontes import BASE_PDA, PASTAS
from .storage import DataRepository

try:
    from quantilica.cli.sdk import EXIT_SYNC_PARTIAL, LISTING_ERROR_REASON
except ImportError:  # quantilica-cli anterior à 0.30.1: o plugin ainda carrega
    EXIT_SYNC_PARTIAL = 3
    LISTING_ERROR_REASON = "listing-error"

logger = logging.getLogger(__name__)

#: Raiz do PDA que o ``list``, o ``sync`` e o ``check`` leem (os testes a trocam).
PDA_BASE = BASE_PDA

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


class AnsApp(FetcherApp):
    """``FetcherApp`` da ANS, com a falha de listagem de um grupo (ou de um período)
    isolada.

    O catálogo é a listagem do servidor, então uma pasta que responde 404, manutenção ou
    um formato novo derrubaria o ``sync`` inteiro, inclusive a Cadop e os grupos que
    estão bem. Aqui a falha fica anotada e os demais seguem:

    - erro no log, com a causa, na hora da listagem;
    - ``sync``: um erro ``descoberta:<grupo>`` (ou ``descoberta:<pasta>/<período>``,
    para
      um mês do ICB ou um ano das demonstrações) soma-se aos do ``download_datasets``, e
      o comando sai 3 (coleta parcial: algum outro arquivo foi baixado ou verificado em
      dia) ou 1 (nada foi verificado: o grupo pedido sozinho falhou);
    - ``check``: um item ``skip-unavailable`` com motivo ``listing-error`` no plano, que
      o ``sync --from-plan`` conta como erro.

    No ICB, um mês ilegível não derruba os outros 65: o ``sync`` baixa o que listou (em
    especial a competência mais nova) e sai 3, e o mês que falhou volta na rodada
    seguinte. O catálogo com um buraco assim nunca é silencioso: a falha sai no log, no
    código de saída e no ``--summary-json``.

    A listagem custa cerca de 96 requisições (as 66 competências do ICB e os 26 anos das
    demonstrações), e o ``list`` a pede duas vezes por grupo: o resultado de um grupo
    sem falha fica em memória até o fim do processo.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        #: chave (grupo, ou ``<pasta>/<período>``) -> causa da falha de listagem.
        self._falhas_descoberta: dict[str, str] = {}
        #: grupo -> entradas já listadas neste processo (só grupos sem falha).
        self._listados: dict[str, list[dict[str, Any]]] = {}
        self.list_datasets = self.listar_grupo

    def limpar_cache(self) -> None:
        """Esquece as listagens guardadas (os testes trocam o servidor falso)."""
        self._listados.clear()

    def listar_grupo(self, group: str | None = None) -> list[dict[str, Any]]:
        """``list_datasets`` que anota, sem interromper, a falha de um grupo."""
        client = self.client
        if not isinstance(client, HttpClient):
            raise TypeError("o catálogo da ANS lê a listagem por HTTP")
        entradas: list[dict[str, Any]] = []
        grupos = list(GROUPS) if group is None else catalog.resolve_group(group)
        for grupo in grupos:
            if grupo not in self._listados:
                falhas: dict[str, str] = {}
                lidas = catalog.list_datasets(
                    grupo, client=client, base=PDA_BASE, falhas=falhas
                )
                for chave, causa in falhas.items():
                    logger.error("ans: listagem de %s falhou: %s", chave, causa)
                self._falhas_descoberta.update(falhas)
                if falhas:
                    entradas.extend(lidas)
                    continue
                self._listados[grupo] = lidas
            entradas.extend(self._listados[grupo])
        return entradas

    def _download_file(self, url: str, output: Path, *args: Any, **kwargs: Any) -> Path:
        """Baixa o arquivo e, no ZIP regional, confere a hora do nome com a do arquivo.

        O nome do ZIP regional (``benef-regiao_AAAA-MM-DD_HHMM``) vem da listagem do
        servidor, e o conteúdo, do ``GET``. Se a ANS regravou o ZIP entre as duas
        leituras, o conteúdo novo cairia sob o nome do ZIP anterior. Depois do
        download, o minuto do ``Last-Modified`` gravado no manifesto tem de coincidir
        com o ``HHMM`` do nome (as horas podem diferir pelo fuso); se não, a entrada
        falha e o arquivo recém-gravado é removido, para a próxima coleta lê-lo sob o
        nome certo. Um arquivo que já existia no caminho não é apagado.
        """
        existia = output.exists()
        caminho = super()._download_file(url, output, *args, **kwargs)
        conferencia = regiao.conferir_hora_do_nome(caminho)
        if conferencia is None:
            return caminho
        nivel, texto = conferencia
        if nivel == "aviso":
            logger.warning("ans: %s", texto)
            return caminho
        if not existia:
            caminho.unlink(missing_ok=True)
            manifest_sidecar_path(caminho).unlink(missing_ok=True)
        raise FetchError(texto)

    def _falhas_pendentes(self) -> dict[str, str]:
        """Entrega as falhas de listagem anotadas e zera a memória."""
        falhas, self._falhas_descoberta = self._falhas_descoberta, {}
        return falhas

    def download_datasets(
        self,
        entries: list[dict[str, Any]],
        output_dir: Path,
        workers: int = 4,
        *,
        force: bool = False,
    ) -> tuple[int, int, list[tuple[str, str]]]:
        """Baixa as entradas e soma aos erros as falhas de listagem pendentes."""
        falhas = self._falhas_pendentes()
        downloaded, total, errors = super().download_datasets(
            entries, output_dir, workers, force=force
        )
        erros = [(f"descoberta:{k}", causa) for k, causa in sorted(falhas.items())]
        return downloaded, total + len(erros), [*errors, *erros]

    def _run_sync(self, recorder: Any, **kwargs: Any) -> None:
        """Corpo do ``sync``, com a falha de listagem sempre como coleta parcial.

        Sem download não há ``download_datasets`` para somar o erro: o ``--dry-run``
        direto lista o que os outros grupos baixariam e sai 3. O ``sync --from-plan``
        de uma noite sem arquivo novo só tem itens em dia e o ``listing-error``: o SDK
        sai 1; se os únicos erros são ``descoberta:*`` e o plano verificou algum outro
        arquivo, a saída é 3, como no ``sync`` direto.

        Depende de ``FetcherApp._run_sync(recorder, *, dry_run, from_plan, ...)``.
        """
        try:
            super()._run_sync(recorder, **kwargs)
        except typer.Exit as exc:
            if exc.exit_code == 1 and _so_listagem_com_outros_verificados(
                recorder, kwargs.get("from_plan")
            ):
                raise typer.Exit(EXIT_SYNC_PARTIAL) from None
            raise
        if not kwargs.get("dry_run"):
            return
        falhas = self._falhas_pendentes()
        if not falhas:
            return
        erros = [(f"descoberta:{k}", causa) for k, causa in sorted(falhas.items())]
        recorder.errors = [*(recorder.errors or []), *erros]
        _out(f"{len(erros)} falha(s) de listagem:")
        for ident, causa in erros:
            _out(f"  {ident}: {causa}")
        raise typer.Exit(EXIT_SYNC_PARTIAL)

    def check_datasets(
        self, entries: list[dict[str, Any]], output_dir: Path, workers: int = 4
    ) -> CheckPlan:
        """Verifica o frescor; o que não pôde ser listado vira item do plano."""
        falhas = self._falhas_pendentes()
        plan = super().check_datasets(entries, output_dir, workers)
        if not falhas:
            return plan
        itens = []
        for chave, causa in sorted(falhas.items()):
            pasta = PASTAS.get(chave, chave)
            grupo = chave if chave in GROUPS else _grupo_da_pasta(chave)
            url = f"{PDA_BASE}{pasta}/"
            itens.append(
                CheckPlanItem(
                    dataset=grupo,
                    id=f"descoberta:{chave}",
                    url=url,
                    partition=None,
                    local_path="",
                    remote_etag=None,
                    remote_last_modified=None,
                    remote_size=None,
                    local_exists=False,
                    action="skip-unavailable",
                    reason=LISTING_ERROR_REASON,
                    entry={
                        "group": grupo,
                        "id": f"descoberta:{chave}",
                        "url": url,
                        "error": causa,
                    },
                )
            )
        return replace(plan, items=[*plan.items, *itens])


def _grupo_da_pasta(chave: str) -> str:
    """O grupo de ``<pasta do PDA>/<período>``."""
    pasta = chave.split("/", 1)[0]
    return next((g for g, p in PASTAS.items() if p == pasta), pasta)


def _so_listagem_com_outros_verificados(recorder: Any, from_plan: Path | None) -> bool:
    """Os erros do ``sync --from-plan`` são só de listagem e o plano tem outro item?"""
    if from_plan is None:
        return False
    erros = list(recorder.errors or [])
    if not erros or not all(str(e[0]).startswith("descoberta:") for e in erros):
        return False
    try:
        plano = CheckPlan.from_json(Path(from_plan).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return any(
        item.action in ("download", "skip-up-to-date")
        and item.reason != LISTING_ERROR_REASON
        for item in plano.items
    )


fetcher = AnsApp(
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
    list_datasets=lambda group: [],  # trocado por ``AnsApp.listar_grupo``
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
    for item in relatorio.lacunas:
        _out(f"LACUNA          {item['group']}: ausentes da listagem {item['faixas']}")
    for item in relatorio.atrasos:
        _out(
            f"ATRASO           {item['group']}: esperado {item['esperado']}, "
            f"último na listagem {item['ultimo'] or 'nenhum'}"
        )
    for texto in relatorio.avisos:
        _out(f"AVISO            {texto}")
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
    """Período novo, pasta nova, nome diferente, mês incompleto, lacuna e atraso."""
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
