"""Catálogo do ans-fetcher: sete conjuntos, um grupo (``dataset_id``) por
conjunto.

Cada grupo é um ``dataset_id`` (norma de identificadores): pasta do bruto, pasta do lake
e página ``docs/datasets/<grupo>.md``.

==========================  ==========================================  ============
grupo                       arquivo na fonte                            entradas
==========================  ==========================================  ============
``icb-beneficiarios``       ``AAAAMM/pda-024-icb-<UF>-AAAA_MM.zip``     lidas da
listagem ``operadoras-ativas``       ``Relatorio_cadop.csv``                     1 (nome
fixo) ``operadoras-canceladas``   ``Relatorio_cadop_canceladas.csv``          1 (nome
fixo) ``demonstracoes-contabeis`` ``AAAA/<n>TAAAA.zip`` (e cinco outras       lidas da
listagem
                            grafias)
``hc-ressarcimento``        ``HC_AAAA.csv``                             lidas da
listagem ``nip``                     ``pda-013-...-nip-AAAA.csv``                lidas
da listagem ``benef-regiao``            ``benef_regiao_geog.zip``                   1
(nome fixo)
==========================  ==========================================  ============

O catálogo **não** fixa ano nem mês final: as entradas de período vêm da listagem do
servidor (``discover.py``), então o primeiro arquivo de 2027 aparece sozinho no dia em
que a ANS o publicar. Os três arquivos de nome fixo (a Cadop, regerada todo dia, e o ZIP
de beneficiários por região) não pedem listagem; ``quantilica ans discover`` confere que
continuam lá.

O TISS, o SIB e o RPC/NTRP ficam para versões futuras (volume).
"""

from __future__ import annotations

from typing import Any, Protocol

from ._catalog_base import DatasetEntry
from .discover import DescobertaError, descobrir
from .fontes import (
    BASE_PDA,
    GRUPO_ATIVAS,
    GRUPO_CANCELADAS,
    GRUPO_CONTABEIS,
    GRUPO_ICB,
    GRUPO_NIP,
    GRUPO_REGIAO,
    GRUPO_RESSARCIMENTO,
    GRUPOS_ICB,
    entrada_benef_regiao,
    entrada_cadop,
)

__all__ = [
    "BASE_PDA",
    "DatasetEntry",
    "DescobertaError",
    "GROUPS",
    "GROUP_ALIASES",
    "list_datasets",
    "resolve_group",
]


class _Cliente(Protocol):
    def get(self, url: str, *args: Any, **kwargs: Any) -> Any: ...


# As entradas dos grupos vêm da fonte (``list_datasets``); aqui ficam só os nomes.
GROUPS: dict[str, dict[str, Any]] = {
    GRUPO_ICB: {
        "name": "Beneficiários consolidados (ICB): um ZIP por competência e UF",
        "entries": [],
    },
    GRUPO_ATIVAS: {
        "name": "Operadoras de planos de saúde ativas (Cadop)",
        "entries": [],
    },
    GRUPO_CANCELADAS: {
        "name": "Operadoras de planos de saúde canceladas (Cadop)",
        "entries": [],
    },
    GRUPO_CONTABEIS: {
        "name": "Demonstrações contábeis das operadoras: um ZIP por trimestre",
        "entries": [],
    },
    GRUPO_RESSARCIMENTO: {
        "name": "Ressarcimento ao SUS: percentual de HC por operadora (um CSV por ano)",
        "entries": [],
    },
    GRUPO_NIP: {
        "name": "Demandas dos consumidores (NIP): um CSV por ano",
        "entries": [],
    },
    GRUPO_REGIAO: {"name": "Beneficiários por região geográfica (ZIP)", "entries": []},
}

GROUP_ALIASES: dict[str, list[str]] = {
    "icb": [GRUPO_ICB],
    "cadop": [GRUPO_ATIVAS, GRUPO_CANCELADAS],
    "operadoras": [GRUPO_ATIVAS, GRUPO_CANCELADAS],
    "contabeis": [GRUPO_CONTABEIS],
    "ressarcimento": [GRUPO_RESSARCIMENTO],
    "beneficiarios": [GRUPO_ICB, GRUPO_REGIAO],
    "regiao": [GRUPO_REGIAO],
}


def resolve_group(group: str) -> list[str]:
    """Os grupos que ``group`` (grupo ou apelido) nomeia, na ordem do catálogo."""
    if group in GROUPS:
        return [group]
    if group in GROUP_ALIASES:
        return list(GROUP_ALIASES[group])
    raise ValueError(f"Grupo desconhecido: {group!r}")


def _entradas(
    grupo: str, client: _Cliente, base: str, falhas: dict[str, str] | None
) -> list[DatasetEntry]:
    if grupo in (GRUPO_ATIVAS, GRUPO_CANCELADAS):
        return [entrada_cadop(grupo, base)]
    if grupo == GRUPO_REGIAO:
        return [entrada_benef_regiao(base)]
    achados = descobrir(client, grupo, base, tolerar=falhas is not None)
    if falhas is not None:
        falhas.update(achados.falhas)
    return achados.entradas


def list_datasets(
    group: str | None = None,
    *,
    client: _Cliente | None = None,
    base: str = BASE_PDA,
    falhas: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Entradas do catálogo, lidas da listagem do servidor.

    Args:
        group: Grupo ou apelido; ``None`` lista todos.
        client: Cliente HTTP do SDK (``default_client()``); sem ele, o cliente padrão
            do ``quantilica-core``.
        base: Raiz do PDA (os testes apontam para um servidor falso).
        falhas: Se dado, uma listagem que falha não interrompe: a causa entra aqui (a
            chave é o grupo, ou ``<pasta>/<período>`` para um mês do ICB ou um ano das
            demonstrações que não pôde ser lido) e os demais grupos e períodos seguem
            listados. Sem ele, a primeira falha levanta ``DescobertaError``.

    Raises:
        ValueError: Grupo desconhecido.
        DescobertaError: A listagem não pôde ser lida (nunca devolve catálogo vazio em
            silêncio), a não ser que ``falhas`` colete a causa.
    """
    if client is None:
        from quantilica.core.http import HttpClient

        client = HttpClient(emulate_browser=True)
    grupos = list(GRUPOS_ICB) if group is None else resolve_group(group)
    entradas: list[dict[str, Any]] = []
    for grupo in grupos:
        try:
            entradas.extend(e.to_dict() for e in _entradas(grupo, client, base, falhas))
        except DescobertaError as exc:
            if falhas is None:
                raise
            falhas[grupo] = str(exc)
    return entradas
