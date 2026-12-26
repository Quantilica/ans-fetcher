"""Conversor do lake: os sete datasets, tipados pelo contrato, com fixtures por era.

Os CSV de ``tests/fixtures`` têm a estrutura da fonte (aspas, codificação, formato de
data, fim de linha) e valores inventados. As demonstrações contábeis têm uma fixture por
era: UTF-8 sem aspas na coluna de cabeçalho (2001), Latin-1 e ``DD/MM/AAAA`` (2007),
Latin-1 com ``DT_CARGA`` e registro sem zeros (2017), UTF-8 com ``AAAA/MM/DD`` e seis
colunas (2022) e UTF-8 com números sem aspas (2026).
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
from pathlib import Path

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import ler, montar_zip

pytest.importorskip("quantilica.analytics.lake")

from quantilica.analytics.lake import check_dataset  # noqa: E402
from quantilica.core import identifiers  # noqa: E402

from ans_fetcher.catalog import GROUPS  # noqa: E402
from ans_fetcher.lake import SOURCE_ID, SPECS, contrato, converter  # noqa: E402

DC = {
    (2001, 1): ("dc/1T2001.csv", "1T2001.csv"),
    (2007, 1): ("dc/1T2007.csv", "1T2007.csv"),
    (2017, 3): ("dc/3T2017.csv", "3T2017.csv"),
    (2022, 1): ("dc/1T2022.csv", "1T2022.csv"),
    (2026, 3): ("dc/3T2026.csv", "3T2026.csv"),
}


def _grava(raiz: Path, dataset: str, nome: str, conteudo: bytes) -> None:
    pasta = raiz / dataset
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_bytes(conteudo)


def _montar_bruto(raiz: Path) -> Path:
    """O bruto de fixture dos sete datasets, no layout do ``DataRepository``."""
    icb = "icb-beneficiarios"
    for ano, mes, uf, csv in (
        (2026, 10, "ac", "icb/pda-024-icb-AC-2026_10.csv"),
        (2021, 5, "sp", "icb/pda-024-icb-SP-2021_05.csv"),
        (2026, 10, "xx", "icb/pda-024-icb-XX-2026_10.csv"),
    ):
        nome = f"pda-024-icb-{uf.upper()}-{ano}_{mes:02d}.csv"
        _grava(
            raiz,
            icb,
            f"{icb}_{ano}-{mes:02d}-{uf}@20261207.zip",
            montar_zip({nome: ler(csv)}),
        )
    _grava(
        raiz,
        "operadoras-ativas",
        "operadoras-ativas@20261225.csv",
        ler("cadop/Relatorio_cadop.csv"),
    )
    _grava(
        raiz,
        "operadoras-canceladas",
        "operadoras-canceladas@20261225.csv",
        ler("cadop/Relatorio_cadop_canceladas.csv"),
    )
    for (ano, tri), (csv, membro) in DC.items():
        nome = f"demonstracoes-contabeis_{ano}-T{tri}@20261207.zip"
        _grava(raiz, "demonstracoes-contabeis", nome, montar_zip({membro: ler(csv)}))
    _grava(
        raiz,
        "hc-ressarcimento",
        "hc-ressarcimento_2018@20261207.csv",
        ler("hc/HC_2018.csv"),
    )
    for ano in (2011, 2026):
        _grava(
            raiz,
            "nip",
            f"nip_{ano}@20261207.csv",
            ler(f"nip/pda-013-demandas_dos_consumidores_nip-{ano}.csv"),
        )
    regiao = montar_zip(
        {
            "tb_br_2512.csv": ler("regiao/tb_br_2512.csv"),
            "tb_br_2603.csv": ler("regiao/tb_br_2603.csv"),
        }
    )
    _grava(raiz, "benef-regiao", "benef-regiao@20261207.zip", regiao)
    return raiz


@pytest.fixture
def bruto(tmp_path: Path) -> Path:
    """Um bruto de fixture só deste teste (os testes que o alteram usam este)."""
    return _montar_bruto(tmp_path / "raw")


@pytest.fixture(scope="module")
def lake(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """O lake convertido uma vez para o módulo (os testes só leem)."""
    base = tmp_path_factory.mktemp("lake-ans")
    resultado = converter.convert(_montar_bruto(base / "raw"), base / "lake")
    assert resultado.errors == [] and resultado.warnings == []
    return base / "lake"


def _linhas(csv: str) -> int:
    return len(ler(csv).splitlines()) - 1


def _ler(lake: Path, dataset: str, *partes: str) -> pl.DataFrame:
    arquivos = sorted((lake / SOURCE_ID / dataset).joinpath(*partes).rglob("*.parquet"))
    return pl.concat([pl.read_parquet(a) for a in arquivos])


def _rodape(arquivo: Path) -> dict[str, str]:
    return {
        k.decode(): v.decode()
        for k, v in (pq.read_schema(arquivo).metadata or {}).items()
    }


def test_converte_os_sete_datasets_sem_erro(lake: Path) -> None:
    gravados = sorted(p.name for p in (lake / SOURCE_ID).iterdir() if p.is_dir())
    assert gravados == sorted(converter.datasets()) == sorted(GROUPS)
    assert (
        identifiers.check_declared_outputs(converter.datasets(), gravados, strict=True)
        == []
    )


def test_check_dataset_aprova_todos(lake: Path) -> None:
    for dataset in converter.datasets():
        assert check_dataset(lake / SOURCE_ID / dataset) == [], dataset


def test_esquema_dos_descritores(lake: Path) -> None:
    for dataset in converter.datasets():
        descritor = json.loads(
            (lake / SOURCE_ID / dataset / "_dataset.json").read_text()
        )
        assert descritor["schema_version"] == 2
        assert descritor["contract_id"] == dataset


# --- ICB ------------------------------------------------------------------------------


def test_icb_particiona_por_competencia_e_uf(lake: Path) -> None:
    pastas = sorted(
        str(p.relative_to(lake / SOURCE_ID / "icb-beneficiarios"))
        for p in (lake / SOURCE_ID / "icb-beneficiarios").glob("competencia=*/uf=*")
    )
    assert pastas == [
        "competencia=2021-05/uf=SP",
        "competencia=2026-10/uf=AC",
        "competencia=2026-10/uf=XX",
    ]
    descritor = json.loads(
        (lake / SOURCE_ID / "icb-beneficiarios/_dataset.json").read_text()
    )
    assert descritor["partition_keys"] == ["competencia", "uf"]
    assert descritor["partition_types"] == {"competencia": "varchar", "uf": "varchar"}


def test_icb_linhas_tipos_e_valores(lake: Path) -> None:
    ac = _ler(lake, "icb-beneficiarios", "competencia=2026-10", "uf=AC")
    assert ac.height == _linhas("icb/pda-024-icb-AC-2026_10.csv") == 14
    assert ac.schema["quantidade_beneficiarios_ativos"] == pl.Int32
    assert ac.schema["data_carga"] == pl.Date
    assert ac["data_carga"].unique().to_list() == [dt.date(2026, 11, 16)]
    # a competência é a chave de partição: o Parquet não a repete
    assert "competencia" not in ac.columns
    assert ac["sigla_uf"].unique().to_list() == ["AC"]
    assert ac["cnpj_operadora"].str.len_chars().unique().to_list() == [14]
    assert ac["codigo_operadora"].str.len_chars().unique().to_list() == [6]
    assert ac["codigo_plano"].is_in(["-1"]).any()  # `-1` fica como a fonte publica


def test_icb_apostrofo_do_nome_do_municipio_sobrevive(lake: Path) -> None:
    sp = _ler(lake, "icb-beneficiarios", "competencia=2021-05", "uf=SP")
    assert "Santa Bárbara d'Oeste" in sp["nome_municipio"].to_list()


def test_icb_arquivo_xx_traz_municipio_nao_identificado(lake: Path) -> None:
    xx = _ler(lake, "icb-beneficiarios", "competencia=2026-10", "uf=XX")
    assert xx["codigo_municipio_ibge_6_digitos"].unique().to_list() == ["-1"]
    assert xx["nome_municipio"].unique().to_list() == ["Não Identificado"]


def test_icb_chave_declarada_nao_repete(lake: Path) -> None:
    tudo = pl.scan_parquet(
        str(lake / SOURCE_ID / "icb-beneficiarios" / "**" / "*.parquet"),
        hive_partitioning=True,
    ).collect()
    chave = [f.name for f in contrato("icb-beneficiarios").fields if f.chave_cruzamento]
    assert "competencia" in chave and "codigo_municipio_ibge_6_digitos" in chave
    chave = [c for c in chave if c in tudo.columns]
    assert tudo.group_by(chave).len().filter(pl.col("len") > 1).height == 0


# --- Cadop (dado pessoal) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("dataset", "csv", "linhas", "colunas"),
    [
        ("operadoras-ativas", "cadop/Relatorio_cadop.csv", 8, 20),
        ("operadoras-canceladas", "cadop/Relatorio_cadop_canceladas.csv", 8, 22),
    ],
)
def test_cadop_snapshot(
    lake: Path, dataset: str, csv: str, linhas: int, colunas: int
) -> None:
    arquivos = list((lake / SOURCE_ID / dataset).rglob("*.parquet"))
    assert [a.name for a in arquivos] == [f"{dataset}.parquet"]  # sem partição
    df = pl.read_parquet(arquivos[0])
    assert df.height == _linhas(csv) == linhas
    assert df.width == colunas
    assert df["registro_operadora"].n_unique() == linhas
    assert df["data_registro_ans"].dtype == pl.Date
    # vazio na fonte é nulo no lake
    assert df["nome_fantasia"].null_count() > 0 and df["complemento"].null_count() > 0


def test_cadop_contatos_do_representante_ficam_marcados_como_dado_pessoal() -> None:
    """O lake espelha o que a fonte publica; o contrato marca as colunas de pessoa."""
    for dataset in ("operadoras-ativas", "operadoras-canceladas"):
        descricoes = {f.name: f.description or "" for f in contrato(dataset).fields}
        for coluna in (
            "telefone",
            "fax",
            "endereco_eletronico",
            "representante",
            "cargo_representante",
        ):
            assert descricoes[coluna].startswith("Dado pessoal"), (dataset, coluna)
        assert not descricoes["razao_social"].startswith("Dado pessoal")


def test_cep_da_cadop_repoe_o_zero_inicial_perdido(lake: Path) -> None:
    """A fonte perde o zero inicial (`1001000`, 7 dígitos): a norma do CEP o repõe."""
    for dataset in ("operadoras-ativas", "operadoras-canceladas"):
        cep = _ler(lake, dataset)["cep"]
        assert "01001000" in cep.to_list(), dataset
        assert cep.null_count() == 0
        assert cep.str.len_chars().unique().to_list() == [8]


def test_cep_truncado_pela_fonte_vira_nulo_e_nao_e_completado(tmp_path: Path) -> None:
    """`4735` e `42600` (menos de 7 dígitos) são CEP truncado: nulo, com a contagem."""
    linhas = ler("cadop/Relatorio_cadop_canceladas.csv").decode().splitlines()
    corpo = (linhas[1:] * 60)[:480]
    corpo[0] = corpo[0].replace('"01000000"', '"4735"')
    corpo[1] = corpo[1].replace('"1001000"', '"42600"')
    csv = "\n".join([linhas[0], *corpo, ""]).encode()
    _grava(
        tmp_path / "raw",
        "operadoras-canceladas",
        "operadoras-canceladas@20261225.csv",
        csv,
    )
    resultado = converter.convert(
        tmp_path / "raw", tmp_path / "lake", datasets=["operadoras-canceladas"]
    )
    assert resultado.errors == []
    arquivo = next(
        (tmp_path / "lake" / SOURCE_ID / "operadoras-canceladas").rglob("*.parquet")
    )
    cep = pl.read_parquet(arquivo)["cep"]
    assert (
        cep.null_count() == 2
        and cep.str.len_chars().drop_nulls().unique().to_list() == [8]
    )
    assert json.loads(_rodape(arquivo)["quantilica.cast_nulls"]) == {"cep": 2}


def test_contrato_do_cep_pede_digitos_tamanho_8_e_minimo_7() -> None:
    for dataset in ("operadoras-ativas", "operadoras-canceladas"):
        cep = next(f for f in contrato(dataset).fields if f.name == "cep")
        assert (cep.limpeza, cep.tamanho, cep.minimo) == ("digitos", 8, 7)


def test_cadop_canceladas_aceita_ddd_sem_digitos(lake: Path) -> None:
    df = _ler(lake, "operadoras-canceladas")
    assert "." in df["ddd"].to_list()  # registros antigos trazem `.` no DDD
    assert df["data_descredenciamento"].dtype == pl.Date


# --- demonstrações contábeis: as duas eras --------------------------------------------


def test_demonstracoes_particionam_por_ano_e_trimestre(lake: Path) -> None:
    base = lake / SOURCE_ID / "demonstracoes-contabeis"
    pastas = sorted(str(p.relative_to(base)) for p in base.glob("ano=*/trimestre=*"))
    assert pastas == [
        "ano=2001/trimestre=T1",
        "ano=2007/trimestre=T1",
        "ano=2017/trimestre=T3",
        "ano=2022/trimestre=T1",
        "ano=2026/trimestre=T3",
    ]
    descritor = json.loads((base / "_dataset.json").read_text())
    assert descritor["partition_types"] == {"ano": "int", "trimestre": "varchar"}


@pytest.mark.parametrize(("periodo", "arquivo"), DC.items())
def test_demonstracoes_linhas_por_era(
    lake: Path, periodo: tuple[int, int], arquivo: tuple[str, str]
) -> None:
    ano, tri = periodo
    df = _ler(lake, "demonstracoes-contabeis", f"ano={ano}", f"trimestre=T{tri}")
    assert df.height == _linhas(arquivo[0])
    # a data é sempre o primeiro dia do trimestre, qualquer que seja o formato da fonte
    assert df["data_referencia"].unique().to_list() == [
        dt.date(ano, (tri - 1) * 3 + 1, 1)
    ]
    assert df.schema["saldo_final"] == pl.Decimal(18, 2)
    assert df["registro_operadora"].str.len_chars().unique().to_list() == [6]


def test_demonstracoes_era_de_5_colunas_nao_tem_saldo_inicial(lake: Path) -> None:
    base = lake / SOURCE_ID / "demonstracoes-contabeis"
    antigo = next((base / "ano=2007").rglob("*.parquet"))
    assert "saldo_inicial" not in pq.read_schema(antigo).names
    assert json.loads(_rodape(antigo)["quantilica.missing_columns"]) == [
        "saldo_inicial",
        "data_carga",
    ]
    novo = next((base / "ano=2026").rglob("*.parquet"))
    assert "saldo_inicial" in pq.read_schema(novo).names
    assert json.loads(_rodape(novo)["quantilica.missing_columns"]) == ["data_carga"]


def test_demonstracoes_latin1_e_utf8_sem_mojibake(lake: Path) -> None:
    textos = {
        (ano, tri): set(
            _ler(lake, "demonstracoes-contabeis", f"ano={ano}", f"trimestre=T{tri}")[
                "descricao_conta"
            ]
        )
        for ano, tri in DC
    }
    for periodo, descricoes in textos.items():
        assert "APLICAÇÕES FINANCEIRAS" in descricoes, (
            periodo
        )  # Latin-1 (2007, 2017) ou UTF-8
        assert not any(
            "Ã" in d and "Ã" != d[d.index("Ã") : d.index("Ã") + 1] for d in ()
        ), periodo
        assert not any("�" in d for d in descricoes), periodo


def test_demonstracoes_saldo_com_virgula_decimal_e_sinal(lake: Path) -> None:
    df = _ler(lake, "demonstracoes-contabeis", "ano=2026", "trimestre=T3")
    assert decimal.Decimal("1234.50") in df["saldo_final"].to_list()
    assert any(v < 0 for v in df["saldo_final"].to_list())  # saldo credor
    assert df["saldo_inicial"].null_count() == 0


def test_demonstracoes_registro_sem_zeros_a_esquerda_e_completado(lake: Path) -> None:
    df = _ler(lake, "demonstracoes-contabeis", "ano=2017", "trimestre=T3")
    assert {"000027", "005193"} <= set(df["registro_operadora"])


def test_demonstracoes_dt_carga_so_existe_em_2017_t3(lake: Path) -> None:
    df = _ler(lake, "demonstracoes-contabeis", "ano=2017", "trimestre=T3")
    assert df.schema["data_carga"] == pl.Datetime
    assert df["data_carga"].unique().to_list() == [
        dt.datetime(2017, 11, 21, 14, 15, 24)
    ]


def test_demonstracoes_chave_conta_por_operadora_nao_repete(lake: Path) -> None:
    for ano, tri in DC:
        df = _ler(lake, "demonstracoes-contabeis", f"ano={ano}", f"trimestre=T{tri}")
        assert (
            df.group_by(["registro_operadora", "codigo_conta_contabil"])
            .len()
            .filter(pl.col("len") > 1)
            .height
            == 0
        )


# --- ressarcimento, NIP, região -------------------------------------------------------


def test_hc_ressarcimento(lake: Path) -> None:
    df = _ler(lake, "hc-ressarcimento", "ano=2018")
    assert df.height == _linhas("hc/HC_2018.csv") == 9
    assert df["codigo_operadora"].str.len_chars().unique().to_list() == [6]
    assert "005193" in df["codigo_operadora"].to_list()  # `05193` na fonte
    assert df["competencia"].dtype == pl.Date
    assert df["competencia"].min() == dt.date(2018, 10, 1)
    assert df.schema["percentual_hc"] == pl.Decimal(5, 2)
    assert decimal.Decimal("62.23") in df["percentual_hc"].to_list()


def test_nip_linhas_nulos_e_dados_pessoais(lake: Path) -> None:
    df = _ler(lake, "nip", "ano=2026")
    assert (
        df.height == _linhas("nip/pda-013-demandas_dos_consumidores_nip-2026.csv") == 12
    )
    assert df["numero_demanda"].is_unique().all()
    assert df.schema["numero_demanda"] == pl.Int64
    assert df.schema["idade_beneficiario"] == pl.Int32
    # a fonte preenche o município com espaços até 100 caracteres
    assert df["municipio_local_atendimento"].drop_nulls().str.len_chars().max() == len(
        "SAO PAULO"
    )
    assert (
        df["idade_beneficiario"].max() == 1826
    )  # o valor absurdo da fonte fica como veio
    assert set(df["sexo_beneficiario"].drop_nulls()) == {"F", "M", "S"}
    assert df["data_auto"].dtype == pl.Date and df["data_auto"].null_count() > 0
    # a fonte omite o zero à esquerda em parte dos registros (`05193`): o contrato os
    # completa
    registros = df["registro_operadora"].drop_nulls()
    assert "005193" in registros.to_list()
    assert registros.str.len_chars().unique().to_list() == [6]
    antigo = _ler(lake, "nip", "ano=2011")
    assert antigo["idade_beneficiario"].min() == -1
    assert (
        antigo["natureza_nip"].null_count() == antigo.height
    )  # coluna vazia nos anos antigos


def test_nip_colunas_de_pessoa_ficam_marcadas() -> None:
    descricoes = {f.name: f.description or "" for f in contrato("nip").fields}
    assert descricoes["idade_beneficiario"].startswith("Dado pessoal")
    for coluna in ("sexo_beneficiario", "uf_beneficiario", "municipio_beneficiario"):
        assert descricoes[coluna].startswith("Dado pessoal possível"), coluna


def test_benef_regiao_um_trimestre_por_membro(lake: Path) -> None:
    base = lake / SOURCE_ID / "benef-regiao"
    assert sorted(p.name for p in base.glob("competencia=*")) == [
        "competencia=2025-12",
        "competencia=2026-03",
    ]
    a = _ler(lake, "benef-regiao", "competencia=2025-12")
    b = _ler(lake, "benef-regiao", "competencia=2026-03")
    assert (
        (a.height, b.height)
        == (_linhas("regiao/tb_br_2512.csv"), _linhas("regiao/tb_br_2603.csv"))
        == (10, 12)
    )
    assert a.schema["beneficiarios_total"] == pl.Int32
    assert "competencia" not in a.columns  # é a chave de partição
    assert a["codigo_capital"].unique().sort().to_list() == [
        "000000",
        "330455",
        "355030",
    ]  # zeros ficam
    assert (
        a["beneficiarios_total"]
        == a["beneficiarios_medico_hospitalar"] + a["beneficiarios_odontologico"]
    ).all()


# --- idempotência, inventário e falhas ------------------------------------------------


def test_segunda_conversao_pula_tudo(bruto: Path, tmp_path: Path) -> None:
    primeiro = converter.convert(bruto, tmp_path / "lake")
    segundo = converter.convert(bruto, tmp_path / "lake")
    assert primeiro.converted == 3 + 2 + 5 + 1 + 2 + 2 and primeiro.skipped == 0
    assert (segundo.converted, segundo.skipped, segundo.errors) == (
        0,
        primeiro.converted,
        [],
    )


def test_pedir_um_dataset_converte_so_ele(bruto: Path, tmp_path: Path) -> None:
    resultado = converter.convert(bruto, tmp_path / "lake", datasets=["nip"])
    assert resultado.errors == [] and resultado.converted == 2
    assert [p.name for p in (tmp_path / "lake" / SOURCE_ID).iterdir()] == ["nip"]
    so_regiao = converter.convert(bruto, tmp_path / "lake2", datasets=["benef-regiao"])
    assert so_regiao.converted == 2 and so_regiao.errors == []


def test_dataset_desconhecido_e_erro(bruto: Path, tmp_path: Path) -> None:
    resultado = converter.convert(bruto, tmp_path / "lake", datasets=["tiss"])
    assert resultado.errors == ["dataset desconhecido: tiss"]


def test_diretorio_inexistente_e_erro(tmp_path: Path) -> None:
    resultado = converter.convert(tmp_path / "nao-existe", tmp_path / "lake")
    assert resultado.errors and resultado.converted == 0


def test_coluna_nova_na_fonte_derruba_so_o_arquivo(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    csv = ler("hc/HC_2018.csv").replace(
        b"PORCENTAGEM_HC", b"PORCENTAGEM_HC;NOVA_COLUNA"
    )
    csv = csv.replace(b"\r\n", b";x\r\n").replace(
        b"HC;NOVA_COLUNA;x", b"HC;NOVA_COLUNA"
    )
    _grava(raiz, "hc-ressarcimento", "hc-ressarcimento_2018@20261207.csv", csv)
    _grava(
        raiz,
        "hc-ressarcimento",
        "hc-ressarcimento_2019@20261207.csv",
        ler("hc/HC_2018.csv"),
    )
    resultado = converter.convert(raiz, tmp_path / "lake")
    assert resultado.converted == 1
    assert len(resultado.errors) == 1 and "hc-ressarcimento_2018" in resultado.errors[0]


def test_zip_ilegivel_da_regiao_e_erro_do_arquivo(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava(raiz, "benef-regiao", "benef-regiao@20261207.zip", b"isto nao e um zip")
    resultado = converter.convert(raiz, tmp_path / "lake", datasets=["benef-regiao"])
    assert resultado.converted == 0
    assert any("ZIP ilegível" in e for e in resultado.errors)


def test_membro_desconhecido_do_zip_regional_vira_aviso(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    zip_ = montar_zip(
        {"tb_br_2512.csv": ler("regiao/tb_br_2512.csv"), "LEIAME.txt": b"x"}
    )
    _grava(raiz, "benef-regiao", "benef-regiao@20261207.zip", zip_)
    resultado = converter.convert(raiz, tmp_path / "lake", datasets=["benef-regiao"])
    assert resultado.converted == 1 and resultado.errors == []
    assert resultado.warnings == [
        "benef-regiao@20261207.zip: membro LEIAME.txt sem tabela (fica só no bruto)"
    ]


def test_so_a_versao_vigente_converte_e_o_inventario_diz_o_resto(
    bruto: Path, tmp_path: Path
) -> None:
    antigo = bruto / "nip" / "nip_2026@20261101.csv"
    antigo.write_bytes(b"lixo")
    (bruto / "nip" / "nip_2026@20261207.csv.manifest.json").write_text("{}")
    (bruto / "_documentacao").mkdir()
    (bruto / "_documentacao" / "dicionario.ods").write_bytes(b"x")
    resultado = converter.convert(bruto, tmp_path / "lake", datasets=["nip"])
    assert resultado.errors == [] and resultado.converted == 2

    plano = {p.path: p for p in converter.inventory(bruto)}
    assert plano[antigo].skip_reason == "superado"
    assert (
        plano[bruto / "_documentacao" / "dicionario.ods"].skip_reason == "nao_tabular"
    )
    assert plano[bruto / "nip" / "nip_2026@20261207.csv"].dataset == "nip"
    assert bruto / "nip" / "nip_2026@20261207.csv.manifest.json" not in plano
    assert {p.dataset for p in plano.values() if p.dataset} == set(converter.datasets())


def test_ids_pela_gramatica_e_ligacao_pasta_dataset() -> None:
    for dataset in SPECS:
        assert identifiers.check_dataset_id(dataset, source_id="ans", strict=True) == []
    problemas = identifiers.check_lake_linkage(
        set(GROUPS), converter.datasets(), strict=True
    )
    assert problemas == []


def test_todo_contrato_declara_chave_e_descricao() -> None:
    for dataset in SPECS:
        campos = contrato(dataset).fields
        assert all(f.description for f in campos), dataset
        assert any(f.chave_cruzamento for f in campos), dataset
        assert contrato(dataset).colunas_extras == "erro"


def test_arrow_do_contrato_bate_com_o_parquet(lake: Path) -> None:
    """Cada coluna gravada tem o tipo do contrato (decimal, data, inteiro, texto)."""
    esperado = {
        "string": pa.string(),
        "int32": pa.int32(),
        "int64": pa.int64(),
        "date": pa.date32(),
    }
    for dataset in SPECS:
        campos = {f.name: f for f in contrato(dataset).fields}
        for arquivo in (lake / SOURCE_ID / dataset).rglob("*.parquet"):
            for coluna in pq.read_schema(arquivo):
                tipo = campos[coluna.name].tipo
                if tipo in esperado:
                    assert coluna.type == esperado[tipo], (dataset, coluna.name)


# --- benef-regiao: o ZIP novo não traz mais os trimestres antigos ---------------------


def _zip_regiao(*trimestres: str) -> bytes:
    """Um ZIP regional sintético: cada trimestre com linhas próprias (aaaa-mm no
    valor)."""
    membros = {}
    for aamm in trimestres:
        base = ler("regiao/tb_br_2512.csv").decode("ascii")
        competencia = f"20{aamm[:2]}-{aamm[2:]}"
        membros[f"tb_br_{aamm}.csv"] = base.replace("2025-12", competencia).encode(
            "ascii"
        )
    return montar_zip(membros)


def _parquets(lake: Path) -> dict[str, tuple[str, int]]:
    """Por partição: o sha256 do ZIP de origem e as linhas (o que define o conteúdo)."""
    saida = {}
    for arquivo in sorted((lake / SOURCE_ID / "benef-regiao").rglob("*.parquet")):
        rodape = _rodape(arquivo)
        saida[arquivo.parent.name] = (
            rodape["quantilica.origin_sha256"],
            pq.read_metadata(arquivo).num_rows,
        )
    return saida


def test_regiao_lake_incremental_e_do_zero_ficam_iguais(tmp_path: Path) -> None:
    """v1 traz 2512 e 2603; v2, 2603 e 2606. O lake reconstruído guarda os três."""
    raiz = tmp_path / "raw"
    _grava(
        raiz, "benef-regiao", "benef-regiao@20261101.zip", _zip_regiao("2512", "2603")
    )
    incremental = tmp_path / "incremental"
    assert converter.convert(raiz, incremental, datasets=["benef-regiao"]).errors == []
    _grava(
        raiz, "benef-regiao", "benef-regiao@20261201.zip", _zip_regiao("2603", "2606")
    )
    assert converter.convert(raiz, incremental, datasets=["benef-regiao"]).errors == []
    do_zero = tmp_path / "do-zero"
    assert converter.convert(raiz, do_zero, datasets=["benef-regiao"]).errors == []

    esperado = {"competencia=2025-12", "competencia=2026-03", "competencia=2026-06"}
    assert set(_parquets(incremental)) == esperado
    assert _parquets(do_zero) == _parquets(incremental)
    # cada trimestre vem do ZIP mais recente que o traz
    zips = {p.name: p for p in (raiz / "benef-regiao").glob("*.zip")}
    import hashlib

    def sha(nome: str) -> str:
        return hashlib.sha256(zips[nome].read_bytes()).hexdigest()

    origem = {k: v[0] for k, v in _parquets(do_zero).items()}
    assert origem == {
        "competencia=2025-12": sha("benef-regiao@20261101.zip"),
        "competencia=2026-03": sha("benef-regiao@20261201.zip"),
        "competencia=2026-06": sha("benef-regiao@20261201.zip"),
    }


def test_regiao_inventario_marca_superado_so_o_zip_sem_trimestre_proprio(
    tmp_path: Path,
) -> None:
    raiz = tmp_path / "raw"
    _grava(raiz, "benef-regiao", "benef-regiao@20261001.zip", _zip_regiao("2603"))
    _grava(
        raiz, "benef-regiao", "benef-regiao@20261101.zip", _zip_regiao("2512", "2603")
    )
    _grava(
        raiz, "benef-regiao", "benef-regiao@20261201.zip", _zip_regiao("2603", "2606")
    )
    plano = {p.path.name: p for p in converter.inventory(raiz)}
    assert plano["benef-regiao@20261001.zip"].skip_reason == "superado"  # só tem 2603
    assert (
        plano["benef-regiao@20261101.zip"].dataset == "benef-regiao"
    )  # único com 2512
    assert plano["benef-regiao@20261201.zip"].dataset == "benef-regiao"


# --- demonstrações: a data tem de cair no 1º dia do trimestre da partição -------------


def test_data_referencia_fora_do_primeiro_dia_do_trimestre_falha(
    tmp_path: Path,
) -> None:
    """Uma grafia com dia e mês trocados dá data válida e errada: o arquivo falha."""
    raiz = tmp_path / "raw"
    csv = ler("dc/1T2007.csv").replace(b"01/01/2007", b"04/01/2007")  # 4 de janeiro
    _grava(
        raiz,
        "demonstracoes-contabeis",
        "demonstracoes-contabeis_2007-T1@20261207.zip",
        montar_zip({"1T2007.csv": csv}),
    )
    certo = ler("dc/3T2026.csv")
    _grava(
        raiz,
        "demonstracoes-contabeis",
        "demonstracoes-contabeis_2026-T3@20261207.zip",
        montar_zip({"3T2026.csv": certo}),
    )
    resultado = converter.convert(
        raiz, tmp_path / "lake", datasets=["demonstracoes-contabeis"]
    )
    assert len(resultado.errors) == 1
    assert "demonstracoes-contabeis_2007-T1" in resultado.errors[0]
    assert "esperado 2007-01-01" in resultado.errors[0]
    base = tmp_path / "lake" / SOURCE_ID / "demonstracoes-contabeis"
    assert not list(
        base.glob("ano=2007/**/*.parquet")
    )  # o arquivo ruim não fica no lake
    assert list(base.glob("ano=2026/**/*.parquet"))  # o bom fica
    assert resultado.converted == 1


def test_data_referencia_de_outro_trimestre_tambem_falha(tmp_path: Path) -> None:
    """``01/04/2007`` num arquivo de 2007-T1: data válida, trimestre errado."""
    raiz = tmp_path / "raw"
    csv = ler("dc/1T2007.csv").replace(b"01/01/2007", b"01/04/2007")
    _grava(
        raiz,
        "demonstracoes-contabeis",
        "demonstracoes-contabeis_2007-T1@20261207.zip",
        montar_zip({"1T2007.csv": csv}),
    )
    resultado = converter.convert(
        raiz, tmp_path / "lake", datasets=["demonstracoes-contabeis"]
    )
    assert len(resultado.errors) == 1 and "2007-04-01" in resultado.errors[0]
