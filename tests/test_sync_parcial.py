"""``sync``, ``check`` e ``list`` com listagem que falha: o resto segue, a falha
aparece.

A listagem do servidor é o catálogo. Uma pasta que responde 404, manutenção ou um
formato novo não pode derrubar o ``sync`` dos grupos que estão bem, nem passar em
silêncio com o grupo vazio. A saída é 3 quando algum outro arquivo foi baixado ou
verificado e 1 quando nada foi (o mesmo contrato do ``capes-fetcher``).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import FakeAns, ler, publicar_tudo
from quantilica.core.http import HostPolicy, HttpClient
from typer.testing import CliRunner

from ans_fetcher import plugin

ANSI = re.compile(r"\x1b\[[0-9;]*m")
PASTA_ICB = "informacoes_consolidadas_de_beneficiarios-024"
#: Listagem no formato ``<pre>`` (``IndexOptions -HTMLTable``): o leitor não a entende.
PAGINA_PRE = (
    "<html><head><title>Index of /FTP/PDA/hc_ressarcimento_sus</title></head><body>"
    '<h1>Index of /FTP/PDA/hc_ressarcimento_sus</h1><pre><img src="/icons/blank.gif"> '
    '<a href="?C=N;O=D">Name</a> <a href="?C=M;O=A">Last modified</a> '
    '<a href="?C=S;O=A">Size</a><hr><img src="/icons/back.gif"> '
    '<a href="/FTP/PDA/">Parent Directory</a>\n'
    '<img src="/icons/text.gif"> <a href="HC_2026.csv">HC_2026.csv</a>   '
    "2026-12-06 13:00  764K\n</pre><hr></body></html>\n"
)


@pytest.fixture
def servidor(fake_ans: FakeAns, monkeypatch: pytest.MonkeyPatch) -> FakeAns:
    """O servidor falso com tudo publicado e o plugin apontado para ele."""
    publicar_tudo(fake_ans)
    fake_ans.arquivo(
        "operadoras_de_plano_de_saude_ativas",
        "Relatorio_cadop.csv",
        ler("cadop/Relatorio_cadop.csv"),
        '"a-1"',
        (2026, 12, 25),
    )
    fake_ans.arquivo(
        "operadoras_de_plano_de_saude_canceladas",
        "Relatorio_cadop_canceladas.csv",
        ler("cadop/Relatorio_cadop_canceladas.csv"),
        '"b-1"',
        (2026, 12, 25),
    )
    client = HttpClient(
        emulate_browser=True, attempts=1, retry_base_delay=0.0, jitter=0.0
    )
    client.host_policies["127.0.0.1"] = HostPolicy(min_interval=0.0)
    monkeypatch.setattr(plugin.fetcher, "client", client)
    monkeypatch.setattr(plugin, "PDA_BASE", fake_ans.pda)
    monkeypatch.setattr(plugin.fetcher, "_falhas_descoberta", {})
    plugin.fetcher.limpar_cache()
    yield fake_ans
    plugin.fetcher.limpar_cache()


def rodar(*args: str):
    return CliRunner().invoke(plugin.app, list(args))


def sync(out: Path, *grupos: str, resumo: Path | None = None):
    extra = ["--summary-json", str(resumo)] if resumo else []
    resultado = rodar("sync", *grupos, "-o", str(out), "--workers", "1", *extra)
    dados = json.loads(resumo.read_text()) if resumo else {}
    return resultado, dados


def baixados(out: Path, grupo: str) -> list[str]:
    pasta = out / grupo
    if not pasta.is_dir():
        return []
    return sorted(p.name for p in pasta.iterdir() if "manifest" not in p.name)


# --- item 1: a listagem que o leitor não entende nunca vira grupo vazio ------------


def test_listagem_em_formato_pre_nao_esvazia_o_grupo_em_silencio(
    servidor: FakeAns, tmp_path: Path
) -> None:
    servidor.pages["/FTP/PDA/hc_ressarcimento_sus/"] = PAGINA_PRE
    resultado, resumo = sync(
        tmp_path / "raw",
        "hc-ressarcimento",
        "operadoras-ativas",
        resumo=tmp_path / "r.json",
    )
    assert resultado.exit_code == 3, resultado.output
    assert resumo["status"] == "partial"
    assert [e["id"] for e in resumo["errors"]] == ["descoberta:hc-ressarcimento"]
    assert "links que o leitor não entende" in resumo["errors"][0]["message"]
    # a Cadop, que estava bem, foi baixada
    assert baixados(tmp_path / "raw", "operadoras-ativas") == [
        "operadoras-ativas@20261225.csv"
    ]


def test_grupo_pedido_sozinho_que_falha_sai_1(
    servidor: FakeAns, tmp_path: Path
) -> None:
    servidor.pages["/FTP/PDA/hc_ressarcimento_sus/"] = PAGINA_PRE
    resultado, _ = sync(tmp_path / "raw", "hc-ressarcimento")
    assert resultado.exit_code == 1, resultado.output


def test_pasta_raiz_vazia_e_erro_nao_catalogo_vazio(
    servidor: FakeAns, tmp_path: Path
) -> None:
    """A pasta do grupo lista só a pasta-mãe: o conjunto saiu do ar, não "sem
    arquivo"."""
    servidor.pagina("demandas_dos_consumidores_nip", [])
    resultado, resumo = sync(
        tmp_path / "raw", "nip", "operadoras-ativas", resumo=tmp_path / "r.json"
    )
    assert resultado.exit_code == 3, resultado.output
    assert "não lista nenhum item" in resumo["errors"][0]["message"]


def test_todos_os_nomes_mudaram_e_erro(servidor: FakeAns, tmp_path: Path) -> None:
    servidor.pagina(
        "hc_ressarcimento_sus",
        [("historico_2026.csv", "2026-12-06 13:00", "764K")],
    )
    resultado, resumo = sync(
        tmp_path / "raw",
        "hc-ressarcimento",
        "operadoras-ativas",
        resumo=tmp_path / "r.json",
    )
    assert resultado.exit_code == 3, resultado.output
    erro = resumo["errors"][0]["message"]
    assert (
        "nenhum arquivo que o fetcher reconheça" in erro
        and "historico_2026.csv" in erro
    )


# --- item 2: a falha de um grupo ou de um mês não derruba os demais -----------------


def test_grupo_com_404_nao_derruba_a_cadop(servidor: FakeAns, tmp_path: Path) -> None:
    del servidor.pages["/FTP/PDA/demonstracoes_contabeis/"]
    resultado, resumo = sync(
        tmp_path / "raw",
        "demonstracoes-contabeis",
        "operadoras-ativas",
        "operadoras-canceladas",
        resumo=tmp_path / "r.json",
    )
    assert resultado.exit_code == 3, resultado.output
    assert [e["id"] for e in resumo["errors"]] == ["descoberta:demonstracoes-contabeis"]
    assert baixados(tmp_path / "raw", "operadoras-ativas")
    assert baixados(tmp_path / "raw", "operadoras-canceladas")


def test_mes_do_icb_ilegivel_nao_derruba_os_outros_meses(servidor: FakeAns) -> None:
    """Dry-run do ICB inteiro com 2022-03 em 404: lista os 65 meses, anota o 66º e sai
    3."""
    del servidor.pages[f"/FTP/PDA/{PASTA_ICB}/202203/"]
    resultado = rodar("sync", "--dry-run", "icb-beneficiarios")
    saida = ANSI.sub("", resultado.output)
    assert resultado.exit_code == 3, saida
    assert f"descoberta:{PASTA_ICB}/202203" in saida
    achado = re.search(r"(\d+) arquivo\(s\) listado", saida)
    assert achado and int(achado[1]) == 65 * 28


def test_mes_do_icb_ilegivel_no_sync_baixa_o_resto_e_sai_3(
    servidor: FakeAns, tmp_path: Path
) -> None:
    """Sync real de um recorte: o mês em falha vira erro, o mês novo é baixado."""
    for mes in re.findall(
        r'href="(\d{6})/"',
        (Path(__file__).parent / "fixtures/listagens/icb_raiz.html").read_text(
            "latin-1"
        ),
    ):
        if mes not in ("202203", "202610"):
            del servidor.pages[f"/FTP/PDA/{PASTA_ICB}/{mes}/"]
    # raiz com só dois meses
    raiz = servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"]
    servidor.pages[f"/FTP/PDA/{PASTA_ICB}/"] = "\n".join(
        linha
        for linha in raiz.splitlines()
        if not re.search(r'href="(?!202203|202610)\d{6}/"', linha)
    )
    del servidor.pages[f"/FTP/PDA/{PASTA_ICB}/202203/"]
    from conftest import montar_zip

    corpo = montar_zip(
        {"pda-024-icb-AC-2026_10.csv": ler("icb/pda-024-icb-AC-2026_10.csv")}
    )
    for uf in re.findall(
        r"pda-024-icb-([A-Z]{2})-2026_10",
        servidor.pages[f"/FTP/PDA/{PASTA_ICB}/202610/"],
    ):
        servidor.arquivo(
            f"{PASTA_ICB}/202610",
            f"pda-024-icb-{uf}-2026_10.zip",
            corpo,
            f'"{uf}"',
            (2026, 12, 7),
        )
    resultado, resumo = sync(
        tmp_path / "raw", "icb-beneficiarios", resumo=tmp_path / "r.json"
    )
    assert resultado.exit_code == 3, resultado.output
    assert [e["id"] for e in resumo["errors"]] == [f"descoberta:{PASTA_ICB}/202203"]
    assert len(baixados(tmp_path / "raw", "icb-beneficiarios")) == 28


def test_check_mostra_a_listagem_que_falhou_como_item_com_erro(
    servidor: FakeAns, tmp_path: Path
) -> None:
    servidor.pages["/FTP/PDA/hc_ressarcimento_sus/"] = PAGINA_PRE
    plano = tmp_path / "plano.json"
    resultado = rodar(
        "check",
        "hc-ressarcimento",
        "operadoras-ativas",
        "-o",
        str(tmp_path / "raw"),
        "--out",
        str(plano),
    )
    itens = {i["id"]: i for i in json.loads(plano.read_text())["items"]}
    erro = itens["descoberta:hc-ressarcimento"]
    assert (erro["action"], erro["reason"], erro["dataset"]) == (
        "skip-unavailable",
        "listing-error",
        "hc-ressarcimento",
    )
    assert "links que o leitor não entende" in erro["entry"]["error"]
    assert itens["operadoras-ativas"]["action"] == "download"
    assert resultado.exit_code in (0, 1, 3)


def test_catalogo_sem_falha_sai_0(servidor: FakeAns, tmp_path: Path) -> None:
    resultado, resumo = sync(
        tmp_path / "raw",
        "operadoras-ativas",
        "operadoras-canceladas",
        resumo=tmp_path / "r.json",
    )
    assert resultado.exit_code == 0, resultado.output
    assert resumo["errors"] == []


# --- item 7: o list não lista duas vezes ---------------------------------------------


def test_list_pede_cada_listagem_uma_vez_so(servidor: FakeAns) -> None:
    resultado = rodar("list")
    assert resultado.exit_code == 0, resultado.output
    pedidos = {
        c: n
        for (m, c), n in servidor.requests.items()
        if m == "GET" and c.endswith("/")
    }
    assert pedidos["/FTP/PDA/hc_ressarcimento_sus/"] == 1
    assert pedidos["/FTP/PDA/demonstracoes_contabeis/2007/"] == 1
    assert pedidos[f"/FTP/PDA/{PASTA_ICB}/202610/"] == 1
    assert pedidos["/FTP/PDA/dados_de_beneficiarios_por_regiao_geografica/"] == 1
    assert (
        sum(pedidos.values()) == 1 + 66 + 1 + 26 + 1 + 1 + 1
    )  # ICB, demonstrações, NIP, HC e a região (a data do ZIP vem da listagem)


def test_sync_from_plan_de_noite_sem_arquivo_novo_e_parcial(
    servidor: FakeAns, tmp_path: Path
) -> None:
    """Check e ``sync --from-plan`` duas noites: o grupo que falha não vira falha
    geral."""
    servidor.pages["/FTP/PDA/hc_ressarcimento_sus/"] = PAGINA_PRE
    out = tmp_path / "raw"
    grupos = ("hc-ressarcimento", "operadoras-ativas")
    sync(out, "operadoras-ativas")  # a Cadop já está em dia
    plano = tmp_path / "plano.json"
    rodar("check", *grupos, "-o", str(out), "--out", str(plano))
    acoes = {i["action"] for i in json.loads(plano.read_text())["items"]}
    assert acoes == {"skip-up-to-date", "skip-unavailable"}
    resumo = tmp_path / "r.json"
    resultado = rodar(
        "sync", "--from-plan", str(plano), "-o", str(out), "--summary-json", str(resumo)
    )
    assert resultado.exit_code == 3, resultado.output
    dados = json.loads(resumo.read_text())
    assert dados["status"] == "partial"
    assert [e["id"] for e in dados["errors"]] == ["descoberta:hc-ressarcimento"]
