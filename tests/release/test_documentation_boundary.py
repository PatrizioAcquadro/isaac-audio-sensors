from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WIKI_ROOT = REPO_ROOT / "knowledge" / "wiki"
WIKILINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^#{1,6} (.+)$", re.MULTILINE)


def test_wiki_index_lists_every_canonical_page() -> None:
    index = (WIKI_ROOT / "index.md").read_text(encoding="utf-8")
    pages = {
        path.relative_to(WIKI_ROOT).as_posix()
        for path in WIKI_ROOT.rglob("*.md")
        if path.name not in {"index.md", "log.md"}
    }
    # The navigation root must work on GitHub as well as in a local vault.
    links = set(MARKDOWN_LINK_RE.findall(index))
    assert not (pages - links), (
        f"wiki pages missing from index: {sorted(pages - links)}"
    )


def test_every_internal_wikilink_resolves() -> None:
    for page in WIKI_ROOT.rglob("*.md"):
        text = page.read_text(encoding="utf-8")
        for match in WIKILINK_RE.finditer(text):
            target, _, heading = match.group(1).split("|", 1)[0].partition("#")
            target_path = WIKI_ROOT / f"{target}.md"
            assert target_path.is_file(), f"{page}: unresolved wikilink {target!r}"
            if heading:
                headings = HEADING_RE.findall(target_path.read_text(encoding="utf-8"))
                assert heading in headings, f"{page}: missing heading {match.group()}"


def test_maintained_markdown_links_resolve() -> None:
    pages = [REPO_ROOT / "README.md", REPO_ROOT / "CHANGELOG.md"]
    for root in (
        WIKI_ROOT,
        REPO_ROOT / "exts",
        REPO_ROOT / "examples",
        REPO_ROOT / "tools",
    ):
        pages.extend(root.rglob("*.md"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for target in MARKDOWN_LINK_RE.findall(text):
            path, _, anchor = target.partition("#")
            if path.startswith(("http://", "https://", "mailto:")):
                continue
            target_path = (page.parent / path).resolve() if path else page
            assert target_path.exists(), f"{page}: unresolved Markdown link {target!r}"
            if anchor and target_path.suffix == ".md":
                headings = HEADING_RE.findall(target_path.read_text(encoding="utf-8"))
                slugs = {
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                    for h in headings
                }
                assert anchor in slugs, f"{page}: unresolved heading in {target!r}"
