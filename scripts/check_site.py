"""Check the main pages of an existing Jekyll build without network access."""

import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


SITE = Path("_site")
PAGES = {
    "index.html", "publications.html", "research.html", "people.html",
    "teaching.html", "talks.html", "contact.html",
}


def local_path(url):
    """All seven source pages are at the site root."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("", "http", "https") or not parts.path:
        return None
    if parts.hostname not in (None, "garcialab.berkeley.edu", "localhost", "127.0.0.1"):
        return None
    return posixpath.normpath("/" + unquote(parts.path)).lstrip("/") or "index.html"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.missing = {
            "html lang", "title", "h1", "main landmark with id=main", "skip link to #main",
            "Berkeley accessibility link",
        }
        self.text_tag = None
        self.in_nav = False
        self.nav = set()
        self.targets = set()
        self.errors = []

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or "" for key, value in attrs}
        if tag == "html" and attrs.get("lang", "").strip():
            self.missing.discard("html lang")
        if tag in ("title", "h1"):
            self.text_tag = tag
        if attrs.get("id") == "main" and (tag == "main" or attrs.get("role") == "main"):
            self.missing.discard("main landmark with id=main")
        if tag == "nav":
            self.in_nav = True
        if tag == "a":
            href = attrs.get("href", "")
            if "href" in attrs and not href.strip():
                self.errors.append(f"line {self.getpos()[0]}: empty link")
            if href == "#main":
                self.missing.discard("skip link to #main")
            if href == "https://dap.berkeley.edu/get-help/report-web-accessibility-issue":
                self.missing.discard("Berkeley accessibility link")
            if self.in_nav and (target := local_path(href)):
                self.nav.add(target)
        if tag == "img" and "alt" not in attrs:
            self.errors.append(f"line {self.getpos()[0]}: image without alt")
        if tag == "iframe" and not attrs.get("title", "").strip():
            self.errors.append(f"line {self.getpos()[0]}: iframe without a title")

        # Header images use inline background-image rather than an img tag.
        backgrounds = re.findall(r"url\(([^)]+)\)", attrs.get("style", ""))
        urls = [url.strip().strip("'\"") for url in backgrounds]
        for url in [attrs.get("href", ""), attrs.get("src", ""), *urls]:
            if target := local_path(url):
                self.targets.add(target)

    def handle_data(self, data):
        if self.text_tag and data.strip():
            self.missing.discard(self.text_tag)

    def handle_endtag(self, tag):
        if tag == self.text_tag:
            self.text_tag = None
        if tag == "nav":
            self.in_nav = False


def main():
    # Compare exact filenames even on case-insensitive macOS volumes.
    files = {p.relative_to(SITE).as_posix() for p in SITE.rglob("*") if p.is_file()}
    errors = []
    for name in sorted(PAGES):
        if name not in files:
            errors.append(f"Missing {SITE / name}")
            continue
        page = Page()
        page.feed((SITE / name).read_text(encoding="utf-8"))
        page.close()
        errors.extend(f"{name}: {error}" for error in page.errors)
        for item in sorted(page.missing):
            errors.append(f"{name}: missing {item}")
        for link in sorted(PAGES - page.nav):
            errors.append(f"{name}: navigation missing {link}")
        for target in sorted(page.targets - files):
            if f"{target}/index.html" in files:
                continue
            errors.append(f"{name}: missing local file {target}")

    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(PAGES)} main pages for local links, assets and accessibility basics.")


if __name__ == "__main__":
    main()
