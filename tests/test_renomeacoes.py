"""Regra de renomeação do bruto: o ZIP regional ganha a data da listagem no nome."""

from __future__ import annotations

import pytest
from quantilica.core.renames import Renomeacao, load_rule, resolve

from ans_fetcher.fontes import entrada_benef_regiao
from ans_fetcher.renomeacoes import DATA_DA_LISTAGEM, renomear

ANTIGO = "ans/benef-regiao/benef-regiao@20261207.zip"
NOVO = "ans/benef-regiao/benef-regiao_2026-12-07_0922@20261207.zip"


def test_zip_guardado_ganha_a_data_da_listagem() -> None:
    assert renomear(ANTIGO) == NOVO


def test_o_manifesto_nao_e_caminho_da_regra() -> None:
    """A regra só vê caminhos de dado; o manifesto ao lado é reescrito à parte."""
    assert renomear(ANTIGO + ".manifest.json") is None


def test_regra_e_idempotente_e_ignora_o_que_nao_e_do_zip_antigo() -> None:
    assert renomear(NOVO) is None
    assert renomear("ans/nip/nip_2026@20261207.csv") is None
    assert renomear("ans/benef-regiao/dicionario.pdf") is None
    assert renomear("b3/benef-regiao/benef-regiao@20261207.zip") is None


@pytest.mark.parametrize(
    "caminho",
    [
        "ans/benef-regiao/benef-regiao@20261101.zip",  # carimbo sem data conhecida
        "ans/benef-regiao/benef-regiao.zip",  # sem carimbo
    ],
)
def test_data_desconhecida_e_erro_nao_chute(caminho: str) -> None:
    with pytest.raises(ValueError, match="sem data conhecida"):
        renomear(caminho)


def test_o_nome_novo_e_o_que_o_sync_da_para_o_mesmo_zip() -> None:
    """O dia e a hora da tabela são os da listagem real; o id é o nome sem carimbo."""
    dia, hora = DATA_DA_LISTAGEM["20261207"].split("_")
    entrada = entrada_benef_regiao(f"{dia} {hora[:2]}:{hora[2:]}  ")
    assert NOVO.split("/")[-1].split("@")[0] == entrada.id


def test_resolve_do_core_aceita_a_regra_e_mantem_o_dataset() -> None:
    """O ``resolve`` do core: o caminho novo e o ``dataset_id`` da pasta."""
    assert resolve(renomear, ANTIGO) == Renomeacao(NOVO, "benef-regiao")
    assert resolve(renomear, NOVO) is None


def test_a_regra_esta_declarada_no_ponto_de_entrada() -> None:
    regra = load_rule("ans")
    assert regra is not None and regra is renomear
