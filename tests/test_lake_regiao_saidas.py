"""``benef-regiao``: um ZIP vira um Parquet por trimestre e declara as saídas.

O ZIP regional traz um CSV por trimestre e o conversor grava um Parquet por trimestre
(``ano=AAAA/mes=MM/benef-regiao.parquet``), todos com o mesmo bruto de origem. Sem a
declaração das saídas (``quantilica.origin_outputs``, no rodapé de cada Parquet) a
auditoria do lake lê uma origem em vários lugares e acusa ``versao_duplicada``; com ela,
confere cada Parquet contra as saídas do ZIP.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from conftest import ler, montar_zip

pytest.importorskip("quantilica.analytics.lake")

from quantilica.analytics.lake import output_id  # noqa: E402
from quantilica.analytics.lake_audit import lake_audit  # noqa: E402
from quantilica.analytics.lake_publish import write_build_manifest  # noqa: E402

from ans_fetcher import lake  # noqa: E402
from ans_fetcher.lake import SOURCE_ID, converter  # noqa: E402

REGIAO = "benef-regiao"


def _zip(*aamm: str) -> bytes:
    base = ler("regiao/tb_br_2512.csv").decode("ascii")
    return montar_zip(
        {
            f"tb_br_{m}.csv": base.replace("2025-12", f"20{m[:2]}-{m[2:]}").encode()
            for m in aamm
        }
    )


def _bruto(tmp_path: Path, **zips: bytes) -> Path:
    """O bruto sob ``<tmp>/entrada/ans/`` (a auditoria quer ``<fonte>/<dataset>``).

    Cada argumento é um ZIP: a chave é o dia da listagem (``2026_12_07``), que vira o
    nome lógico ``benef-regiao_2026-12-07_0900`` e o carimbo ``@20261207``.
    """
    pasta = tmp_path / "entrada" / SOURCE_ID / REGIAO
    pasta.mkdir(parents=True)
    for data, conteudo in zips.items():
        iso = data.replace("_", "-")
        (pasta / f"benef-regiao_{iso}_0900@{data.replace('_', '')}.zip").write_bytes(
            conteudo
        )
    return tmp_path / "entrada"


def _converter(entrada: Path, lake_dir: Path):
    return converter.convert(entrada / SOURCE_ID, lake_dir, datasets=[REGIAO])


def _auditar(entrada: Path, lake_dir: Path):
    """A auditoria local do build, sem escrever no lake nem em estado algum."""
    fonte = lake_dir / SOURCE_ID
    write_build_manifest(
        fonte,
        "teste",
        {
            p.relative_to(fonte).as_posix(): p.stat().st_size
            for p in fonte.rglob("*.parquet")
        },
    )
    return lake_audit(
        lake_dir,
        input_dir=entrada,
        sources=[SOURCE_ID],
        readers=False,
        converters={SOURCE_ID: converter},
        read_only=True,
    )


def _rodape(arquivo: Path) -> dict[str, str]:
    return {
        k.decode(): v.decode()
        for k, v in (pq.read_schema(arquivo).metadata or {}).items()
    }


def test_cada_parquet_declara_as_saidas_do_zip(tmp_path: Path) -> None:
    entrada = _bruto(tmp_path, **{"2026_12_07": _zip("2512", "2603", "2606")})
    resultado = _converter(entrada, tmp_path / "lake")
    assert resultado.errors == [] and resultado.converted == 3
    esperado = sorted(
        output_id({"ano": a, "mes": m}, "benef-regiao")
        for a, m in ((2025, "12"), (2026, "03"), (2026, "06"))
    )
    arquivos = sorted((tmp_path / "lake" / SOURCE_ID / REGIAO).rglob("*.parquet"))
    assert len(arquivos) == 3
    for arquivo in arquivos:
        declaradas = json.loads(_rodape(arquivo)["quantilica.origin_outputs"])
        assert declaradas == esperado
    assert esperado[0] == "ano=2025/mes=12/benef-regiao"


def test_auditoria_nao_acusa_versao_duplicada_do_zip_de_varios_trimestres(
    tmp_path: Path,
) -> None:
    """O caso real: um ZIP com quatro trimestres, um Parquet por trimestre."""
    entrada = _bruto(tmp_path, **{"2026_12_07": _zip("2512", "2603", "2606", "2609")})
    assert _converter(entrada, tmp_path / "lake").errors == []
    relatorio = _auditar(entrada, tmp_path / "lake")
    assert relatorio.findings == [] and relatorio.ok


def test_sem_a_declaracao_a_auditoria_acusa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O controle: a regra da auditoria é real, e é a declaração que a satisfaz."""
    monkeypatch.setattr(lake, "_saidas_da_regiao", lambda _competencias: None)
    entrada = _bruto(tmp_path, **{"2026_12_07": _zip("2512", "2603")})
    assert _converter(entrada, tmp_path / "lake").errors == []
    categorias = [f.category for f in _auditar(entrada, tmp_path / "lake").findings]
    assert categorias == ["versao_duplicada"]


def test_declara_a_uniao_dos_membros_do_zip_mesmo_os_que_outro_zip_assumiu(
    tmp_path: Path,
) -> None:
    """O ZIP antigo declara os dois trimestres; o novo assume 2026-03 e 2026-06."""
    entrada = _bruto(
        tmp_path,
        **{"2026_11_01": _zip("2512", "2603"), "2026_12_01": _zip("2603", "2606")},
    )
    assert _converter(entrada, tmp_path / "lake").errors == []
    assert _auditar(entrada, tmp_path / "lake").ok
    base = tmp_path / "lake" / SOURCE_ID / REGIAO
    antigo = _rodape(base / "ano=2025" / "mes=12" / "benef-regiao.parquet")
    assert (
        antigo["quantilica.origin_file"] == "benef-regiao_2026-11-01_0900@20261101.zip"
    )
    assert json.loads(antigo["quantilica.origin_outputs"]) == [
        "ano=2025/mes=12/benef-regiao",
        "ano=2026/mes=03/benef-regiao",
    ]
    novo = _rodape(base / "ano=2026" / "mes=06" / "benef-regiao.parquet")
    assert novo["quantilica.origin_file"] == "benef-regiao_2026-12-01_0900@20261201.zip"


def test_zip_novo_nao_reconverte_o_que_o_antigo_ja_gravou(tmp_path: Path) -> None:
    """A declaração do ZIP antigo não muda quando chega o novo: o lake não é refeito."""
    entrada = _bruto(tmp_path, **{"2026_11_01": _zip("2512", "2603")})
    lake_dir = tmp_path / "lake"
    assert _converter(entrada, lake_dir).converted == 2
    arquivo = (
        lake_dir / SOURCE_ID / REGIAO / "ano=2025" / "mes=12" / "benef-regiao.parquet"
    )
    antes = arquivo.read_bytes()
    pasta = entrada / SOURCE_ID / REGIAO
    (pasta / "benef-regiao_2026-12-01_0900@20261201.zip").write_bytes(
        _zip("2603", "2606")
    )
    resultado = _converter(entrada, lake_dir)
    assert resultado.errors == []
    assert resultado.converted == 2  # 2026-03 e 2026-06, que passam ao ZIP novo
    assert resultado.skipped == 1  # 2025-12 fica como estava
    assert arquivo.read_bytes() == antes


def test_segunda_conversao_pula_tudo(tmp_path: Path) -> None:
    entrada = _bruto(tmp_path, **{"2026_12_07": _zip("2512", "2603")})
    _converter(entrada, tmp_path / "lake")
    de_novo = _converter(entrada, tmp_path / "lake")
    assert (de_novo.converted, de_novo.skipped, de_novo.errors) == (0, 2, [])


def test_saidas_da_regiao_e_uniao_ordenada_sem_repeticao() -> None:
    saidas = lake._saidas_da_regiao(["2026-06", "2025-12", "2026-06"])
    assert saidas == ["ano=2025/mes=12/benef-regiao", "ano=2026/mes=06/benef-regiao"]
