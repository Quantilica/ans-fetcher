"""Universal Hive Parquet Lake converter for ans-fetcher.

Sete datasets, um por pasta do bruto (relação 1:1, norma de identificadores) e um
contrato de colunas tipado por dataset (``contratos/<dataset_id>.columns.toml``):

========================  ======================================
=========================== dataset                   bruto
     partição
========================  ======================================
=========================== ``icb-beneficiarios``     ZIP por competência e UF
     ``competencia=``/``uf=`` ``operadoras-ativas``     CSV único (a Cadop de hoje)
            nenhuma (snapshot)
``operadoras-canceladas`` CSV único                               nenhuma (snapshot)
``demonstracoes-contabeis`` ZIP por trimestre
``ano=``/``trimestre=`` ``hc-ressarcimento``      CSV por ano
 ``ano=`` ``nip``                   CSV por ano                             ``ano=``
``benef-regiao``          um ZIP com um CSV por trimestre         ``competencia=``
========================  ======================================
===========================

A partição vem do **nome do arquivo bruto**
(``icb-beneficiarios_2026-10-ac@20261207.zip`` é ``competencia=2026-10/uf=AC``), não das
linhas: o ``LakeWriter`` só particiona pelo nome. No ``benef-regiao`` o ZIP traz um CSV
por trimestre e a partição vem do nome do membro (``tb_br_2512.csv`` é
``competencia=2025-12``), lido um membro por vez.

O Parquet é tipado (``quantilica.schema_version`` 2): o CSV é lido como texto e o
contrato converte (vírgula decimal, datas de três formatos, códigos com zeros à
esquerda). Uma coluna do CSV que o contrato não declara é erro, e o valor que não
converte derruba o arquivo acima da tolerância do contrato. Uma coluna que o arquivo não
traz (o ``saldo_inicial`` das demonstrações contábeis antes de 2021-T4) fica fora do
Parquet e listada em ``quantilica.missing_columns``.

A codificação das demonstrações contábeis é detectada por arquivo: UTF-8 até 2006 e
desde 2021-T4 (com exceções), Latin-1 de 2007 a 2021-T3. Os demais conjuntos são UTF-8.

No ``benef-regiao`` o ZIP só guarda os quatro trimestres mais recentes e a ANS o
regrava no mesmo nome. Cada ZIP recebido é um arquivo bruto próprio, com o dia e a hora
da listagem no nome lógico (``benef-regiao_2026-12-07_0922@20261207.zip``), e fica
guardado: o lake acumula o histórico. Cada trimestre é convertido do ZIP mais novo (pela
data e hora do nome) que o contém, entre todos os ZIPs vigentes (um por nome lógico),
então o lake reconstruído do zero é igual ao lake atualizado a cada ZIP novo. O Parquet
segue em ``ano=AAAA/mes=MM/benef-regiao.parquet`` (a chave de saída é fixa, não o nome
do ZIP). O nome antigo, sem data (``benef-regiao@20261207.zip``), ainda é aceito, com
aviso, como o ZIP mais antigo. Um trimestre que o lake tem e nenhum ZIP guardado traz é
erro do dataset. As demonstrações contábeis têm ainda uma conferência:
``data_referencia`` tem de ser o 1º dia do
trimestre da partição, ou o arquivo falha (uma grafia de data com dia e mês trocados
daria uma data válida e errada). O CEP da Cadop tem 8 dígitos; um CEP com menos de 7 é
truncado e vira nulo.

**Série contínua.** Os datasets de um arquivo por período (o ICB por mês, as
demonstrações contábeis por trimestre, o NIP e o ressarcimento por ano, o ZIP regional
por trimestre) não podem ter um período inteiro faltando entre o primeiro e o último do
bruto: o mês incompleto o conversor recusa, mas o mês **sem nenhum arquivo** não deixa
nada para recusar, e o lake sairia com o buraco, em silêncio. A conferência olha a série
inteira visível no bruto (não só o que mudou) e o buraco vira erro do dataset, com a
lista dos períodos ("meses inteiros ausentes do bruto: 2025-09 a 2026-01"). Um período
que a ANS nunca publicou é aceito só se declarado, com o motivo, em
``ans_fetcher.fontes.LACUNAS_DECLARADAS``. As pontas (períodos depois do último ou antes
do primeiro) o bruto sozinho não prova; o conversor as confere com o lake que já existe
sob ``lake_dir``: um período já publicado e sumido do bruto também é erro.

A idempotência do ``LakeWriter`` é por arquivo de origem (``sha256``): o ZIP regerado
com o mesmo conteúdo não reconverte. O que a ANS regera todo dia sem mudar o dado (a
Cadop) só produz um arquivo bruto novo, e um Parquet novo, se os bytes mudarem.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import tempfile
import zipfile
from collections.abc import Callable
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Any, cast

try:
    import polars as pl
    from quantilica.analytics.lake import (
        ConvertResult,
        DatasetSpec,
        GroupMember,
        LakeWriter,
        SpecLakeConverter,
        output_id,
        sha256_file,
    )
    from quantilica.analytics.lake_comum import load_packaged_contract, one_line
    from quantilica.analytics.lake_tipos import Conformed, TiposError, conform_polars
    from quantilica.analytics.schema import DataContract
    from quantilica.core.lake import (
        SCHEMA_VERSION,
        DatasetDescriptor,
        Planned,
        file_key,
        select_current,
    )
except ImportError as exc:
    raise ImportError(
        "ans_fetcher.lake requer o extra 'analysis': "
        "uv add 'ans-fetcher[analysis]' "
        "--index https://index.quantilica.com/simple/"
    ) from exc

from ans_fetcher import __version__
from ans_fetcher.continuidade import faixas, verificar
from ans_fetcher.fontes import LACUNAS_DECLARADAS, SERIES, UFS_DO_ICB
from ans_fetcher.regiao import (
    avisos_de_ordem,
    classificar,
    competencia_do_membro,
    conferir_hora_do_nome,
    membros_do_zip,
    ordem,
)

__all__ = [
    "DATASETS",
    "SOURCE_ID",
    "SPECS",
    "contrato",
    "converter",
    "particoes_do_nome",
]

SOURCE_ID = "ans"
CONTRACTS_PACKAGE = "ans_fetcher"

ICB = "icb-beneficiarios"
ATIVAS = "operadoras-ativas"
CANCELADAS = "operadoras-canceladas"
CONTABEIS = "demonstracoes-contabeis"
RESSARCIMENTO = "hc-ressarcimento"
NIP = "nip"
REGIAO = "benef-regiao"

Particao = dict[str, str | int | None]

_ICB = re.compile(r"^icb-beneficiarios_(?P<ano>\d{4})-(?P<mes>\d{2})-(?P<uf>[a-z]{2})$")

#: Coluna física do ICB que o conversor grava para cada membro do grupo: a UF do ZIP de
#: origem (``AC``... e ``XX``). É a coluna de membro do agrupamento; a coluna de
#: dado ``sigla_uf`` é a do CSV e vale o mesmo.
COLUNA_UF_ARQUIVO = "sigla_uf_arquivo"
#: Sobe quando muda o que o conversor grava no grupo do ICB sem mudar o contrato.
ICB_CONVERTER_VERSION = "1"
_TRIMESTRE = re.compile(r"^demonstracoes-contabeis_(?P<ano>\d{4})-T(?P<tri>[1-4])$")
_ANO = re.compile(r"^(?:hc-ressarcimento|nip)_(?P<ano>\d{4})$")


def contrato(dataset_id: str) -> DataContract:
    """Contrato de colunas empacotado de ``dataset_id`` (em cache).

    Raises:
        FileNotFoundError: O dataset não tem contrato empacotado.
        ContratoInvalido: O contrato quebra as regras de um contrato tipado.
    """
    return load_packaged_contract(CONTRACTS_PACKAGE, dataset_id)


def _achar(padrao: re.Pattern[str], path: Path) -> re.Match[str]:
    achado = padrao.match(file_key(path))
    if achado is None:
        raise ValueError(f"o nome {path.name} não segue a convenção do bruto")
    return achado


def _particao_do_grupo(path: Path) -> Particao:
    raise ValueError(
        f"{path.name}: a partição do ICB vem do grupo do mês, não do arquivo; "
        "converta por converter.convert()"
    )


def _particoes_trimestre(path: Path) -> Particao:
    """``demonstracoes-contabeis_2026-T3@...zip`` -> ``ano=2026``, ``trimestre=T3``."""
    a = _achar(_TRIMESTRE, path)
    return {"ano": int(a["ano"]), "trimestre": f"T{a['tri']}"}


def _particoes_ano(path: Path) -> Particao:
    """``nip_2026@...csv`` e ``hc-ressarcimento_2026@...csv`` -> ``ano=2026``."""
    return {"ano": int(_achar(_ANO, path)["ano"])}


def _sem_particao(_path: Path) -> Particao:
    return {}


def _particao_do_membro(path: Path) -> Particao:
    raise ValueError(
        f"{path.name}: a partição de {REGIAO} vem do membro do ZIP, não do arquivo; "
        "converta por converter.convert()"
    )


def particoes_do_nome(dataset_id: str, path: Path) -> Particao:
    """A partição do arquivo bruto ``path`` do dataset ``dataset_id``, pelo nome."""
    return SPECS[dataset_id].partitions_from(path)


def _spec(
    dataset_id: str,
    chaves: tuple[str, ...],
    particao: Callable[[Path], Particao],
    **opcoes: Any,
) -> DatasetSpec:
    base: dict[str, Any] = {
        "encoding": "utf-8",
        "separator": ";",
        "decimal_comma": False,
        "contract": partial(contrato, dataset_id),
        "fallback": False,
        # Dialeto fixo: aspas duplas, escapadas por aspas duplas. A detecção
        # automática do DuckDB pode escolher ``'`` como escape e perder o apóstrofo de
        # nomes como ``D'Oeste``; declarado, o conversor não depende dela.
        "quote": '"',
        "escape": '"',
    }
    return DatasetSpec(dataset_id, chaves, particao, **{**base, **opcoes})


SPECS: dict[str, DatasetSpec] = {
    ICB: _spec(ICB, ("ano", "mes"), _particao_do_grupo, members="*.csv"),
    ATIVAS: _spec(ATIVAS, (), _sem_particao),
    CANCELADAS: _spec(CANCELADAS, (), _sem_particao),
    # Codificação por arquivo (UTF-8 ou Latin-1): ``detect`` com o plano B do Latin-1.
    CONTABEIS: _spec(
        CONTABEIS,
        ("ano", "trimestre"),
        _particoes_trimestre,
        members="*.csv",
        encoding="detect",
        fallback=True,
        decimal_comma=True,
    ),
    RESSARCIMENTO: _spec(
        RESSARCIMENTO, ("ano",), _particoes_ano, decimal_comma=True, encoding="detect"
    ),
    NIP: _spec(NIP, ("ano",), _particoes_ano),
    REGIAO: _spec(REGIAO, ("ano", "mes"), _particao_do_membro, members="*.csv"),
}

DATASETS = tuple(SPECS)

_SUFIXOS_BRUTO = frozenset({".csv", ".zip"})


def _glob_exato(nome: str) -> str:
    """O nome do membro como glob de ``fnmatch`` que casa só ele."""
    return "".join(f"[{c}]" if c in "*?[" else c for c in nome)


def _arquivos(pasta: Path) -> list[Path]:
    """Os brutos de dados do dataset (sem manifestos, restos e arquivos ocultos)."""
    if not pasta.is_dir():
        return []
    return sorted(
        p
        for p in pasta.iterdir()
        if p.is_file()
        and p.suffix.lower() in _SUFIXOS_BRUTO
        and not p.name.endswith((".manifest.json", ".tmp"))
        and not p.name.startswith(".")
    )


def _carimbar_esquema(
    dataset_dir: Path,
    contract: DataContract | None = None,
    converter: str | None = None,
) -> None:
    """``schema_version`` e o contrato no ``_dataset.json``, também se tudo foi pulado.

    O ``write_group`` não grava o contrato nem o conversor no descritor; o conversor do
    ICB os põe aqui.
    """
    try:
        descritor = DatasetDescriptor.load(dataset_dir)
    except (OSError, ValueError):
        return
    antes = descritor.to_dict()
    descritor.schema_version = SCHEMA_VERSION
    if contract is not None:
        descritor.contract_id = contract.dataset_id
        descritor.contract_version = contract.version
    if converter is not None:
        descritor.converter = converter
    if antes != descritor.to_dict():
        descritor.save(dataset_dir)


def _nunca_lida() -> pl.LazyFrame:
    raise AssertionError("membro lido durante a checagem de grupo em dia")


def _pasta_de_trabalho(lake_dir: Path) -> Path:
    """Onde extrair o CSV de um ZIP: ``QUANTILICA_LAKE_SCRATCH``, ou o próprio lake."""
    base = os.environ.get("QUANTILICA_LAKE_SCRATCH")
    pasta = Path(base) if base else lake_dir
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _grupos_icb(
    raiz: Path, resultado: ConvertResult
) -> dict[tuple[int, int], dict[str, Path]]:
    """Os ZIPs vigentes do ICB por mês e UF: ``(ano, mes) -> {UF: ZIP}``."""
    meses: dict[tuple[int, int], dict[str, Path]] = {}
    for zip_path in cast("list[Path]", select_current(_arquivos(raiz / ICB))):
        achado = _ICB.match(file_key(zip_path))
        if achado is None:
            resultado.errors.append(
                f"{zip_path.name}: o nome não segue a convenção do bruto"
            )
            continue
        mes = meses.setdefault((int(achado["ano"]), int(achado["mes"])), {})
        mes[achado["uf"].upper()] = zip_path
    return meses


def _membro_icb(
    zip_path: Path,
    uf: str,
    contract: DataContract | None,
    pilha: ExitStack,
    trabalho: Path,
) -> GroupMember:
    """O ZIP de uma UF já tipado pelo contrato, como membro do grupo do mês.

    O CSV é extraído para a pasta de trabalho, lido como texto em fluxo, tipado pelo
    contrato e gravado como Parquet temporário; o CSV é apagado em seguida, então só um
    CSV está em disco por vez. O Parquet tipado vive na ``pilha`` até o grupo ser
    gravado.
    """
    if contract is None:
        raise ValueError(f"{ICB}: sem contrato de colunas")
    pasta = Path(
        pilha.enter_context(
            tempfile.TemporaryDirectory(prefix=".ans-icb-", dir=trabalho)
        )
    )
    with zipfile.ZipFile(zip_path) as zf:
        nomes = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(nomes) != 1:
            raise ValueError(
                f"{zip_path.name}: esperava 1 CSV no ZIP, achei {len(nomes)}"
            )
        csv = Path(zf.extract(nomes[0], pasta))
    lazy = pl.scan_csv(
        csv, separator=";", quote_char='"', infer_schema=False, encoding="utf8"
    )
    try:
        conforme: Conformed = conform_polars(
            lazy, contract, partition_keys=("ano", "mes", COLUNA_UF_ARQUIVO)
        )
    except TiposError as exc:
        raise ValueError(f"{zip_path.name}: {exc}") from exc
    if not isinstance(
        conforme.data, pl.LazyFrame
    ):  # pragma: no cover - lazy entra, lazy sai
        raise TypeError("o ICB é tipado em fluxo")
    tipado = pasta / "tipado.parquet"
    conforme.data.sink_parquet(tipado)
    csv.unlink()
    return GroupMember(
        zip_path,
        tipado,
        key=file_key(zip_path),
        sha256=sha256_file(zip_path),
        columns={COLUNA_UF_ARQUIVO: uf},
        contract=contract,
        cast_nulls=conforme.cast_nulls,
        cast_report=conforme.cast_report,
        missing_columns=conforme.missing,
    )


def _membros_regiao(
    raiz: Path, resultado: ConvertResult | None = None
) -> tuple[dict[str, tuple[Path, str]], list[Path], dict[Path, list[str]]]:
    """Os trimestres do ``benef-regiao`` e o ZIP de onde cada um se converte.

    Varre todos os ZIPs vigentes do bruto (um por nome lógico), do mais antigo ao mais
    novo: o trimestre fica com o membro do ZIP mais novo que o contém. Devolve também
    os ZIPs que fornecem pelo menos um trimestre (os demais, com todos os trimestres já
    em ZIP mais novo, são versões superadas) e, por ZIP, as competências de **todos** os
    membros dele (as saídas que o ZIP pode gerar, tenha ou não vencido o trimestre).
    ZIP ilegível vai para ``resultado`` como erro; o membro do ZIP mais novo (pela ordem
    do nome) que não segue o nome ``tb_br_AAMM.csv`` também é erro do dataset (o ZIP
    regional só traz tabelas, e o trimestre de um nome fora do padrão sumiria do lake).
    """
    escolhidos: dict[str, tuple[Path, str]] = {}
    do_zip: dict[Path, list[str]] = {}
    zips, erros, avisos = classificar(_arquivos(raiz / REGIAO))
    if resultado is not None:
        resultado.errors.extend(erros)
        resultado.warnings.extend(avisos)
        for zip_path in zips:
            conferencia = conferir_hora_do_nome(zip_path)
            if conferencia is not None:
                nivel, texto = conferencia
                (resultado.errors if nivel == "erro" else resultado.warnings).append(
                    texto
                )
    for zip_path in zips:
        try:
            nomes = membros_do_zip(zip_path)
        except (OSError, zipfile.BadZipFile) as exc:
            if resultado is not None:
                resultado.errors.append(f"{zip_path.name}: ZIP ilegível: {exc}")
            continue
        for nome in sorted(nomes):
            competencia = competencia_do_membro(nome)
            if competencia is None:
                if resultado is not None and zip_path == zips[-1]:
                    resultado.errors.append(
                        f"{zip_path.name}: membro {nome} não segue o nome "
                        "tb_br_AAMM.csv: o trimestre dele ficaria fora do lake sem "
                        "sinal; confira o ZIP e o padrão de nome antes de publicar"
                    )
                continue
            escolhidos[competencia] = (zip_path, nome)
            do_zip.setdefault(zip_path, []).append(competencia)
    if resultado is not None:
        resultado.warnings.extend(avisos_de_ordem(do_zip))
    usados = sorted({zip_path for zip_path, _ in escolhidos.values()}, key=ordem)
    return escolhidos, usados, do_zip


def _saidas_da_regiao(competencias: list[str]) -> list[str]:
    """As saídas que o ZIP regional declara no rodapé de cada Parquet que grava.

    Um ZIP vira **um Parquet por trimestre** (``ano=AAAA/mes=MM/benef-regiao.parquet``),
    todos com o mesmo bruto de origem. Sem a declaração, a auditoria vê uma origem em
    vários lugares e acusa ``versao_duplicada``; com ela (``origin_outputs``), confere
    cada Parquet contra as saídas do ZIP e cada saída em um só lugar. Vale a **união**
    dos membros do ZIP, e não só dos trimestres que ele ganhou: o trimestre que um ZIP
    mais novo assumiu continua sendo uma saída que este ZIP poderia gerar, e a
    declaração dos Parquets que ele manteve não muda a cada ZIP novo (o que
    reconverteria o lake à toa). A chave de saída é fixa (``benef-regiao``), a mesma em
    todos os ZIPs: o nome do ZIP não entra.
    """
    return sorted(
        output_id({"ano": int(c[:4]), "mes": c[5:]}, REGIAO) for c in set(competencias)
    )


#: Os Parquets de uma saída: ``benef-regiao.parquet`` ou as partes ``benef-regiao-NNN``
#: (o escritor divide a saída quando pedem ``max_part_bytes``).
_PARTE_REGIAO = re.compile(rf"^{REGIAO}(?:-\d{{3}})?\.parquet$")


def _conferir_avulsos(
    lake_dir: Path, dataset_dir: Path, resultado: ConvertResult
) -> None:
    """Erro do dataset para todo Parquet do ``benef-regiao`` que não é a saída esperada.

    A saída de um trimestre é ``benef-regiao.parquet`` (ou as partes
    ``benef-regiao-NNN.parquet``). Um Parquet a mais na partição (o que um conversor de
    outra versão gravou com o nome do ZIP, por exemplo) duplicaria as linhas do
    trimestre e passaria na auditoria como saída publicável. O conversor não apaga o
    que não gravou: acusa o caminho e deixa a remoção a quem opera.
    """
    for parquet in sorted(dataset_dir.glob("ano=*/mes=*/*.parquet")):
        if _PARTE_REGIAO.match(parquet.name):
            continue
        resultado.errors.append(
            f"{REGIAO}: Parquet avulso em {parquet.relative_to(lake_dir).as_posix()}: "
            f"a saída de cada trimestre é {REGIAO}.parquet (ou as partes "
            f"{REGIAO}-NNN.parquet), e um arquivo a mais duplica as linhas dele; "
            "remova o arquivo avulso e converta de novo (o conversor não apaga o que "
            "não gravou)"
        )


def _origem_difere(dataset_dir: Path, competencia: str, zip_nome: str) -> bool:
    """O Parquet do trimestre já existe e algum rodapé cita outro ZIP como origem.

    Com a chave de saída fixa, o conversor pula o Parquet que já tem o ``sha256`` do
    ZIP; o ZIP renomeado (o mesmo conteúdo sob outro nome) ou o mais novo que regravou
    o mesmo conteúdo seria pulado e o rodapé ficaria com um nome que já não é o do
    bruto vigente. Quem chama reconverte esse trimestre. Vale o rodapé de todas as
    partes da saída.
    """
    pasta = dataset_dir / f"ano={competencia[:4]}" / f"mes={competencia[5:]}"
    if not pasta.is_dir():
        return False
    for parquet in sorted(pasta.glob("*.parquet")):
        if not _PARTE_REGIAO.match(parquet.name):
            continue
        try:
            meta = pl.read_parquet_metadata(parquet)
        except Exception:  # noqa: BLE001 - ilegível: o escritor decide (e reconverte)
            continue
        origem = meta.get("quantilica.origin_file")
        if origem is not None and origem != zip_nome:
            return True
    return False


def _conferir_trimestres(raiz: Path, lake_dir: Path, resultado: ConvertResult) -> None:
    """Confere que ``data_referencia`` cai no 1º dia do trimestre da partição.

    O CSV das demonstrações escreve a data de três jeitos (``AAAA-MM-DD``,
    ``DD/MM/AAAA`` e ``AAAA/MM/DD``); uma grafia que o contrato leia com o dia e o mês
    trocados daria uma data válida e errada. O arquivo que viola não fica no lake: o
    Parquet é apagado e o erro entra no resultado.
    """
    arquivos = cast("list[Path]", select_current(_arquivos(raiz / CONTABEIS)))
    for path in arquivos:
        try:
            particao = _particoes_trimestre(path)
        except ValueError:
            continue
        ano, tri = int(particao["ano"] or 0), int(str(particao["trimestre"])[1:])
        esperado = dt.date(ano, (tri - 1) * 3 + 1, 1)
        parquet = (
            lake_dir
            / SOURCE_ID
            / CONTABEIS
            / f"ano={ano}"
            / f"trimestre=T{tri}"
            / f"{file_key(path)}.parquet"
        )
        if not parquet.is_file():
            continue
        coluna = pl.read_parquet(parquet, columns=["data_referencia"])[
            "data_referencia"
        ]
        menor, maior = coluna.min(), coluna.max()
        if menor != esperado or maior != esperado:
            parquet.unlink()
            if resultado.converted:
                resultado.converted -= 1
            resultado.errors.append(
                f"{path.name}: data_referencia de {menor} a {maior}, esperado "
                f"{esperado} (1º dia de T{tri}/{ano}): grafia de data trocada?"
            )


def _periodos_do_bruto(raiz: Path, dataset: str) -> set[int] | None:
    """Os períodos que o bruto de ``dataset`` traz, pelos nomes; ``None`` sem série.

    Lê só os nomes (a versão não importa: o período é o mesmo em qualquer carimbo). O
    nome que não segue a convenção fica de fora: quem o acusa é a conversão.
    """
    serie = SERIES.get(dataset)
    if serie is None:
        return None
    if dataset == REGIAO:
        competencias, _, _ = _membros_regiao(raiz)
        return {
            serie.indice(int(c[:4]), (int(c[5:]) - 1) // 3 + 1) for c in competencias
        }
    padrao = {ICB: _ICB, CONTABEIS: _TRIMESTRE}.get(dataset, _ANO)
    periodos: set[int] = set()
    for path in _arquivos(raiz / dataset):
        achado = padrao.match(file_key(path))
        if achado is None:
            continue
        sub = achado.groupdict().get("mes") or achado.groupdict().get("tri") or "0"
        periodos.add(serie.indice(int(achado["ano"]), int(sub)))
    return periodos


#: Como a partição de cada dataset de série aparece no lake: o nível ``ano=`` e, abaixo
#: dele, a pasta do mês ou do trimestre (nenhuma, no dataset anual).
_PASTA_DO_PERIODO = {
    ICB: re.compile(r"^mes=(?P<sub>\d{2})$"),
    REGIAO: re.compile(r"^mes=(?P<sub>\d{2})$"),
    CONTABEIS: re.compile(r"^trimestre=T(?P<sub>[1-4])$"),
}


def _periodos_do_lake(dataset_dir: Path, dataset: str) -> set[int]:
    """Os períodos que o lake já tem em ``dataset_dir`` (pasta com ao menos um Parquet).

    Os datasets de série cuja pasta do lake repete o período. No ``benef-regiao`` a
    pasta ``mes=`` é o mês do trimestre (``mes=12`` é o 4º), convertido aqui para a
    série trimestral.
    """
    serie = SERIES[dataset]
    abaixo = _PASTA_DO_PERIODO.get(dataset)
    periodos: set[int] = set()
    if not dataset_dir.is_dir():
        return periodos
    for pasta_ano in dataset_dir.glob("ano=*"):
        ano = pasta_ano.name.removeprefix("ano=")
        if not ano.isdigit() or not pasta_ano.is_dir():
            continue
        if abaixo is None:
            if any(pasta_ano.glob("*.parquet")):
                periodos.add(serie.indice(int(ano)))
            continue
        for sub in pasta_ano.iterdir():
            achado = abaixo.match(sub.name)
            if achado and sub.is_dir() and any(sub.glob("*.parquet")):
                numero = int(achado["sub"])
                if dataset == REGIAO:
                    numero = (numero - 1) // 3 + 1
                periodos.add(serie.indice(int(ano), numero))
    return periodos


def _conferir_continuidade(
    lake_dir: Path,
    dataset: str,
    presentes: set[int],
    resultado: ConvertResult,
) -> None:
    """Erro do dataset se falta um período inteiro no meio da série do bruto, ou se o
    lake já publicado tem um período que o bruto não traz mais.

    A série é toda a que o bruto mostra, não só os arquivos novos: a conversão
    incremental pula o que não mudou, mas esta conferência não. Com ``presentes`` vazio
    (o bruto do dataset sumiu por inteiro) só roda a conferência do lake: se ele já tem
    períodos, é erro; na primeira carga (lake vazio) não há o que acusar.
    """
    serie = SERIES[dataset]
    lacunas = LACUNAS_DECLARADAS.get(dataset, ())
    try:
        achado = verificar(presentes, serie, lacunas)
    except ValueError as exc:
        resultado.errors.append(f"{dataset}: lacunas declaradas inválidas: {exc}")
        return
    for lacuna in achado.obsoletas:
        intervalo = f"{lacuna.inicio} a {lacuna.fim}" if lacuna.fim else lacuna.inicio
        resultado.warnings.append(
            f"{dataset}: a lacuna declarada {intervalo} ({lacuna.motivo}) tem período "
            "que existe no bruto; revise LACUNAS_DECLARADAS"
        )
    if achado.primeiro is None or achado.ultimo is None:
        de_a = "o bruto não traz nenhum período"
    else:
        de_a = f"o bruto vai de {serie.rotulo(achado.primeiro)} a "
        de_a += serie.rotulo(achado.ultimo)
    if achado.ausentes:
        resultado.errors.append(
            f"{dataset}: {serie.plural} inteiros ausentes do bruto: "
            f"{faixas(achado.ausentes, serie)} ({de_a}); o dataset não "
            "deve ser publicado com lacuna: confira se a coleta trouxe todos os "
            "arquivos do período e se eles chegaram a esta pasta (ou, se a ANS nunca "
            "os publicou, declare a lacuna em LACUNAS_DECLARADAS, com o motivo)"
        )
    aceitas = {
        i
        for lacuna in lacunas
        for i in range(
            serie.ler(lacuna.inicio), serie.ler(lacuna.fim or lacuna.inicio) + 1
        )
    }
    sumidos = (
        _periodos_do_lake(lake_dir / SOURCE_ID / dataset, dataset)
        - presentes
        - set(achado.ausentes)
        - aceitas
    )
    if sumidos:
        causa = (
            "nenhum ZIP regional guardado traz esses trimestres (um ZIP foi removido "
            "do bruto?); "
            if dataset == REGIAO
            else ""
        )
        resultado.errors.append(
            f"{dataset}: {serie.plural} que o lake já tem e o bruto não traz mais: "
            f"{faixas(sumidos, serie)} ({de_a}); {causa}o bruto está "
            "incompleto, e não se publica por cima do que já estava no lake"
        )


class AnsLakeConverter(SpecLakeConverter):
    """Conversor por especificação: um arquivo por vez, o ZIP regional por membro."""

    def convert(
        self,
        input_dir: Path | str,
        lake_dir: Path | str,
        *,
        datasets: list[str] | None = None,
        force: bool = False,
        if_converter_older: bool | None = None,
    ) -> ConvertResult:
        """Converte a versão vigente de cada arquivo bruto para o lake.

        ``datasets`` aceita os sete ids; sem ele, todos.
        """
        pedidos = list(SPECS) if datasets is None else datasets
        resultado = super().convert(
            input_dir,
            lake_dir,
            datasets=[d for d in pedidos if d in SPECS and d not in (ICB, REGIAO)],
            force=force,
            if_converter_older=if_converter_older,
        )
        resultado.errors.extend(
            f"dataset desconhecido: {d}" for d in pedidos if d not in SPECS
        )
        for dataset in pedidos:
            presentes = _periodos_do_bruto(Path(input_dir), dataset)
            if presentes is not None:
                _conferir_continuidade(Path(lake_dir), dataset, presentes, resultado)
        if ICB in pedidos:
            self._converter_icb(
                Path(input_dir), Path(lake_dir), resultado, force, if_converter_older
            )
        if CONTABEIS in pedidos:
            _conferir_trimestres(Path(input_dir), Path(lake_dir), resultado)
        if REGIAO in pedidos:
            self._converter_regiao(
                Path(input_dir), Path(lake_dir), resultado, force, if_converter_older
            )
        return resultado

    def _converter_icb(
        self,
        raiz: Path,
        lake_dir: Path,
        resultado: ConvertResult,
        force: bool,
        if_converter_older: bool | None,
    ) -> None:
        """Um Parquet por mês (``ano=/mes=``) com as 28 UFs, via ``write_group``.

        Pela regra de agrupamento de partições, as UFs do mesmo mês vão num só arquivo
        (``icb-beneficiarios_AAAA-MM.parquet``), com a UF do ZIP de origem na coluna
        ``sigla_uf_arquivo``, a proveniência de cada ZIP em ``quantilica.members`` e o
        nome do bruto em ``_origem``. O mês que o lake já tem com os mesmos ZIPs e o
        mesmo contrato é pulado sem decodificar nada; um ZIP novo ou regravado refaz o
        mês inteiro, e só ele.

        **Mês incompleto não é gravado.** Com menos UFs que as 28 do ICB o grupo sairia
        com menos beneficiários que o mês tem, e quem lesse o lake não teria sinal.
        Então o mês fica de fora e vira erro com as UFs que faltam; se o lake já tem o
        mês completo, ele fica como está (nada é regravado nem apagado) e o erro diz
        o que sumiu do bruto. Quando a UF atrasada chega, o mês se completa e o grupo é
        gravado.
        """
        meses = _grupos_icb(raiz, resultado)
        if not meses:
            return
        spec = self.specs[ICB]
        try:
            contract = spec.resolved_contract()
        except Exception as exc:  # noqa: BLE001 - o contrato inválido é erro do dataset
            resultado.errors.append(f"{ICB}: contrato: {one_line(exc)}")
            return
        writer = LakeWriter(
            lake_dir / self.source_id / ICB,
            DatasetDescriptor(
                source_id=self.source_id,
                dataset_id=ICB,
                alias=spec.alias,
                partition_keys=list(spec.partition_keys),
                partition_types=spec.partition_types,
                schema_version=SCHEMA_VERSION,
            ),
            force=force,
            converter_revision=self.revision,
            if_converter_older=if_converter_older,
        )
        gravou = False
        with writer.session():
            for (ano, mes), por_uf in sorted(meses.items()):
                gravou |= self._converter_mes_icb(
                    writer, contract, lake_dir, ano, mes, por_uf, resultado
                )
        if gravou:
            _carimbar_esquema(
                writer.dataset_dir, contract, f"ans-fetcher {self.version}"
            )

    def _converter_mes_icb(  # noqa: PLR0913
        self,
        writer: LakeWriter,
        contract: DataContract | None,
        lake_dir: Path,
        ano: int,
        mes: int,
        por_uf: dict[str, Path],
        resultado: ConvertResult,
    ) -> bool:
        grupo = f"{ICB}_{ano:04d}-{mes:02d}"
        faltam = sorted(UFS_DO_ICB - set(por_uf))
        if faltam:
            resultado.errors.append(
                f"{grupo}: mês incompleto no bruto, faltam {len(faltam)} UF(s) "
                f"({', '.join(faltam)}); o mês não foi gravado nem regravado"
            )
            return False
        opcoes: dict[str, Any] = {
            "partitions": {"ano": ano, "mes": f"{mes:02d}"},
            "contract_version": contract.version if contract else None,
            "converter_version": ICB_CONVERTER_VERSION,
            "prune": True,
        }
        leves = [
            GroupMember(
                zip_path,
                _nunca_lida,
                key=file_key(zip_path),
                sha256=sha256_file(zip_path),
                columns={COLUNA_UF_ARQUIVO: uf},
                contract=contract,
            )
            for uf, zip_path in sorted(por_uf.items())
        ]
        try:
            if writer.is_current_group(grupo, leves, **opcoes):
                resultado.skipped += len(leves)
                return True
            with ExitStack() as pilha:
                trabalho = _pasta_de_trabalho(lake_dir)
                membros = [
                    _membro_icb(zip_path, uf, contract, pilha, trabalho)
                    for uf, zip_path in sorted(por_uf.items())
                ]
                gravado = writer.write_group(
                    grupo,
                    membros,
                    converter=f"ans-fetcher {self.version}",
                    sort_by=[COLUNA_UF_ARQUIVO, "_origem"],
                    **opcoes,
                )
        except Exception as exc:  # noqa: BLE001 - um mês ruim não derruba os outros
            resultado.errors.append(f"{grupo}: {one_line(exc)}")
            return False
        resultado.converted += len(gravado.written)
        resultado.skipped += len(gravado.kept)
        return True

    def _converter_regiao(
        self,
        raiz: Path,
        lake_dir: Path,
        resultado: ConvertResult,
        force: bool,
        if_converter_older: bool | None,
    ) -> None:
        """Converte cada trimestre do ZIP mais novo que o traz.

        O ZIP regional só guarda os quatro trimestres mais recentes: o ZIP novo deixa de
        trazer os mais antigos. Por isso cada ZIP recebido fica no bruto (um nome lógico
        por data) e o conversor varre **todos** os ZIPs vigentes, convertendo, para cada
        trimestre, o membro do ZIP mais novo que o contém. Assim o lake acumula o
        histórico e, reconstruído do zero, fica igual ao lake atualizado a cada ZIP
        novo. O trimestre cujo Parquet cita outro nome de ZIP (o bruto foi renomeado, ou
        um ZIP mais novo regravou o mesmo conteúdo) é reconvertido, para o rodapé citar
        o ZIP vigente.
        """
        _conferir_avulsos(lake_dir, lake_dir / self.source_id / REGIAO, resultado)
        escolhidos, _, do_zip = _membros_regiao(raiz, resultado)
        if not escolhidos:
            return
        spec = self.specs[REGIAO]
        try:
            contract = spec.resolved_contract()
        except Exception as exc:  # noqa: BLE001 - o contrato inválido é erro do dataset
            resultado.errors.append(f"{REGIAO}: contrato: {one_line(exc)}")
            return
        writer = LakeWriter(
            lake_dir / self.source_id / REGIAO,
            DatasetDescriptor(
                source_id=self.source_id,
                dataset_id=REGIAO,
                alias=spec.alias,
                partition_keys=list(spec.partition_keys),
                partition_types=spec.partition_types,
                schema_version=SCHEMA_VERSION,
            ),
            force=force,
            converter_revision=self.revision,
            if_converter_older=if_converter_older,
        )
        gravou = False
        with writer.session():
            for competencia, (zip_path, nome) in sorted(escolhidos.items()):
                gravou |= self._converter_membro(
                    writer,
                    spec,
                    contract,
                    zip_path,
                    nome,
                    competencia,
                    _saidas_da_regiao(do_zip[zip_path]),
                    resultado,
                    forcar=_origem_difere(
                        writer.dataset_dir, competencia, zip_path.name
                    ),
                )
        if gravou:
            _carimbar_esquema(writer.dataset_dir)

    def _converter_membro(  # noqa: PLR0913
        self,
        writer: LakeWriter,
        spec: DatasetSpec,
        contract: DataContract | None,
        zip_path: Path,
        nome: str,
        competencia: str,
        saidas: list[str],
        resultado: ConvertResult,
        *,
        forcar: bool = False,
    ) -> bool:
        forcado = writer.force
        writer.force = forcado or forcar
        try:
            escrito = writer.write_duckdb(
                zip_path,
                partitions={"ano": int(competencia[:4]), "mes": competencia[5:]},
                file_key_name=REGIAO,
                separator=spec.separator,
                encoding=spec.encoding,
                header=spec.header,
                contract=contract,
                converter=f"ans-fetcher {self.version}",
                decimal_comma=spec.decimal_comma,
                members=_glob_exato(nome),
                quote=spec.quote,
                escape=spec.escape,
                parallel=spec.parallel,
                origin_outputs=saidas,
            )
        except Exception as exc:  # noqa: BLE001 - um membro ruim não derruba os outros
            resultado.errors.append(f"{nome}: {one_line(exc)}")
            return False
        finally:
            writer.force = forcado
        if escrito.status == "skipped":
            resultado.skipped += 1
        else:
            resultado.converted += 1
        return True

    def inventory(self, input_dir: Path) -> list[Planned]:
        """Um ``Planned`` por arquivo bruto: o dataset que ele alimenta ou o motivo.

        Espelha :meth:`convert`: só a versão vigente de cada arquivo (a de maior carimbo
        ``@``) vira Parquet; as anteriores são ``"superado"``. O que não está numa pasta
        de dataset (documentação, dicionários) é ``"nao_tabular"``; manifestos e restos
        ``*.tmp`` não entram.
        """
        raiz = Path(input_dir)
        if not raiz.is_dir():
            return []
        planejado: list[Planned] = []
        for dataset in SPECS:
            arquivos = _arquivos(raiz / dataset)
            if dataset == REGIAO:
                _, usados, _ = _membros_regiao(raiz)
                vigentes = set(usados)
            else:
                vigentes = set(cast("list[Path]", select_current(arquivos)))
            planejado.extend(
                Planned(p, dataset=dataset)
                if p in vigentes
                else Planned(p, skip_reason="superado")
                for p in arquivos
            )
        listados = {p.path for p in planejado}
        for path in sorted(raiz.rglob("*")):
            if not path.is_file() or path.name.startswith("."):
                continue
            if path.name.endswith((".manifest.json", ".tmp")) or path in listados:
                continue
            planejado.append(Planned(path, skip_reason="nao_tabular"))
        return planejado


converter = AnsLakeConverter(SOURCE_ID, SPECS, version=__version__)
