"""Plugin do fetcher: frescor, cortesia com o host e o comando ``discover``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import FakeAns, publicar_tudo
from quantilica.core.http import HttpClient
from quantilica.core.sync import FreshnessPolicy
from typer.testing import CliRunner

from ans_fetcher import discover
from ans_fetcher.plugin import ANS_HOST, ANS_HOST_POLICY, app, fetcher


def test_politica_de_frescor_declarada() -> None:
    """A fonte responde HEAD com ETag e Last-Modified (sondagem de 26/12/2026)."""
    assert fetcher.freshness_policy is FreshnessPolicy.HEAD_OR_MANIFEST


def test_saida_padrao_e_a_do_sdk() -> None:
    assert fetcher.default_output == Path("/data/ans")


def test_host_da_ans_tem_poucas_conexoes_e_espaco_entre_requisicoes() -> None:
    """O ICB tem 1.848 ZIPs e o HEAD de frescor passa por todos: ritmo moderado."""
    politica = fetcher.client.host_policies[ANS_HOST]  # type: ignore[union-attr]
    assert politica is ANS_HOST_POLICY
    assert politica.max_concurrency <= 2
    assert politica.min_interval >= 0.2
    assert politica.backoff_base is not None
    assert politica.deadline is None  # o CSV do NIP chega a 190 MB


def test_comandos_da_cli() -> None:
    nomes = {c.name for c in app.registered_commands}
    assert {"sync", "check", "list", "discover", "convert", "pipeline"} <= nomes


@pytest.fixture
def servidor(fake_ans: FakeAns, monkeypatch: pytest.MonkeyPatch) -> FakeAns:
    publicar_tudo(fake_ans)
    client = HttpClient(
        emulate_browser=True, attempts=2, retry_base_delay=0.0, jitter=0.0
    )
    monkeypatch.setattr(fetcher, "client", client)
    original = discover.discover
    monkeypatch.setattr(
        discover,
        "discover",
        lambda cl, **kw: original(cl, base=fake_ans.pda, **kw),
    )
    return fake_ans


def test_discover_na_cli_sem_novidade(
    servidor: FakeAns, monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    original = discover.discover
    monkeypatch.setattr(
        discover,
        "discover",
        lambda cl, **kw: original(cl, hoje=dt.date(2026, 12, 26), **kw),
    )
    resultado = CliRunner().invoke(app, ["discover"])
    assert resultado.exit_code == 0, resultado.output
    assert "Sem novidades" in resultado.output
    assert "arquivo(s) na listagem" in resultado.output


def test_discover_na_cli_fail_on_change_e_json(
    servidor: FakeAns, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import datetime as dt

    original = discover.discover
    monkeypatch.setattr(
        discover,
        "discover",
        lambda cl, **kw: original(cl, hoje=dt.date(2027, 5, 20), **kw),
    )
    texto = CliRunner().invoke(app, ["discover", "--fail-on-change"])
    assert texto.exit_code == 1
    assert "ATRASO" in texto.output and "icb-beneficiarios" in texto.output
    dados = CliRunner().invoke(app, ["discover", "--json"])
    assert dados.exit_code == 0
    assert json.loads(dados.output)["has_changes"] is True


def test_discover_na_cli_com_listagem_fora_do_ar_sai_com_2(servidor: FakeAns) -> None:
    servidor.manutencao.add("/FTP/PDA/")
    resultado = CliRunner().invoke(app, ["discover"])
    assert resultado.exit_code == 2
    assert "Não consegui ler a listagem" in resultado.output
