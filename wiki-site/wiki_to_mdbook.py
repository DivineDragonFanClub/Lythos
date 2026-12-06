#!/usr/bin/env python3
"""Turn the Lythos GitHub wiki into an mdBook source folder

Usage:
  wiki_to_mdbook.py prepare WIKI_DIR SRC_DIR   # copy pages, fix links, build SUMMARY.md
  wiki_to_mdbook.py sitemap BOOK_DIR BASE_URL  # write sitemap.xml + robots.txt after mdbook build
"""
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, unquote

WIKI_URL = "https://github.com/DivineDragonFanClub/Lythos/wiki"
SPECIAL = {"_Sidebar", "_Footer", "_Header"}

NAME = r"(?:[^\s()<>\[\]\"'#?]|\([^\s()<>\"']*\))*"
WIKI_LINK = re.compile(
    r"https?://(?:www\.)?github\.com/DivineDragonFanClub/Lythos/wiki/(" + NAME + r")/?(#[^\s)\"'<>]*)?"
)
MD_LINK = re.compile(r"\[([^\]]*)\]\(\s*<?((?:[^()\s<>]|\([^()\s]*\))+)>?\s*\)")


# GitHub turns these into emoji but mdBook doesn't
EMOJI = {"white_check_mark": "✅", "x": "❌", "arrow_left": "⬅️", "arrow_right": "➡️",
         "warning": "⚠️", "heavy_check_mark": "✔️", "star": "⭐"}

# GitHub shows a bare attachment link on its own line as a video player
BARE_VIDEO = re.compile(
    r"^[ \t]*(https://github\.com/(?:user-attachments/assets|DivineDragonFanClub/Lythos/assets)/\S+)[ \t]*$", re.M)


def github_isms(text: str) -> str:
    text = re.sub(r":([a-z0-9_]+):", lambda m: EMOJI.get(m.group(1), m.group(0)), text)
    return BARE_VIDEO.sub(r'<video src="\1" controls style="max-width:100%"></video>', text)


def norm(name: str) -> str:
    return unquote(name).strip().replace(" ", "-").lower()


def loose(name: str) -> str:
    return re.sub(r"[\W_]", "", unquote(name).lower())


def title_of(stem: str) -> str:
    return stem.replace("-", " ")


class Wiki:
    def __init__(self, wiki_dir: Path):
        self.pages = {}
        self.loose = {}
        for f in sorted(wiki_dir.glob("*.md")):
            if f.stem not in SPECIAL:
                self.pages[norm(f.stem)] = f.stem
                self.loose.setdefault(loose(f.stem), f.stem)
        self.dir = wiki_dir

    def resolve(self, name: str):
        if not name:
            return self.pages.get("home")
        return self.pages.get(norm(name)) or self.loose.get(loose(name))

    def rewrite_links(self, text: str) -> str:
        def repl(m):
            stem = self.resolve(m.group(1))
            if stem is None:  # page doesn't exist (yet), keep pointing at the wiki
                return m.group(0)
            anchor = (m.group(2) or "").lower()
            return quote(stem + ".md", safe="-_.~") + anchor

        text = WIKI_LINK.sub(repl, text)
        return re.sub(r"\]\((#[^)\s]+)\)", lambda m: "](" + m.group(1).lower() + ")", text)


def prepare(wiki_dir: Path, src: Path):
    wiki = Wiki(wiki_dir)
    if src.exists():
        shutil.rmtree(src)
    src.mkdir(parents=True)

    for stem in wiki.pages.values():
        text = (wiki_dir / f"{stem}.md").read_text(encoding="utf-8")
        text = github_isms(wiki.rewrite_links(text))
        # GitHub shows the page name as a title, mdBook needs it in the page itself
        if not re.match(r"\s*#\s", text):
            text = f"# {title_of(stem)}\n\n{text}"
        (src / f"{stem}.md").write_text(text, encoding="utf-8")

    (src / "SUMMARY.md").write_text(build_summary(wiki), encoding="utf-8")
    print(f"Prepared {len(wiki.pages)} pages in {src}")


def build_summary(wiki: Wiki) -> str:
    used = set()
    out = ["# Summary", ""]
    home = wiki.resolve("")
    if home:
        out += [f"[Home](<{home}.md>)", ""]
        used.add(home)

    sidebar = wiki.dir / "_Sidebar.md"
    lines = sidebar.read_text(encoding="utf-8").splitlines() if sidebar.exists() else []
    stack = []  # indents of open list levels

    def item(level, label, stem=None):
        label = label.replace("[", "").replace("]", "").strip() or (title_of(stem) if stem else "…")
        target = f"<{stem}.md>" if stem else ""
        out.append("    " * level + f"- [{label}]({target})")

    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        if re.fullmatch(r"\s*(-{3,}|\*{3,}|_{3,})\s*", line):
            out += ["", "---", ""]
            stack = []
            continue
        m = re.match(r"^(\s*)[*+-]\s+(.*)$", line)
        if not m:
            heading = re.sub(r"[*_#]", "", line).strip()
            out += ["", f"# {heading}", ""]
            stack = []
            continue

        indent, content = len(m.group(1).expandtabs(4)), m.group(2)

        while stack and stack[-1] >= indent:
            stack.pop()

        level = len(stack)
        stack.append(indent)

        links = []

        for lm in MD_LINK.finditer(content):
            wm = WIKI_LINK.fullmatch(lm.group(2))
            stem = wiki.resolve(wm.group(1)) if wm else None
            if stem and stem not in used:
                links.append((lm.group(1), stem))
                used.add(stem)
        if links:
            for label, stem in links:
                item(level, label.replace("**", ""), stem)
        else:
            plain = MD_LINK.sub(lambda x: x.group(1), content)
            item(level, plain.replace("**", ""))

    # pages that exist but aren't in the sidebar still need to be built
    others = sorted((s for s in wiki.pages.values() if s not in used), key=str.lower)
    if others:
        out += ["", "# Other pages", ""]
        for stem in others:
            item(0, title_of(stem), stem)
    return "\n".join(out) + "\n"


def sitemap(book: Path, base_url: str):
    base = base_url.rstrip("/") + "/"
    skip = {"print.html", "404.html", "toc.html"}
    urls = [
        base + quote(p.relative_to(book).as_posix())
        for p in sorted(book.rglob("*.html"))
        if p.name not in skip and "theme" not in p.parts
    ]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    xml += [f"  <url><loc>{u}</loc></url>" for u in urls]
    xml.append("</urlset>")
    (book / "sitemap.xml").write_text("\n".join(xml) + "\n", encoding="utf-8")
    (book / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n")
    print(f"Wrote sitemap with {len(urls)} pages")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 4 and sys.argv[1] == "sitemap":
        sitemap(Path(sys.argv[2]), sys.argv[3])
    else:
        sys.exit(__doc__)
