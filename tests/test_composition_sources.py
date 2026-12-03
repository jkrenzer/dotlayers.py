"""Verify remote catalog sources through the public composition commands."""

import json
import os
import shutil
import subprocess
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import pytest

from dotlayers.cli import main

MANIFEST = "schema: {version: 1}\nname: Project overlays\nid: project-overlays\n"


@pytest.fixture
def serve():
    """Serve HTTP fixtures with clean shutdown after each test."""
    servers = []

    def start(handler):
        """Start a server on an ephemeral port and return its URL."""
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        servers.append((server, thread))
        return f"http://127.0.0.1:{server.server_port}"

    yield start
    for server, thread in servers:
        server.shutdown()
        thread.join()
        server.server_close()


def test_http_manifest_and_bundled_layers(tmp_path: Path, serve) -> None:
    """Resolve relative URLs against a remote manifest and install in merge order."""
    web = tmp_path / "web"
    web.mkdir()
    target = tmp_path / "project"
    target.mkdir()
    url = serve(partial(SimpleHTTPRequestHandler, directory=web))
    (web / "compose.yaml").write_text(
        MANIFEST + "overlays:\n  - builtin:modules/skills\n"
        '  - "review.md#.agents/rules/review.md"\n',
        encoding="utf-8",
    )
    (web / "review.md").write_text("# Remote review\n", encoding="utf-8")
    args = [str(target), "--entry", f"{url}/compose.yaml"]
    assert main(["plan", *args]) == 0
    assert not list(target.iterdir())
    assert main(["apply", *args]) == 0
    assert (target / ".agents/rules/review.md").read_text() == "# Remote review\n"
    assert (target / ".agents/skills/project-orientation/SKILL.md").is_file()
    assert main(["check", *args]) == 0


def test_search_hosted_manifest_and_its_payload(tmp_path: Path, serve, capsys) -> None:
    """Find a hosted overlay by README and declared file without listing directories."""
    url = serve(partial(SimpleHTTPRequestHandler, directory=tmp_path))
    (tmp_path / "compose.yaml").write_text(
        MANIFEST + 'overlays: ["review.md#.agents/rules/review.md"]\n', encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("Remote review documentation\n", encoding="utf-8")
    (tmp_path / "review.md").write_text("Remote instructions\n", encoding="utf-8")
    source = f"{url}/compose.yaml"
    assert (
        main(["search", "readme:documentation AND file:**/review.md", "--source", source, "--json"])
        == 0
    )
    results = json.loads(capsys.readouterr().out)["results"]
    assert [item["entry"] for item in results] == [source]
    (tmp_path / "README.md").unlink()
    assert main(["search", "NOT readme:documentation", "--source", source]) == 0
    capsys.readouterr()
    pytest.importorskip("regex")
    assert main(["search", 'grep:"Remote instructions"', "--source", source]) == 0
    assert ".agents/rules/review.md:1: Remote instructions" in capsys.readouterr().out


def test_http_errors_leave_project_untouched(tmp_path: Path, serve, capsys) -> None:
    """Handle fetch failures and reject unsafe template access before applying."""
    web = tmp_path / "web"
    web.mkdir()
    target = tmp_path / "project"
    target.mkdir()
    url = serve(partial(SimpleHTTPRequestHandler, directory=web))
    (web / "unsafe.md").write_text("{{ cycler.__init__.__globals__ }}\n", encoding="utf-8")
    for entry in (
        "http:// bad/compose.yaml",
        f"{url}/missing.md#.agents/rules/missing.md",
        f"{url}/unsafe.md#.agents/rules/unsafe.md.j2",
    ):
        assert main(["apply", str(target), "--entry", entry]) == 2
        assert capsys.readouterr().err
        assert not list(target.iterdir())


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required")
def test_git_overlay_at_a_pinned_commit(tmp_path: Path, serve, monkeypatch, capsys) -> None:
    """Fetch a Git subtree over HTTP using the Git protocol and merge it with a bundle."""
    repository = tmp_path / "remote.git"
    repository.mkdir()

    def git(*args: str) -> str:
        """Run Git in the fixture repository and return its output."""
        return subprocess.check_output(["git", "-C", str(repository), *args], text=True).strip()

    git("init", "--quiet")
    git("config", "uploadpack.allowReachableSHA1InWant", "true")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.org")
    team = repository / "team"
    (team / ".agents").mkdir(parents=True)
    (team / "compose.yaml").write_text(MANIFEST.replace("project-overlays", "team"))
    rule = team / ".agents" / "remote.md"
    rule.write_text("Pinned revision\n")
    (repository / "dotlayers.yaml").write_text(
        "schema: {version: 1, kind: schema.krenzer.space/dotlayers/config/v1}\n"
        "catalog: {roots: [team]}\n",
        encoding="utf-8",
    )
    git("add", "team", "dotlayers.yaml")
    git("commit", "--quiet", "-m", "Pinned revision")
    commit = git("rev-parse", "HEAD")
    rule.write_text("Later revision\n")
    git("commit", "--quiet", "-am", "Later revision")

    class GitHTTPHandler(BaseHTTPRequestHandler):
        """Serve the fixture repository over Git smart HTTP."""

        def do_GET(self) -> None:  # noqa: N802
            """Advertise Git refs."""
            self.serve_git()

        def do_POST(self) -> None:  # noqa: N802
            """Handle the Git fetch request."""
            self.serve_git()

        def serve_git(self) -> None:
            """Forward the request to Git's HTTP backend and relay its response."""
            parsed = urlsplit(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            cgi_env = os.environ | {
                "GIT_PROJECT_ROOT": str(tmp_path),
                "GIT_HTTP_EXPORT_ALL": "1",
                "PATH_INFO": parsed.path.replace("/remote.git/", "/remote.git/.git/", 1),
                "QUERY_STRING": parsed.query,
                "REQUEST_METHOD": self.command,
                "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                "CONTENT_LENGTH": str(length),
            }
            cgi_env.pop("GIT_DIR", None)
            result = subprocess.run(
                ["git", "http-backend"],
                input=self.rfile.read(length),
                env=cgi_env,
                check=True,
                stdout=subprocess.PIPE,
            )
            headers, body = result.stdout.split(b"\r\n\r\n", 1)
            fields = [line.decode().split(": ", 1) for line in headers.split(b"\r\n")]
            self.send_response(int(dict(fields).get("Status", "200").split()[0]))
            for name, value in fields:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

    url = serve(GitHTTPHandler)
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    (catalog / "compose.yaml").write_text(
        MANIFEST + "overlays:\n  - builtin:modules/skills\n"
        f'  - "git+{url}/remote.git#ref={commit}&path=team"\n',
        encoding="utf-8",
    )
    target = tmp_path / "project"
    target.mkdir()
    caller_metadata = tmp_path / "caller-git-dir"
    monkeypatch.setenv("GIT_DIR", str(caller_metadata))
    args = [str(target), "--source-root", str(catalog), "--entry", "."]
    assert main(["plan", *args]) == 0
    assert not list(target.iterdir())
    assert main(["apply", *args]) == 0
    assert (target / ".agents/remote.md").read_text() == "Pinned revision\n"
    assert not caller_metadata.exists()
    assert main(["check", *args]) == 0

    assert (
        main(
            [
                "search",
                "file:.agents/remote.md",
                "--source",
                f"git+{url}/remote.git#ref={commit}",
                "--json",
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])["results"][0]
    assert result["entry"] == f"git+{url}/remote.git#ref={commit}&path=team"
    assert (
        main(["check", str(target), "--entry", result["entry"], "--entry", "modules/skills"]) == 0
    )
