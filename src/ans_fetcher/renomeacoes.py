"""Regra de renomeação do bruto da ANS (ponto de entrada ``quantilica.renomeacoes``).

O ZIP de beneficiários por região (``benef-regiao``) deixa de ser um nome lógico só
(``benef-regiao@<carimbo>.zip``, regravado pela ANS no mesmo lugar) e passa a levar o
dia e a hora do ZIP na listagem do servidor, para que cada ZIP recebido fique guardado:
``benef-regiao_AAAA-MM-DD_HHMM@<carimbo>.zip``.

O nome antigo só traz o carimbo de coleta (o dia do ``Last-Modified``, em UTC), e o
dia e a hora do nome novo são os da listagem (hora local do servidor): a hora não se
deduz do carimbo. A regra só conhece o ZIP que já estava guardado quando o nome mudou,
com o dia e a hora que a listagem mostrava (``DATA_DA_LISTAGEM``); um carimbo que a
tabela não traz é erro (``ValueError``), nunca um nome deduzido, porque um nome
diferente do que o ``sync`` daria faria o ZIP ser baixado de novo sob o nome certo.

A regra é idempotente: o que já tem o nome novo não muda. Só devolve o caminho novo; o
``dataset_id`` é a pasta (``benef-regiao``), que não muda.
"""

from __future__ import annotations

import re

from .fontes import GRUPO_REGIAO

__all__ = ["DATA_DA_LISTAGEM", "renomear"]

#: Carimbo do ZIP já guardado -> dia e hora (``AAAA-MM-DD_HHMM``) que a listagem do
#: servidor mostrava para ele. O ZIP de ``2026-12-07 09:22`` (listagem de 26/12/2026)
#: foi coletado em 07/12/2026.
DATA_DA_LISTAGEM = {"20261207": "2026-12-07_0922"}

SOURCE_ID = "ans"

_ANTIGO = re.compile(
    rf"^{GRUPO_REGIAO}(?P<carimbo>@\d{{8}}(?:T\d{{6}})?)?(?P<ext>\.[A-Za-z0-9]+)$"
)


def renomear(caminho: str) -> str | None:
    """Caminho novo do ZIP regional guardado com o nome antigo, ou ``None`` se não muda.

    Args:
        caminho: ``original_path`` relativo à raiz do bruto, por exemplo
            ``ans/benef-regiao/benef-regiao@20261207.zip``.

    Raises:
        ValueError: O ZIP está com o nome antigo, mas sem carimbo ou com um carimbo
            que ``DATA_DA_LISTAGEM`` não conhece: a regra não deduz a data.
    """
    partes = caminho.split("/")
    if len(partes) != 3 or partes[:2] != [SOURCE_ID, GRUPO_REGIAO]:
        return None
    achado = _ANTIGO.match(partes[2])
    if achado is None:
        return None  # já na convenção (ou um arquivo que não é do ZIP antigo)
    carimbo = (achado["carimbo"] or "")[1:9]
    data = DATA_DA_LISTAGEM.get(carimbo)
    if data is None:
        raise ValueError(
            f"ZIP regional com o nome antigo sem data conhecida: {caminho!r}; "
            "acrescente o carimbo a DATA_DA_LISTAGEM com o dia e a hora da listagem do "
            "servidor"
        )
    return (
        f"{SOURCE_ID}/{GRUPO_REGIAO}/{GRUPO_REGIAO}_{data}"
        f"{achado['carimbo']}{achado['ext']}"
    )
