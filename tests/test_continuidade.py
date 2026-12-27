"""A regra de série contínua, sem disco: ``continuidade.py``."""

from __future__ import annotations

import pytest

from ans_fetcher.continuidade import (
    Lacuna,
    SerieAnual,
    SerieMensal,
    SerieTrimestral,
    faixas,
    verificar,
)
from ans_fetcher.fontes import LACUNAS_DECLARADAS, SERIES


def _meses(*rotulos: str) -> set[int]:
    return {SerieMensal.ler(r) for r in rotulos}


@pytest.mark.parametrize(
    ("serie", "rotulo"),
    [
        (SerieMensal, "2025-09"),
        (SerieMensal, "2026-12"),
        (SerieTrimestral, "2025-T3"),
        (SerieTrimestral, "2001-T1"),
        (SerieAnual, "2026"),
    ],
)
def test_rotulo_e_ler_sao_inversos(serie, rotulo: str) -> None:
    assert serie.rotulo(serie.ler(rotulo)) == rotulo


@pytest.mark.parametrize(
    ("serie", "rotulo"),
    [
        (SerieMensal, "2025-13"),
        (SerieMensal, "2025-T1"),
        (SerieTrimestral, "2025-T5"),
        (SerieTrimestral, "2025-03"),
        (SerieAnual, "25"),
    ],
)
def test_rotulo_fora_do_formato_e_erro(serie, rotulo: str) -> None:
    with pytest.raises(ValueError, match="fora do formato"):
        serie.ler(rotulo)


def test_virada_de_ano_e_sequencial() -> None:
    assert SerieMensal.ler("2026-12") + 1 == SerieMensal.ler("2027-01")
    assert SerieTrimestral.ler("2025-T4") + 1 == SerieTrimestral.ler("2026-T1")


def test_serie_continua_nao_tem_ausente() -> None:
    achado = verificar(_meses("2026-11", "2026-12", "2027-01"), SerieMensal)
    assert achado.ausentes == () and achado.aceitas == () and achado.obsoletas == ()
    assert SerieMensal.rotulo(achado.primeiro or 0) == "2026-11"
    assert SerieMensal.rotulo(achado.ultimo or 0) == "2027-01"


def test_mes_ausente_no_meio_e_achado() -> None:
    achado = verificar(_meses("2025-08", "2026-02"), SerieMensal)
    assert faixas(achado.ausentes, SerieMensal) == "2025-09 a 2026-01"
    assert len(achado.ausentes) == 5


def test_varias_faixas_e_meses_soltos() -> None:
    presentes = _meses("2025-01", "2025-04", "2025-06", "2025-07", "2025-10")
    achado = verificar(presentes, SerieMensal)
    assert faixas(achado.ausentes, SerieMensal) == (
        "2025-02 a 2025-03, 2025-05, 2025-08 a 2025-09"
    )


def test_as_pontas_nao_sao_buraco() -> None:
    """Antes do primeiro e depois do último o bruto sozinho não prova nada."""
    achado = verificar(_meses("2026-03", "2026-04"), SerieMensal)
    assert achado.ausentes == ()


def test_serie_vazia_e_de_um_so_periodo() -> None:
    assert verificar([], SerieMensal).primeiro is None
    unico = verificar(_meses("2026-10"), SerieMensal)
    assert unico.ausentes == () and unico.primeiro == unico.ultimo


def test_trimestre_e_ano_ausentes() -> None:
    tri = {SerieTrimestral.ler(r) for r in ("2025-T4", "2026-T2")}
    assert faixas(verificar(tri, SerieTrimestral).ausentes, SerieTrimestral) == (
        "2026-T1"
    )
    anos = {SerieAnual.ler(r) for r in ("2011", "2013", "2014", "2017")}
    assert faixas(verificar(anos, SerieAnual).ausentes, SerieAnual) == (
        "2012, 2015 a 2016"
    )


def test_lacuna_declarada_e_aceita_e_so_ela() -> None:
    presentes = _meses("2025-08", "2026-02")
    lacuna = Lacuna("2025-09", "a ANS nunca publicou", fim="2025-10")
    achado = verificar(presentes, SerieMensal, [lacuna])
    assert faixas(achado.aceitas, SerieMensal) == "2025-09 a 2025-10"
    assert faixas(achado.ausentes, SerieMensal) == "2025-11 a 2026-01"
    assert achado.obsoletas == ()


def test_lacuna_so_com_inicio_vale_um_periodo() -> None:
    achado = verificar(
        _meses("2025-08", "2025-10"), SerieMensal, [Lacuna("2025-09", "motivo")]
    )
    assert achado.ausentes == () and len(achado.aceitas) == 1


def test_lacuna_declarada_de_periodo_que_existe_e_obsoleta() -> None:
    lacuna = Lacuna("2025-09", "motivo", fim="2025-10")
    achado = verificar(_meses("2025-08", "2025-09", "2025-11"), SerieMensal, [lacuna])
    assert achado.obsoletas == (lacuna,)
    assert faixas(achado.aceitas, SerieMensal) == "2025-10"


def test_lacuna_fora_do_intervalo_da_serie_nao_e_obsoleta_nem_aceita_nada() -> None:
    lacuna = Lacuna("2020-01", "motivo")
    achado = verificar(_meses("2025-08", "2025-10"), SerieMensal, [lacuna])
    assert achado.obsoletas == () and achado.aceitas == ()
    assert len(achado.ausentes) == 1


def test_lacuna_sem_motivo_nao_vale() -> None:
    with pytest.raises(ValueError, match="declare o motivo"):
        Lacuna("2025-09", "  ")


def test_lacuna_com_fim_antes_do_inicio_e_erro() -> None:
    with pytest.raises(ValueError, match="fim antes do início"):
        verificar(
            _meses("2025-01"), SerieMensal, [Lacuna("2025-09", "x", fim="2025-03")]
        )


def test_lacuna_em_rotulo_de_outra_serie_e_erro() -> None:
    with pytest.raises(ValueError, match="fora do formato"):
        verificar(_meses("2025-01"), SerieMensal, [Lacuna("2025-T1", "x")])


def test_nenhum_dataset_tem_lacuna_declarada_sem_estar_em_uma_serie() -> None:
    assert set(LACUNAS_DECLARADAS) <= set(SERIES)


def test_toda_lacuna_declarada_no_codigo_e_valida() -> None:
    """As declarações reais leem no rótulo da série do grupo e trazem motivo."""
    for grupo, lacunas in LACUNAS_DECLARADAS.items():
        verificar([], SERIES[grupo], lacunas)
        assert all(lacuna.motivo.strip() for lacuna in lacunas)
