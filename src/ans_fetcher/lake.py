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

No ``benef-regiao`` o ZIP só guarda os trimestres recentes: cada trimestre é convertido
do ZIP mais recente que o contém (todos os ZIPs do bruto são varridos), então o lake
reconstruído do zero é igual ao lake atualizado a cada ZIP novo. As demonstrações
contábeis têm ainda uma conferência: ``data_referencia`` tem de ser o 1º dia do
trimestre da partição, ou o arquivo falha (uma grafia de data com dia e mês trocados
daria uma data válida e errada). O CEP da Cadop tem 8 dígitos; um CEP com menos de 7 é
truncado e vira nulo.

A idempotência do ``LakeWriter`` é por arquivo de origem (``sha256``): o ZIP regerado
com o mesmo conteúdo não reconverte. O que a ANS regera todo dia sem mudar o dado (a
Cadop) só produz um arquivo bruto novo, e um Parquet novo, se os bytes mudarem.
"""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, cast

try:
    import polars as pl
    from quantilica.analytics.lake import (
        ConvertResult,
        DatasetSpec,
        LakeWriter,
        SpecLakeConverter,
    )
    from quantilica.analytics.lake_comum import load_packaged_contract, one_line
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
_TRIMESTRE = re.compile(r"^demonstracoes-contabeis_(?P<ano>\d{4})-T(?P<tri>[1-4])$")
_ANO = re.compile(r"^(?:hc-ressarcimento|nip)_(?P<ano>\d{4})$")
_MEMBRO_REGIAO = re.compile(r"^tb_br_(?P<aa>\d{2})(?P<mes>\d{2})\.csv$", re.IGNORECASE)
_CARIMBO = re.compile(r"@(?P<carimbo>[0-9T]+)(?=\.|$)")

#: Primeiro ano do século que o ``AAMM`` do nome do membro de ``benef-regiao`` completa
#: (``2512`` é dezembro de 2025): a série começa em 2017.
_SECULO = 2000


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


def _particoes_icb(path: Path) -> Particao:
    """``icb-beneficiarios_2026-10-ac@...zip`` -> ``competencia=2026-10``, ``uf=AC``."""
    a = _achar(_ICB, path)
    return {"competencia": f"{a['ano']}-{a['mes']}", "uf": a["uf"].upper()}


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
    ICB: _spec(ICB, ("competencia", "uf"), _particoes_icb, members="*.csv"),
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
    REGIAO: _spec(REGIAO, ("competencia",), _particao_do_membro, members="*.csv"),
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


def _carimbar_esquema(dataset_dir: Path) -> None:
    """``schema_version`` no ``_dataset.json`` também quando tudo foi pulado."""
    try:
        descritor = DatasetDescriptor.load(dataset_dir)
    except (OSError, ValueError):
        return
    if descritor.schema_version != SCHEMA_VERSION:
        descritor.schema_version = SCHEMA_VERSION
        descritor.save(dataset_dir)


def _versao(path: Path) -> tuple[str, str]:
    """O carimbo ``@AAAAMMDD`` do bruto (sem carimbo, a versão mais antiga) e o nome."""
    achado = _CARIMBO.search(path.name)
    return (achado["carimbo"] if achado else "", path.name)


def _membros_regiao(
    raiz: Path, resultado: ConvertResult | None = None
) -> tuple[dict[str, tuple[Path, str]], list[Path]]:
    """Os trimestres do ``benef-regiao`` e o ZIP de onde cada um se converte.

    Varre todos os ZIPs do bruto, do mais antigo ao mais novo: o trimestre fica com o
    membro do ZIP mais recente que o contém. Devolve também os ZIPs que fornecem pelo
    menos um trimestre (os demais, com todos os trimestres já em ZIP mais novo, são
    versões superadas). ZIP ilegível e membro desconhecido vão para ``resultado``.
    """
    escolhidos: dict[str, tuple[Path, str]] = {}
    for zip_path in sorted(_arquivos(raiz / REGIAO), key=_versao):
        try:
            with zipfile.ZipFile(zip_path) as zf:
                nomes = [i.filename for i in zf.infolist() if not i.is_dir()]
        except (OSError, zipfile.BadZipFile) as exc:
            if resultado is not None:
                resultado.errors.append(f"{zip_path.name}: ZIP ilegível: {exc}")
            continue
        for nome in sorted(nomes):
            achado = _MEMBRO_REGIAO.match(nome)
            if achado is None:
                if resultado is not None and zip_path == _versao_mais_nova(raiz):
                    resultado.warnings.append(
                        f"{zip_path.name}: membro {nome} sem tabela (fica só no bruto)"
                    )
                continue
            competencia = f"{_SECULO + int(achado['aa'])}-{achado['mes']}"
            escolhidos[competencia] = (zip_path, nome)
    usados = sorted({zip_path for zip_path, _ in escolhidos.values()}, key=_versao)
    return escolhidos, usados


def _versao_mais_nova(raiz: Path) -> Path | None:
    zips = sorted(_arquivos(raiz / REGIAO), key=_versao)
    return zips[-1] if zips else None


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
            datasets=[d for d in pedidos if d in SPECS and d != REGIAO],
            force=force,
            if_converter_older=if_converter_older,
        )
        resultado.errors.extend(
            f"dataset desconhecido: {d}" for d in pedidos if d not in SPECS
        )
        if CONTABEIS in pedidos:
            _conferir_trimestres(Path(input_dir), Path(lake_dir), resultado)
        if REGIAO in pedidos:
            self._converter_regiao(
                Path(input_dir), Path(lake_dir), resultado, force, if_converter_older
            )
        return resultado

    def _converter_regiao(
        self,
        raiz: Path,
        lake_dir: Path,
        resultado: ConvertResult,
        force: bool,
        if_converter_older: bool | None,
    ) -> None:
        """Converte cada trimestre do ZIP mais recente que o traz.

        O ZIP regional só guarda os trimestres recentes: o ZIP novo deixa de trazer os
        mais antigos. Por isso o conversor varre **todos** os ZIPs do bruto e converte,
        para cada trimestre, o membro do ZIP mais recente que o contém. Assim o lake
        reconstruído do zero fica igual ao lake atualizado a cada ZIP novo.
        """
        escolhidos, _ = _membros_regiao(raiz, resultado)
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
                    writer, spec, contract, zip_path, nome, competencia, resultado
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
        resultado: ConvertResult,
    ) -> bool:
        try:
            escrito = writer.write_duckdb(
                zip_path,
                partitions={"competencia": competencia},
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
            )
        except Exception as exc:  # noqa: BLE001 - um membro ruim não derruba os outros
            resultado.errors.append(f"{nome}: {one_line(exc)}")
            return False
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
                _, usados = _membros_regiao(raiz)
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
