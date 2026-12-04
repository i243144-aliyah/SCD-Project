"""Scouts call the shared internal Tool Layer adapter exclusively."""

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def test_no_direct_http_imports_or_provider_hosts() -> None:
    forbidden = {"httpx", "requests", "aiohttp", "urllib.request", "http.client", "socket"}
    hosts = re.compile(r"https?://|hn\.algolia\.com|hacker-news\.firebaseio\.com|"
                       r"api\.github\.com|dev\.to/api|oauth\.reddit\.com|api\.producthunt\.com")
    for path in SRC.rglob("*.py"):
        content = path.read_text(encoding="utf-8")
        assert not hosts.search(content), path
        for node in ast.walk(ast.parse(content)):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imports = [node.module or "", *((node.module or "") + "." + alias.name for alias in node.names)]
            else:
                continue
            assert not any(name == root or name.startswith(root + ".")
                           for name in imports for root in forbidden), path
