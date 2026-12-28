"""Tipos e construtores compartilhados pelos catálogos do ans-fetcher.

O ``group`` é o ``dataset_id``: kebab-case, sem período e sem repetir o id da fonte
(``ans``). Ele é também o nome da pasta do bruto, da pasta do lake e da página
``docs/datasets``. O ``id`` da entrada não se escreve à mão: é o nome do arquivo bruto
sem o carimbo e sem a extensão, calculado por ``entry_id`` (norma de identificadores
de dataset).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, cast

from quantilica.core.identifiers import entry_id
from quantilica.core.storage import format_partition_token


@dataclass(frozen=True)
class DatasetEntry:
    """Uma entrada do catálogo: um arquivo remoto que vira um arquivo bruto."""

    id: str
    name: str
    url: str
    ext: str
    group: str
    source: str = "ans"
    year: int | None = None
    quarter: int | None = None
    month: int | None = None
    day: int | None = None
    uf: str | None = None
    slug: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Converte a entrada em dict."""
        return asdict(self)


def make_entry(
    group: str,
    *,
    name: str,
    url: str,
    ext: str = "csv",
    slug: str | None = None,
    periodo: Mapping[str, int | str | None] | None = None,
) -> DatasetEntry:
    """Monta a entrada cujo ``id`` sai da pasta, da partição e do ``slug``.

    ``periodo`` traz as chaves de partição do arquivo (``year``, ``quarter``, ``month``,
    ``day``, ``uf``); sem ela, o arquivo não tem partição (um CSV que a fonte regera no
    lugar).
    """
    p = {k: v for k, v in (periodo or {}).items() if v is not None}
    return DatasetEntry(
        id=entry_id(group, format_partition_token(p), slug),
        name=name,
        url=url,
        ext=ext,
        group=group,
        slug=slug,
        year=cast("int | None", p.get("year")),
        quarter=cast("int | None", p.get("quarter")),
        month=cast("int | None", p.get("month")),
        day=cast("int | None", p.get("day")),
        uf=cast("str | None", p.get("uf")),
    )
