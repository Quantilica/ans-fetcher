"""``discover``: padrões de nome, alarmes de mudança e o relógio (virada de 2026 para
2027).

O catálogo lê a listagem do servidor, então o ano novo entra sem edição de código. O
``discover`` é o alarme: pasta nova, nome fora do padrão, mês incompleto, atraso da ANS
e competência ainda não coletada.
"""

from __future__ import annotations

import ast
import datetime as dt
from pathlib import Path

import pytest
from conftest import FakeAns, gravar_manifesto, publicar_tudo

from ans_fetcher import catalog, discover, fontes, listagem
from ans_fetcher._catalog_base import DatasetEntry
from ans_fetcher.catalog import list_datasets
from ans_fetcher.continuidade import Lacuna
from ans_fetcher.discover import (
    ano_esperado,
    competencia_icb_esperada,
    trimestre_do_nome,
    trimestre_esperado,
)
from ans_fetcher.discover import discover as descobrir_mudancas

HOJE = dt.date(2026, 12, 26)
PASTA_ICB = "informacoes_consolidadas_de_beneficiarios-024"


@pytest.fixture
def servidor(fake_ans: FakeAns) -> FakeAns:
    publicar_tudo(fake_ans)
    return fake_ans


LISTAGENS = Path(__file__).parent / "fixtures" / "listagens"


def _pagina_com(arquivo: str, *pastas: str) -> str:
    """A listagem real ``arquivo`` com mais linhas de pasta, no HTML do servidor."""
    corpo = (LISTAGENS / arquivo).read_text("latin-1")
    linhas = "".join(
        f'<tr><td><a href="{p}">{p}</a></td><td align="right">2027-01-07 10:31  </td>'
        '<td align="right">  - </td></tr>\n'
        for p in pastas
    )
    return corpo.replace("</table>", linhas + "</table>")


def _grupo(entradas: list[dict], grupo: str) -> list[dict]:
    return [e for e in entradas if e["group"] == grupo]


# --- a listagem -----------------------------------------------------------------------


def test_parse_da_listagem_real() -> None:
    html = (Path(__file__).parent / "fixtures/listagens/pda_raiz.html").read_text(
        "latin-1"
    )
    itens = listagem.parse_autoindex(html)
    pastas = [i.nome for i in itens if i.diretorio]
    assert len(pastas) == 55
    assert {
        "TISS/",
        "demonstracoes_contabeis/",
        "informacoes_consolidadas_de_beneficiarios-024/",
    } <= set(pastas)
    assert "/FTP/" not in [i.nome for i in itens]  # a pasta-mãe não entra


def test_nome_longo_truncado_no_texto_do_link_vale_o_href() -> None:
    """O autoindex corta o texto do link (``pda-013-demandas_dos..>``): vale o href."""
    html = (Path(__file__).parent / "fixtures/listagens/nip.html").read_text("latin-1")
    nomes = [i.nome for i in listagem.parse_autoindex(html) if not i.diretorio]
    assert "pda-013-demandas_dos_consumidores_nip-2026.csv" in nomes


def test_pastas_conhecidas_do_pda_batem_com_a_listagem_real() -> None:
    html = (Path(__file__).parent / "fixtures/listagens/pda_raiz.html").read_text(
        "latin-1"
    )
    reais = {i.nome.rstrip("/") for i in listagem.parse_autoindex(html) if i.diretorio}
    assert reais == set(fontes.PASTAS_DO_PDA)


# --- nomes das demonstrações contábeis ------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "ano", "esperado"),
    [
        ("1T2001.zip", 2001, (2001, 1)),
        ("2007_1_trimestre.zip", 2007, (2007, 1)),
        ("20120614_2011_4_trimestre.zip", 2011, (2011, 4)),
        ("20130416_2T2012.zip", 2012, (2012, 2)),
        ("2013-3t.zip", 2013, (2013, 3)),
        ("3-Trimestre.zip", 2017, (2017, 3)),
        ("4T2024.zip", 2024, (2024, 4)),
        ("2T2023.ZIP", 2023, (2023, 2)),
    ],
)
def test_trimestre_do_nome(nome: str, ano: int, esperado: tuple[int, int]) -> None:
    assert trimestre_do_nome(nome, ano) == esperado


@pytest.mark.parametrize(
    ("nome", "ano"),
    [
        ("5T2024.zip", 2024),  # trimestre inexistente
        ("1T2025.zip", 2024),  # o ano do nome não é o da pasta
        ("2024_trimestre_1.zip", 2024),  # grafia nova
        ("1T2024.rar", 2024),
        ("dados-2024.zip", 2024),
    ],
)
def test_nome_fora_do_padrao_nao_vira_periodo(nome: str, ano: int) -> None:
    assert trimestre_do_nome(nome, ano) is None


# --- mudança de padrão de nome, pasta nova e repetidos --------------------------------


def test_nome_novo_vira_achado_e_nunca_entrada(servidor: FakeAns, cliente) -> None:
    servidor.pagina(
        "demonstracoes_contabeis/2027",
        [
            ("1T2027.zip", "2027-06-10 09:00", "7M"),
            ("2027_T2_demonstracoes.zip", "2027-09-10 09:00", "8M"),
        ],
    )
    achados = discover.listar_contabeis(cliente, servidor.pda)
    ids = {e.id for e in achados.entradas}
    assert (
        "demonstracoes-contabeis_2027-T1" not in ids
    )  # 2027/ não está na raiz publicada
    servidor.pagina(
        "demonstracoes_contabeis",
        [(f"{a}/", "2026-12-08 10:00", "-") for a in range(2001, 2027)]
        + [("2027/", "2027-06-10 09:00", "-")],
    )
    achados = discover.listar_contabeis(cliente, servidor.pda)
    ids = {e.id for e in achados.entradas}
    assert "demonstracoes-contabeis_2027-T1" in ids
    assert achados.nao_reconhecidos == [
        "demonstracoes_contabeis/2027/2027_T2_demonstracoes.zip"
    ]
    assert not any(i.endswith("2027-T2") for i in ids)


def test_dois_zips_do_mesmo_trimestre_ficam_com_o_mais_recente(
    servidor: FakeAns, cliente
) -> None:
    servidor.pagina(
        "demonstracoes_contabeis/2012",
        [
            ("20130416_1T2012.zip", "2013-04-16 10:00", "4M"),
            ("1T2012.zip", "2020-06-18 10:00", "4M"),
        ],
    )
    achados = discover.listar_contabeis(cliente, servidor.pda)
    entrada = next(
        e for e in achados.entradas if e.id == "demonstracoes-contabeis_2012-T1"
    )
    assert entrada.url.endswith("/2012/1T2012.zip")
    assert len(achados.repetidos) == 1 and "1T2012.zip" in achados.repetidos[0]


def test_icb_nome_fora_do_padrao_e_pasta_nova(servidor: FakeAns, cliente) -> None:
    pagina = [
        ("pda-024-icb-AC-2026_10.zip", "2026-12-07 10:31", "400K"),
        ("pda-025-icb-AP-2026_10.zip", "2026-12-07 10:31", "5M"),
        ("pda-024-icb-SP-2026_09.zip", "2026-12-07 10:31", "5M"),
        ("extra/", "2026-12-07 10:31", "-"),
    ]
    servidor.pagina(f"{PASTA_ICB}/202610", pagina)
    achados = discover.listar_icb(cliente, servidor.pda)
    del_mes = [e for e in achados.entradas if (e.year, e.month) == (2026, 10)]
    assert [e.uf for e in del_mes] == ["AC"]
    # prefixo diferente e mês que não bate com a pasta: nome fora do padrão
    assert f"{PASTA_ICB}/202610/pda-025-icb-AP-2026_10.zip" in achados.nao_reconhecidos
    assert f"{PASTA_ICB}/202610/pda-024-icb-SP-2026_09.zip" in achados.nao_reconhecidos
    assert f"{PASTA_ICB}/202610/extra/" in achados.pastas_novas


def test_pasta_de_mes_invalida_no_icb_e_pasta_nova(servidor: FakeAns, cliente) -> None:
    servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"] = _pagina_com(
        "icb_raiz.html", "202613/", "historico/"
    )
    achados = discover.listar_icb(cliente, servidor.pda)
    assert sorted(achados.pastas_novas) == [
        f"{PASTA_ICB}/202613/",
        f"{PASTA_ICB}/historico/",
    ]


# --- o relógio: virada de 2026 para 2027 ----------------------------------------------


def test_virada_de_ano_aparece_sem_editar_o_catalogo(
    servidor: FakeAns, cliente
) -> None:
    """Com ``HC_2027.csv`` e ``2027/1T2027.zip`` publicados, o catálogo os lista."""
    antes = list_datasets(client=cliente, base=servidor.pda)
    assert max(e["year"] for e in _grupo(antes, "hc-ressarcimento")) == 2026
    servidor.pagina(
        "hc_ressarcimento_sus",
        [
            ("HC_2026.csv", "2026-12-06 13:00", "764K"),
            ("HC_2027.csv", "2027-12-06 13:00", "800K"),
        ],
    )
    servidor.pagina(
        "demandas_dos_consumidores_nip",
        [("pda-013-demandas_dos_consumidores_nip-2027.csv", "2027-01-15 08:00", "9M")],
    )
    servidor.pagina(
        "demonstracoes_contabeis",
        [(f"{a}/", "2026-12-08 10:00", "-") for a in range(2001, 2027)]
        + [("2027/", "2027-06-09 10:00", "-")],
    )
    servidor.pagina(
        "demonstracoes_contabeis/2027", [("1T2027.zip", "2027-06-09 10:00", "7M")]
    )
    depois = list_datasets(client=cliente, base=servidor.pda)
    assert max(e["year"] for e in _grupo(depois, "hc-ressarcimento")) == 2027
    assert any(e["id"] == "nip_2027" for e in depois)
    assert any(e["id"] == "demonstracoes-contabeis_2027-T1" for e in depois)
    novo = next(e for e in depois if e["id"] == "hc-ressarcimento_2027")
    assert novo["url"] == servidor.pda + "hc_ressarcimento_sus/HC_2027.csv"


def test_ano_novo_sem_o_primeiro_arquivo_nao_quebra_o_catalogo(
    servidor: FakeAns, cliente
) -> None:
    """Em janeiro a pasta do ano novo pode existir, vazia: é o trimestre que falta."""
    servidor.pagina(
        "demonstracoes_contabeis",
        [(f"{a}/", "2026-12-08 10:00", "-") for a in range(2001, 2027)]
        + [("2027/", "2027-01-02 10:00", "-")],
    )
    servidor.pagina("demonstracoes_contabeis/2027", [])  # só a pasta-mãe
    entradas = list_datasets(
        "demonstracoes-contabeis", client=cliente, base=servidor.pda
    )
    assert (entradas[-1]["year"], entradas[-1]["quarter"]) == (2026, 3)


def test_icb_de_2027_aparece_na_pasta_nova(servidor: FakeAns, cliente) -> None:
    """A pasta ``202701/`` (um ano que o código nunca viu) entra sem editar o
    catálogo."""
    servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"] = _pagina_com("icb_raiz.html", "202701/")
    servidor.pagina(
        f"{PASTA_ICB}/202701",
        [
            (f"pda-024-icb-{uf}-2027_01.zip", "2027-03-08 10:31", "1M")
            for uf in ("AC", "SP", "XX")
        ],
    )
    icb = list_datasets("icb-beneficiarios", client=cliente, base=servidor.pda)
    assert (icb[-1]["year"], icb[-1]["month"]) == (2027, 1)
    assert [e["id"] for e in icb[-3:]] == [
        "icb-beneficiarios_2027-01-ac",
        "icb-beneficiarios_2027-01-sp",
        "icb-beneficiarios_2027-01-xx",
    ]
    assert icb[-1]["url"].endswith("202701/pda-024-icb-XX-2027_01.zip")


def test_pasta_de_2027_no_icb_nao_e_pasta_desconhecida(
    servidor: FakeAns, cliente
) -> None:
    servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"] = _pagina_com("icb_raiz.html", "202701/")
    servidor.pagina(
        f"{PASTA_ICB}/202701",
        [("pda-024-icb-AC-2027_01.zip", "2027-03-08 10:31", "1M")],
    )
    achados = discover.listar_icb(cliente, servidor.pda)
    assert achados.pastas_novas == [] and achados.nao_reconhecidos == []


# --- a listagem que o leitor não entende, e a pasta-raiz vazia ----------------------

PAGINA_PRE = (
    "<html><body><h1>Index of /FTP/PDA/x</h1><pre>"
    '<a href="?C=N;O=D">Name</a> <hr><a href="/FTP/PDA/">Parent Directory</a>\n'
    '<a href="HC_2026.csv">HC_2026.csv</a> 2026-12-06 13:00  764K\n</pre></body></html>'
)


def test_formato_pre_e_erro_nao_lista_vazia(servidor: FakeAns, cliente) -> None:
    servidor.pages["/FTP/PDA/hc_ressarcimento_sus/"] = PAGINA_PRE
    with pytest.raises(
        listagem.DescobertaError, match="links que o leitor não entende"
    ):
        listagem.listar(cliente, servidor.pda + "hc_ressarcimento_sus/")


def test_pagina_com_tabela_mas_sem_pasta_mae_nem_ordenacao_nao_e_listagem(
    servidor: FakeAns, cliente
) -> None:
    servidor.pages["/FTP/PDA/qualquer/"] = (
        '<html><body>Index of /x<table><tr><td><a href="a.csv">a.csv</a></td>'
        '<td align="right">2026-12-06 13:00  </td>'
        '<td align="right">1K</td></tr></table>'
        "</body></html>"
    )
    with pytest.raises(listagem.DescobertaError, match="não é uma listagem"):
        listagem.listar(cliente, servidor.pda + "qualquer/")


def test_pasta_vazia_vale_so_em_subpasta_de_periodo(servidor: FakeAns, cliente) -> None:
    assert listagem.listar(cliente, servidor.pda + "demonstracoes_contabeis/2026/")
    servidor.pagina("demonstracoes_contabeis/2027", [])
    assert (
        listagem.listar(cliente, servidor.pda + "demonstracoes_contabeis/2027/") == []
    )
    for pasta, grupo in (
        (PASTA_ICB, "icb-beneficiarios"),
        ("demonstracoes_contabeis", "demonstracoes-contabeis"),
        ("demandas_dos_consumidores_nip", "nip"),
        ("hc_ressarcimento_sus", "hc-ressarcimento"),
        ("operadoras_de_plano_de_saude_ativas", "operadoras-ativas"),
    ):
        servidor.pagina(pasta, [])
        with pytest.raises(listagem.DescobertaError, match="não lista nenhum item"):
            discover.descobrir(cliente, grupo, servidor.pda)


def test_grupo_sem_nenhum_nome_reconhecido_e_erro_mas_o_discover_relata(
    servidor: FakeAns, cliente
) -> None:
    servidor.pagina(
        "hc_ressarcimento_sus", [("tabela_2026.csv", "2026-12-06 13:00", "764K")]
    )
    with pytest.raises(
        discover.DescobertaError, match="nenhum arquivo que o fetcher reconheça"
    ):
        discover.descobrir(cliente, "hc-ressarcimento", servidor.pda)
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert "hc_ressarcimento_sus/tabela_2026.csv" in relatorio.nao_reconhecidos
    assert "hc_ressarcimento_sus (sem arquivos)" in relatorio.pastas_ausentes


# --- um período ilegível: tolerado no sync, erro no discover ------------------------


def test_mes_ilegivel_do_icb_so_derruba_os_outros_sem_tolerar(
    servidor: FakeAns, cliente
) -> None:
    del servidor.pages[f"/FTP/PDA/{PASTA_ICB}/202203/"]
    with pytest.raises(discover.DescobertaError, match="202203"):
        discover.listar_icb(cliente, servidor.pda)
    achados = discover.listar_icb(cliente, servidor.pda, tolerar=True)
    assert list(achados.falhas) == [f"{PASTA_ICB}/202203"]
    assert len(achados.entradas) == 65 * 28
    assert not any(e.month == 3 and e.year == 2022 for e in achados.entradas)
    with pytest.raises(discover.DescobertaError):
        descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)


def test_ano_ilegivel_das_demonstracoes_so_derruba_os_outros_sem_tolerar(
    servidor: FakeAns, cliente
) -> None:
    servidor.manutencao.add("/FTP/PDA/demonstracoes_contabeis/2015/")
    achados = discover.listar_contabeis(cliente, servidor.pda, tolerar=True)
    assert list(achados.falhas) == ["demonstracoes_contabeis/2015"]
    assert len(achados.entradas) == 103 - 4
    with pytest.raises(discover.DescobertaError):
        discover.listar_contabeis(cliente, servidor.pda)


# --- o relógio das demonstrações e o arquivo parado ---------------------------------


@pytest.mark.parametrize(
    ("hoje", "esperado"),
    [
        (
            dt.date(2023, 5, 2),
            (2022, 3),
        ),  # 4T2022 saiu com 122 dias: ainda não é atraso
        (dt.date(2023, 5, 14), (2022, 3)),
        (dt.date(2023, 5, 15), (2022, 4)),  # fim + 135 dias
        (dt.date(2022, 7, 9), (2022, 1)),  # 1T2022 saiu com 85 dias; o limite é 100
        (dt.date(2022, 7, 8), (2021, 4)),
    ],
)
def test_quarto_trimestre_tem_prazo_maior(
    hoje: dt.date, esperado: tuple[int, int]
) -> None:
    assert trimestre_esperado(hoje) == esperado


def _com_arquivo_do_ano(servidor: FakeAns, pasta: str, nome: str, data: str) -> None:
    servidor.pagina(pasta, [(nome, data, "764K")])


def test_arquivo_do_ano_corrente_parado_e_acusado(servidor: FakeAns, cliente) -> None:
    _com_arquivo_do_ano(
        servidor, "hc_ressarcimento_sus", "HC_2026.csv", "2026-10-01 13:00"
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.parados == [
        {
            "group": "hc-ressarcimento",
            "id": "hc-ressarcimento_2026",
            "modificado": "2026-10-01",
            "dias": 86,
        }
    ]
    assert relatorio.has_changes


def test_arquivo_regravado_no_ciclo_mensal_nao_e_parado(
    servidor: FakeAns, cliente
) -> None:
    # 45 dias é o limite: HC_2026 de 06/12 e NIP de 07/12 em 26/12 estão em dia
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.parados == []
    relatorio = descobrir_mudancas(
        cliente, base=servidor.pda, hoje=dt.date(2027, 1, 20)
    )
    assert relatorio.parados == []  # em janeiro o arquivo do ano novo ainda nem existe


def test_arquivo_do_ano_fechado_nao_conta_como_parado(
    servidor: FakeAns, cliente
) -> None:
    """O ano corrente é 2027: os arquivos de 2026 (parados desde dezembro) não
    entram."""
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=dt.date(2027, 6, 1))
    assert relatorio.parados == []
    assert {a["group"] for a in relatorio.atrasos} >= {"nip", "hc-ressarcimento"}


@pytest.mark.parametrize(
    ("hoje", "icb", "trimestre", "ano"),
    [
        (dt.date(2026, 12, 26), (2026, 10), (2026, 2), 2026),
        (dt.date(2027, 1, 1), (2026, 10), (2026, 2), 2026),  # 2026-T3 vence a 08/01
        (dt.date(2027, 1, 10), (2026, 10), (2026, 3), 2026),  # ICB 2026-11 vence 15/01
        (dt.date(2027, 1, 20), (2026, 11), (2026, 3), 2026),
        (dt.date(2027, 3, 1), (2026, 12), (2026, 3), 2026),
        (dt.date(2027, 5, 14), (2027, 2), (2026, 3), 2027),
        (dt.date(2027, 5, 15), (2027, 2), (2026, 4), 2027),  # 2026-T4 vence a 15/05
        (dt.date(2027, 5, 20), (2027, 3), (2026, 4), 2027),
        (dt.date(2027, 12, 31), (2027, 10), (2027, 2), 2027),
    ],
)
def test_o_relogio_diz_o_que_a_ans_ja_devia_ter_publicado(
    hoje: dt.date, icb: tuple[int, int], trimestre: tuple[int, int], ano: int
) -> None:
    assert competencia_icb_esperada(hoje) == icb
    assert trimestre_esperado(hoje) == trimestre
    assert ano_esperado(hoje) == ano


def test_o_relogio_em_janeiro_de_2027_nao_acusa_atraso_de_quem_esta_em_dia(
    servidor: FakeAns, cliente
) -> None:
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=dt.date(2027, 1, 5))
    assert relatorio.atrasos == []
    assert relatorio.known > 0


def test_atraso_da_ans_e_acusado_com_o_periodo_esperado(
    servidor: FakeAns, cliente
) -> None:
    # 20/05/2027: a ANS já devia ter 2027-03 do ICB, o 2026-T4 e os arquivos de 2027
    relatorio = descobrir_mudancas(
        cliente, base=servidor.pda, hoje=dt.date(2027, 5, 20)
    )
    por_grupo = {a["group"]: a for a in relatorio.atrasos}
    assert por_grupo["icb-beneficiarios"] == {
        "group": "icb-beneficiarios",
        "esperado": "2027-03",
        "ultimo": "2026-10",
    }
    assert por_grupo["demonstracoes-contabeis"]["esperado"] == "2026-T4"
    assert por_grupo["demonstracoes-contabeis"]["ultimo"] == "2026-T3"
    assert por_grupo["nip"] == {"group": "nip", "esperado": "2027", "ultimo": "2026"}
    assert por_grupo["hc-ressarcimento"]["esperado"] == "2027"
    assert relatorio.has_changes


# --- o relatório ----------------------------------------------------------------------


def test_discover_sem_mudanca_com_o_servidor_do_dia(servidor: FakeAns, cliente) -> None:
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.known == 66 * 28 + 103 + 16 + 9 + 3
    assert not relatorio.has_changes, relatorio.to_dict()
    assert relatorio.sem_bruto == []  # sem output, nada a comparar


def test_pasta_nova_na_raiz_do_pda(servidor: FakeAns, cliente) -> None:
    servidor.pages["/FTP/PDA/"] = _pagina_com(
        "pda_raiz.html", "beneficiarios_novo_dataset/"
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.pastas_novas == ["beneficiarios_novo_dataset"]
    assert relatorio.has_changes


def test_pasta_da_r1_que_some_da_raiz(servidor: FakeAns, cliente) -> None:
    raiz = (Path(__file__).parent / "fixtures/listagens/pda_raiz.html").read_text(
        "latin-1"
    )
    sem = "\n".join(
        linha
        for linha in raiz.splitlines()
        if 'href="hc_ressarcimento_sus/"' not in linha
    )
    servidor.pages["/FTP/PDA/"] = sem
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.pastas_ausentes == ["hc_ressarcimento_sus"]


def test_mes_do_icb_com_uf_a_menos_e_incompleto(servidor: FakeAns, cliente) -> None:
    servidor.pagina(
        f"{PASTA_ICB}/202610",
        [
            (f"pda-024-icb-{uf}-2026_10.zip", "2026-12-07 10:31", "1M")
            for uf in (
                "AC",
                "AL",
                "AM",
                "AP",
                "BA",
                "CE",
                "DF",
                "ES",
                "GO",
                "MA",
                "MG",
                "MS",
                "MT",
                "PA",
                "PB",
                "PE",
                "PI",
                "PR",
                "RJ",
                "RN",
                "RO",
                "RR",
                "RS",
                "SC",
                "SE",
                "SP",
                "TO",
            )
        ],
    )  # sem o XX
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.incompletas == [
        {"competencia": "2026-10", "faltam": ["XX"], "a_mais": []}
    ]


def test_arquivo_fixo_que_some_da_pasta(servidor: FakeAns, cliente) -> None:
    servidor.pagina(
        "operadoras_de_plano_de_saude_ativas",
        [("Relatorio_cadop_2027.csv", "2027-01-02 06:30", "340K")],
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert (
        "operadoras_de_plano_de_saude_ativas/Relatorio_cadop_2027.csv"
        in relatorio.nao_reconhecidos
    )
    assert (
        "operadoras_de_plano_de_saude_ativas (sem arquivos)"
        in relatorio.pastas_ausentes
    )


def test_competencia_nova_so_aparece_contra_o_bruto_local(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    (out / "nip").mkdir(parents=True)
    for ano in range(2011, 2026):  # falta 2026
        (out / "nip" / f"nip_{ano}@20261207.csv").write_bytes(b"x")
    (out / "nip" / "nip_2026@20261207.csv.manifest.json").write_text("{}")
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert relatorio.novas == [
        {
            "group": "nip",
            "id": "nip_2026",
            "url": servidor.pda
            + "demandas_dos_consumidores_nip/"
            + "pda-013-demandas_dos_consumidores_nip-2026.csv",
        }
    ]
    assert "nip" not in relatorio.sem_bruto
    assert "icb-beneficiarios" in relatorio.sem_bruto  # sem bruto: nada a comparar
    assert relatorio.has_changes


def test_regiao_zip_novo_so_aparece_contra_o_bruto_local(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    (out / "benef-regiao").mkdir(parents=True)
    (out / "benef-regiao" / "benef-regiao_2026-12-07_0922@20261207.zip").write_bytes(
        b"x"
    )
    em_dia = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert [n for n in em_dia.novas if n["group"] == "benef-regiao"] == []
    assert em_dia.lacunas == []  # a série do benef-regiao sai dos membros do ZIP

    # a ANS regravou o ZIP: a listagem traz outra data, e o ZIP novo ainda não veio
    servidor.pages["/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/"] = (
        servidor.pages[
            "/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/"
        ].replace("2026-12-07 09:22", "2027-03-05 08:10")
    )
    novo = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert [n["id"] for n in novo.novas if n["group"] == "benef-regiao"] == [
        "benef-regiao_2027-03-05_0810"
    ]
    assert novo.known == em_dia.known  # um ZIP na listagem, como antes


def test_regiao_com_o_nome_antigo_no_bruto_aparece_como_nova_ate_renomear(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    (out / "benef-regiao").mkdir(parents=True)
    (out / "benef-regiao" / "benef-regiao@20261207.zip").write_bytes(b"x")
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert [n["id"] for n in relatorio.novas if n["group"] == "benef-regiao"] == [
        "benef-regiao_2026-12-07_0922"
    ]


def test_regiao_sem_dia_e_hora_na_listagem_vira_aviso_e_o_resto_segue(
    servidor: FakeAns, cliente
) -> None:
    pasta = "/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/"
    original = servidor.pages[pasta]
    for texto in ("", "2026-12-07"):  # sem data, ou a data sem a hora
        servidor.pages[pasta] = original.replace("2026-12-07 09:22", texto)
        relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
        (aviso,) = relatorio.avisos
        assert aviso.startswith("benef-regiao: ") and "dia e hora legíveis" in aviso
        assert relatorio.has_changes
        # os outros seis grupos foram lidos
        assert relatorio.known == 66 * 28 + 103 + 16 + 9 + 2


def _zip(*aamm: str) -> bytes:
    from conftest import montar_zip

    return montar_zip({f"tb_br_{m}.csv": b"a;b\n1;2\n" for m in aamm})


def test_discover_acusa_o_zip_regional_com_o_nome_antigo(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    (out / "benef-regiao").mkdir(parents=True)
    (out / "benef-regiao" / "benef-regiao@20261207.zip").write_bytes(_zip("2512"))
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    (aviso,) = relatorio.avisos
    assert "benef-regiao@20261207.zip" in aviso and "padrão antigo" in aviso
    assert relatorio.has_changes


def test_discover_acusa_o_zip_regional_com_nome_fora_do_padrao(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    (out / "benef-regiao").mkdir(parents=True)
    (out / "benef-regiao" / "benef-regiao_ontem@20261207.zip").write_bytes(_zip("2512"))
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert any("benef-regiao_ontem@20261207.zip" in a for a in relatorio.avisos)


def test_discover_acusa_a_hora_do_nome_que_nao_e_a_do_arquivo_baixado(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    pasta = out / "benef-regiao"
    pasta.mkdir(parents=True)
    zip_ = pasta / "benef-regiao_2026-12-07_0922@20261207.zip"
    zip_.write_bytes(_zip("2512"))
    gravar_manifesto(zip_, "2026-12-07T12:22:19Z")  # 09:22 locais: confere
    em_dia = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert em_dia.avisos == []

    gravar_manifesto(zip_, "2026-12-07T18:40:00Z")  # regravado depois da listagem
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    (aviso,) = relatorio.avisos
    assert "o nome diz 09:22" in aviso and "18:40 UTC" in aviso
    assert relatorio.has_changes

    gravar_manifesto(zip_, None)  # sem o Last-Modified: só não dá para conferir
    sem = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    (aviso,) = sem.avisos
    assert "não traz o Last-Modified" in aviso


def test_discover_deixa_de_acusar_a_janela_quando_um_zip_posterior_assume(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    pasta = out / "benef-regiao"
    pasta.mkdir(parents=True)
    (pasta / "benef-regiao_2026-12-07_0922@20261207.zip").write_bytes(
        _zip("2512", "2603", "2606", "2609")
    )
    (pasta / "benef-regiao_2027-01-04_0900@20270104.zip").write_bytes(
        _zip("2603", "2606", "2609", "2612")
    )
    reposto = pasta / "benef-regiao_2027-02-01_1530@20270201.zip"
    reposto.write_bytes(_zip("2603", "2606", "2609"))
    com = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert [a for a in com.avisos if "traz até" in a]

    (pasta / "benef-regiao_2027-02-01_1800@20270201.zip").write_bytes(
        _zip("2603", "2606", "2609", "2612")
    )
    sem = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert sem.avisos == []  # o --fail-on-change deixa de ficar vermelho


def test_discover_acusa_a_janela_que_anda_para_tras(
    servidor: FakeAns, cliente, tmp_path: Path
) -> None:
    """Um ZIP de nome mais novo cuja janela termina antes da de um ZIP anterior (a ANS
    repôs um ZIP antigo): os trimestres em comum passam a vir dele."""
    out = tmp_path / "raw"
    pasta = out / "benef-regiao"
    pasta.mkdir(parents=True)
    (pasta / "benef-regiao_2026-12-07_0922@20261207.zip").write_bytes(
        _zip("2512", "2603", "2606", "2609")
    )
    (pasta / "benef-regiao_2027-01-04_0900@20270104.zip").write_bytes(
        _zip("2603", "2606", "2609", "2612")
    )
    sem = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    assert [a for a in sem.avisos if "traz até" in a] == []

    (pasta / "benef-regiao_2027-02-01_1000@20270201.zip").write_bytes(
        _zip("2512", "2603", "2606", "2609")
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE, output=out)
    (aviso,) = [a for a in relatorio.avisos if "traz até" in a]
    assert aviso.startswith(
        "benef-regiao_2027-02-01_1000@20270201.zip traz até 2026-09"
    )
    assert "benef-regiao_2027-01-04_0900@20270104.zip traz até 2026-12" in aviso
    assert "2026-03, 2026-06, 2026-09" in aviso
    assert relatorio.has_changes


def test_discover_com_listagem_fora_do_ar_levanta(servidor: FakeAns, cliente) -> None:
    servidor.manutencao.add("/FTP/PDA/")
    with pytest.raises(discover.DescobertaError):
        descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)


# --- guarda: nenhum ano final literal no catálogo -------------------------------------

ANO_RECENTE = 2025
"""De 2025 em diante, um limite literal é um ano final fixo (a fonte ainda estende)."""

_NOMES_DE_ANO_FINAL = ("ULTIMO", "LAST", "FIM", "END", "MAX")


def _valor_literal(no: ast.expr) -> int | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, int):
        return no.value
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, ast.USub):
        interno = _valor_literal(no.operand)
        return None if interno is None else -interno
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.Add | ast.Sub):
        esq, dir_ = _valor_literal(no.left), _valor_literal(no.right)
        if esq is not None and dir_ is not None:
            return esq + dir_ if isinstance(no.op, ast.Add) else esq - dir_
    return None


def _anos_finais_literais(arvore: ast.AST) -> list[tuple[int, int]]:
    """(linha, ano) de cada ``range`` com ano final literal e de cada ``ULTIMO_*``."""
    achados: list[tuple[int, int]] = []
    for no in ast.walk(arvore):
        if (
            isinstance(no, ast.Call)
            and isinstance(no.func, ast.Name)
            and no.func.id == "range"
            and len(no.args) >= 2
        ):
            fim = _valor_literal(no.args[1])
            if fim is not None and fim - 1 >= ANO_RECENTE:
                achados.append((no.lineno, fim - 1))
        elif isinstance(no, ast.Assign | ast.AnnAssign):
            alvos = no.targets if isinstance(no, ast.Assign) else [no.target]
            valor = _valor_literal(no.value) if no.value is not None else None
            for alvo in alvos:
                if (
                    isinstance(alvo, ast.Name)
                    and valor is not None
                    and valor >= ANO_RECENTE
                    and any(parte in alvo.id for parte in _NOMES_DE_ANO_FINAL)
                    and "MIN" not in alvo.id
                ):
                    achados.append((no.lineno, valor))
    return achados


def test_guarda_pega_ano_final_literal() -> None:
    ruim = ast.parse("a = range(2012, 2027)\nULTIMO_ANO = 2026")
    assert [ano for _, ano in _anos_finais_literais(ruim)] == [2026, 2026]
    bom = ast.parse("a = range(2012, hoje.year + 1)\nPRIMEIRO_ANO = 2012")
    assert _anos_finais_literais(bom) == []


@pytest.mark.parametrize("modulo", [catalog, discover, fontes, listagem])
def test_nenhum_ano_final_literal_no_catalogo(modulo) -> None:
    arquivo = Path(modulo.__file__)
    problemas = {
        f"{arquivo.name}:{linha}": ano
        for linha, ano in _anos_finais_literais(ast.parse(arquivo.read_text("utf-8")))
    }
    assert problemas == {}, f"ano final literal em {arquivo.name}: {problemas}"


# --- lacuna: período inteiro ausente da listagem --------------------------------------


def _sem_a_linha(corpo: str, href: str) -> str:
    """A página do índice sem a linha que aponta para ``href``."""
    linhas = [
        ln for ln in corpo.splitlines(keepends=True) if f'href="{href}"' not in ln
    ]
    assert len(linhas) < len(corpo.splitlines())
    return "".join(linhas)


def test_mes_do_icb_que_a_listagem_nao_traz_e_lacuna(
    servidor: FakeAns, cliente
) -> None:
    caminho = f"/FTP/PDA/{PASTA_ICB}/"
    servidor.pages[caminho] = _sem_a_linha(servidor.pages[caminho], "202203/")
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.lacunas == [
        {"group": "icb-beneficiarios", "ausentes": ["2022-03"], "faixas": "2022-03"}
    ]
    assert relatorio.has_changes


def test_lacuna_declarada_na_fonte_nao_e_acusada(
    servidor: FakeAns, cliente, monkeypatch: pytest.MonkeyPatch
) -> None:
    caminho = f"/FTP/PDA/{PASTA_ICB}/"
    servidor.pages[caminho] = _sem_a_linha(servidor.pages[caminho], "202203/")
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS,
        "icb-beneficiarios",
        (Lacuna("2022-03", "a ANS nunca publicou esta competência"),),
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.lacunas == []


def test_ano_do_nip_ausente_no_meio_da_serie_e_lacuna(
    servidor: FakeAns, cliente
) -> None:
    caminho = "/FTP/PDA/demandas_dos_consumidores_nip/"
    corpo = servidor.pages[caminho]
    servidor.pages[caminho] = _sem_a_linha(
        corpo, "pda-013-demandas_dos_consumidores_nip-2019.csv"
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    assert relatorio.lacunas == [
        {"group": "nip", "ausentes": ["2019"], "faixas": "2019"}
    ]


def _entrada_trimestral(ano: int, trimestre: int | None) -> DatasetEntry:
    return DatasetEntry(
        id=f"demonstracoes-contabeis_{ano}-T{trimestre}",
        name="x",
        url="https://exemplo.invalid/x.zip",
        ext="zip",
        group="demonstracoes-contabeis",
        year=ano,
        quarter=trimestre,
    )


def test_entrada_sem_trimestre_nao_tem_periodo() -> None:
    assert (
        discover._periodo_da_entrada(
            "demonstracoes-contabeis", _entrada_trimestral(2026, None)
        )
        is None
    )
    certo = discover._periodo_da_entrada(
        "demonstracoes-contabeis", _entrada_trimestral(2026, 1)
    )
    assert certo == fontes.SERIES["demonstracoes-contabeis"].ler("2026-T1")


def test_entrada_sem_trimestre_nao_tapa_o_buraco_e_vira_aviso() -> None:
    """Sem trimestre, a entrada não pode ser lida como o T4 do ano anterior."""
    entradas = [
        _entrada_trimestral(2025, 1),
        _entrada_trimestral(2025, 2),
        _entrada_trimestral(2025, 3),
        _entrada_trimestral(2026, 1),
        _entrada_trimestral(2026, None),
    ]
    avisos: list[str] = []
    achados = discover._lacunas(
        {"demonstracoes-contabeis": discover.Achados(entradas=entradas)}, avisos
    )
    assert [a["faixas"] for a in achados] == ["2025-T4"]
    (aviso,) = avisos
    assert "demonstracoes-contabeis_2026-TNone" in aviso


def test_lacunas_declaradas_invalidas_sao_aviso_do_discover_e_nao_excecao(
    servidor: FakeAns, cliente, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        fontes.LACUNAS_DECLARADAS,
        "nip",
        (Lacuna("2012-03", "rótulo de mês num anual"),),
    )
    relatorio = descobrir_mudancas(cliente, base=servidor.pda, hoje=HOJE)
    (aviso,) = relatorio.avisos
    assert aviso.startswith("nip: lacunas declaradas inválidas")
    assert relatorio.has_changes
    assert relatorio.to_dict()["avisos"] == [aviso]
