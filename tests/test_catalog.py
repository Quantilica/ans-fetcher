"""Catálogo do ans-fetcher: grupos, nomes do bruto e entradas lidas da listagem real."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FakeAns, publicar_tudo
from quantilica.core.identifiers import check_dataset_id, entry_id
from quantilica.core.lake import file_key
from quantilica.core.storage import ConventionalDataRepository

from ans_fetcher.catalog import (
    BASE_PDA,
    GROUP_ALIASES,
    GROUPS,
    list_datasets,
    resolve_group,
)
from ans_fetcher.discover import DescobertaError
from ans_fetcher.storage import DataRepository

PERIODOS_ICB = 66  # 2021-05 a 2026-10 na listagem real de 26/12/2026


@pytest.fixture
def servidor(fake_ans: FakeAns) -> FakeAns:
    publicar_tudo(fake_ans)
    return fake_ans


def _por_grupo(entradas: list[dict]) -> dict[str, list[dict]]:
    por_grupo: dict[str, list[dict]] = {}
    for e in entradas:
        por_grupo.setdefault(e["group"], []).append(e)
    return por_grupo


def test_catalogo_completo_traz_os_sete_grupos(servidor: FakeAns, cliente) -> None:
    entradas = list_datasets(client=cliente, base=servidor.pda)
    por_grupo = _por_grupo(entradas)
    assert list(por_grupo) == list(GROUPS)
    assert len(por_grupo["icb-beneficiarios"]) == PERIODOS_ICB * 28
    assert (
        len(por_grupo["demonstracoes-contabeis"]) == 103
    )  # 2001-T1 a 2026-T3: 25 anos de 4 trimestres e 3 de 2026
    assert [e["year"] for e in por_grupo["nip"]] == list(range(2011, 2027))
    assert [e["year"] for e in por_grupo["hc-ressarcimento"]] == list(range(2018, 2027))
    for grupo in ("operadoras-ativas", "operadoras-canceladas", "benef-regiao"):
        assert len(por_grupo[grupo]) == 1


def test_urls_e_ids_do_icb(servidor: FakeAns, cliente) -> None:
    entradas = list_datasets("icb-beneficiarios", client=cliente, base=servidor.pda)
    por_id = {e["id"]: e for e in entradas}
    ac = por_id["icb-beneficiarios_2026-10-ac"]
    assert ac["url"] == (
        servidor.pda + "informacoes_consolidadas_de_beneficiarios-024/202610/"
        "pda-024-icb-AC-2026_10.zip"
    )
    assert (ac["year"], ac["month"], ac["uf"], ac["ext"]) == (2026, 10, "AC", "zip")
    ufs = {e["uf"] for e in entradas}
    assert len(ufs) == 28 and {"XX", "DF", "SP"} <= ufs
    assert entradas[0]["id"] == "icb-beneficiarios_2021-05-ac"  # em ordem de período


def test_demonstracoes_leem_as_seis_grafias_de_nome(servidor: FakeAns, cliente) -> None:
    entradas = list_datasets(
        "demonstracoes-contabeis", client=cliente, base=servidor.pda
    )
    por_id = {e["id"]: e["url"].rsplit("/", 1)[1] for e in entradas}
    assert por_id["demonstracoes-contabeis_2001-T1"] == "1T2001.zip"
    assert por_id["demonstracoes-contabeis_2007-T1"] == "2007_1_trimestre.zip"
    assert por_id["demonstracoes-contabeis_2011-T4"] == "20120614_2011_4_trimestre.zip"
    assert por_id["demonstracoes-contabeis_2012-T1"] == "20130416_1T2012.zip"
    assert por_id["demonstracoes-contabeis_2013-T2"] == "2013-2t.zip"
    assert por_id["demonstracoes-contabeis_2017-T3"] == "3-Trimestre.zip"
    assert por_id["demonstracoes-contabeis_2026-T3"] == "3T2026.zip"
    assert "demonstracoes-contabeis_2026-T4" not in por_id  # ainda não publicado


def test_arquivos_fixos_nao_pedem_listagem(servidor: FakeAns, cliente) -> None:
    antes = sum(servidor.requests.values())
    entradas = list_datasets("cadop", client=cliente, base=servidor.pda)
    assert sum(servidor.requests.values()) == antes
    assert [e["url"].rsplit("/", 1)[1] for e in entradas] == [
        "Relatorio_cadop.csv",
        "Relatorio_cadop_canceladas.csv",
    ]
    assert {e["id"] for e in entradas} == {"operadoras-ativas", "operadoras-canceladas"}


PASTA_REGIAO = "dados_de_beneficiarios_por_regiao_geografica"
PAGINA_REGIAO = f"/FTP/PDA/{PASTA_REGIAO}/"


def test_regiao_nome_logico_leva_a_data_da_listagem(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    (entrada,) = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    assert entrada["id"] == "benef-regiao_2026-12-07_0922"
    assert (entrada["year"], entrada["month"], entrada["day"]) == (2026, 12, 7)
    assert entrada["url"] == servidor.pda + f"{PASTA_REGIAO}/benef_regiao_geog.zip"
    caminho = DataRepository(tmp_path).path_for_entry(entrada)
    assert caminho.name == "benef-regiao_2026-12-07_0922.zip"
    assert file_key(caminho.name) == entrada["id"]
    # o carimbo é só do arquivo baixado: o id não muda com ele
    from datetime import date

    carimbado = DataRepository(tmp_path).path_for_entry(
        entrada, last_modified=date(2026, 12, 8)
    )
    assert carimbado.name == "benef-regiao_2026-12-07_0922@20261208.zip"
    assert file_key(carimbado.name) == entrada["id"]


def test_regiao_o_mesmo_zip_da_sempre_o_mesmo_nome(servidor: FakeAns, cliente) -> None:
    """O nome vem só da listagem: o ``Last-Modified`` do HEAD (UTC) não entra."""
    primeira = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    # o HEAD do mesmo ZIP diz outro dia (UTC, ou o servidor mudou o fuso): o nome fica
    servidor.arquivo(
        PASTA_REGIAO, "benef_regiao_geog.zip", b"x", '"a-1"', (2026, 12, 6)
    )
    assert list_datasets("benef-regiao", client=cliente, base=servidor.pda) == primeira


def test_regiao_regravado_no_mesmo_dia_e_outro_nome(servidor: FakeAns, cliente) -> None:
    """A hora e o minuto da listagem entram no nome: a regravação do mesmo dia (e o
    carimbo, que é o dia do ``Last-Modified`` em UTC, pode até mudar) é outro ZIP."""
    (primeira,) = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    servidor.pages[PAGINA_REGIAO] = servidor.pages[PAGINA_REGIAO].replace(
        "2026-12-07 09:22", "2026-12-07 23:58"
    )
    (segunda,) = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    assert (primeira["id"], segunda["id"]) == (
        "benef-regiao_2026-12-07_0922",
        "benef-regiao_2026-12-07_2358",
    )


def test_id_do_zip_regional_segue_a_gramatica_do_identificador(
    servidor: FakeAns, cliente
) -> None:
    (entrada,) = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    assert (
        check_dataset_id(entrada["slug"], source_id="ans") == []
    )  # a gramática do slug
    assert entrada["id"] == entry_id("benef-regiao", "2026-12-07", "0922")


def test_regiao_zip_regravado_em_outro_dia_e_outro_nome(
    servidor: FakeAns, cliente
) -> None:
    servidor.pages[PAGINA_REGIAO] = servidor.pages[PAGINA_REGIAO].replace(
        "2026-12-07 09:22", "2027-03-05 08:10"
    )
    (entrada,) = list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    assert entrada["id"] == "benef-regiao_2027-03-05_0810"


@pytest.mark.parametrize(
    "data",
    [
        "",
        "-",
        "07-Dec-2026 09:22",
        "2026-13-07 09:22",
        "2026-12-07",
        "2026-12-07 25:00",
    ],
)
def test_regiao_sem_data_legivel_e_erro_de_listagem_nunca_nome_chutado(
    servidor: FakeAns, cliente, data: str
) -> None:
    servidor.pages[PAGINA_REGIAO] = servidor.pages[PAGINA_REGIAO].replace(
        "2026-12-07 09:22", data
    )
    with pytest.raises(DescobertaError, match="dia e hora legíveis"):
        list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    falhas: dict[str, str] = {}
    entradas = list_datasets(
        "benef-regiao", client=cliente, base=servidor.pda, falhas=falhas
    )
    assert entradas == [] and list(falhas) == ["benef-regiao"]


def test_regiao_pede_a_listagem_uma_vez(servidor: FakeAns, cliente) -> None:
    list_datasets("benef-regiao", client=cliente, base=servidor.pda)
    assert servidor.count("GET", PAGINA_REGIAO) == 1


def test_grupos_e_apelidos(servidor: FakeAns, cliente) -> None:
    assert resolve_group("cadop") == ["operadoras-ativas", "operadoras-canceladas"]
    assert resolve_group("nip") == ["nip"]
    for apelido, grupos in GROUP_ALIASES.items():
        assert apelido not in GROUPS
        assert set(grupos) <= set(GROUPS)
    with pytest.raises(ValueError, match="Grupo desconhecido"):
        list_datasets("grupo_inexistente_xyz", client=cliente, base=servidor.pda)
    assert list_datasets("ressarcimento", client=cliente, base=servidor.pda) == (
        list_datasets("hc-ressarcimento", client=cliente, base=servidor.pda)
    )


def test_grupos_sao_ids_de_dataset_validos() -> None:
    """O group é o dataset_id: kebab-case, sem período, sem repetir a fonte."""
    for group in GROUPS:
        assert check_dataset_id(group, source_id="ans") == []


def test_arquivo_bruto_segue_a_norma(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    """Pasta = group, prefixo do arquivo = pasta e id da entrada = nome sem carimbo."""
    repo = DataRepository(tmp_path)
    entradas = list_datasets(client=cliente, base=servidor.pda)
    assert entradas, "o catálogo não tem entradas: o teste ficaria vazio"
    for entry in entradas:
        path = repo.path_for_entry(entry)
        pasta = path.relative_to(tmp_path).parts[0]
        assert pasta == entry["group"]
        assert path.name.startswith((f"{pasta}_", f"{pasta}@", f"{pasta}."))
        assert file_key(path.name) == entry["id"]


def test_tokens_do_bruto(tmp_path: Path) -> None:
    repo = DataRepository(tmp_path)
    icb = repo.path_for_entry(
        {
            "group": "icb-beneficiarios",
            "year": 2026,
            "month": 10,
            "uf": "SP",
            "ext": "zip",
        }
    )
    assert icb.name == "icb-beneficiarios_2026-10-sp.zip"
    dc = repo.path_for_entry(
        {"group": "demonstracoes-contabeis", "year": 2026, "quarter": 3, "ext": "zip"}
    )
    assert dc.name == "demonstracoes-contabeis_2026-T3.zip"  # T3, sem zero à esquerda
    assert file_key(dc.name) == entry_id("demonstracoes-contabeis", "2026-T3")


def test_repositorio_herda_a_convencao_do_core() -> None:
    assert issubclass(DataRepository, ConventionalDataRepository)
    assert "path_for_entry" not in vars(DataRepository)


def test_listagem_que_nao_e_listagem_e_erro_nao_catalogo_vazio(
    servidor: FakeAns, cliente
) -> None:
    """Página de manutenção com status 200 não vira "pasta sem arquivos"."""
    servidor.manutencao.add("/FTP/PDA/hc_ressarcimento_sus/")
    with pytest.raises(DescobertaError, match="não é uma listagem"):
        list_datasets("hc-ressarcimento", client=cliente, base=servidor.pda)


def test_pasta_fora_do_ar_e_erro(servidor: FakeAns, cliente) -> None:
    del servidor.pages["/FTP/PDA/demandas_dos_consumidores_nip/"]
    with pytest.raises(DescobertaError, match="não consegui listar"):
        list_datasets("nip", client=cliente, base=servidor.pda)


def test_base_padrao_e_a_do_pda() -> None:
    assert BASE_PDA == "https://dadosabertos.ans.gov.br/FTP/PDA/"
