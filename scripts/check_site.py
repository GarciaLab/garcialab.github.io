"""Check the main pages and course markup of a Jekyll build offline."""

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


class CoursePage(HTMLParser):
    """Check course lists, table rows and links before browsers repair invalid markup."""

    required = {"ul": {"li"}, "ol": {"li"}, "tr": {"td", "th"}}

    def __init__(self):
        super().__init__()
        self.containers = []
        self.in_anchor = False
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            if self.in_anchor:
                self.errors.append(f"line {self.getpos()[0]}: nested <a> element")
            self.in_anchor = True
        if self.containers:
            parent, line, _ = self.containers[-1]
            if tag in self.required[parent]:
                self.containers[-1] = (parent, line, True)
        if tag in self.required:
            self.containers.append((tag, self.getpos()[0], False))

    def handle_endtag(self, tag):
        if tag == "a":
            self.in_anchor = False
        if self.containers and self.containers[-1][0] == tag:
            _, line, has_child = self.containers.pop()
            if not has_child:
                self.errors.append(f"line {line}: empty <{tag}>")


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

    courses = sorted((SITE / "courses").rglob("index.html"))
    if not courses:
        errors.append("No course pages found")
    for path in courses:
        course = CoursePage()
        course.feed(path.read_text(encoding="utf-8"))
        course.close()
        errors.extend(f"{path.relative_to(SITE)}: {error}" for error in course.errors)

    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(PAGES)} main pages for local links, assets and accessibility basics.")
    print(f"Checked {len(courses)} course pages for nested links, empty lists and empty table rows.")


if __name__ == "__main__":
    main()
