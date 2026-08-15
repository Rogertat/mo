"""Jenkins pytest runs as a non-root uid with HOME=/; crawl4ai must not mkdir /."""

from __future__ import annotations

import os

from core.audit.crawler import ensure_crawl4ai_writable_base


def test_ensure_crawl4ai_writable_base_skips_filesystem_root(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", "/")
    monkeypatch.delenv("CRAWL4_AI_BASE_DIRECTORY", raising=False)
    monkeypatch.chdir(tmp_path)

    base = ensure_crawl4ai_writable_base()

    assert base not in ("", "/")
    assert os.environ["CRAWL4_AI_BASE_DIRECTORY"] == base
    assert os.access(os.path.join(base, ".crawl4ai"), os.W_OK)
