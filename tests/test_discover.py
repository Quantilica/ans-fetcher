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
from conftest import FakeAns, publicar_tudo

from ans_fetcher import catalog, discover, fontes, listagem
from ans_fetcher.catalog import list_datasets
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
    servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"] = _pagina_com("icb_raiz.html", "202611/")
    servidor.pagina(
        f"{PASTA_ICB}/202611",
        [
            (f"pda-024-icb-{uf}-2026_11.zip", "2027-01-07 10:31", "1M")
            for uf in ("AC", "SP", "XX")
        ],
    )
    icb = list_datasets("icb-beneficiarios", client=cliente, base=servidor.pda)
    assert (icb[-1]["year"], icb[-1]["month"]) == (2026, 11)
    assert [e["uf"] for e in icb if e["month"] == 11 and e["year"] == 2026] == [
        "AC",
        "SP",
        "XX",
    ]


@pytest.mark.parametrize(
    ("hoje", "icb", "trimestre", "ano"),
    [
        (dt.date(2026, 12, 26), (2026, 10), (2026, 2), 2026),
        (dt.date(2027, 1, 1), (2026, 10), (2026, 2), 2026),  # 2026-T3 vence a 03/01
        (
            dt.date(2027, 1, 10),
            (2026, 10),
            (2026, 3),
            2026,
        ),  # ICB 2026-11 vence a 15/01
        (dt.date(2027, 1, 20), (2026, 11), (2026, 3), 2026),
        (dt.date(2027, 3, 1), (2026, 12), (2026, 3), 2026),
        (dt.date(2027, 4, 4), (2027, 1), (2026, 3), 2027),
        (dt.date(2027, 4, 5), (2027, 1), (2026, 4), 2027),  # 2026-T4 vence a 05/04
        (dt.date(2027, 4, 20), (2027, 2), (2026, 4), 2027),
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
    # 20/04/2027: a ANS já devia ter 2027-02 do ICB, o 2026-T4 e os arquivos de 2027
    relatorio = descobrir_mudancas(
        cliente, base=servidor.pda, hoje=dt.date(2027, 4, 20)
    )
    por_grupo = {a["group"]: a for a in relatorio.atrasos}
    assert por_grupo["icb-beneficiarios"] == {
        "group": "icb-beneficiarios",
        "esperado": "2027-02",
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
