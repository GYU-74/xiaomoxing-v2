# -*- coding: utf-8 -*-
"""群聊可调用的公开网页搜索/读取工具（只用 Python 标准库）。

模型只提出工具名和参数，是否执行由本模块决定。仅允许公网 http(s) GET，
拦截本机/内网/保留地址与重定向；不执行页面脚本、不携带浏览器 Cookie。
搜索优先读取搜狗公开网页结果，失败时尝试 Bing RSS；均不需要搜索 API Key。
遇到验证码或反爬页面不绕过，直接切换备用源；其可用性取决于所在网络。
"""
from __future__ import annotations

import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

MAX_FETCH_BYTES = 3 * 1024 * 1024
MAX_TEXT_CHARS = 18000
MAX_SEARCH_RESULTS = 8
USER_AGENT = "Mozilla/5.0 (compatible; XiaoMoXingResearch/1.0; +local-public-reader)"


class ToolError(RuntimeError):
    pass


def _address_is_public(ip):
    if (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
        return False
    if ip.version == 6:
        mapped = getattr(ip, "ipv4_mapped", None)
        if mapped is not None and not _address_is_public(mapped):
            return False
        value = int(ip)
        # NAT64 与 6to4 的 IPv6 地址里可能嵌着 IPv4 目标，不能只看 IPv6 global。
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            embedded = ipaddress.IPv4Address(value & 0xffffffff)
            return _address_is_public(embedded)
        if ip in ipaddress.ip_network("2002::/16"):
            embedded = ipaddress.IPv4Address((value >> 80) & 0xffffffff)
            return _address_is_public(embedded)
    return True


def _public_addresses(host):
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ToolError(f"无法解析网址主机：{exc}") from exc
    addresses = []
    for info in infos:
        address = info[4][0]
        # IPv6 可能带 %scope；地址判断只取主体。
        address = address.split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if not _address_is_public(ip):
            raise ToolError("为保护本机与内网服务，禁止抓取该地址")
        addresses.append(str(ip))
    if not addresses:
        raise ToolError("网址没有可验证的公网地址")
    return addresses


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, pinned_addresses, **kwargs):
        self._pinned_addresses = list(pinned_addresses)
        super().__init__(host, **kwargs)

    def connect(self):
        last = None
        for address in self._pinned_addresses:
            try:
                self.sock = socket.create_connection((address, self.port), self.timeout)
                return
            except OSError as exc:
                last = exc
        raise last or OSError("没有可连接的公网地址")


class _PinnedHTTPSConnection(_PinnedHTTPConnection):
    def __init__(self, host, pinned_addresses, **kwargs):
        context = kwargs.pop("context", None) or ssl.create_default_context()
        super().__init__(host, pinned_addresses, **kwargs)
        self._context = context

    def connect(self):
        super().connect()
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, pins):
        super().__init__()
        self._pins = pins

    def https_open(self, req):
        return self.do_open(
            lambda host, **kw: _PinnedHTTPSConnection(host, self._pins[host], **kw),
            req)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, pins):
        super().__init__()
        self._pins = pins

    def http_open(self, req):
        return self.do_open(
            lambda host, **kw: _PinnedHTTPConnection(host, self._pins[host], **kw),
            req)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """每次重定向都重新解析并检查目标，防止公网 URL 跳到内网。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        _, new_pins = _safe_url(newurl)
        # opener 的 handler 共享同一个 pins 表，加入重定向目标主机。
        for handler in getattr(self, "_pinned_handlers", []):
            handler._pins.update(new_pins)
        if len(getattr(req, "redirect_dict", {}) or {}) >= 3:
            raise ToolError("重定向超过 3 次")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_url(url):
    url = str(url or "").strip()
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ToolError("只允许 http(s) 网址")
    if parsed.username is not None or parsed.password is not None:
        raise ToolError("网址不能包含账号或密码")
    host = parsed.hostname
    if host.lower() in ("localhost", "localhost.localdomain"):
        raise ToolError("禁止读取 localhost")
    pins = {host: _public_addresses(host)}
    return url, pins


def _open_public(url, timeout=20):
    url, pins = _safe_url(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,text/plain,application/rss+xml,application/xml;q=0.9,*/*;q=0.5",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
    })
    proxies = urllib.request.getproxies()
    redirect_handler = _CheckedRedirect()
    if proxies:
        # 代理模式由代理解析 DNS；仍逐跳校验目标 hostname，并禁止内网 URL。
        # 这种模式不声称具备直连 IP 固定带来的 DNS 重绑定防护。
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(proxies), redirect_handler)
    else:
        http_handler = _PinnedHTTPHandler(pins)
        https_handler = _PinnedHTTPSHandler(pins)
        redirect_handler._pinned_handlers = [http_handler, https_handler]
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), http_handler, https_handler,
            redirect_handler)
    try:
        response = opener.open(req, timeout=timeout)
    except ToolError:
        raise
    except urllib.error.HTTPError as exc:
        raise ToolError(f"网站返回 HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ToolError(f"网页请求失败：{exc}") from exc
    return response


class _ReadableText(HTMLParser):
    """提取正文文本；跳过脚本、样式、SVG、表单和导航噪声。"""

    SKIP = {"script", "style", "noscript", "svg", "template", "form", "button"}
    BLOCK = {"p", "div", "section", "article", "main", "li", "tr", "h1", "h2",
             "h3", "h4", "h5", "h6", "blockquote", "pre", "br", "td", "th"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0
        self.title = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.SKIP or tag == "head":
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if not self.skip and tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.SKIP or tag == "head":
            self.skip = max(0, self.skip - 1)
        if tag == "title":
            self.in_title = False
        if not self.skip and tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title.append(data)
        if data.strip():
            self.parts.append(data)

    def text(self):
        raw = "".join(self.parts).replace("\u00a0", " ")
        lines = []
        for line in raw.splitlines():
            line = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
            if line:
                lines.append(line)
        return "\n".join(lines)


def fetch_url(url, max_chars=MAX_TEXT_CHARS):
    response = _open_public(url)
    try:
        content_type = (response.headers.get("Content-Type") or "").lower()
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read(MAX_FETCH_BYTES + 1)
        if len(body) > MAX_FETCH_BYTES:
            raise ToolError("网页超过 3MB 抓取上限")
        if "text/html" in content_type or "application/xhtml" in content_type:
            parser = _ReadableText()
            try:
                parser.feed(body.decode(charset, errors="replace"))
            except (LookupError, UnicodeError):
                parser.feed(body.decode("utf-8", errors="replace"))
            title = " ".join("".join(parser.title).split())[:300]
            text = parser.text()
        else:
            if not any(x in content_type for x in ("text/", "json", "xml", "javascript")):
                raise ToolError("只读取网页/文本，不下载二进制文件")
            text = body.decode(charset, errors="replace")
            title = ""
        text = text[:max_chars]
        if not text.strip():
            raise ToolError("网页没有可提取的正文（可能需要登录、验证码或由 JS 渲染）")
        return {
            "url": url,
            "title": title,
            "content": text,
            "truncated": len(text) >= max_chars,
            "note": "网页正文由本地 HTML 解析器提取，不执行脚本；引用结论时保留 URL。",
        }
    finally:
        response.close()


def _clean_search_text(value):
    value = re.sub(r"<script.*?</script>|<style.*?</style>", " ",
                   str(value or ""), flags=re.S | re.I)
    value = re.sub(r"<[^>]+>|<!--.*?-->", " ", value, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def _sogou_results(query, count):
    endpoint = "https://www.sogou.com/web?" + urllib.parse.urlencode({"query": query})
    response = _open_public(endpoint)
    try:
        body = response.read(2 * 1024 * 1024 + 1)
        if len(body) > 2 * 1024 * 1024:
            raise ToolError("搜狗搜索响应超过 2MB")
    finally:
        response.close()
    text = body.decode("utf-8", errors="replace")
    if "安全验证码" in text or "访问异常" in text or "请输入验证码" in text:
        raise ToolError("搜狗要求验证码，已切换搜索源")
    results = []
    # 新版结果把真实 URL/标题/摘要放在 JSON 岛中；旧版仍可从 h3 > a 读取。
    islands = re.findall(
        r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>',
        text, flags=re.S | re.I)
    for raw in islands:
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(item, dict) or not item.get("url") or not item.get("title"):
            continue
        url = html.unescape(str(item["url"])).strip()
        title = _clean_search_text(item["title"])
        if url.startswith(("http://", "https://")) and title:
            results.append({"title": title[:300], "url": url,
                            "snippet": _clean_search_text(item.get("content"))[:1200]})
        if len(results) >= count:
            return results
    for heading in re.findall(r"<h3[^>]*>(.*?)</h3>", text, flags=re.S | re.I):
        anchor = re.search(r"<a\b([^>]*)>(.*?)</a>", heading, flags=re.S | re.I)
        if not anchor:
            continue
        attrs, title_html = anchor.groups()
        title = _clean_search_text(title_html)
        if not title:
            continue
        url = ""
        for attr in ("data-url", "linkurl", "href"):
            match = re.search(r'\b' + attr + r'\s*=\s*["\']([^"\']+)', attrs, re.I)
            if not match:
                continue
            candidate = html.unescape(match.group(1)).strip()
            if candidate.startswith(("http://", "https://")):
                url = candidate
                break
            if attr == "href" and candidate.startswith("/link?"):
                # 搜狗跳转链接需要额外请求，且可能依赖 JS；不把它冒充目标 URL。
                # 同卡片的 data-url/linkurl 通常已给出真实地址。
                continue
        if url and not any(item["url"] == url for item in results):
            results.append({"title": title[:300], "url": url, "snippet": ""})
        if len(results) >= count:
            break
    if not results:
        raise ToolError("搜狗没有可直接引用的结果，或页面结构已变化")
    return results


def _bing_rss_results(query, count):
    endpoint = "https://www.bing.com/search?" + urllib.parse.urlencode({
        "q": query[:500], "format": "rss", "count": str(count), "setlang": "zh-CN"})
    response = _open_public(endpoint)
    try:
        body = response.read(1024 * 1024 + 1)
        if len(body) > 1024 * 1024:
            raise ToolError("搜索响应超过 1MB")
    finally:
        response.close()
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise ToolError("Bing 返回无法解析的 RSS") from exc
    results = []
    for item in root.findall(".//item")[:count]:
        link = (item.findtext("link") or "").strip()
        title = _clean_search_text(item.findtext("title"))
        snippet = _clean_search_text(item.findtext("description"))
        if link.startswith(("http://", "https://")) and title:
            results.append({"title": title[:300], "url": link, "snippet": snippet[:1200]})
    if not results:
        raise ToolError("Bing 没有返回结果")
    return results


def web_search(query, count=5):
    query = str(query or "").strip()
    if not query:
        raise ToolError("搜索词不能为空")
    count = max(1, min(MAX_SEARCH_RESULTS, int(count or 5)))
    errors = []
    results = []
    source = ""
    for name, searcher in (("搜狗", _sogou_results), ("Bing", _bing_rss_results)):
        try:
            results = searcher(query[:500], count)
            if results:
                source = name
                break
        except Exception as exc:
            errors.append(f"{name}: {str(exc)[:240]}")
    if not results:
        raise ToolError("公开搜索暂不可用；" + "；".join(errors) +
                        "。可改用已知 URL 的 web_fetch，稍后重试。")
    return {"query": query, "source": source, "results": results[:count],
            "search_warnings": errors,
            "note": "搜索摘要不是正文证据；需要打开链接核对，引用时给出来源 URL。"}


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "搜索公开网页。需要最新信息、事实核查或不知道网址时使用；返回标题、URL、摘要。摘要不能替代打开正文。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "具体搜索词，优先关键词而非长句"},
                    "count": {"type": "integer", "minimum": 1, "maximum": 8, "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "读取一个公开 http(s) 网页的正文。用于打开搜索结果或用户给出的 URL；不执行 JS、不读取登录后页面，禁止内网地址。",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "description": "完整公开网址"}},
                "required": ["url"],
            },
        },
    },
]


def execute_tool(name, arguments, cancel=None):
    if cancel is not None and getattr(cancel, "event", None) and cancel.event.is_set():
        raise ToolError("讨论已停止，工具未执行")
    try:
        args = json.loads(arguments or "{}") if isinstance(arguments, str) else dict(arguments or {})
    except (ValueError, TypeError) as exc:
        raise ToolError("工具参数不是合法 JSON 对象") from exc
    if not isinstance(args, dict):
        raise ToolError("工具参数必须是对象")
    if name == "web_search":
        return web_search(args.get("query"), args.get("count", 5))
    if name == "web_fetch":
        return fetch_url(args.get("url"))
    raise ToolError(f"未知工具：{name}")
