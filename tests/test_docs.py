"""Keep documentation that is duplicated between README and the docs site in sync."""

from __future__ import annotations

import re
from pathlib import Path

MERMAID_BLOCK = re.compile(r"^```mermaid\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def _mermaid_blocks(path: Path) -> list[str]:
    return MERMAID_BLOCK.findall(path.read_text(encoding="utf-8"))


def test_readme_and_docs_share_the_same_diagram(repo_root: Path) -> None:
    readme = _mermaid_blocks(repo_root / "README.md")
    docs_home = _mermaid_blocks(repo_root / "docs" / "index.md")
    assert len(readme) == 1
    assert docs_home == readme, "update the diagram in both README.md and docs/index.md"
