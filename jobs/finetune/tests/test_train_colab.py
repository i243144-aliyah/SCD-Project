"""Tests for train_colab notebook generation (P28)."""

from __future__ import annotations

import nbformat


def test_generate_notebook_valid():
    from jobs.finetune.train_colab import generate_notebook, load_settings
    settings = load_settings()
    nb = generate_notebook(settings)
    nbformat.validate(nb)


def test_notebook_has_cells():
    from jobs.finetune.train_colab import generate_notebook, load_settings
    settings = load_settings()
    nb = generate_notebook(settings)
    assert len(nb.cells) >= 10


def test_notebook_deterministic():
    from jobs.finetune.train_colab import generate_notebook, load_settings
    settings = load_settings()
    nb1 = generate_notebook(settings)
    nb2 = generate_notebook(settings)
    for c1, c2 in zip(nb1.cells, nb2.cells):
        assert c1.source == c2.source


def test_notebook_contains_key_settings():
    from jobs.finetune.train_colab import generate_notebook, load_settings
    settings = load_settings()
    nb = generate_notebook(settings)
    all_source = "\n".join(c.source for c in nb.cells)
    assert "Qwen/Qwen2.5-1.5B-Instruct" in all_source
    assert "Q4_K_M" in all_source
    assert "LoraConfig" in all_source
    assert "r=16" in all_source
