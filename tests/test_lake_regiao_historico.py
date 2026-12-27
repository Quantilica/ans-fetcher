"""``benef-regiao``: cada ZIP recebido fica guardado e o lake acumula os trimestres.

A ANS regrava ``benef_regiao_geog.zip`` no mesmo nome com os quatro trimestres mais
recentes. O bruto guarda cada ZIP sob um nome lógico com a data da listagem
(``benef-regiao_AAAA-MM-DD`` mais o carimbo de coleta), então a visão vigente do build
(um arquivo por nome lógico) traz **todos** os ZIPs, e a auditoria do lake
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
from conftest import ler, montar_zip

pytest.importorskip("quantilica.analytics.lake")

from quantilica.analytics.lake_audit import AuditReport, lake_audit  # noqa: E402
from quantilica.analytics.lake_publish import write_build_manifest  # noqa: E402
from quantilica.core.lake import materialize_view  # noqa: E402

from ans_fetcher.lake import SOURCE_ID, converter  # noqa: E402

REGIAO = "benef-regiao"
#: Cada ZIP: nome lógico com a data da listagem, carimbo da coleta e a janela de
#: trimestres (``AAMM``) que ele traz. A janela anda um trimestre a cada ZIP novo.
ZIP1 = "benef-regiao_2026-10-05@20261005.zip"
ZIP2 = "benef-regiao_2027-01-04@20270104.zip"
ZIP3 = "benef-regiao_2027-04-05@20270405.zip"
ZIP4 = "benef-regiao_2027-04-20@20270420.zip"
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
    _guardar(raiz, "benef-regiao_2026-10-05@20261005.zip", _zip(JANELAS[ZIP1], 5))
    _guardar(raiz, "benef-regiao_2026-10-05@20261006.zip", _zip(JANELAS[ZIP1], 0))
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4
    assert {v[0] for v in _estado(lake).values()} == {
        "benef-regiao_2026-10-05@20261006.zip"
    }


# --- a transição do nome antigo (sem data) para o nome com a data ---------------------

ANTIGO = "benef-regiao@20261207.zip"
NOVO = "benef-regiao_2026-12-07@20261207.zip"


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
    _guardar(raiz, "benef-regiao_2027-01-04@20270104.zip", _zip(JANELAS[ZIP2], 1))
    relatorio, erros, convertidos = _build(raiz, visao, lake)
    _limpo(relatorio, erros)
    assert convertidos == 4  # 2603, 2606, 2609 passam ao ZIP novo; 2612 é novo
    origens = _origens(_estado(lake))
    assert origens["ano=2025/mes=12"] == ANTIGO
    assert origens["ano=2026/mes=12"] == "benef-regiao_2027-01-04@20270104.zip"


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
    _guardar(raiz, "benef-regiao_2026-10-05@20270101.zip", ruim)
    _guardar(raiz, ZIP2)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    assert resultado.errors == []
    # e vira erro quando passa a ser o mais novo
    _guardar(raiz, "benef-regiao_2027-06-01@20270601.zip", ruim)
    resultado = converter.convert(raiz / SOURCE_ID, lake, datasets=[REGIAO])
    (erro,) = resultado.errors
    assert "benef-regiao_2027-06-01@20270601.zip: membro tb_br_202612.csv" in erro
