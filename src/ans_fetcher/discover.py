"""Descoberta dos arquivos da ANS na listagem do servidor e alarme de mudança.

O servidor publica um índice Apache por pasta, e o catálogo **não** fixa ano nem mês
final: ele lê a listagem, então o primeiro ``pda-024-icb-AC-2027_01.zip`` ou o
``HC_2027.csv`` aparecem sozinhos, no dia em que a ANS os publicar (e um período que a
ANS ainda não publicou simplesmente não está na lista: não há 404 a tolerar).

Os padrões de nome mudaram ao longo do tempo, principalmente nas demonstrações
contábeis, cujos ZIPs de 2001 a 2026 têm seis grafias (``1T2001.zip``,
``2007_1_trimestre.zip``, ``20120614_2011_1_trimestre.zip``, ``20130416_1T2012.zip``,
``2013-1t.zip``, ``3-Trimestre.zip``). Um nome que nenhum padrão reconhece **nunca**
vira entrada com período chutado: vai para o log e para ``Achados.nao_reconhecidos``, e
o ``discover`` o relata como mudança.

:func:`discover` é o alarme: compara a listagem com o que o código sabe da fonte (as
pastas do PDA, os padrões de nome, os meses completos do ICB), com o relógio (o que a
ANS já devia ter publicado) e, se houver bruto local, com o que já foi coletado.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from quantilica.core.lake import file_key

from ._catalog_base import DatasetEntry, make_entry
from .continuidade import faixas, verificar
from .fontes import (
    ARQUIVO_FIXO,
    BASE_PDA,
    DOCUMENTACAO,
    GRUPO_CONTABEIS,
    GRUPO_ICB,
    GRUPO_NIP,
    GRUPO_REGIAO,
    GRUPO_RESSARCIMENTO,
    GRUPOS_ICB,
    LACUNAS_DECLARADAS,
    PADRAO_ICB,
    PADRAO_NIP,
    PADRAO_RESSARCIMENTO,
    PASTAS,
    PASTAS_DO_PDA,
    SERIES,
    ListagemSemDataError,
    entrada_benef_regiao,
    entrada_cadop,
)
from .listagem import DescobertaError, ItemListagem, listar
from .regiao import avisos_do_bruto

__all__ = [
    "Achados",
    "DescobertaError",
    "DiscoverReport",
    "ano_esperado",
    "competencia_icb_esperada",
    "descobrir",
    "discover",
    "trimestre_esperado",
]

logger = logging.getLogger("ans_fetcher.discover")

#: Dias, depois do fim do mês seguinte ao de referência, que a ANS leva para publicar o
#: ICB: a competência ``M`` saiu em ``M+2`` (``202609`` em 05/11/2026, ``202610`` em
#: 07/12/2026). O alarme de atraso espera a competência ``M`` até o dia 15 de ``M+2``.
_ICB_DIA_LIMITE = 15
#: Dias depois do fim do trimestre em que o alarme passa a esperar as demonstrações
#: contábeis, medidos nas listagens de 2020 a 2026 (data do arquivo menos o fim do
#: trimestre): de 54 a 85 dias nos três primeiros trimestres (limite 100) e de 76 a 122
#: dias no quarto (4T2022: 122; 4T2021: 101; limite 135).
_DC_DIAS_LIMITE = {1: 100, 2: 100, 3: 100, 4: 135}
#: Dias sem regravação a partir dos quais o arquivo do ano corrente do NIP e do
#: ressarcimento é acusado como parado: os dois são regravados todo mês (HC_2026 em
#: 06/12/2026 e NIP 2026 em 07/12/2026, com dados até o fim de novembro).
_ANUAL_DIAS_PARADO = 45
#: Mês do ano a partir do qual o alarme espera o arquivo do ano corrente do NIP e do
#: ressarcimento (em janeiro só o ano anterior é esperado).
_ANUAL_MES_LIMITE = 4

_ICB_MES = re.compile(r"^(?P<ano>\d{4})(?P<mes>\d{2})/$")
_ANO_PASTA = re.compile(r"^(?P<ano>\d{4})/$")

# Demonstrações contábeis: seis grafias entre 2001 e 2026. ``(?:\d{8}_)?`` é a data de
# republicação que a ANS pôs no nome de 2011 e 2012; só ``N-Trimestre`` (2017) não traz
# o ano, e então ele vem da pasta.
_DATA = r"(?:\d{8}_)?"
_DC_PADROES = (
    re.compile(rf"^{_DATA}(?P<tri>[1-4])T(?P<ano>\d{{4}})\.zip$", re.IGNORECASE),
    re.compile(
        rf"^{_DATA}(?P<ano>\d{{4}})_(?P<tri>[1-4])_trimestre\.zip$", re.IGNORECASE
    ),
    re.compile(rf"^{_DATA}(?P<ano>\d{{4}})-(?P<tri>[1-4])t\.zip$", re.IGNORECASE),
    re.compile(rf"^{_DATA}(?P<tri>[1-4])-trimestre\.zip$", re.IGNORECASE),
)


@dataclass
class Achados:
    """O que a listagem de um grupo trouxe.

    Attributes:
        entradas: As entradas do catálogo, em ordem de período.
        nao_reconhecidos: Arquivos (caminho relativo ao PDA) que nenhum padrão de nome
            reconhece: a ANS mudou o nome, ou pôs um arquivo novo na pasta.
        pastas_novas: Subpastas que o código não conhece.
        repetidos: Períodos com mais de um arquivo na pasta (vale o de modificação mais
            recente); o texto traz os nomes.
        falhas: Subpastas de período (um mês do ICB, um ano das demonstrações) que a
            listagem não pôde ler, só com ``tolerar=True``: causa por caminho. Os outros
            períodos seguem listados.
        modificados: Data de modificação da listagem (``AAAA-MM-DD HH:MM``, hora do
            servidor) de cada entrada, por id.
    """

    entradas: list[DatasetEntry] = field(default_factory=list)
    nao_reconhecidos: list[str] = field(default_factory=list)
    pastas_novas: list[str] = field(default_factory=list)
    repetidos: list[str] = field(default_factory=list)
    falhas: dict[str, str] = field(default_factory=dict)
    modificados: dict[str, str] = field(default_factory=dict)

    def somar(self, outro: Achados) -> None:
        """Junta os achados de outra pasta."""
        self.entradas.extend(outro.entradas)
        self.nao_reconhecidos.extend(outro.nao_reconhecidos)
        self.pastas_novas.extend(outro.pastas_novas)
        self.repetidos.extend(outro.repetidos)
        self.falhas.update(outro.falhas)
        self.modificados.update(outro.modificados)


def _base(base: str) -> str:
    return base if base.endswith("/") else base + "/"


def _mais_recente(itens: list[ItemListagem]) -> ItemListagem:
    # ``AAAA-MM-DD HH:MM`` ordena como texto; o nome desempata.
    return max(itens, key=lambda item: (item.modificado, item.nome))


def _avisar(achados: Achados) -> None:
    for caminho in achados.nao_reconhecidos:
        logger.warning(
            "ans: %s não segue nenhum padrão de nome conhecido: ignorado", caminho
        )
    for caminho in achados.pastas_novas:
        logger.warning("ans: pasta %s desconhecida: ignorada", caminho)


def _listar_raiz(client: Any, url: str) -> list[ItemListagem]:
    """A listagem da pasta-raiz de um grupo; vazia é erro.

    A pasta de um grupo nunca está vazia (tem os períodos, ou o arquivo): uma lista
    vazia é a página que mudou de formato ou o conjunto que saiu do ar, e devolvê-la
    esvaziaria o grupo em silêncio. Vazia só vale numa subpasta de período (a do ano
    novo, em janeiro).
    """
    itens = listar(client, url)
    if not itens:
        raise DescobertaError(f"a pasta {url} não lista nenhum item")
    return itens


def _periodo_ilegivel(
    achados: Achados, chave: str, exc: DescobertaError, tolerar: bool
) -> None:
    """Anota a subpasta de período que não pôde ser lida, ou repassa o erro."""
    if not tolerar:
        raise exc
    achados.falhas[chave] = str(exc)
    logger.error("ans: %s: %s", chave, exc)


# --- ICB: uma pasta por competência, um ZIP por UF --------------------------------


def listar_icb(client: Any, base: str = BASE_PDA, *, tolerar: bool = False) -> Achados:
    """Os ZIPs do ICB: uma entrada por competência e UF (28 por mês, com ``XX``).

    Percorre a pasta do conjunto (as pastas ``AAAAMM/``) e cada pasta de competência
    (``pda-024-icb-<UF>-AAAA_MM.zip``). O nome tem de bater com a pasta; uma pasta que
    não é ``AAAAMM/`` nem ``dicionario/``, ou um ZIP que foge do padrão, é achado, não
    entrada.

    Com ``tolerar``, uma competência cuja pasta não pôde ser lida (404, manutenção) vai
    para ``Achados.falhas`` e as outras seguem: um mês ilegível não pode impedir o
    ``sync`` de baixar os 65 restantes (em especial o mais novo). Sem ``tolerar``, o
    erro sobe.

    Raises:
        DescobertaError: A pasta do conjunto não pôde ser lida ou está vazia (e, sem
            ``tolerar``, qualquer competência).
    """
    raiz = f"{_base(base)}{PASTAS[GRUPO_ICB]}/"
    achados = Achados()
    meses: list[tuple[int, int]] = []
    for item in _listar_raiz(client, raiz):
        if item.nome == "dicionario/" or DOCUMENTACAO.match(item.nome):
            continue
        achado = _ICB_MES.match(item.nome)
        if achado and 1 <= int(achado["mes"]) <= 12:
            meses.append((int(achado["ano"]), int(achado["mes"])))
        elif item.diretorio:
            achados.pastas_novas.append(f"{PASTAS[GRUPO_ICB]}/{item.nome}")
        else:
            achados.nao_reconhecidos.append(f"{PASTAS[GRUPO_ICB]}/{item.nome}")
    for ano, mes in sorted(meses):
        try:
            achados.somar(_icb_do_mes(client, raiz, ano, mes))
        except DescobertaError as exc:
            chave = f"{PASTAS[GRUPO_ICB]}/{ano:04d}{mes:02d}"
            _periodo_ilegivel(achados, chave, exc, tolerar)
    _avisar(achados)
    return achados


def _icb_do_mes(client: Any, raiz: str, ano: int, mes: int) -> Achados:
    pasta = f"{ano:04d}{mes:02d}/"
    achados = Achados()
    for item in listar(client, f"{raiz}{pasta}"):
        caminho = f"{PASTAS[GRUPO_ICB]}/{pasta}{item.nome}"
        achado = PADRAO_ICB.match(item.nome)
        if item.diretorio:
            achados.pastas_novas.append(caminho)
        elif achado is None or (int(achado["ano"]), int(achado["mes"])) != (ano, mes):
            achados.nao_reconhecidos.append(caminho)
        else:
            uf = achado["uf"]
            entrada = make_entry(
                GRUPO_ICB,
                name=f"Beneficiários consolidados {ano}-{mes:02d} {uf}",
                url=f"{raiz}{pasta}{item.nome}",
                ext="zip",
                periodo={"year": ano, "month": mes, "uf": uf},
            )
            achados.entradas.append(entrada)
            achados.modificados[entrada.id] = item.modificado
    achados.entradas.sort(key=lambda e: e.uf or "")
    return achados


# --- Demonstrações contábeis: uma pasta por ano, um ZIP por trimestre -------------


def trimestre_do_nome(nome: str, ano_da_pasta: int) -> tuple[int, int] | None:
    """``(ano, trimestre)`` do nome de um ZIP de demonstrações, ou ``None``.

    Reconhece as seis grafias da fonte. O ano do nome tem de ser o da pasta; sem ano no
    nome (``3-Trimestre.zip``), vale o da pasta.
    """
    for padrao in _DC_PADROES:
        achado = padrao.match(nome)
        if achado is None:
            continue
        ano = int(achado["ano"]) if "ano" in padrao.groupindex else ano_da_pasta
        return (ano, int(achado["tri"])) if ano == ano_da_pasta else None
    return None


def listar_contabeis(
    client: Any, base: str = BASE_PDA, *, tolerar: bool = False
) -> Achados:
    """Uma entrada por trimestre publicado (2001 em diante), lida da listagem.

    Percorre a pasta do conjunto (as pastas de ano) e cada pasta de ano. Dois ZIPs do
    mesmo trimestre na mesma pasta ficam com o mais recente e o outro vira
    ``repetidos``. Com ``tolerar``, um ano cuja pasta não pôde ser lida vai para
    ``Achados.falhas`` e os outros seguem.

    Raises:
        DescobertaError: A pasta do conjunto não pôde ser lida ou está vazia (e, sem
            ``tolerar``, qualquer ano).
    """
    raiz = f"{_base(base)}{PASTAS[GRUPO_CONTABEIS]}/"
    achados = Achados()
    anos: list[int] = []
    for item in _listar_raiz(client, raiz):
        achado = _ANO_PASTA.match(item.nome)
        if achado:
            anos.append(int(achado["ano"]))
        elif item.diretorio:
            achados.pastas_novas.append(f"{PASTAS[GRUPO_CONTABEIS]}/{item.nome}")
        elif not DOCUMENTACAO.match(item.nome):
            achados.nao_reconhecidos.append(f"{PASTAS[GRUPO_CONTABEIS]}/{item.nome}")
    for ano in sorted(anos):
        try:
            achados.somar(_contabeis_do_ano(client, raiz, ano))
        except DescobertaError as exc:
            chave = f"{PASTAS[GRUPO_CONTABEIS]}/{ano}"
            _periodo_ilegivel(achados, chave, exc, tolerar)
    _avisar(achados)
    return achados


def _contabeis_do_ano(client: Any, raiz: str, ano: int) -> Achados:
    achados = Achados()
    por_trimestre: dict[int, list[ItemListagem]] = defaultdict(list)
    for item in listar(client, f"{raiz}{ano}/"):
        caminho = f"{PASTAS[GRUPO_CONTABEIS]}/{ano}/{item.nome}"
        if item.diretorio:
            achados.pastas_novas.append(caminho)
            continue
        if DOCUMENTACAO.match(item.nome):
            continue
        periodo = trimestre_do_nome(item.nome, ano)
        if periodo is None:
            achados.nao_reconhecidos.append(caminho)
        else:
            por_trimestre[periodo[1]].append(item)
    for trimestre in sorted(por_trimestre):
        itens = por_trimestre[trimestre]
        item = _mais_recente(itens)
        if len(itens) > 1:
            nomes = ", ".join(sorted(i.nome for i in itens))
            achados.repetidos.append(
                f"{PASTAS[GRUPO_CONTABEIS]}/{ano}: {trimestre}T: {nomes}"
            )
        entrada = make_entry(
            GRUPO_CONTABEIS,
            name=f"Demonstrações contábeis {ano}-T{trimestre}",
            url=f"{raiz}{ano}/{item.nome}",
            ext="zip",
            periodo={"year": ano, "quarter": trimestre},
        )
        achados.entradas.append(entrada)
        achados.modificados[entrada.id] = item.modificado
    return achados


# --- NIP e ressarcimento: um CSV por ano na mesma pasta ----------------------------

_ANUAIS = {
    GRUPO_NIP: (PADRAO_NIP, "Demandas dos consumidores (NIP)"),
    GRUPO_RESSARCIMENTO: (PADRAO_RESSARCIMENTO, "Ressarcimento ao SUS (HC)"),
}


def listar_anual(client: Any, grupo: str, base: str = BASE_PDA) -> Achados:
    """Uma entrada por ano publicado (``nip`` e ``hc-ressarcimento``).

    Raises:
        DescobertaError: A listagem não pôde ser lida ou a pasta está vazia.
    """
    padrao, titulo = _ANUAIS[grupo]
    raiz = f"{_base(base)}{PASTAS[grupo]}/"
    achados = Achados()
    for item in _listar_raiz(client, raiz):
        caminho = f"{PASTAS[grupo]}/{item.nome}"
        achado = padrao.match(item.nome)
        if item.diretorio:
            achados.pastas_novas.append(caminho)
        elif achado:
            ano = int(achado["ano"])
            entrada = make_entry(
                grupo,
                name=f"{titulo} {ano}",
                url=f"{raiz}{item.nome}",
                ext="csv",
                periodo={"year": ano},
            )
            achados.entradas.append(entrada)
            achados.modificados[entrada.id] = item.modificado
        elif not DOCUMENTACAO.match(item.nome):
            achados.nao_reconhecidos.append(caminho)
    achados.entradas.sort(key=lambda e: e.year or 0)
    _avisar(achados)
    return achados


# --- Arquivo fixo: o mesmo nome, regerado no lugar ---------------------------------


def listar_fixo(client: Any, grupo: str, base: str = BASE_PDA) -> Achados:
    """Confere que a pasta de um arquivo fixo (Cadop, região) ainda o traz.

    Devolve a entrada se o arquivo está na listagem; senão, nenhuma entrada, e o que a
    pasta traz no lugar vai para ``nao_reconhecidos``.
    """
    raiz = f"{_base(base)}{PASTAS[grupo]}/"
    nome_esperado = ARQUIVO_FIXO[grupo]
    achados = Achados()
    achou = False
    modificado = ""
    for item in _listar_raiz(client, raiz):
        caminho = f"{PASTAS[grupo]}/{item.nome}"
        if item.nome == nome_esperado:
            achou = True
            modificado = item.modificado
        elif item.diretorio:
            achados.pastas_novas.append(caminho)
        elif not DOCUMENTACAO.match(item.nome):
            achados.nao_reconhecidos.append(caminho)
    if achou:
        if grupo == GRUPO_REGIAO:
            entrada = entrada_benef_regiao(modificado, base)
            achados.modificados[entrada.id] = modificado
        else:
            entrada = entrada_cadop(grupo, base)
        achados.entradas.append(entrada)
    _avisar(achados)
    return achados


def descobrir(
    client: Any,
    grupo: str,
    base: str = BASE_PDA,
    *,
    tolerar: bool = False,
    exigir_entradas: bool = True,
) -> Achados:
    """Os achados da listagem de ``grupo`` (as entradas e o que destoa do padrão).

    Args:
        tolerar: Um período (mês do ICB, ano das demonstrações) ilegível vai para
            ``Achados.falhas`` em vez de derrubar o grupo.
        exigir_entradas: Um grupo lido sem nenhuma entrada (a ANS trocou o padrão de
            nome de todos os arquivos) é erro, não catálogo vazio. O ``discover`` passa
            ``False`` para relatar os nomes que não reconhece.

    Raises:
        DescobertaError: A listagem não pôde ser lida (e, sem ``tolerar``, um período
            ilegível) ou o grupo ficou sem entrada.
    """
    if grupo == GRUPO_ICB:
        achados = listar_icb(client, base, tolerar=tolerar)
    elif grupo == GRUPO_CONTABEIS:
        achados = listar_contabeis(client, base, tolerar=tolerar)
    elif grupo in _ANUAIS:
        achados = listar_anual(client, grupo, base)
    else:
        achados = listar_fixo(client, grupo, base)
    if exigir_entradas and not achados.entradas and not achados.falhas:
        vistos = "; ".join(achados.nao_reconhecidos[:3]) or "nenhum arquivo de dados"
        raise DescobertaError(
            f"a listagem de {PASTAS[grupo]}/ não trouxe nenhum arquivo que o fetcher "
            f"reconheça (vistos: {vistos})"
        )
    return achados


# --- O que a ANS já devia ter publicado (relógio) ----------------------------------


def _indice(ano: int, mes: int) -> int:
    return ano * 12 + (mes - 1)


def competencia_icb_esperada(hoje: dt.date) -> tuple[int, int]:
    """A competência do ICB que a ANS já devia ter publicado em ``hoje``.

    A competência ``M`` sai em ``M+2`` (até o dia 15, com folga): 25/12/2026 espera
    ``2026-10``; 10/01/2027 ainda espera ``2026-10`` e 20/01/2027 já espera ``2026-11``.
    """
    referencia = hoje - dt.timedelta(days=_ICB_DIA_LIMITE)
    n = _indice(referencia.year, referencia.month) - 2
    return n // 12, n % 12 + 1


def _fim_do_trimestre(ano: int, tri: int) -> dt.date:
    mes = tri * 3
    proximo = dt.date(ano + mes // 12, mes % 12 + 1, 1)
    return proximo - dt.timedelta(days=1)


def trimestre_esperado(hoje: dt.date) -> tuple[int, int]:
    """O trimestre de demonstrações que a ANS já devia ter publicado em ``hoje``.

    O trimestre ``T`` sai até 100 dias depois do seu fim (135 no quarto, que a ANS leva
    mais tempo para fechar: 76 a 122 dias nas listagens de 2020 a 2026): 15/01/2027
    espera ``2026-T3`` e o ``2026-T4`` só é esperado a partir de 15/05/2027.
    """
    ano, tri = hoje.year, 4
    while True:
        prazo = _fim_do_trimestre(ano, tri) + dt.timedelta(days=_DC_DIAS_LIMITE[tri])
        if prazo <= hoje:
            return ano, tri
        tri -= 1
        if tri == 0:
            ano, tri = ano - 1, 4


def ano_esperado(hoje: dt.date) -> int:
    """O ano do NIP e do ressarcimento que a ANS já devia ter publicado em ``hoje``."""
    return hoje.year if hoje.month >= _ANUAL_MES_LIMITE else hoje.year - 1


def _ultimo(entradas: list[DatasetEntry]) -> tuple[int, ...]:
    return max(
        ((e.year or 0, e.month or e.quarter or 0) for e in entradas),
        default=(0, 0),
    )


# --- O relatório ------------------------------------------------------------------


@dataclass
class DiscoverReport:
    """Resultado de :func:`discover`.

    Attributes:
        known: Quantas entradas a listagem trouxe, em todos os grupos.
        novas: Entradas da listagem que o bruto local ainda não tem (só com ``output``
            que já tenha o grupo).
        sem_bruto: Grupos sem nenhum arquivo no bruto local (nada a comparar).
        pastas_novas: Pastas que o código não conhece (na raiz do PDA ou dentro de um
            conjunto).
        pastas_ausentes: Pastas coletadas que a raiz do PDA já não lista.
        nao_reconhecidos: Arquivos que nenhum padrão de nome reconhece (a ANS mudou o
            nome ou pôs arquivo novo).
        repetidos: Períodos com mais de um arquivo na pasta.
        incompletas: Competências do ICB com UFs a menos (ou a mais) que as demais.
        lacunas: Períodos inteiros que a listagem não traz entre o primeiro e o último
            do grupo (um mês do ICB, um trimestre das demonstrações, um ano do NIP ou
            do ressarcimento) e que não estão declarados como lacuna da fonte.
        atrasos: Períodos que a ANS já devia ter publicado e a listagem não traz.
        parados: Arquivos do ano corrente (NIP e ressarcimento) que a ANS não regrava há
            mais de 45 dias, a cadência mensal observada.
        avisos: O que impediu a conferência de continuidade de rodar por inteiro (a
            ``LACUNAS_DECLARADAS`` de um grupo inválida; entrada da listagem sem o mês
            ou o trimestre do período); a conferência segue sem esse trecho. Também o
            que pede a atenção de quem opera no ``benef-regiao``: a listagem sem dia e
            hora legíveis para o ZIP (o grupo fica de fora do relatório), o ZIP
            guardado com o nome antigo (sem data) ou fora do padrão, e o ZIP cuja
            janela anda para trás em relação à de um ZIP de data anterior.
    """

    known: int = 0
    novas: list[dict[str, Any]] = field(default_factory=list)
    sem_bruto: list[str] = field(default_factory=list)
    pastas_novas: list[str] = field(default_factory=list)
    pastas_ausentes: list[str] = field(default_factory=list)
    nao_reconhecidos: list[str] = field(default_factory=list)
    repetidos: list[str] = field(default_factory=list)
    incompletas: list[dict[str, Any]] = field(default_factory=list)
    lacunas: list[dict[str, Any]] = field(default_factory=list)
    atrasos: list[dict[str, Any]] = field(default_factory=list)
    parados: list[dict[str, Any]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        """Há algo novo, fora do padrão, incompleto ou atrasado."""
        return bool(
            self.novas
            or self.pastas_novas
            or self.pastas_ausentes
            or self.nao_reconhecidos
            or self.repetidos
            or self.incompletas
            or self.lacunas
            or self.atrasos
            or self.parados
            or bool(self.avisos)
        )

    def to_dict(self) -> dict[str, Any]:
        """O relatório como dict serializável."""
        dados = asdict(self)
        dados["has_changes"] = self.has_changes
        return dados


def _bruto_local(output: Path, grupo: str) -> set[str] | None:
    """Os ids dos arquivos brutos do grupo, ou ``None`` se não há bruto do grupo."""
    pasta = output / grupo
    if not pasta.is_dir():
        return None
    ids = {
        file_key(p.name)
        for p in pasta.iterdir()
        if p.is_file()
        and not p.name.startswith(".")
        and not p.name.endswith((".manifest.json", ".tmp"))
    }
    return ids or None


def _zips_do_bruto(output: Path) -> list[Path]:
    """Os ZIPs regionais guardados no bruto local (sem manifestos, restos e ocultos)."""
    pasta = output / GRUPO_REGIAO
    if not pasta.is_dir():
        return []
    return sorted(
        p
        for p in pasta.iterdir()
        if p.is_file()
        and not p.name.startswith(".")
        and not p.name.endswith((".manifest.json", ".tmp"))
    )


def _icb_incompletas(entradas: list[DatasetEntry]) -> list[dict[str, Any]]:
    """Meses do ICB cujo conjunto de UFs difere do da maioria dos meses."""
    por_mes: dict[tuple[int, int], set[str]] = defaultdict(set)
    for e in entradas:
        por_mes[(e.year or 0, e.month or 0)].add(e.uf or "")
    if not por_mes:
        return []
    contagem: dict[frozenset[str], int] = defaultdict(int)
    for ufs in por_mes.values():
        contagem[frozenset(ufs)] += 1
    referencia = max(contagem, key=lambda ufs: (contagem[ufs], len(ufs)))
    achados = []
    for (ano, mes), ufs in sorted(por_mes.items()):
        if frozenset(ufs) != referencia:
            achados.append(
                {
                    "competencia": f"{ano}-{mes:02d}",
                    "faltam": sorted(referencia - ufs),
                    "a_mais": sorted(ufs - referencia),
                }
            )
    return achados


def _periodo_da_entrada(grupo: str, e: DatasetEntry) -> int | None:
    """O número de ordem do período da entrada; ``None`` se o ano ou o mês/trimestre
    que a série exige faltar (a entrada não entra na conta de continuidade).
    """
    serie = SERIES[grupo]
    if e.year is None:
        return None
    if serie.passo == "ano":
        return serie.indice(e.year)
    sub = e.month if serie.passo == "mes" else e.quarter
    if sub is None:
        return None
    return serie.indice(e.year, sub)


def _lacunas(por_grupo: dict[str, Achados], avisos: list[str]) -> list[dict[str, Any]]:
    """Períodos inteiros ausentes da listagem, entre o primeiro e o último do grupo.

    O que impede a conta (entrada sem período, ``LACUNAS_DECLARADAS`` inválida) vai
    para ``avisos``, sem derrubar o ``discover``.
    """
    achados: list[dict[str, Any]] = []
    for grupo, serie in SERIES.items():
        entradas = por_grupo.get(grupo, Achados()).entradas
        if grupo == GRUPO_REGIAO or not entradas:
            continue
        periodos: set[int] = set()
        for e in entradas:
            periodo = _periodo_da_entrada(grupo, e)
            if periodo is None:
                avisos.append(
                    f"{grupo}: a entrada {e.id} não traz o período inteiro (ano e "
                    "mês ou trimestre); fica fora da conferência de continuidade"
                )
            else:
                periodos.add(periodo)
        try:
            faltam = verificar(
                periodos, serie, LACUNAS_DECLARADAS.get(grupo, ())
            ).ausentes
        except ValueError as exc:
            avisos.append(f"{grupo}: lacunas declaradas inválidas: {exc}")
            continue
        if faltam:
            achados.append(
                {
                    "group": grupo,
                    "ausentes": [serie.rotulo(i) for i in faltam],
                    "faixas": faixas(faltam, serie),
                }
            )
    return achados


def _atrasos(por_grupo: dict[str, Achados], hoje: dt.date) -> list[dict[str, Any]]:
    atrasos: list[dict[str, Any]] = []
    esperado_icb = competencia_icb_esperada(hoje)
    ultimo_icb = _ultimo(por_grupo.get(GRUPO_ICB, Achados()).entradas)
    if ultimo_icb < esperado_icb:
        atrasos.append(
            {
                "group": GRUPO_ICB,
                "esperado": f"{esperado_icb[0]}-{esperado_icb[1]:02d}",
                "ultimo": _rotulo(ultimo_icb, "-{:02d}"),
            }
        )
    esperado_dc = trimestre_esperado(hoje)
    ultimo_dc = _ultimo(por_grupo.get(GRUPO_CONTABEIS, Achados()).entradas)
    if ultimo_dc < esperado_dc:
        atrasos.append(
            {
                "group": GRUPO_CONTABEIS,
                "esperado": f"{esperado_dc[0]}-T{esperado_dc[1]}",
                "ultimo": _rotulo(ultimo_dc, "-T{}"),
            }
        )
    for grupo in (GRUPO_NIP, GRUPO_RESSARCIMENTO):
        ultimo = _ultimo(por_grupo.get(grupo, Achados()).entradas)[0]
        if ultimo < ano_esperado(hoje):
            atrasos.append(
                {
                    "group": grupo,
                    "esperado": str(ano_esperado(hoje)),
                    "ultimo": str(ultimo) if ultimo else None,
                }
            )
    return atrasos


def _parados(por_grupo: dict[str, Achados], hoje: dt.date) -> list[dict[str, Any]]:
    """O arquivo do ano corrente do NIP e do ressarcimento sem regravação há tempo
    demais.

    A ANS os regrava todo mês (``HC_2026.csv`` em 06/12/2026 e o NIP de 2026 em
    07/12/2026, com dados até o fim de novembro). Um arquivo do ano corrente parado há
    mais de 45 dias já perdeu um ciclo. O arquivo do ano que ainda não saiu (janeiro)
    não entra aqui: é o ``atrasos`` que o cobra, a partir de abril.
    """
    parados: list[dict[str, Any]] = []
    for grupo in (GRUPO_NIP, GRUPO_RESSARCIMENTO):
        achados = por_grupo.get(grupo)
        if achados is None:
            continue
        for entrada in achados.entradas:
            modificado = achados.modificados.get(entrada.id)
            if entrada.year != hoje.year or not modificado:
                continue
            dias = (
                hoje - dt.datetime.strptime(modificado[:10], "%Y-%m-%d").date()
            ).days
            if dias > _ANUAL_DIAS_PARADO:
                parados.append(
                    {
                        "group": grupo,
                        "id": entrada.id,
                        "modificado": modificado[:10],
                        "dias": dias,
                    }
                )
    return parados


def _rotulo(periodo: tuple[int, ...], formato: str) -> str | None:
    return f"{periodo[0]}{formato.format(periodo[1])}" if periodo[0] else None


def _conferir_raiz(client: Any, base: str, relatorio: DiscoverReport) -> None:
    pastas = {item.nome.rstrip("/") for item in listar(client, base) if item.diretorio}
    relatorio.pastas_novas.extend(sorted(pastas - PASTAS_DO_PDA))
    relatorio.pastas_ausentes.extend(sorted(set(PASTAS.values()) - pastas))


def discover(
    client: Any,
    *,
    output: Path | str | None = None,
    hoje: dt.date | None = None,
    base: str = BASE_PDA,
    grupos: tuple[str, ...] = GRUPOS_ICB,
) -> DiscoverReport:
    """Compara a listagem do servidor com o código, o relógio e o bruto local.

    Args:
        client: Cliente HTTP (``default_client()`` do SDK).
        output: Raiz do bruto local; com ela, as entradas ainda não coletadas viram
            ``novas``. Sem ela, nada se compara com o disco.
        hoje: A data de referência dos alarmes de atraso (testes); padrão, hoje.
        base: Raiz do PDA (os testes apontam para um servidor falso).
        grupos: Os grupos a conferir.

    Raises:
        DescobertaError: Uma listagem não pôde ser lida.
    """
    hoje = hoje or dt.date.today()
    relatorio = DiscoverReport()
    _conferir_raiz(client, _base(base), relatorio)
    por_grupo: dict[str, Achados] = {}
    for grupo in grupos:
        try:
            achados = descobrir(client, grupo, base, exigir_entradas=False)
        except ListagemSemDataError as exc:
            # o ZIP regional sem dia e hora legíveis na listagem: o grupo fica de fora
            # do relatório, o resto segue
            relatorio.avisos.append(f"{grupo}: {exc}")
            continue
        por_grupo[grupo] = achados
        relatorio.known += len(achados.entradas)
        relatorio.nao_reconhecidos.extend(achados.nao_reconhecidos)
        relatorio.pastas_novas.extend(achados.pastas_novas)
        relatorio.repetidos.extend(achados.repetidos)
        if not achados.entradas:
            relatorio.pastas_ausentes.append(f"{PASTAS[grupo]} (sem arquivos)")
        if output is not None:
            local = _bruto_local(Path(output), grupo)
            if local is None:
                relatorio.sem_bruto.append(grupo)
                continue
            relatorio.novas.extend(
                {"group": grupo, "id": e.id, "url": e.url}
                for e in achados.entradas
                if e.id not in local
            )
            if grupo == GRUPO_REGIAO:
                relatorio.avisos.extend(avisos_do_bruto(_zips_do_bruto(Path(output))))
    relatorio.incompletas.extend(
        _icb_incompletas(por_grupo.get(GRUPO_ICB, Achados()).entradas)
    )
    relatorio.lacunas.extend(_lacunas(por_grupo, relatorio.avisos))
    relatorio.atrasos.extend(_atrasos(por_grupo, hoje))
    relatorio.parados.extend(_parados(por_grupo, hoje))
    return relatorio
