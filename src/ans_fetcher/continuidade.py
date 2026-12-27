"""Continuidade das séries por período: um mês, trimestre ou ano que falta no meio.

Os conjuntos da ANS com um arquivo por período (o ICB por mês, as demonstrações
contábeis por trimestre, o NIP e o ressarcimento por ano, o ZIP regional por
trimestre) são séries contínuas: todo período entre o primeiro e o último existe. Um
período inteiro ausente do bruto não faz o conversor falhar sozinho (não há arquivo
para recusar), e o lake sairia com um buraco, sem sinal. Este módulo é só a regra, sem
ler disco: recebe os períodos presentes e devolve o que falta.

Um período pode faltar de verdade na fonte (a ANS não o publicou). Isso se declara, com
o motivo, em :data:`ans_fetcher.fontes.LACUNAS_DECLARADAS`; não há como desligar a
checagem.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "Lacuna",
    "Serie",
    "SerieAnual",
    "SerieMensal",
    "SerieTrimestral",
    "Verificacao",
    "faixas",
    "verificar",
]

Passo = Literal["mes", "trimestre", "ano"]


@dataclass(frozen=True)
class Lacuna:
    """Um intervalo de períodos que a fonte nunca publicou.

    Attributes:
        inicio: Primeiro período, no rótulo da série (``2024-03``, ``2013-T2``,
            ``2015``).
        fim: Último período do intervalo; sem ele, a lacuna é só o ``inicio``.
        motivo: Por que o período não existe na fonte (obrigatório: sem motivo a
            declaração não vale).
    """

    inicio: str
    motivo: str
    fim: str | None = None

    def __post_init__(self) -> None:
        if not self.motivo.strip():
            raise ValueError(f"lacuna {self.inicio}: declare o motivo")


@dataclass(frozen=True)
class Serie:
    """Uma série de períodos numerados: ``indice`` ordena e ``rotulo`` escreve."""

    passo: Passo

    @property
    def plural(self) -> str:
        """O período no plural, para as mensagens (``meses``)."""
        return {"mes": "meses", "trimestre": "trimestres", "ano": "anos"}[self.passo]

    def indice(self, ano: int, sub: int = 0) -> int:
        """O número de ordem do período (``sub`` é o mês ou o trimestre)."""
        if self.passo == "mes":
            return ano * 12 + (sub - 1)
        if self.passo == "trimestre":
            return ano * 4 + (sub - 1)
        return ano

    def rotulo(self, indice: int) -> str:
        """``2025-09`` (mês), ``2025-T3`` (trimestre) ou ``2025`` (ano)."""
        if self.passo == "mes":
            return f"{indice // 12}-{indice % 12 + 1:02d}"
        if self.passo == "trimestre":
            return f"{indice // 4}-T{indice % 4 + 1}"
        return str(indice)

    def ler(self, rotulo: str) -> int:
        """O número de ordem de um rótulo (o inverso de :meth:`rotulo`)."""
        padrao = {
            "mes": r"(\d{4})-(0[1-9]|1[0-2])",
            "trimestre": r"(\d{4})-T([1-4])",
            "ano": r"(\d{4})",
        }[self.passo]
        achado = re.fullmatch(padrao, rotulo)
        if achado is None:
            raise ValueError(
                f"período {rotulo!r} fora do formato da série ({self.passo})"
            )
        grupos = achado.groups()
        return self.indice(int(grupos[0]), int(grupos[1]) if len(grupos) > 1 else 0)


SerieMensal = Serie("mes")
SerieTrimestral = Serie("trimestre")
SerieAnual = Serie("ano")


@dataclass(frozen=True)
class Verificacao:
    """O que a conferência de uma série achou.

    Attributes:
        ausentes: Números de ordem dos períodos entre o primeiro e o último presentes
            que não existem e que ninguém declarou como lacuna da fonte: é o erro.
        aceitas: Os que faltam, mas estão declarados como lacuna da fonte.
        obsoletas: Declarações de lacuna com algum período que existe no bruto: a fonte
            passou a publicá-lo, e a declaração está errada ou sobrando.
        primeiro: O primeiro período presente (``None`` com a série vazia).
        ultimo: O último período presente.
    """

    ausentes: tuple[int, ...]
    aceitas: tuple[int, ...]
    obsoletas: tuple[Lacuna, ...]
    primeiro: int | None
    ultimo: int | None


def _declarados(serie: Serie, lacunas: Iterable[Lacuna]) -> list[tuple[Lacuna, range]]:
    declarados = []
    for lacuna in lacunas:
        inicio = serie.ler(lacuna.inicio)
        fim = serie.ler(lacuna.fim) if lacuna.fim else inicio
        if fim < inicio:
            raise ValueError(
                f"lacuna {lacuna.inicio} a {lacuna.fim}: fim antes do início"
            )
        declarados.append((lacuna, range(inicio, fim + 1)))
    return declarados


def verificar(
    presentes: Iterable[int], serie: Serie, lacunas: Iterable[Lacuna] = ()
) -> Verificacao:
    """Confere a continuidade dos períodos ``presentes`` entre o primeiro e o último.

    Não olha as pontas (o que veio depois do último ou antes do primeiro): isso é
    pergunta para quem sabe o que era esperado (o lake já publicado, a listagem).
    """
    existentes = set(presentes)
    declarados = _declarados(serie, lacunas)
    if not existentes:
        return Verificacao((), (), (), None, None)
    primeiro, ultimo = min(existentes), max(existentes)
    buracos = {i for i in range(primeiro, ultimo + 1) if i not in existentes}
    aceitos = {i for _, faixa in declarados for i in faixa}
    obsoletas = tuple(
        lacuna for lacuna, faixa in declarados if any(i in existentes for i in faixa)
    )
    return Verificacao(
        ausentes=tuple(sorted(buracos - aceitos)),
        aceitas=tuple(sorted(buracos & aceitos)),
        obsoletas=obsoletas,
        primeiro=primeiro,
        ultimo=ultimo,
    )


def faixas(indices: Iterable[int], serie: Serie) -> str:
    """Os períodos como faixas legíveis: ``2025-09 a 2026-01, 2026-03``."""
    ordenados = sorted(set(indices))
    blocos: list[list[int]] = []
    for i in ordenados:
        if blocos and i == blocos[-1][-1] + 1:
            blocos[-1].append(i)
        else:
            blocos.append([i])
    textos = []
    for bloco in blocos:
        if len(bloco) == 1:
            textos.append(serie.rotulo(bloco[0]))
        else:
            textos.append(f"{serie.rotulo(bloco[0])} a {serie.rotulo(bloco[-1])}")
    return ", ".join(textos)
