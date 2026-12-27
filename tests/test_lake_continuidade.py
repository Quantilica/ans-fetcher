"""Conversor do lake: período inteiro ausente do bruto é erro do dataset.

O mês incompleto o conversor já recusa (``test_lake_tipado.py``); aqui é o mês que não
tem **nenhum** arquivo, que sem esta conferência sairia como buraco silencioso no lake.
Os arquivos são sintéticos; os testes que só olham os nomes usam arquivos vazios.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import ler, montar_zip

pytest.importorskip("quantilica.analytics.lake")

from ans_fetcher import fontes  # noqa: E402
from ans_fetcher.continuidade import Lacuna  # noqa: E402
from ans_fetcher.lake import _periodos_do_bruto, converter  # noqa: E402

ICB = "icb-beneficiarios"
NIP = "nip"
CONTABEIS = "demonstracoes-contabeis"
REGIAO = "benef-regiao"


def _grava(raiz: Path, dataset: str, nome: str, conteudo: bytes) -> None:
    pasta = raiz / dataset
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_bytes(conteudo)


def _grava_icb(raiz: Path, ano: int, mes: int, ufs: tuple[str, ...] | None = None):
    from conftest import UFS_ICB, icb_mes

    for uf, zip_ in icb_mes(ano, mes, ufs or UFS_ICB).items():
        _grava(raiz, ICB, f"{ICB}_{ano}-{mes:02d}-{uf.lower()}@20261207.zip", zip_)


def _grava_nip(raiz: Path, *anos: int) -> None:
    csv = ler("nip/pda-013-demandas_dos_consumidores_nip-2011.csv")
    for ano in anos:
        _grava(raiz, NIP, f"nip_{ano}@20261207.csv", csv)


def _converter(raiz: Path, lake: Path, dataset: str):
    return converter.convert(raiz, lake, datasets=[dataset])


def _erros_de_serie(resultado, texto: str) -> list[str]:
    return [e for e in resultado.errors if texto in e]


# --- o buraco no meio da série ------------------------------------------------------


def test_mes_inteiro_ausente_no_meio_e_erro_com_a_lista(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava_icb(raiz, 2026, 8)
    _grava_icb(raiz, 2026, 10)
    resultado = _converter(raiz, tmp_path / "lake", ICB)
    (erro,) = resultado.errors
    assert erro.startswith(
        "icb-beneficiarios: meses inteiros ausentes do bruto: 2026-09 (o bruto vai de "
        "2026-08 a 2026-10)"
    )
    assert "LACUNAS_DECLARADAS" in erro
    # os meses presentes seguem convertidos: um mês ausente não derruba os outros
    assert resultado.converted == 56


def test_varios_meses_viram_uma_faixa(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2013, 2014, 2018)
    resultado = _converter(raiz, tmp_path / "lake", NIP)
    (erro,) = resultado.errors
    assert "anos inteiros ausentes do bruto: 2012, 2015 a 2017" in erro
    assert resultado.converted == 4


def test_serie_continua_converte_sem_erro(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava_icb(raiz, 2026, 9)
    _grava_icb(raiz, 2026, 10)
    _grava_nip(raiz, 2024, 2025, 2026)
    resultado = converter.convert(raiz, tmp_path / "lake", datasets=[ICB, NIP])
    assert resultado.errors == [] and resultado.warnings == []


def test_um_unico_periodo_nao_tem_buraco(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2026)
    assert _converter(raiz, tmp_path / "lake", NIP).errors == []


def test_mes_parcial_conta_como_presente_e_o_erro_e_o_do_mes_incompleto(
    tmp_path: Path,
) -> None:
    raiz = tmp_path / "raw"
    _grava_icb(raiz, 2026, 9, ufs=("AC", "SP"))
    _grava_icb(raiz, 2026, 10)
    resultado = _converter(raiz, tmp_path / "lake", ICB)
    (erro,) = resultado.errors
    assert "mês incompleto" in erro and "ausentes do bruto" not in erro


def test_mes_parcial_e_mes_ausente_aparecem_juntos(tmp_path: Path) -> None:
    """Meses parciais e meses inteiros que não chegaram ao conversor, juntos: arquivos
    baixados que não estão na pasta do bruto não deixam nenhum registro para recusar."""
    raiz = tmp_path / "raw"
    _grava_icb(raiz, 2026, 7)
    _grava_icb(raiz, 2026, 9, ufs=("AC",))
    _grava_icb(raiz, 2026, 10)
    resultado = _converter(raiz, tmp_path / "lake", ICB)
    assert (
        len(_erros_de_serie(resultado, "meses inteiros ausentes do bruto: 2026-08"))
        == 1
    )
    assert len(_erros_de_serie(resultado, "mês incompleto")) == 1


def test_ausente_em_dataset_nao_pedido_nao_e_conferido(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2026)
    _grava_icb(raiz, 2026, 10)
    assert _converter(raiz, tmp_path / "lake", ICB).errors == []


# --- a lacuna que a fonte tem de verdade --------------------------------------------


def test_lacuna_declarada_com_motivo_e_aceita(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS,
        NIP,
        (Lacuna("2012", "a ANS não publicou o NIP de 2012", fim="2013"),),
    )
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2014)
    resultado = _converter(raiz, tmp_path / "lake", NIP)
    assert resultado.errors == [] and resultado.warnings == []


def test_lacuna_declarada_nao_cobre_o_que_vai_alem_dela(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS, NIP, (Lacuna("2012", "a ANS não publicou 2012"),)
    )
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2015)
    (erro,) = _converter(raiz, tmp_path / "lake", NIP).errors
    assert "anos inteiros ausentes do bruto: 2013 a 2014" in erro


def test_lacuna_declarada_de_um_dataset_nao_vale_para_outro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS, ICB, (Lacuna("2012", "vale só para o ICB"),)
    )
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2013)
    assert len(_converter(raiz, tmp_path / "lake", NIP).errors) == 1


def test_lacuna_declarada_que_a_fonte_passou_a_publicar_vira_aviso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS, NIP, (Lacuna("2012", "a ANS não publicou 2012"),)
    )
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2012, 2013)
    resultado = _converter(raiz, tmp_path / "lake", NIP)
    assert resultado.errors == []
    (aviso,) = resultado.warnings
    assert "lacuna declarada 2012" in aviso and "a ANS não publicou 2012" in aviso


def test_lacuna_declarada_em_rotulo_invalido_e_erro_do_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS, NIP, (Lacuna("2012-03", "rótulo de mês num anual"),)
    )
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2013)
    (erro,) = _converter(raiz, tmp_path / "lake", NIP).errors
    assert "lacunas declaradas inválidas" in erro


# --- conversão incremental: a série inteira, não só o que mudou ----------------------


def test_arquivo_novo_que_abre_buraco_e_acusado_com_o_resto_em_dia(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2012)
    assert _converter(raiz, lake, NIP).errors == []
    _grava_nip(raiz, 2014)  # chega 2014; 2013 nunca veio
    resultado = _converter(raiz, lake, NIP)
    assert resultado.skipped == 2 and resultado.converted == 1  # só o novo é lido
    (erro,) = resultado.errors
    assert "anos inteiros ausentes do bruto: 2013" in erro


def test_buraco_entre_arquivos_ja_convertidos_continua_acusado(tmp_path: Path) -> None:
    """Nada novo no bruto: a segunda rodada pula tudo e o buraco segue erro."""
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2013)
    primeiro = _converter(raiz, lake, NIP)
    segundo = _converter(raiz, lake, NIP)
    assert segundo.converted == 0 and segundo.skipped == 2
    assert len(primeiro.errors) == len(segundo.errors) == 1


# --- as pontas: o que o lake já publicado sabe ---------------------------------------


def test_periodo_do_lake_que_o_bruto_nao_traz_mais_e_erro(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2012, 2013)
    assert _converter(raiz, lake, NIP).errors == []
    (raiz / NIP / "nip_2013@20261207.csv").unlink()  # a ponta some do bruto
    resultado = _converter(raiz, lake, NIP)
    (erro,) = resultado.errors
    assert "anos que o lake já tem e o bruto não traz mais: 2013" in erro
    assert "(o bruto vai de 2011 a 2012)" in erro


def test_bruto_do_dataset_sumido_por_inteiro_com_lake_publicado_e_erro(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2012)
    assert _converter(raiz, lake, NIP).errors == []
    for arquivo in (raiz / NIP).glob("nip_*"):
        arquivo.unlink()  # a pasta continua, mas sem nenhum período
    (erro,) = _converter(raiz, lake, NIP).errors
    assert "anos que o lake já tem e o bruto não traz mais: 2011 a 2012" in erro
    assert "o bruto não traz nenhum período" in erro


def test_pasta_do_bruto_inexistente_com_lake_publicado_tambem_e_erro(
    tmp_path: Path,
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011)
    assert _converter(raiz, lake, NIP).errors == []
    (raiz / NIP / "nip_2011@20261207.csv").unlink()
    (raiz / NIP).rmdir()
    (erro,) = _converter(raiz, lake, NIP).errors
    assert "anos que o lake já tem e o bruto não traz mais: 2011" in erro


def test_bruto_vazio_na_primeira_carga_e_inerte(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    (raiz / NIP).mkdir(parents=True)
    resultado = _converter(raiz, tmp_path / "lake", NIP)
    assert resultado.errors == [] and resultado.warnings == []


def test_ponta_ausente_sem_lake_anterior_o_bruto_sozinho_nao_pega(
    tmp_path: Path,
) -> None:
    """O limite da checagem: sem lake publicado nem lista do esperado, a ponta passa."""
    raiz = tmp_path / "raw"
    _grava_nip(raiz, 2011, 2012)  # 2013 e 2014 existem na fonte, mas não vieram
    assert _converter(raiz, tmp_path / "lake", NIP).errors == []


def test_icb_ponta_que_sumiu_do_bruto_e_acusada_pelo_lake(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_icb(raiz, 2026, 9)
    _grava_icb(raiz, 2026, 10)
    assert _converter(raiz, lake, ICB).errors == []
    for arquivo in (raiz / ICB).glob(f"{ICB}_2026-10-*"):
        arquivo.unlink()
    (erro,) = _converter(raiz, lake, ICB).errors
    assert "meses que o lake já tem e o bruto não traz mais: 2026-10" in erro


def test_periodo_do_lake_declarado_como_lacuna_nao_e_acusado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2012, 2013)
    _converter(raiz, lake, NIP)
    (raiz / NIP / "nip_2012@20261207.csv").unlink()
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS, NIP, (Lacuna("2012", "a ANS retirou o ano"),)
    )
    assert _converter(raiz, lake, NIP).errors == []


def test_buraco_que_o_lake_tambem_tem_nao_e_acusado_duas_vezes(tmp_path: Path) -> None:
    raiz, lake = tmp_path / "raw", tmp_path / "lake"
    _grava_nip(raiz, 2011, 2012, 2013)
    _converter(raiz, lake, NIP)
    (raiz / NIP / "nip_2012@20261207.csv").unlink()
    erros = _converter(raiz, lake, NIP).errors
    assert len(erros) == 1 and "ausentes do bruto: 2012" in erros[0]


# --- as outras séries (nomes) ---------------------------------------------------------


def test_periodos_do_bruto_das_demonstracoes_por_trimestre(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    for nome in ("2025-T3", "2025-T4", "2026-T2"):
        _grava(raiz, CONTABEIS, f"{CONTABEIS}_{nome}@20261207.zip", b"")
    _grava(raiz, CONTABEIS, "outro-nome@20261207.zip", b"")  # a conversão o acusa
    periodos = _periodos_do_bruto(raiz, CONTABEIS)
    serie = fontes.SERIES[CONTABEIS]
    assert periodos == {
        serie.ler("2025-T3"),
        serie.ler("2025-T4"),
        serie.ler("2026-T2"),
    }


def test_demonstracoes_sem_o_trimestre_do_meio_e_erro(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    for nome in ("2025-T3", "2026-T1"):
        _grava(raiz, CONTABEIS, f"{CONTABEIS}_{nome}@20261207.zip", b"")
    resultado = converter.convert(raiz, tmp_path / "lake", datasets=[CONTABEIS])
    assert _erros_de_serie(
        resultado, "trimestres inteiros ausentes do bruto: 2025-T4 (o bruto vai de"
    )


def _zip_regiao(*aamm: str) -> bytes:
    base = ler("regiao/tb_br_2512.csv").decode("ascii")
    return montar_zip(
        {
            f"tb_br_{m}.csv": base.replace("2025-12", f"20{m[:2]}-{m[2:]}").encode()
            for m in aamm
        }
    )


def test_regiao_sem_um_trimestre_no_meio_e_erro(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava(
        raiz,
        REGIAO,
        "benef-regiao_2026-12-07_0922@20261207.zip",
        _zip_regiao("2512", "2606"),
    )
    resultado = converter.convert(raiz, tmp_path / "lake", datasets=[REGIAO])
    (erro,) = resultado.errors
    assert "trimestres inteiros ausentes do bruto: 2026-T1" in erro
    assert "(o bruto vai de 2025-T4 a 2026-T2)" in erro


def test_regiao_com_trimestres_seguidos_nao_tem_erro(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava(
        raiz,
        REGIAO,
        "benef-regiao_2026-12-07_0922@20261207.zip",
        _zip_regiao("2512", "2603", "2606"),
    )
    assert converter.convert(raiz, tmp_path / "lake", datasets=[REGIAO]).errors == []


def test_regiao_trimestres_de_zips_diferentes_formam_a_serie(tmp_path: Path) -> None:
    """Cada ZIP guardado traz uma janela: a série é a união delas, sem buraco."""
    raiz = tmp_path / "raw"
    _grava(
        raiz, REGIAO, "benef-regiao_2026-10-05_0900@20261005.zip", _zip_regiao("2512")
    )
    _grava(
        raiz, REGIAO, "benef-regiao_2027-01-04_0900@20270104.zip", _zip_regiao("2603")
    )
    assert converter.convert(raiz, tmp_path / "lake", datasets=[REGIAO]).errors == []


def test_regiao_buraco_entre_zips_de_datas_diferentes_e_erro(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava(
        raiz, REGIAO, "benef-regiao_2026-10-05_0900@20261005.zip", _zip_regiao("2512")
    )
    _grava(
        raiz, REGIAO, "benef-regiao_2027-04-05_0900@20270405.zip", _zip_regiao("2606")
    )
    (erro,) = converter.convert(raiz, tmp_path / "lake", datasets=[REGIAO]).errors
    assert "trimestres inteiros ausentes do bruto: 2026-T1" in erro


def test_cadop_nao_tem_serie(tmp_path: Path) -> None:
    raiz = tmp_path / "raw"
    _grava(
        raiz,
        "operadoras-ativas",
        "operadoras-ativas@20261225.csv",
        ler("cadop/Relatorio_cadop.csv"),
    )
    assert _periodos_do_bruto(raiz, "operadoras-ativas") is None
