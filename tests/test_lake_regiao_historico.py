"""``benef-regiao``: cada ZIP recebido fica guardado e o lake acumula os trimestres.

A ANS regrava ``benef_regiao_geog.zip`` no mesmo nome com os quatro trimestres mais
recentes. O bruto guarda cada ZIP sob um nome lógico com o dia e a hora da listagem
(``benef-regiao_AAAA-MM-DD_HHMM`` mais o carimbo de coleta), então a visão vigente do
build (um arquivo por nome lógico) traz **todos** os ZIPs, e a auditoria do lake
(``lake_audit``, a da biblioteca) lê a origem de cada Parquet numa versão vigente. Estes
testes montam o ciclo
inteiro em diretórios temporários, com ZIPs sintéticos: a visão como o build faz
(``materialize_view``), a conversão incremental, a auditoria a cada build e a
reconstrução do zero.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
import pytest
from conftest import gravar_manifesto, ler, montar_zip

pytest.importorskip("quantilica.analytics.lake")

from quantilica.analytics.lake_audit import AuditReport, lake_audit  # noqa: E402
from quantilica.analytics.lake_publish import write_build_manifest  # noqa: E402
from quantilica.core.lake import materialize_view  # noqa: E402

from ans_fetcher.lake import SOURCE_ID, converter  # noqa: E402

REGIAO = "benef-regiao"
#: Cada ZIP: nome lógico com a data da listagem, carimbo da coleta e a janela de
#: trimestres (``AAMM``) que ele traz. A janela anda um trimestre a cada ZIP novo.
ZIP1 = "benef-regiao_2026-10-05_0900@20261005.zip"
ZIP2 = "benef-regiao_2027-01-04_0900@20270104.zip"
ZIP3 = "benef-regiao_2027-04-05_0900@20270405.zip"
ZIP4 = "benef-regiao_2027-04-20_0900@20270420.zip"
JANELAS = {
    ZIP1: ("2512", "2603", "2606", "2609"),
    ZIP2: ("2603", "2606", "2609", "2612"),
    ZIP3: ("2606", "2609", "2612", "2703"),
    ZIP4: ("2606", "2609", "2612", "2703"),  # a mesma janela do ZIP3, regravada
}
#: Linhas que cada ZIP tira do fim de cada trimestre: o mesmo trimestre tem conteúdo
#: diferente em cada ZIP, e o número de linhas do Parquet diz de qual ZIP ele veio.
CORTES = {ZIP1: 0, ZIP2: 1, ZIP3: 2, ZIP4: 3}
LINHAS = 10  # dados de ``tb_br_2512.csv``


def _zip(janela: tuple[str, ...], corte: int = 0) -> bytes:
    base = ler("regiao/tb_br_2512.csv").decode("ascii").splitlines()
    membros = {}
    for aamm in janela:
        linhas = base[: len(base) - corte]
        texto = "\n".join(linhas).replace("2025-12", f"20{aamm[:2]}-{aamm[2:]}")
        membros[f"tb_br_{aamm}.csv"] = (texto + "\n").encode("ascii")
    return montar_zip(membros)


def _guardar(raiz: Path, nome: str, conteudo: bytes | None = None) -> Path:
    """Guarda um ZIP no bruto (``<raiz>/ans/benef-regiao/``) como a coleta faz."""
    pasta = raiz / SOURCE_ID / REGIAO
    pasta.mkdir(parents=True, exist_ok=True)
    if conteudo is None:
        conteudo = _zip(JANELAS[nome], CORTES[nome])
    arquivo = pasta / nome
    arquivo.write_bytes(conteudo)
    return arquivo


def _build(raiz: Path, visao: Path, lake: Path) -> tuple[AuditReport, list[str], int]:
    """Um build como o do lake: visão vigente, conversão e auditoria dela."""
    materialize_view(raiz, visao)
    resultado = converter.convert(visao / SOURCE_ID, lake, datasets=[REGIAO])
    fonte = lake / SOURCE_ID
    write_build_manifest(
        fonte,
        "teste",
        {
            p.relative_to(fonte).as_posix(): p.stat().st_size
            for p in fonte.rglob("*.parquet")
        },
    )
    relatorio = lake_audit(
        lake,
        input_dir=visao,
        sources=[SOURCE_ID],
        readers=False,
        converters={SOURCE_ID: converter},
        read_only=True,
    )
    return relatorio, resultado.errors, resultado.converted


def _estado(lake: Path) -> dict[str, tuple[str, str, int]]:
    """Por trimestre: o ZIP de origem, o sha256 dele e as linhas do Parquet."""
    saida = {}
    for arquivo in sorted((lake / SOURCE_ID / REGIAO).rglob("*.parquet")):
        rodape = {
            k.decode(): v.decode()
            for k, v in (pq.read_schema(arquivo).metadata or {}).items()
        }
        chave = f"{arquivo.parent.parent.name}/{arquivo.parent.name}"
        saida[chave] = (
            rodape["quantilica.origin_file"],
            rodape["quantilica.origin_sha256"],
            pq.read_metadata(arquivo).num_rows,
        )
    return saida


def _dados(lake: Path) -> dict[str, pl.DataFrame]:
    return {
        f"{a.parent.parent.name}/{a.parent.name}": pl.read_parquet(a)
        for a in sorted((lake / SOURCE_ID / REGIAO).rglob("*.parquet"))
    }


def _limpo(relatorio: AuditReport, erros: list[str]) -> None:
    assert erros == []
    assert relatorio.findings == [], [f.message for f in relatorio.findings]
    assert relatorio.ok


def _origens(estado: dict[str, tuple[str, str, int]]) -> dict[str, str]:
    return {k: v[0] for k, v in estado.items()}


def test_tres_builds_incrementais_e_a_reconstrucao_do_zero_passam_na_auditoria(
    tmp_path: Path,
) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"

    # build 1: o primeiro ZIP, 2512 a 2609
    _guardar(raiz, ZIP1)
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4
    assert set(_estado(lake)) == {
        "ano=2025/mes=12",
        "ano=2026/mes=03",
        "ano=2026/mes=06",
        "ano=2026/mes=09",
    }

    # build 2: o ZIP2 não traz mais 2512; o lake mantém o trimestre do ZIP1
    _guardar(raiz, ZIP2)
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4  # 2603, 2606, 2609 (agora do ZIP2) e 2612 (novo)
    assert _origens(_estado(lake)) == {
        "ano=2025/mes=12": ZIP1,
        "ano=2026/mes=03": ZIP2,
        "ano=2026/mes=06": ZIP2,
        "ano=2026/mes=09": ZIP2,
        "ano=2026/mes=12": ZIP2,
    }

    # build 3: o ZIP3 não traz mais 2512 nem 2603; os dois ficam
    _guardar(raiz, ZIP3)
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4  # 2606, 2609, 2612 (agora do ZIP3) e 2703 (novo)
    incremental = _estado(lake)
    assert _origens(incremental) == {
        "ano=2025/mes=12": ZIP1,
        "ano=2026/mes=03": ZIP2,
        "ano=2026/mes=06": ZIP3,
        "ano=2026/mes=09": ZIP3,
        "ano=2026/mes=12": ZIP3,
        "ano=2027/mes=03": ZIP3,
    }
    # o conteúdo é o do ZIP de origem (as linhas dizem de qual ZIP veio)
    assert {k: v[2] for k, v in incremental.items()} == {
        "ano=2025/mes=12": LINHAS - CORTES[ZIP1],
        "ano=2026/mes=03": LINHAS - CORTES[ZIP2],
        "ano=2026/mes=06": LINHAS - CORTES[ZIP3],
        "ano=2026/mes=09": LINHAS - CORTES[ZIP3],
        "ano=2026/mes=12": LINHAS - CORTES[ZIP3],
        "ano=2027/mes=03": LINHAS - CORTES[ZIP3],
    }

    # um build sem ZIP novo não reconverte nada
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 0

    # reconstrução do zero, sobre o mesmo bruto: os mesmos Parquets e auditoria limpa
    do_zero = tmp_path / "lake-do-zero"
    relatorio, erros, _ = _build(raiz, tmp_path / "visao-do-zero", do_zero)
    _limpo(relatorio, erros)
    assert _estado(do_zero) == incremental
    pares = zip(_dados(do_zero).items(), _dados(lake).items(), strict=True)
    for (chave, a), (outra, b) in pares:
        assert chave == outra and a.equals(b), chave


def test_zip_regravado_com_a_mesma_janela_e_outra_data_passa_na_auditoria(
    tmp_path: Path,
) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    for nome in (ZIP1, ZIP2, ZIP3):
        _guardar(raiz, nome)
        _limpo(*_build(raiz, visao, lake)[:2])

    _guardar(raiz, ZIP4)
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4  # os quatro trimestres passam ao ZIP mais novo
    estado = _estado(lake)
    assert _origens(estado) == {
        "ano=2025/mes=12": ZIP1,
        "ano=2026/mes=03": ZIP2,
        "ano=2026/mes=06": ZIP4,
        "ano=2026/mes=09": ZIP4,
        "ano=2026/mes=12": ZIP4,
        "ano=2027/mes=03": ZIP4,
    }
    # o ZIP3 não fornece mais nenhum trimestre: superado no inventário, sem erro
    plano = {p.path.name: p for p in converter.inventory(visao / SOURCE_ID)}
    assert plano[ZIP3].skip_reason == "superado"
    assert plano[ZIP4].dataset == REGIAO
    assert [n for n, p in plano.items() if p.skip_reason == "superado"] == [ZIP3]

    do_zero = tmp_path / "lake-do-zero"
    relatorio, erros, _ = _build(raiz, tmp_path / "visao-do-zero", do_zero)
    _limpo(relatorio, erros)
    assert _estado(do_zero) == estado


def test_zip_regravado_com_o_mesmo_conteudo_reconverte_so_a_origem(
    tmp_path: Path,
) -> None:
    """Os mesmos bytes sob outra data: o rodapé passa a citar o ZIP vigente."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, ZIP3)
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, ZIP4, _zip(JANELAS[ZIP3], CORTES[ZIP3]))  # idêntico ao ZIP3
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4
    assert set(_origens(_estado(lake)).values()) == {ZIP4}
    do_zero = tmp_path / "lake-do-zero"
    _limpo(*_build(raiz, tmp_path / "visao-do-zero", do_zero)[:2])
    assert _estado(do_zero) == _estado(lake)


def test_versao_nova_do_mesmo_zip_substitui_a_anterior_na_visao(
    tmp_path: Path,
) -> None:
    """Duas versões do mesmo nome lógico: vale a de maior carimbo, como no build."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, "benef-regiao_2026-10-05_0900@20261005.zip", _zip(JANELAS[ZIP1], 5))
    _guardar(raiz, "benef-regiao_2026-10-05_0900@20261006.zip", _zip(JANELAS[ZIP1], 0))
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4
    assert {v[0] for v in _estado(lake).values()} == {
        "benef-regiao_2026-10-05_0900@20261006.zip"
    }


# --- a transição do nome antigo (sem data) para o nome com a data ---------------------

ANTIGO = "benef-regiao@20261207.zip"
NOVO = "benef-regiao_2026-12-07_0922@20261207.zip"


def _guardar_antigo(raiz: Path) -> bytes:
    conteudo = _zip(("2512", "2603", "2606", "2609"))
    _guardar(raiz, ANTIGO, conteudo)
    return conteudo


def test_nome_antigo_converte_com_aviso_e_passa_na_auditoria(tmp_path: Path) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar_antigo(raiz)
    materialize_view(raiz, visao)
    resultado = converter.convert(visao / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == [] and resultado.converted == 4
    (aviso,) = resultado.warnings
    assert ANTIGO in aviso and "sem a data do ZIP" in aviso
    relatorio, erros, _ = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert set(_origens(_estado(lake)).values()) == {ANTIGO}


def test_zip_com_data_depois_do_nome_antigo_vale_so_para_o_que_traz(
    tmp_path: Path,
) -> None:
    """O ZIP datado é mais novo que o sem data: assume os trimestres que traz."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar_antigo(raiz)  # 2512 a 2609
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, "benef-regiao_2027-01-04_0900@20270104.zip", _zip(JANELAS[ZIP2], 1))
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4  # 2603, 2606, 2609 passam ao ZIP novo; 2612 é novo
    origens = _origens(_estado(lake))
    assert origens["ano=2025/mes=12"] == ANTIGO
    assert origens["ano=2026/mes=12"] == "benef-regiao_2027-01-04_0900@20270104.zip"


def test_depois_da_renomeacao_o_lake_se_reconverte_sozinho(tmp_path: Path) -> None:
    """O bruto renomeado (mesmos bytes, nome novo): o Parquet cita o nome antigo e a
    conversão seguinte o troca, sem reconstruir o dataset, com auditoria limpa."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    conteudo = _guardar_antigo(raiz)
    _limpo(*_build(raiz, visao, lake)[:2])
    antes = _dados(lake)

    (raiz / SOURCE_ID / REGIAO / ANTIGO).unlink()  # o que a renomeação faz
    _guardar(raiz, NOVO, conteudo)
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4
    assert set(_origens(_estado(lake)).values()) == {NOVO}
    for chave, quadro in _dados(lake).items():
        assert quadro.equals(antes[chave]), chave  # o dado não muda, só a origem

    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 0  # e a conversão seguinte não refaz nada


def test_nome_antigo_e_novo_juntos_antes_da_renomeacao_nao_duplicam(
    tmp_path: Path,
) -> None:
    """Se o ``sync`` baixou o ZIP sob o nome novo antes de o antigo ser renomeado, os
    dois ficam no bruto: o datado assume os trimestres e o antigo fica superado."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    conteudo = _guardar_antigo(raiz)
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, NOVO, conteudo)
    relatorio, erros, _ = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert set(_origens(_estado(lake)).values()) == {NOVO}
    plano = {p.path.name: p for p in converter.inventory(visao / SOURCE_ID)}
    assert plano[ANTIGO].skip_reason == "superado" and plano[NOVO].dataset == REGIAO


def test_nome_fora_do_padrao_e_erro_e_o_zip_nao_converte(tmp_path: Path) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, "benef-regiao_ontem@20261207.zip", _zip(("2512",)))
    materialize_view(raiz, visao)
    resultado = converter.convert(visao / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.converted == 0
    (erro,) = resultado.errors
    assert "benef-regiao_ontem@20261207.zip" in erro and "AAAA-MM-DD" in erro


def test_membro_fora_do_padrao_so_e_erro_no_zip_mais_novo_pela_data(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    ruim = montar_zip(
        {
            "tb_br_2512.csv": ler("regiao/tb_br_2512.csv"),
            "tb_br_202612.csv": ler("regiao/tb_br_2512.csv"),
        }
    )
    # o ZIP ruim é o mais antigo (data do nome) e tem o carimbo MAIS novo
    _guardar(raiz, "benef-regiao_2026-10-05_0900@20270101.zip", ruim)
    _guardar(raiz, ZIP2)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    # e vira erro quando passa a ser o mais novo
    _guardar(raiz, "benef-regiao_2027-06-01_0900@20270601.zip", ruim)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    (erro,) = resultado.errors
    assert "benef-regiao_2027-06-01_0900@20270601.zip: membro tb_br_202612.csv" in erro


# --- regravação no mesmo dia: o nome leva a hora da listagem --------------------------

DIA_A = "benef-regiao_2027-03-06_0900@20270306.zip"  # 2603 a 2612, às 09:00
#: Regravado às 23:00 do mesmo dia local: o ``Last-Modified`` (UTC) já é o dia 7, e o
#: ZIP não traz mais o 2612.
DIA_B = "benef-regiao_2027-03-06_2300@20270307.zip"


def test_regravacao_no_mesmo_dia_da_listagem_sem_um_trimestre_passa_na_auditoria(
    tmp_path: Path,
) -> None:
    """O defeito que a data sozinha deixava: dois ZIPs com o mesmo dia na listagem eram
    duas versões do mesmo nome, e a segunda (sem o 2612) deixava o Parquet do 2612 com
    origem numa versão superada. Com a hora no nome são dois ZIPs vigentes."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, DIA_A, _zip(("2603", "2606", "2609", "2612"), 1))
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, DIA_B, _zip(("2603", "2606", "2609"), 2))
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 3
    assert _origens(_estado(lake)) == {
        "ano=2026/mes=03": DIA_B,
        "ano=2026/mes=06": DIA_B,
        "ano=2026/mes=09": DIA_B,
        "ano=2026/mes=12": DIA_A,  # o ZIP B não traz mais o 2612: continua no A
    }
    do_zero = tmp_path / "lake-do-zero"
    _limpo(*_build(raiz, tmp_path / "visao-do-zero", do_zero)[:2])
    assert _estado(do_zero) == _estado(lake)


def test_mesmo_dia_hora_e_carimbo_com_conteudo_diferente_e_erro_documentado(
    tmp_path: Path,
) -> None:
    """Caso que não acontece (a hora e o minuto da listagem iguais): o ZIP regravado cai
    no mesmo caminho e o trimestre que ele deixou de trazer fica sem ZIP no bruto. Não
    se publica: o conversor acusa o trimestre do lake sem origem, antes da auditoria, e
    a auditoria vê o ``sha256`` do ZIP mudado."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, DIA_A, _zip(("2603", "2606", "2609", "2612"), 1))
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, DIA_A, _zip(("2603", "2606", "2609"), 2))  # mesmo caminho
    relatorio, erros, _ = _build(raiz, visao, lake)
    (erro,) = erros
    assert "trimestres que o lake já tem e o bruto não traz mais: 2026-T4" in erro
    assert "nenhum ZIP regional guardado traz esses trimestres" in erro
    assert not relatorio.ok
    assert "sha256_divergente" in {f.category for f in relatorio.findings}


def test_mesmo_nome_com_dois_carimbos_so_vale_o_mais_novo_e_o_que_sumiu_e_erro(
    tmp_path: Path,
) -> None:
    """Outro caso que não acontece: duas versões do mesmo nome lógico (carimbos
    diferentes). Vale a de maior carimbo, como em todo dataset; o trimestre que só a
    anterior trazia é erro do dataset, com a causa, e não uma origem superada."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    antiga = "benef-regiao_2027-03-06_0900@20270306.zip"
    nova = "benef-regiao_2027-03-06_0900@20270307.zip"
    _guardar(raiz, antiga, _zip(("2603", "2606", "2609", "2612"), 1))
    _limpo(*_build(raiz, visao, lake)[:2])
    _guardar(raiz, nova, _zip(("2603", "2606", "2609"), 2))
    _, erros, _ = _build(raiz, visao, lake)
    (erro,) = erros
    assert "trimestres que o lake já tem e o bruto não traz mais: 2026-T4" in erro


# --- o lake tem um trimestre que nenhum ZIP guardado traz -----------------------------


def test_zip_removido_do_bruto_deixa_trimestre_do_lake_sem_origem_e_e_erro(
    tmp_path: Path,
) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, ZIP1)  # 2512 a 2609
    _guardar(raiz, ZIP2)  # 2603 a 2612
    _limpo(*_build(raiz, visao, lake)[:2])
    (raiz / SOURCE_ID / REGIAO / ZIP1).unlink()  # só o ZIP1 trazia o 2512
    _, erros, _ = _build(raiz, visao, lake)
    (erro,) = erros
    assert "trimestres que o lake já tem e o bruto não traz mais: 2025-T4" in erro
    assert "nenhum ZIP regional guardado traz esses trimestres" in erro
    assert "não se publica" in erro


def test_primeira_carga_e_lake_vazio_nao_acusam_nada(tmp_path: Path) -> None:
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, ZIP3)
    _limpo(*_build(raiz, visao, lake)[:2])


# --- a ordem é a do nome, não a do carimbo de coleta ----------------------------------


def test_a_ordem_dos_zips_e_a_do_nome_nao_a_do_carimbo(tmp_path: Path) -> None:
    """O ZIP de nome mais antigo foi coletado depois (carimbo maior): o de nome mais
    novo é quem fornece os trimestres em comum."""
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    velho_coletado_depois = "benef-regiao_2027-01-04_0900@20270110.zip"
    novo_coletado_antes = "benef-regiao_2027-02-01_0900@20270105.zip"
    _guardar(raiz, velho_coletado_depois, _zip(("2603", "2606", "2609", "2612"), 1))
    _guardar(raiz, novo_coletado_antes, _zip(("2603", "2606", "2609", "2612"), 2))
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    assert set(_origens(_estado(lake)).values()) == {novo_coletado_antes}


def test_o_nome_antigo_e_o_mais_antigo_mesmo_com_o_carimbo_mais_novo(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar(raiz, "benef-regiao@20270301.zip", _zip(JANELAS[ZIP1], 0))
    _guardar(raiz, ZIP1, _zip(JANELAS[ZIP1], 1))  # carimbo 20261005, mas tem data
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    assert set(_origens(_estado(lake)).values()) == {ZIP1}


# --- a janela que anda para trás ------------------------------------------------------


def test_zip_antigo_reposto_com_data_nova_vira_aviso_nao_erro(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar(raiz, ZIP1)  # 2512 a 2609
    _guardar(raiz, ZIP2)  # 2603 a 2612
    reposto = "benef-regiao_2027-02-01_1000@20270201.zip"
    _guardar(raiz, reposto, _zip(JANELAS[ZIP1], 3))  # a janela do ZIP1, de novo
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    (aviso,) = resultado.warnings
    assert reposto in aviso and "traz até 2026-09" in aviso
    assert ZIP2 in aviso and "traz até 2026-12" in aviso
    # os trimestres em comum passaram a vir do ZIP reposto (a ordem é a do nome)
    assert _origens(_estado(lake))["ano=2026/mes=03"] == reposto


def test_janela_que_so_anda_para_a_frente_nao_tem_aviso(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    for nome in (ZIP1, ZIP2, ZIP3):
        _guardar(raiz, nome)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == [] and resultado.warnings == []


# --- a saída dividida em partes -------------------------------------------------------


def test_a_cura_de_origem_olha_todas_as_partes_da_saida(tmp_path: Path) -> None:
    from ans_fetcher import lake as lake_mod

    pasta = tmp_path / "ano=2025" / "mes=12"
    pasta.mkdir(parents=True)
    quadro = pl.DataFrame({"a": [1]})

    def parte(nome: str, origem: str) -> None:
        quadro.write_parquet(pasta / nome, metadata={"quantilica.origin_file": origem})

    parte("benef-regiao-001.parquet", "novo.zip")
    parte("benef-regiao-002.parquet", "antigo.zip")  # só a segunda cita o antigo
    parte("outro-dataset.parquet", "qualquer.zip")  # não é parte desta saída
    assert lake_mod._origem_difere(tmp_path, "2025-12", "novo.zip") is True
    parte("benef-regiao-002.parquet", "novo.zip")
    assert lake_mod._origem_difere(tmp_path, "2025-12", "novo.zip") is False
    assert (
        lake_mod._origem_difere(tmp_path, "2026-03", "novo.zip") is False
    )  # sem pasta


def test_zip_reposto_some_o_aviso_quando_um_zip_posterior_assume_os_trimestres(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar(raiz, ZIP1)  # 2512 a 2609
    _guardar(raiz, ZIP2)  # 2603 a 2612
    reposto = "benef-regiao_2027-02-01_1530@20270201.zip"
    _guardar(raiz, reposto, _zip(("2603", "2606", "2609"), 3))
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert len(resultado.warnings) == 1  # o ZIP reposto regride

    certo = "benef-regiao_2027-02-01_1800@20270201.zip"  # a janela certa, depois dele
    _guardar(raiz, certo, _zip(JANELAS[ZIP2], 4))
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == [] and resultado.warnings == []
    assert set(_origens(_estado(lake)).values()) == {ZIP1, certo}


def test_aviso_de_regressao_fica_enquanto_o_zip_reposto_ainda_e_origem(
    tmp_path: Path,
) -> None:
    """O ZIP posterior assume os trimestres que ele traz, mas o 2512 só o ZIP reposto
    (e o ZIP1) trazem: o 2512 continua vindo do reposto, e o aviso diz só esse."""
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar(raiz, ZIP1)
    _guardar(raiz, ZIP2)
    _guardar(raiz, "benef-regiao_2027-02-01_1530@20270201.zip", _zip(JANELAS[ZIP1], 3))
    _guardar(raiz, "benef-regiao_2027-02-01_1800@20270201.zip", _zip(JANELAS[ZIP2], 4))
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    (aviso,) = resultado.warnings
    assert "(2025-12)" in aviso and "2026-03" not in aviso


# --- a hora do nome contra o Last-Modified do arquivo baixado ------------------------


def _guardar_com_manifesto(raiz: Path, nome: str, last_modified: str | None) -> Path:
    arquivo = _guardar(raiz, nome, _zip(("2512",)))
    gravar_manifesto(arquivo, last_modified)
    return arquivo


def test_hora_do_nome_confere_a_menos_do_fuso(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    # a listagem real: 09:22 locais (UTC-3) e Last-Modified 12:22:19Z
    _guardar_com_manifesto(raiz, NOVO, "2026-12-07T12:22:19Z")
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == [] and resultado.warnings == []


def test_hora_do_nome_diferente_da_do_arquivo_e_erro_do_dataset(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar_com_manifesto(raiz, NOVO, "2026-12-07T18:40:05Z")  # regravado às 15:40
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    (erro,) = resultado.errors
    assert "o nome diz 09:22" in erro and "2026-12-07 18:40 UTC" in erro


def test_manifesto_sem_last_modified_e_aviso_e_sem_manifesto_nao_confere(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar_com_manifesto(raiz, NOVO, None)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    (aviso,) = resultado.warnings
    assert "não traz o Last-Modified" in aviso
    sem = tmp_path / "sem"
    _guardar(sem, NOVO, _zip(("2512",)))
    resultado = converter.convert(sem / SOURCE_ID, tmp_path / "l2", datasets=[REGIAO])
    assert resultado.errors == [] and resultado.warnings == []


def test_nome_antigo_fica_fora_da_conferencia_de_hora(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar_com_manifesto(raiz, ANTIGO, "2026-12-07T12:22:19Z")
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []  # só o aviso do nome antigo
    (aviso,) = resultado.warnings
    assert "padrão antigo" in aviso


# --- Parquet avulso na partição -------------------------------------------------------


def test_parquet_avulso_na_particao_e_erro_e_nao_e_apagado(tmp_path: Path) -> None:
    """O que um conversor de outra versão deixou (o Parquet com o nome do ZIP ao lado
    do ``benef-regiao.parquet``): duplicaria as linhas, e o build não pode publicar."""
    raiz, visao, lake = tmp_path / "raw", tmp_path / "visao", tmp_path / "lake"
    _guardar(raiz, NOVO, _zip(("2512", "2603")))
    _limpo(*_build(raiz, visao, lake)[:2])
    base = lake / SOURCE_ID / REGIAO
    avulsos = []
    for pasta in sorted(base.glob("ano=*/mes=*")):
        avulso = pasta / "benef-regiao_2026-12-07_0922.parquet"
        avulso.write_bytes((pasta / "benef-regiao.parquet").read_bytes())
        avulsos.append(avulso)

    _, erros, convertidos = _build(raiz, visao, lake)

    assert convertidos == 0  # nada a reconverter: só o erro
    assert len(erros) == 2
    assert (
        "Parquet avulso em ans/benef-regiao/ano=2025/mes=12/"
        "benef-regiao_2026-12-07_0922.parquet" in erros[0]
    )
    assert "remova o arquivo avulso e converta de novo" in erros[0]
    assert all(a.is_file() for a in avulsos)  # o conversor não apaga o que não gravou
    for a in avulsos:
        a.unlink()
    _limpo(*_build(raiz, visao, lake)[:2])  # removido o avulso, volta a passar


def test_partes_da_saida_nao_sao_avulsas(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _guardar(raiz, NOVO, _zip(("2512",)))
    converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    pasta = lake / SOURCE_ID / REGIAO / "ano=2025" / "mes=12"
    (pasta / "benef-regiao.parquet").rename(pasta / "benef-regiao-001.parquet")
    from ans_fetcher import lake as lake_mod

    resultado = lake_mod.ConvertResult()
    lake_mod._conferir_avulsos(lake, lake / SOURCE_ID / REGIAO, resultado)
    assert resultado.errors == []
