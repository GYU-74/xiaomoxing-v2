# -*- coding: utf-8 -*-
"""把 HTML 教材转成分子链可索引的逐行 Markdown 正文（只用标准库）。

原件不改；投喂流程生成同名 `.检索.md`。跳过 script/style/svg/template，
保留标题、段落、列表、表格、代码、引用和 SVG 的 figcaption。
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser
from pathlib import Path

SKIP = {"script", "style", "noscript", "template", "svg", "head"}
BLOCK = {
    "p", "div", "section", "article", "header", "footer", "main", "aside",
    "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "blockquote", "pre",
    "figcaption", "dt", "dd", "details", "summary", "br", "hr",
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []
        self.buf = []
        self.skip_depth = 0
        self.pre_depth = 0
        self.heading = []
        self.cell = False

    def _flush(self):
        text = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.buf)).strip()
        text = text.replace("\u00a0", " ")
        if text:
            self.lines.append(text)
        self.buf = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._flush()
            self.heading.append(tag)
        if tag == "pre":
            self._flush()
            self.pre_depth += 1
        if tag == "td" or tag == "th":
            if self.buf and "".join(self.buf).strip():
                self.buf.append("｜")
            self.cell = True
        elif tag == "li":
            self._flush()
            self.buf.append("• ")
        elif tag == "br":
            self._flush()
        elif tag in BLOCK:
            self._flush()

    def handle_startendtag(self, tag, attrs):
        if tag.lower() == "br" and not self.skip_depth:
            self._flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag == "pre":
            self._flush()
            self.pre_depth = max(0, self.pre_depth - 1)
        if tag in ("td", "th"):
            self.cell = False
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._flush()
            if self.heading:
                self.heading.pop()
        elif tag in BLOCK:
            self._flush()

    def handle_data(self, data):
        if self.skip_depth or not data:
            return
        if self.pre_depth:
            # pre 内保留换行；统一在最终逐行清洗。
            self.buf.append(data)
        else:
            self.buf.append(data)

    def close(self):
        super().close()
        self._flush()


def html_to_markdown(source) -> str:
    raw = Path(source).read_bytes()
    encoding = "utf-8"
    match = re.search(br'<meta[^>]+charset=["\']?([A-Za-z0-9_-]+)', raw[:8192], re.I)
    if match:
        encoding = match.group(1).decode("ascii", "replace")
    try:
        text = raw.decode(encoding)
    except (LookupError, UnicodeDecodeError):
        text = raw.decode("utf-8", "replace")
    parser = _TextExtractor()
    parser.feed(text)
    parser.close()

    output = []
    seen_recent = set()
    for raw_line in parser.lines:
        for piece in raw_line.splitlines():
            line = re.sub(r"\s+", " ", piece).strip()
            if len(line) < 4:
                continue
            # 导航按钮、重复表头及相邻重复段不反复入索引；同一句在不同章节
            # 的有意重复仍保留（只去连续重复）。
            if line in seen_recent:
                continue
            seen_recent = {line}
            output.append(line)
    return "\n".join(output) + "\n"


def sidecar_path(html_path) -> str:
    path = Path(html_path)
    return str(path.with_name(path.stem + ".检索.md"))


def ensure_sidecar(html_path) -> str | None:
    """HTML 有正文变化时更新旁置 Markdown；返回生成路径，失败返回 None。"""
    target = sidecar_path(html_path)
    text = html_to_markdown(html_path)
    if len(text.strip()) < 40:
        raise ValueError("HTML 未提取到足够正文")
    old = None
    if os.path.isfile(target):
        old = Path(target).read_text(encoding="utf-8", errors="replace")
    header = "<!-- 由教材提取.py 从同名 HTML 自动生成；请勿单独改写，重建会覆盖。 -->\n"
    content = header + text
    if old != content:
        tmp = target + ".tmp"
        Path(tmp).write_text(content, encoding="utf-8")
        os.replace(tmp, target)
    return target
