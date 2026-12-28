"""Pytest configuration and fixtures for ans-fetcher.

``FakeAns`` é um servidor HTTP local que imita o Apache da ANS: índices de pasta
(autoindex, no HTML do servidor real), ``HEAD`` e ``GET`` de arquivos com ``ETag`` (no
estilo do Apache, ``"<tamanho hex>-<mtime hex>"``), ``Last-Modified`` e
``Content-Length``, ``Range`` com ``If-Range`` e ``If-None-Match`` (304). Os testes não
usam a rede.

As listagens de ``tests/fixtures/listagens/*.html`` são **cópias reais** das páginas do
servidor (26/12/2026). Os CSV de ``tests/fixtures/<dataset>/`` têm a estrutura da fonte
(cabeçalhos, aspas, codificação, fins de linha, formatos de data) com valores
**inventados**: nenhum nome, telefone, e-mail ou documento real.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import io
import re
import threading
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
LISTAGENS = FIXTURES / "listagens"

#: CSV de fixture de cada dataset de ZIP e o nome do membro na fonte.
MEMBRO_ICB = "pda-024-icb-AC-2026_10.csv"


def http_date(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> str:
    """``Last-Modified`` UTC no formato HTTP (meio-dia, se não se diz a hora)."""
    moment = dt.datetime(year, month, day, hour, minute, tzinfo=dt.UTC)
    return email.utils.format_datetime(moment, usegmt=True)


def _escrever(zf: zipfile.ZipFile, nome: str, conteudo: bytes) -> None:
    """Membro com data fixa: dois ``montar_zip`` seguidos dão os mesmos bytes."""
    info = zipfile.ZipInfo(nome, date_time=(2026, 12, 7, 10, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(info, conteudo)


def montar_zip(membros: dict[str, bytes]) -> bytes:
    """Um ZIP com os ``membros`` (nome na fonte -> bytes)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in membros.items():
            _escrever(zf, nome, conteudo)
    return buffer.getvalue()


def ler(caminho: str) -> bytes:
    """Bytes de um arquivo de ``tests/fixtures``."""
    return (FIXTURES / caminho).read_bytes()


def zip_de(caminho: str, nome_membro: str | None = None) -> bytes:
    """O fixture ``caminho`` como o único membro de um ZIP (nome da fonte)."""
    return montar_zip({nome_membro or Path(caminho).name: ler(caminho)})


UFS_ICB = tuple(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO "
    "XX".split()
)
LINHAS_BASE_ICB = 14  # linhas do CSV de fixture de uma UF


def icb_mes(
    ano: int, mes: int, ufs: tuple[str, ...] = UFS_ICB, *, carga: str = "2026-11-16"
) -> dict[str, bytes]:
    """Os ZIPs de uma competência do ICB (UF -> bytes), das fixtures sintéticas.

    ``AC`` e ``XX`` de 2026-10 e ``SP`` de 2021-05 usam a fixture própria (o apóstrofo
    do município e o município não identificado); as demais UFs repetem as linhas de
    ``AC`` com a UF e a competência trocadas. ``carga`` muda a coluna ``DT_CARGA`` (a
    ANS regera a competência).
    """
    saida = {}
    for uf in ufs:
        if (uf, ano, mes) in (("AC", 2026, 10), ("XX", 2026, 10), ("SP", 2021, 5)):
            csv = ler(f"icb/pda-024-icb-{uf}-{ano}_{mes:02d}.csv")
        else:
            csv = ler("icb/pda-024-icb-AC-2026_10.csv")
            csv = csv.replace(b';"AC";', f';"{uf}";'.encode())
            csv = csv.replace(b'"2026-10";', f'"{ano}-{mes:02d}";'.encode())
        csv = csv.replace(b'"2026-11-16"', f'"{carga}"'.encode())
        saida[uf] = montar_zip({f"pda-024-icb-{uf}-{ano}_{mes:02d}.csv": csv})
    return saida


def autoindex(itens: list[tuple[str, str, str]]) -> str:
    """HTML de um índice Apache (o do servidor real) de ``(nome, data, tamanho)``."""
    linhas = [
        '<tr><td valign="top"><img src="/icons/back.gif" alt="[PARENTDIR]"></td>'
        '<td><a href="/FTP/PDA/">Parent Directory</a></td><td>&nbsp;</td>'
        '<td align="right">  - </td><td>&nbsp;</td></tr>'
    ]
    for nome, data, tamanho in itens:
        linhas.append(
            '<tr><td valign="top"><img src="/icons/text.gif" alt="[   ]"></td>'
            f'<td><a href="{escape(nome)}">{escape(nome)}</a></td>'
            f'<td align="right">{data}  </td><td align="right">{tamanho}</td>'
            "<td>&nbsp;</td></tr>"
        )
    return (
        '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">\n<html><head>'
        "<title>Index of /FTP/PDA</title></head><body><h1>Index of /FTP/PDA</h1>"
        "<table>" + "\n".join(linhas) + "</table></body></html>\n"
    )


@dataclass
class Served:
    """Um arquivo servido: corpo, ``ETag`` e ``Last-Modified``."""

    body: bytes
    etag: str
    last_modified: str
    content_type: str = "application/octet-stream"


@dataclass
class FakeAns:
    """Estado do servidor falso (mutável entre as chamadas do teste)."""

    files: dict[str, Served] = field(default_factory=dict)
    pages: dict[str, str] = field(default_factory=dict)
    requests: Counter[tuple[str, str]] = field(default_factory=Counter)
    ranges: dict[str, list[str]] = field(default_factory=dict)
    if_ranges: dict[str, list[str]] = field(default_factory=dict)
    nao_modificado: Counter[str] = field(default_factory=Counter)
    #: Caminho -> bytes a enviar na primeira resposta ``GET`` completa antes de derrubar
    #: a conexão (uma vez só: a retomada passa).
    cortar_em: dict[str, int] = field(default_factory=dict)
    #: Caminhos que respondem 503 (página de manutenção em HTML, status 200 se
    # ``None``).
    manutencao: set[str] = field(default_factory=set)
    base: str = ""

    @property
    def pda(self) -> str:
        """A raiz do PDA no servidor falso (a ``base`` do catálogo)."""
        return f"{self.base}/FTP/PDA/"

    def count(self, method: str, path: str) -> int:
        """Quantas requisições ``method`` chegaram a ``path``."""
        return self.requests[(method, path)]

    def pagina(self, pasta: str, itens: list[tuple[str, str, str]]) -> None:
        """Publica o índice de ``pasta`` (relativa ao PDA, sem a barra final)."""
        caminho = "/FTP/PDA/" + (pasta + "/" if pasta else "")
        self.pages[caminho] = autoindex(itens)

    def pagina_real(self, pasta: str, arquivo: str) -> None:
        """Publica a cópia real da listagem de ``pasta`` (``fixtures/listagens``)."""
        caminho = "/FTP/PDA/" + (pasta + "/" if pasta else "")
        self.pages[caminho] = (LISTAGENS / arquivo).read_text(encoding="latin-1")

    def arquivo(
        self, pasta: str, nome: str, corpo: bytes, etag: str, dia: tuple[int, ...]
    ) -> str:
        """Serve ``corpo`` em ``/FTP/PDA/<pasta>/<nome>``; devolve o caminho."""
        caminho = f"/FTP/PDA/{pasta}/{nome}" if pasta else f"/FTP/PDA/{nome}"
        self.files[caminho] = Served(corpo, etag, http_date(*dia))
        return caminho


_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def _aplicar_range(
    served: Served,
    method: str,
    range_header: str,
    if_range: str | None,
    headers: dict[str, str],
) -> tuple[bytes, int]:
    """O corpo e o status de um ``GET`` com ``Range`` (206 se o ``If-Range`` vale)."""
    body = served.body
    achado = _RANGE.fullmatch(range_header)
    if not (
        achado and method == "GET" and (if_range is None or if_range == served.etag)
    ):
        return body, 200
    ini, fim = achado.groups()
    inicio = int(ini) if ini else max(len(body) - int(fim), 0)
    ultimo = int(fim) if ini and fim else len(body) - 1
    headers["Content-Range"] = f"bytes {inicio}-{ultimo}/{len(body)}"
    return body[inicio : ultimo + 1], 206


def _make_handler(state: FakeAns) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: object) -> None:  # silencia o stderr
            return

        def _send(
            self, status: int, body: bytes, headers: dict[str, str], *, cortar: int = -1
        ) -> None:
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command == "HEAD":
                return
            if cortar >= 0:
                self.wfile.write(body[:cortar])
                self.wfile.flush()
                self.close_connection = True
                self.connection.shutdown(2)
                return
            self.wfile.write(body)

        def _serve(self) -> None:
            path = self.path.split("?", 1)[0]
            state.requests[(self.command, path)] += 1
            if path in state.manutencao:
                self._send(
                    200,
                    b"<html><body>Em manutencao</body></html>",
                    {"Content-Type": "text/html"},
                )
                return
            if path in state.pages:
                corpo = state.pages[path].encode("utf-8")
                self._send(200, corpo, {"Content-Type": "text/html;charset=UTF-8"})
                return
            served = state.files.get(path)
            if served is None:
                self._send(404, b"not found", {"Content-Type": "text/plain"})
                return
            headers = {
                "Content-Type": served.content_type,
                "ETag": served.etag,
                "Last-Modified": served.last_modified,
                "Accept-Ranges": "bytes",
            }
            pedido = self.headers.get("If-None-Match")
            if pedido is not None and pedido == served.etag:
                state.nao_modificado[path] += 1
                self.send_response(304)
                self.send_header("ETag", served.etag)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if self.command == "GET":
                state.ranges.setdefault(path, []).append(self.headers.get("Range", ""))
                state.if_ranges.setdefault(path, []).append(
                    self.headers.get("If-Range", "")
                )
            body, status = _aplicar_range(
                served,
                self.command,
                self.headers.get("Range", ""),
                self.headers.get("If-Range"),
                headers,
            )
            cortar = -1
            if self.command == "GET" and status == 200 and path in state.cortar_em:
                cortar = state.cortar_em.pop(path)
            self._send(status, body, headers, cortar=cortar)

        def do_GET(self) -> None:  # noqa: N802
            self._serve()

        def do_HEAD(self) -> None:  # noqa: N802
            self._serve()

    return Handler


@pytest.fixture
def fake_ans() -> Iterator[FakeAns]:
    """Servidor falso da ANS, em ``127.0.0.1`` numa porta livre."""
    state = FakeAns()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
    state.base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def cliente():
    """Cliente HTTP sem espera entre requisições, para o servidor falso."""
    from quantilica.core.http import HostPolicy, HttpClient

    client = HttpClient(
        emulate_browser=True, attempts=3, retry_base_delay=0.0, jitter=0.0
    )
    client.host_policies["127.0.0.1"] = HostPolicy(min_interval=0.0)
    return client


def publicar_tudo(fake: FakeAns) -> None:
    """Publica as listagens reais (raiz, ICB, demonstrações, NIP, HC, Cadop, região).

    O ICB tem a raiz e os dois meses reais; os demais meses ficam com a listagem de
    ``202610`` (28 UFs, nomes ajustados ao mês).
    """
    fake.pagina_real("", "pda_raiz.html")
    pasta = "informacoes_consolidadas_de_beneficiarios-024"
    fake.pagina_real(pasta, "icb_raiz.html")
    modelo = (LISTAGENS / "icb_202610.html").read_text(encoding="latin-1")
    meses = re.findall(
        r'href="(\d{6})/"', (LISTAGENS / "icb_raiz.html").read_text("latin-1")
    )
    for mes in meses:
        corpo = modelo.replace("2026_10", f"{mes[:4]}_{mes[4:]}")
        fake.pages[f"/FTP/PDA/{pasta}/{mes}/"] = corpo
    fake.pagina_real(
        "informacoes_consolidadas_de_beneficiarios-024/202105", "icb_202105.html"
    )
    fake.pagina_real(
        "informacoes_consolidadas_de_beneficiarios-024/202610", "icb_202610.html"
    )
    pasta = "demonstracoes_contabeis"
    fake.pagina_real(pasta, "contabeis_raiz.html")
    for ano in range(2001, 2027):
        fake.pagina_real(f"{pasta}/{ano}", f"contabeis_{ano}.html")
    fake.pagina_real("demandas_dos_consumidores_nip", "nip.html")
    fake.pagina_real("hc_ressarcimento_sus", "hc.html")
    fake.pagina_real("operadoras_de_plano_de_saude_ativas", "cadop_ativas.html")
    fake.pagina_real("operadoras_de_plano_de_saude_canceladas", "cadop_canceladas.html")
    fake.pagina_real(
        "dados_de_beneficiarios_por_regiao_geografica", "benef_regiao.html"
    )


@pytest.fixture
def escrever_bruto(tmp_path: Path) -> Callable[..., Path]:
    """Grava ``conteudo`` no bruto de um dataset e devolve a raiz do bruto.

    O arquivo segue a convenção do ``DataRepository``:
    ``<dataset>/<nome>@<carimbo>.<ext>``.
    """

    def escrever(
        dataset: str, nome: str, conteudo: bytes, *, carimbo: str = "20261207"
    ) -> Path:
        raiz = tmp_path / "raw"
        pasta = raiz / dataset
        pasta.mkdir(parents=True, exist_ok=True)
        base, _, ext = nome.partition(".")
        (pasta / f"{base}@{carimbo}.{ext}").write_bytes(conteudo)
        return raiz

    return escrever


def gravar_manifesto(arquivo: Path, last_modified: str | None) -> None:
    """Grava ao lado de ``arquivo`` o manifesto de um download.

    ``last_modified`` é o ``Last-Modified`` em UTC (``AAAA-MM-DDTHH:MM:SSZ``); sem ele,
    o manifesto não traz a data da fonte.
    """
    import json

    meta = {"modified_source": "header"} if last_modified else {}
    if last_modified:
        meta["last_modified"] = last_modified
    manifesto = {
        "manifest_version": 2,
        "path": str(arquivo),
        "dataset_id": arquivo.parent.name,
        "source_id": "ans",
        "producer": "ans",
        "url": "http://127.0.0.1/benef_regiao_geog.zip",
        "sha256": "0" * 64,
        "size_bytes": arquivo.stat().st_size,
        "fetched_at": "2026-12-27T14:41:18Z",
        "source_meta": meta,
    }
    arquivo.with_name(arquivo.name + ".manifest.json").write_text(
        json.dumps(manifesto), encoding="utf-8"
    )
