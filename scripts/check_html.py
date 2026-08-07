"""Quick structural sanity check for the SPA HTML (dev utility)."""
from html.parser import HTMLParser
from pathlib import Path


class Checker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("meta", "link", "input", "br", "hr", "img", "path", "circle", "rect", "text"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append((tag, self.getpos(), self.stack[-3:]))


html = Path("app/static/index.html").read_text(encoding="utf-8")
p = Checker()
p.feed(html)
print("Unclosed:", p.stack if p.stack else "NONE")
print("Mismatches:", p.errors if p.errors else "NONE")
