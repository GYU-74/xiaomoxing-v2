# -*- coding: utf-8 -*-
"""公开百科与音乐素材 I/O 适配器；不赋权、不直接写记忆账。

返回的培养材料仍须由可支配词条.词条支配器登记。真实事件发生时，才由家语律
选择培养引用并构建当次场域集合。网络失败原样报错，不用夹具冒充公开入口。
"""
from __future__ import annotations

import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request

UA = "EVA-OpenMemory-EntryCulture/1.0 (public source research; no credential)"
MAX_DOWNLOAD = 24 * 1024 * 1024


def _请求(url, *, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), dict(r.headers)


def _JSON(url):
    raw, _ = _请求(url)
    return json.loads(raw.decode("utf-8"))


def _净(x):
    return html.unescape(re.sub(r"<[^>]+>", "", str(x or ""))).strip()


def 维基百科(词条, 语言="zh"):
    q = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "prop": "extracts|info", "exintro": "1", "explaintext": "1",
        "inprop": "url", "titles": str(词条), "redirects": "1"})
    url = "https://%s.wikipedia.org/w/api.php?%s" % (语言, q)
    d = _JSON(url)
    pages = (d.get("query") or {}).get("pages") or []
    if not pages or pages[0].get("missing") is not None or not pages[0].get("extract"):
        raise ValueError("维基百科没有返回可用正文：" + str(词条))
    p = pages[0]
    return {"词条": str(p.get("title") or 词条), "正文": str(p["extract"]).strip(),
            "来源": "维基百科", "来源URL": str(p.get("fullurl") or url),
            "权利": "CC-BY-SA-4.0", "作者": "Wikipedia contributors",
            "类型": "百科", "标签": ["维基百科", "公开百科"]}


def 百度百科(词条):
    url = "https://baike.baidu.com/item/" + urllib.parse.quote(str(词条))
    raw, _ = _请求(url)
    text = raw.decode("utf-8", errors="replace")
    desc = ""
    for tag in re.findall(r"<meta\b[^>]*>", text, flags=re.I):
        if re.search(r"(?:name|property)=[\"'](?:description|og:description)[\"']", tag, re.I):
            m = re.search(r"content=[\"'](.*?)[\"']", tag, re.I | re.S)
            if m:
                desc = _净(m.group(1))
                break
    if not desc:
        m = re.search(r"<title>(.*?)</title>", text, re.I | re.S)
        desc = _净(m.group(1)) if m else ""
    if not desc or "验证" in desc[:30]:
        raise ValueError("百度百科未返回可用公开摘要，不绕过反爬")
    return {"词条": str(词条), "正文": desc, "来源": "百度百科", "来源URL": url,
            "权利": "UNKNOWN", "作者": "百度百科页面署名作者", "类型": "百科",
            "标签": ["百度百科", "公开百科"]}


def _音频文件特征(path):
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    特征 = {"状态": "UNKNOWN", "原因": "未运行ffprobe"}
    try:
        cp = subprocess.run([
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_name,sample_rate,channels",
            "-of", "json", str(p)], capture_output=True, text=True, timeout=30)
        if cp.returncode == 0:
            d = json.loads(cp.stdout or "{}")
            streams = d.get("streams") or []
            特征 = {"状态": "READY", "时长秒": float((d.get("format") or {}).get("duration") or 0.0),
                    "编码": streams[0].get("codec_name") if streams else "UNKNOWN",
                    "采样率": int(streams[0].get("sample_rate") or 0) if streams else 0,
                    "声道": int(streams[0].get("channels") or 0) if streams else 0}
    except Exception as e:
        特征 = {"状态": "UNKNOWN", "原因": type(e).__name__}
    return {"SHA256": h.hexdigest(), "字节": p.stat().st_size, "音频特征": 特征}


def 本地音乐(path, *, 词条="", 作者="", 权利="USER_OWNED", 来源URL=""):
    p = Path(path).resolve()
    if not p.is_file():
        raise ValueError("音乐文件不存在：" + str(p))
    if p.stat().st_size > MAX_DOWNLOAD:
        raise ValueError("单个音乐素材超过24MiB上限")
    元 = _音频文件特征(p)
    元.update({"文件": str(p), "远程URL": ""})
    return {"词条": str(词条 or p.stem), "正文": "音乐素材培养皿：" + str(词条 or p.stem),
            "来源": "本地音乐素材", "来源URL": str(来源URL or p.as_uri()),
            "权利": str(权利 or "USER_OWNED"), "作者": str(作者 or ""),
            "类型": "音乐素材", "标签": ["音乐", "音频素材"], "素材": 元}


def 维基共享音乐(搜索, *, 下载目录=None):
    q = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "generator": "search", "gsrnamespace": "6", "gsrlimit": "10",
        "gsrsearch": str(搜索) + " filetype:audio", "prop": "imageinfo",
        "iiprop": "url|extmetadata|size"})
    api = "https://commons.wikimedia.org/w/api.php?" + q
    d = _JSON(api)
    pages = (d.get("query") or {}).get("pages") or []
    if not pages:
        raise ValueError("维基共享资源没有检索到音频：" + str(搜索))
    候选 = None
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        em = info.get("extmetadata") or {}
        lic = _净((em.get("LicenseShortName") or {}).get("value"))
        if info.get("url") and lic:
            候选 = (p, info, em, lic)
            break
    if not 候选:
        raise ValueError("检索结果缺少可核对的音频URL或许可")
    p, info, em, lic = 候选
    if int(info.get("size") or 0) > MAX_DOWNLOAD:
        raise ValueError("远程音乐素材超过24MiB上限")
    权利 = "PUBLIC_DOMAIN" if "public domain" in lic.lower() else (
        "CC0" if "cc0" in lic.lower() else (
        "CC-BY-4.0" if "4.0" in lic and "by-sa" not in lic.lower() else (
        "CC-BY-SA-4.0" if "by-sa" in lic.lower() and "4.0" in lic else lic)))
    作者 = _净((em.get("Artist") or {}).get("value"))
    元 = {"文件名": str(p.get("title") or ""), "远程URL": str(info["url"]),
          "页面": str(info.get("descriptionurl") or ""), "许可原文": lic,
          "作者": 作者, "文件": "", "音频特征": {"状态": "UNKNOWN", "原因": "尚未下载"}}
    出 = {"词条": str(p.get("title") or 搜索).removeprefix("File:"),
          "正文": "音乐素材培养皿：" + str(p.get("title") or 搜索),
          "来源": "维基共享资源", "来源URL": str(info.get("descriptionurl") or api),
          "权利": 权利, "作者": 作者, "类型": "音乐素材",
          "标签": ["音乐", "音频素材", "维基共享资源"], "素材": 元}
    if 下载目录 is not None:
        root = Path(下载目录)
        root.mkdir(parents=True, exist_ok=True)
        name = Path(urllib.parse.urlparse(info["url"]).path).name or "commons-audio.bin"
        path = root / name
        req = urllib.request.Request(info["url"], headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        h = hashlib.sha256()
        total = 0
        with urllib.request.urlopen(req, timeout=60) as r, path.open("wb") as f:
            while True:
                b = r.read(1024 * 1024)
                if not b:
                    break
                total += len(b)
                if total > MAX_DOWNLOAD:
                    raise ValueError("下载超过24MiB上限")
                h.update(b)
                f.write(b)
        测 = _音频文件特征(path)
        if 测["SHA256"] != h.hexdigest():
            raise ValueError("音乐素材哈希复核不一致")
        元.update(测)
        元["文件"] = str(path)
    return 出


def 登记(器, 材料, *, 范围=(), 别名=()):
    """把适配器材料登记为无权培养皿；此动作本身不进入记忆账。"""
    return 器.登记(材料["词条"], 材料["正文"], 来源=材料["来源"],
                   来源URL=材料["来源URL"], 权利=材料.get("权利", "UNKNOWN"),
                   作者=材料.get("作者", ""), 标签=材料.get("标签", []),
                   别名=别名, 范围=范围, 类型=材料.get("类型", "百科"),
                   素材=材料.get("素材"))
