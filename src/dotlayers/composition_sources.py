"""Resolve URL-backed composition sources into temporary catalog trees."""

import hashlib
import ntpath
import os
import shutil
import subprocess  # nosec B404
from contextlib import ExitStack
from http.client import HTTPException
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from dotlayers.composition_config import (
    CONFIG_FILENAME,
    CompositionConfig,
    load_composition_config,
)
from dotlayers.resources import builtin_source_root

REMOTE_SCHEMES = {"http", "https", "git+http", "git+https", "git+ssh"}
INSTRUCTION_FILES = {
    "AGENTS.md",
    "AGENTS.md.j2",
    "AGENTS.md.jinja2",
    "AGENTS.md.yaml",
    "AGENTS.md.yml",
}


class _HTTPRedirects(HTTPRedirectHandler):
    """Keep redirects on HTTP transports."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        """Reject redirects to other protocols before issuing the next request."""
        if urlsplit(newurl).scheme not in {"http", "https"}:
            raise ValueError(f"unsupported redirect scheme: {urlsplit(newurl).scheme}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _relative_path(value: str) -> Path:
    """Parse a portable, contained path from a URL parameter."""
    if (
        not value
        or value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or PureWindowsPath(value).drive
        or any(
            part == ".." or part.endswith((".", " ")) or ntpath.isreserved(part)
            for part in PurePosixPath(value).parts
        )
    ):
        raise ValueError(f"invalid source path: {value!r}")
    return Path(value)


class CompositionSources:
    """Share downloaded sources and bundled resources for a single render."""

    def __init__(self, resources: ExitStack) -> None:
        """Keep resources alive until the composition finishes rendering."""
        self.resources = resources
        self.bundled: Path | None = None
        self.inline: dict[Path, CompositionConfig] = {}
        self.git: dict[tuple[str, str], Path] = {}
        self.http: dict[str, Path] = {}
        self.http_configs: dict[Path, CompositionConfig] = {}
        self.manifest_urls: dict[Path, str] = {}

    @property
    def has_remote_sources(self) -> bool:
        """Indicate whether templates need the remote-source sandbox."""
        return bool(self.git or self.http)

    def resolve(self, reference: str, origin: Path) -> tuple[Path, Path] | None:
        """Resolve a URL or bundled entry, leaving local paths to the catalog walker."""
        if reference.startswith("builtin:"):
            if self.bundled is None:
                self.bundled = self.resources.enter_context(builtin_source_root()).resolve()
            return self.bundled, _relative_path(reference.removeprefix("builtin:") or ".")
        parsed = urlsplit(reference)
        if parsed.scheme not in REMOTE_SCHEMES:
            if origin not in self.manifest_urls:
                return None
            if parsed.scheme or parsed.netloc:
                raise ValueError(f"unsupported HTTP overlay reference: {reference!r}")
            ref_path = parsed.path
            if not ref_path.endswith((".yaml", ".yml")) and not parsed.fragment:
                ref_path = f"{ref_path.rstrip('/')}/{CONFIG_FILENAME}"
            reference = urljoin(self.manifest_urls[origin], parsed._replace(path=ref_path).geturl())
            parsed = urlsplit(reference)

        if not parsed.hostname or parsed.password is not None:
            raise ValueError("source URL requires a host and must not contain a password")
        if parsed.scheme.startswith("git+"):
            parameters = parse_qs(parsed.fragment, keep_blank_values=True, strict_parsing=True)
            if parameters.keys() - {"ref", "path"} or any(
                len(values) != 1 for values in parameters.values()
            ):
                raise ValueError("Git URL fragment accepts one ref and one path")
            ref = parameters.get("ref", ["HEAD"])[0]
            if not ref or ref.startswith("-") or any(character.isspace() for character in ref):
                raise ValueError("invalid Git ref")
            path = _relative_path(parameters.get("path", ["."])[0])
            url = parsed._replace(scheme=parsed.scheme.removeprefix("git+"), fragment="").geturl()
            key = url, ref
            if key not in self.git:
                self.git[key] = self._fetch_git(url, ref)
            return self.git[key], path

        if parsed.username is not None:
            raise ValueError("HTTP file URLs must not contain user information")
        if reference not in self.http:
            self._fetch_http(reference)
        return self.http[reference], Path(".")

    def config(self, subtree: Path) -> CompositionConfig | None:
        """Return a registered manifest for an inline or HTTP layer."""
        return self.inline.get(subtree) or self.http_configs.get(subtree)

    def read_manifest_sibling(self, subtree: Path, name: str, limit: int) -> bytes | None:
        """Read an optional small file beside a hosted manifest."""
        url = urljoin(self.manifest_urls[subtree], name)
        try:
            with build_opener(_HTTPRedirects()).open(url, timeout=30) as response:
                data: bytes = response.read(limit)
                return data
        except HTTPError as error:
            if error.code == 404:
                return None
            raise ValueError(f"{url}: {error}") from error
        except (OSError, HTTPException) as error:
            raise ValueError(f"{url}: {error}") from error

    def _temporary_root(self) -> Path:
        """Create a source directory that is removed when the composition closes."""
        return Path(self.resources.enter_context(TemporaryDirectory(prefix="dotlayers-"))).resolve()

    def _fetch_git(self, url: str, ref: str) -> Path:
        """Fetch and check out the requested Git ref in a temporary directory."""
        root = self._temporary_root()
        git = shutil.which("git")
        if git is None:
            raise ValueError("Git sources require git on PATH")
        env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "http:https:ssh"}
        for variable in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_COMMON_DIR",
            "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_GRAFT_FILE",
            "GIT_SHALLOW_FILE",
            "GIT_NAMESPACE",
            "GIT_QUARANTINE_PATH",
        ):
            env.pop(variable, None)
        commands = (
            ["init", "--quiet"],
            ["fetch", "--quiet", "--depth=1", "--no-tags", "--", url, ref],
            ["checkout", "--quiet", "--detach", "FETCH_HEAD"],
        )
        for command in commands:
            try:
                subprocess.run(  # nosec B603
                    [git, "-c", f"core.hooksPath={os.devnull}", *command],
                    cwd=root,
                    env=env,
                    check=True,
                    capture_output=True,
                    timeout=120,
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                raise ValueError(
                    f"Git source {url!r} failed during {command[0]} for {ref!r}"
                ) from error
        return root

    def _fetch_http(self, reference: str) -> None:
        """Download and register an HTTP manifest or single-file overlay."""
        parsed = urlsplit(reference)
        url = parsed._replace(fragment="").geturl()
        root = self._temporary_root()
        destination = _relative_path(unquote(parsed.fragment)) if parsed.fragment else None
        if destination is not None and not (
            destination.as_posix() in INSTRUCTION_FILES
            or (destination.parts[:1] == (".agents",) and len(destination.parts) > 1)
        ):
            raise ValueError("HTTP file destination must be AGENTS.md or a file beneath .agents/")
        output = root / (destination or Path(CONFIG_FILENAME))
        opener = build_opener(_HTTPRedirects())
        try:
            with opener.open(url, timeout=30) as response:
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("wb") as stream:
                    shutil.copyfileobj(response, stream)
                final_url = response.geturl()
        except (OSError, HTTPException) as error:
            raise ValueError(f"HTTP source {url!r}: {error}") from error
        if destination is None:
            if final_url in self.http:
                self.http[reference] = self.http[final_url]
                return
            config = load_composition_config(root)
            self.manifest_urls[root] = final_url
            self.http[final_url] = root
        else:
            layer_id = hashlib.sha256(reference.encode()).hexdigest()
            config = CompositionConfig.model_validate(
                {
                    "schema": {"version": 1},
                    "name": destination.as_posix(),
                    "id": f"http-{layer_id}",
                }
            )
        self.http[reference] = root
        self.http_configs[root] = config
