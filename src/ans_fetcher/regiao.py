"""Os ZIPs do ``benef-regiao`` no bruto: nomes, ordem, janelas e avisos.

A ANS regrava ``benef_regiao_geog.zip`` no mesmo nome, com os quatro trimestres mais
recentes (``tb_br_AAMM.csv``). O bruto guarda cada ZIP recebido sob um nome lógico com o
dia **e a hora** da listagem do servidor (``benef-regiao_2026-12-07_0922``): o mesmo
nome só se repete para o mesmo ZIP, e uma regravação, mesmo no mesmo dia, é outro
arquivo (ver :func:`ans_fetcher.fontes.entrada_benef_regiao`).

Este módulo só lê nomes e a lista de membros dos ZIPs (stdlib e ``quantilica-core``);
quem converte é ``lake.py`` e quem avisa o operador é o ``discover``.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import cast

from quantilica.core.lake import file_key, select_current

from .fontes import GRUPO_REGIAO

__all__ = [
    "MEMBRO_REGIAO",
    "ZIP_REGIAO",
    "avisos_de_ordem",
    "avisos_do_bruto",
    "classificar",
    "competencia_do_membro",
    "membros_do_zip",
    "ordem",
]

#: O nome lógico de um ZIP regional: ``benef-regiao_AAAA-MM-DD_HHMM`` (o dia e a hora da
#: listagem do servidor).
ZIP_REGIAO = re.compile(
    rf"^{GRUPO_REGIAO}_(?P<data>\d{{4}}-\d{{2}}-\d{{2}})_(?P<hora>\d{{4}})$"
)
#: O membro do ZIP: um CSV por trimestre, ``tb_br_AAMM.csv``.
MEMBRO_REGIAO = re.compile(r"^tb_br_(?P<aa>\d{2})(?P<mes>\d{2})\.csv$", re.IGNORECASE)
_CARIMBO = re.compile(r"@(?P<carimbo>[0-9T]+)(?=\.|$)")
#: Primeiro ano do século que o ``AAMM`` do nome do membro completa (``2512`` é
#: dezembro de 2025): a série começa em 2017.
_SECULO = 2000


def ordem(path: Path) -> tuple[str, str, str]:
    """A ordem dos ZIPs regionais: o dia e a hora do nome, o carimbo ``@`` e o nome.

    O nome antigo, sem data (``benef-regiao@20261207.zip``), vem antes de qualquer ZIP
    datado: é o mais antigo possível. A ordem é a do **nome**, nunca a do carimbo: o
    carimbo é o dia da coleta, e um ZIP baixado depois pode ser o mais antigo.
    """
    achado = ZIP_REGIAO.match(file_key(path))
    carimbo = _CARIMBO.search(path.name)
    return (
        f"{achado['data']}_{achado['hora']}" if achado else "",
        carimbo["carimbo"] if carimbo else "",
        path.name,
    )


def classificar(arquivos: Iterable[Path]) -> tuple[list[Path], list[str], list[str]]:
    """Os ZIPs regionais vigentes, do mais antigo ao mais novo, e o que há a dizer.

    Um por nome lógico (por dia e hora): de duas versões do mesmo nome vale a de maior
    carimbo, como em qualquer outro dataset. O nome sem data (``benef-regiao``) é aceito
    como o ZIP mais antigo, com um aviso; um nome que não é nem esse nem
    ``benef-regiao_AAAA-MM-DD_HHMM`` é erro e o ZIP fica de fora (seus trimestres não
    entrariam no lake sem sinal).

    Returns:
        ``(zips, erros, avisos)``.
    """
    zips: list[Path] = []
    erros: list[str] = []
    avisos: list[str] = []
    for zip_path in cast("list[Path]", select_current(list(arquivos))):
        chave = file_key(zip_path)
        if chave == GRUPO_REGIAO:
            avisos.append(
                f"{zip_path.name}: nome sem a data do ZIP (padrão antigo): tratado "
                "como o ZIP mais antigo; renomeie o bruto para "
                f"{GRUPO_REGIAO}_AAAA-MM-DD_HHMM@<carimbo>.zip (regra de renomeação "
                "do ans-fetcher)"
            )
        elif ZIP_REGIAO.match(chave) is None:
            erros.append(
                f"{zip_path.name}: o nome do ZIP regional tem de ser "
                f"{GRUPO_REGIAO}_AAAA-MM-DD_HHMM@<carimbo>.zip (o dia e a hora são os "
                "da listagem do servidor); o ZIP não foi convertido"
            )
            continue
        zips.append(zip_path)
    return sorted(zips, key=ordem), erros, avisos


def membros_do_zip(zip_path: Path) -> list[str]:
    """Os nomes dos arquivos do ZIP (sem as pastas).

    Raises:
        OSError, zipfile.BadZipFile: O ZIP não pôde ser lido.
    """
    with zipfile.ZipFile(zip_path) as zf:
        return [i.filename for i in zf.infolist() if not i.is_dir()]


def competencia_do_membro(nome: str) -> str | None:
    """``AAAA-MM`` do membro ``tb_br_AAMM.csv``; ``None`` fora do padrão."""
    achado = MEMBRO_REGIAO.match(nome)
    if achado is None:
        return None
    return f"{_SECULO + int(achado['aa'])}-{achado['mes']}"


def avisos_de_ordem(janelas: dict[Path, list[str]]) -> list[str]:
    """Os ZIPs cuja janela anda para trás em relação à de um ZIP de data anterior.

    ``janelas`` é, por ZIP (já em ordem), as competências dos membros. Um ZIP mais novo
    pelo nome cujo último trimestre é anterior ao último de um ZIP mais antigo, com
    trimestres em comum, passa a ser a origem desses trimestres: o conteúdo regride a
    uma versão que pode ser anterior a uma retificação (a ANS repôs um ZIP antigo, ou a
    data da listagem andou para trás). Não é erro (pode ser a correção certa), mas o
    operador tem de saber.
    """
    avisos: list[str] = []
    maior: tuple[str, Path] | None = None
    anteriores: set[str] = set()
    for zip_path, competencias in janelas.items():
        if not competencias:
            continue
        ultimo = max(competencias)
        comuns = sorted(anteriores & set(competencias))
        if maior is not None and ultimo < maior[0] and comuns:
            avisos.append(
                f"{zip_path.name} traz até {ultimo}, mas o ZIP anterior "
                f"{maior[1].name} traz até {maior[0]}: os trimestres em comum "
                f"({', '.join(comuns)}) passam a vir do ZIP de nome mais novo, que tem "
                "a janela mais antiga (a ANS repôs um ZIP antigo?); confira se o "
                "conteúdo não regrediu a uma versão anterior a uma retificação"
            )
        if maior is None or ultimo > maior[0]:
            maior = (ultimo, zip_path)
        anteriores.update(competencias)
    return avisos


def avisos_do_bruto(arquivos: Iterable[Path]) -> list[str]:
    """O que o operador deve saber sobre os ZIPs regionais guardados (``discover``).

    O nome antigo, o nome fora do padrão e a janela que anda para trás. O ZIP ilegível
    não entra aqui: o conversor o acusa como erro.
    """
    zips, erros, avisos = classificar(arquivos)
    janelas: dict[Path, list[str]] = {}
    for zip_path in zips:
        try:
            nomes = membros_do_zip(zip_path)
        except (OSError, zipfile.BadZipFile):
            continue
        janelas[zip_path] = [
            c for n in nomes if (c := competencia_do_membro(n)) is not None
        ]
    return [*erros, *avisos, *avisos_de_ordem(janelas)]
