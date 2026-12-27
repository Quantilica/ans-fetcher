"""Sync com servidor falso: frescor por ETag, versões novas e retomada por Range.

O Apache da ANS responde ``HEAD`` com ``ETag`` (tamanho-mtime) e ``Last-Modified`` e
aceita ``Range``. A regra de ouro é não baixar de novo o que não mudou, baixar o arquivo
inteiro como versão nova quando muda (a Cadop é regerada todo dia) e retomar por
``Range`` o download que a conexão derrubou.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from conftest import FakeAns, ler, montar_zip, publicar_tudo
from quantilica.core.http import HostPolicy, HttpClient, remote_zip_members
from quantilica.core.manifests import read_manifest_sidecar

from ans_fetcher.catalog import list_datasets
from ans_fetcher.plugin import fetcher

PASTA = "operadoras_de_plano_de_saude_ativas"
NOME = "Relatorio_cadop.csv"
PATH = f"/FTP/PDA/{PASTA}/{NOME}"
GRUPO = "operadoras-ativas"


@pytest.fixture
def app(fake_ans: FakeAns, monkeypatch: pytest.MonkeyPatch):
    """O ``fetcher`` do pacote apontado para o servidor falso."""
    publicar_tudo(fake_ans)
    client = HttpClient(
        emulate_browser=True, attempts=3, retry_base_delay=0.0, jitter=0.0
    )
    client.host_policies["127.0.0.1"] = HostPolicy(min_interval=0.0)
    monkeypatch.setattr(fetcher, "client", client)
    return fetcher


def servir(fake: FakeAns, etag: str, dia: int, corpo: bytes | None = None) -> bytes:
    corpo = corpo if corpo is not None else ler("cadop/Relatorio_cadop.csv")
    fake.arquivo(PASTA, NOME, corpo, etag, (2026, 12, dia))
    return corpo


def sync(app, fake: FakeAns, out: Path, grupo: str = GRUPO):
    entradas = list_datasets(grupo, client=app.client, base=fake.pda)
    resultado = app.download_datasets(entradas, out, workers=1)
    return resultado, app.last_download_stats.transferred


def brutos(out: Path, grupo: str = GRUPO) -> list[str]:
    return sorted(p.name for p in (out / grupo).glob("*") if "manifest" not in p.name)


def test_baixa_o_arquivo_na_pasta_do_dataset(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    corpo = servir(fake_ans, '"5413a-66371f850a58c"', 25)

    (baixados, total, erros), transferidos = sync(app, fake_ans, out)

    assert (baixados, total, erros, transferidos) == (1, 1, [], 1)
    assert brutos(out) == [f"{GRUPO}@20261225.csv"]
    arquivo = out / GRUPO / f"{GRUPO}@20261225.csv"
    manifesto = read_manifest_sidecar(arquivo)
    assert manifesto is not None and manifesto.url.endswith(PATH)
    assert arquivo.read_bytes() == corpo


def test_nao_mudou_nao_baixa_de_novo(app, fake_ans: FakeAns, tmp_path: Path) -> None:
    out = tmp_path / "raw"
    servir(fake_ans, '"a-1"', 25)
    sync(app, fake_ans, out)
    assert fake_ans.count("GET", PATH) == 1

    (_, _, erros), transferidos = sync(app, fake_ans, out)

    assert erros == [] and brutos(out) == [f"{GRUPO}@20261225.csv"]
    assert fake_ans.count("GET", PATH) == 1  # nenhum GET novo
    assert fake_ans.count("HEAD", PATH) >= 1  # o veredito veio do HEAD
    assert transferidos == 0


def test_regerada_no_dia_seguinte_vira_versao_nova_e_nada_se_apaga(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    """A Cadop é regerada todo dia: ETag e Last-Modified novos, versão nova ao lado."""
    out = tmp_path / "raw"
    servir(fake_ans, '"a-1"', 25)
    sync(app, fake_ans, out)

    servir(fake_ans, '"b-2"', 26, corpo=ler("cadop/Relatorio_cadop_canceladas.csv"))
    (baixados, _, erros), transferidos = sync(app, fake_ans, out)

    assert (baixados, erros, transferidos) == (1, [], 1)
    assert brutos(out) == [f"{GRUPO}@20261225.csv", f"{GRUPO}@20261226.csv"]
    assert fake_ans.count("GET", PATH) == 2


def test_etag_gravado_no_manifesto_da_304_na_condicional(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    from quantilica.core.http import HttpStatusError

    out = tmp_path / "raw"
    servir(fake_ans, '"a-1"', 25)
    sync(app, fake_ans, out)
    manifesto = read_manifest_sidecar(out / GRUPO / f"{GRUPO}@20261225.csv")
    assert manifesto is not None and manifesto.source_meta is not None
    assert manifesto.source_meta.etag == '"a-1"'

    with pytest.raises(HttpStatusError) as exc:
        app.client.get(fake_ans.base + PATH, headers={"If-None-Match": '"a-1"'})

    assert exc.value.status_code == 304


def test_download_interrompido_retoma_por_range(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    """A conexão cai no meio: o cliente pede o resto por ``Range`` com ``If-Range``."""
    out = tmp_path / "raw"
    pesado = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(1 << 16))
    corpo = ler("cadop/Relatorio_cadop.csv") + pesado
    servir(fake_ans, '"a-1"', 25, corpo=corpo)
    corte = len(corpo) // 2
    fake_ans.cortar_em[PATH] = corte

    (baixados, _, erros), _ = sync(app, fake_ans, out)

    assert (baixados, erros) == (1, [])
    arquivo = out / GRUPO / f"{GRUPO}@20261225.csv"
    assert arquivo.read_bytes() == corpo
    pedidos = fake_ans.ranges[PATH]
    assert len(pedidos) >= 2
    inicio = int(pedidos[-1].removeprefix("bytes=").split("-")[0])
    assert 0 < inicio <= corte  # retomou de onde parou, não do zero
    assert fake_ans.if_ranges[PATH][-1] == '"a-1"'
    assert list(arquivo.parent.glob(".*tmp")) == []


def test_zip_do_icb_e_a_regiao_baixam_com_o_nome_da_convencao(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    zip_icb = montar_zip(
        {"pda-024-icb-AC-2026_10.csv": ler("icb/pda-024-icb-AC-2026_10.csv")}
    )
    pasta = "informacoes_consolidadas_de_beneficiarios-024/202610"
    fake_ans.arquivo(
        pasta, "pda-024-icb-AC-2026_10.zip", zip_icb, '"z-1"', (2026, 12, 7)
    )
    entradas = [
        e
        for e in list_datasets(
            "icb-beneficiarios", client=app.client, base=fake_ans.pda
        )
        if e["id"] == "icb-beneficiarios_2026-10-ac"
    ]
    assert len(entradas) == 1

    (baixados, _, erros) = app.download_datasets(entradas, out, workers=1)

    assert (baixados, erros) == (1, [])
    assert brutos(out, "icb-beneficiarios") == [
        "icb-beneficiarios_2026-10-ac@20261207.zip"
    ]
    membros = remote_zip_members(
        app.client, fake_ans.base + f"/FTP/PDA/{pasta}/pda-024-icb-AC-2026_10.zip"
    )
    assert {m.name for m in membros} == {"pda-024-icb-AC-2026_10.csv"}


def test_check_diz_o_que_baixar_sem_baixar(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    servir(fake_ans, '"a-1"', 25)
    entradas = list_datasets(GRUPO, client=app.client, base=fake_ans.pda)

    plano = app.check_datasets(entradas, out, workers=1)
    assert [(i.action, i.local_exists) for i in plano.items] == [("download", False)]
    assert fake_ans.count("GET", PATH) == 0  # o check só faz HEAD

    sync(app, fake_ans, out)
    plano = app.check_datasets(entradas, out, workers=1)
    assert [i.action for i in plano.items] == ["skip-up-to-date"]


# --- benef-regiao: cada ZIP regravado é um arquivo bruto novo ------------------------

PASTA_REGIAO = "dados_de_beneficiarios_por_regiao_geografica"
PATH_REGIAO = f"/FTP/PDA/{PASTA_REGIAO}/benef_regiao_geog.zip"
REGIAO = "benef-regiao"


def servir_regiao(fake: FakeAns, etag: str, dia: int, corpo: bytes) -> None:
    fake.arquivo(PASTA_REGIAO, "benef_regiao_geog.zip", corpo, etag, (2026, 12, dia))


def test_regiao_baixa_com_a_data_da_listagem_e_nao_baixa_de_novo(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    zip_ = montar_zip({"tb_br_2512.csv": ler("regiao/tb_br_2512.csv")})
    servir_regiao(fake_ans, '"r-1"', 7, zip_)

    (baixados, _, erros), _ = sync(app, fake_ans, out, REGIAO)
    assert (baixados, erros) == (1, [])
    assert brutos(out, REGIAO) == ["benef-regiao_2026-12-07_0922@20261207.zip"]
    assert fake_ans.count("GET", PATH_REGIAO) == 1

    # o mesmo ZIP no servidor: o nome é o mesmo, nada é baixado
    (_, _, erros), transferidos = sync(app, fake_ans, out, REGIAO)
    assert erros == [] and transferidos == 0
    assert brutos(out, REGIAO) == ["benef-regiao_2026-12-07_0922@20261207.zip"]
    assert fake_ans.count("GET", PATH_REGIAO) == 1
    plano = app.check_datasets(
        list_datasets(REGIAO, client=app.client, base=fake_ans.pda), out, workers=1
    )
    assert [(i.id, i.action) for i in plano.items] == [
        ("benef-regiao_2026-12-07_0922", "skip-up-to-date")
    ]


def test_regiao_regravada_pela_ans_vira_arquivo_novo_e_o_antigo_fica(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    out = tmp_path / "raw"
    servir_regiao(fake_ans, '"r-1"', 7, montar_zip({"tb_br_2512.csv": b"a;b\n1;2\n"}))
    sync(app, fake_ans, out, REGIAO)

    pagina = fake_ans.pages[f"/FTP/PDA/{PASTA_REGIAO}/"]
    fake_ans.pages[f"/FTP/PDA/{PASTA_REGIAO}/"] = pagina.replace(
        "2026-12-07 09:22", "2027-03-05 08:10"
    )
    fake_ans.arquivo(
        PASTA_REGIAO,
        "benef_regiao_geog.zip",
        montar_zip({"tb_br_2603.csv": b"a;b\n3;4\n"}),
        '"r-2"',
        (2027, 3, 5),
    )
    (baixados, _, erros), _ = sync(app, fake_ans, out, REGIAO)

    assert (baixados, erros) == (1, [])
    assert brutos(out, REGIAO) == [
        "benef-regiao_2026-12-07_0922@20261207.zip",
        "benef-regiao_2027-03-05_0810@20270305.zip",
    ]


def test_regiao_regravacoes_no_mesmo_dia_sao_arquivos_distintos(
    app, fake_ans: FakeAns, tmp_path: Path
) -> None:
    """O nome leva o dia e a hora da listagem: a regravação do mesmo dia é outro ZIP e
    nada é sobrescrito, nem com o ``Last-Modified`` (UTC) já no dia seguinte."""
    out = tmp_path / "raw"
    primeiro = montar_zip({"tb_br_2512.csv": b"a;b\n1;2\n"})
    servir_regiao(fake_ans, '"r-1"', 7, primeiro)
    sync(app, fake_ans, out, REGIAO)

    pagina = fake_ans.pages[f"/FTP/PDA/{PASTA_REGIAO}/"]
    fake_ans.pages[f"/FTP/PDA/{PASTA_REGIAO}/"] = pagina.replace(
        "2026-12-07 09:22", "2026-12-07 23:58"
    )
    segundo = montar_zip({"tb_br_2603.csv": b"a;b\n3;4\n"})
    servir_regiao(fake_ans, '"r-2"', 8, segundo)  # 23:58 locais já são 8/12 em UTC

    (baixados, _, erros), _ = sync(app, fake_ans, out, REGIAO)

    assert (baixados, erros) == (1, [])
    assert brutos(out, REGIAO) == [
        "benef-regiao_2026-12-07_0922@20261207.zip",
        "benef-regiao_2026-12-07_2358@20261208.zip",
    ]
    assert (
        out / REGIAO / "benef-regiao_2026-12-07_0922@20261207.zip"
    ).read_bytes() == (primeiro)
