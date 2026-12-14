#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""gen_rss.py — 给「大肥狗的小破站」生成 RSS 2.0 订阅源。

只依赖 Python 标准库（pathlib / html.parser / datetime / email.utils / xml.dom.minidom / argparse / subprocess），
不装 feedgen、不跑构建、不改站点任何文件；默认把 feed.xml 写在脚本旁边，只有显式传 --out 才会写进仓库。

随笔约定（写在 notes/ 下，HTML 文件，可任意嵌套子目录）：
  notes/2026-12-06-rss.html         -> https://bigfatdog2026.github.io/notes/2026-12-06-rss.html
  notes/2026/12/review.html         -> https://bigfatdog2026.github.io/notes/2026/12/review.html
  notes/life/index.html             -> https://bigfatdog2026.github.io/notes/life/
  以下划线或点开头的文件/目录视为草稿，跳过：notes/_draft.html、notes/.wip/x.html
  迁移跳转页（含 data-no-feed 或 <meta http-equiv="refresh">）自动跳过，不进订阅源。

每篇文章的元数据按优先级从页面自身读取，不需要额外的清单文件：
  标题  <meta property="og:title"> / <meta name="title"> > 第一个 <h1> > <title>
  日期  <time datetime="..."> > <meta property="article:published_time"> / name="date" / name="pubdate"
        > git 里该文件首次被添加的时间 > 文件修改时间
  摘要  og:description / description > 正文第一个 <p>（压成一行，截断到 200 字）
  分类  <meta name="keywords" content="HTML, 踩坑">（逗号分隔）

用法：
  python gen_rss.py                          # 扫真实仓库，输出到脚本旁的 feed.xml
  python gen_rss.py --site D:\path\to\site --out D:\path\to\feed.xml
发布时（本次不做）：python gen_rss.py --out <仓库>\feed.xml，然后 git add feed.xml && git commit && git push。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from xml.dom import minidom
from xml.sax.saxutils import escape, quoteattr

# ---------------------------------------------------------------- 频道配置
SITE_URL = "https://bigfatdog2026.github.io/"
FEED_FILE = "feed.xml"
CHANNEL_TITLE = "大肥狗的小破站"
CHANNEL_LINK = SITE_URL
CHANNEL_DESC = "北邮沙河计院大一，白天上课晚上瞎折腾。这里放大肥狗的随笔、作品和踩坑记录。"
CHANNEL_LANG = "zh-CN"
EDITOR = "dafeigou@bupt.edu.cn (大肥狗)"
POSTS_DIR = "notes"
POST_SUFFIXES = (".html", ".htm")
DEFAULT_SITE = Path(r"C:\Users\Public\dafeigou\bigfatdog2026.github.io")
DEFAULT_TZ = timezone(timedelta(hours=8))  # 大肥狗在东八区；不带时区的日期按北京时间算
MAX_DESC = 200

TITLE_META = ("og:title", "twitter:title", "title")
DATE_META = ("article:published_time", "date", "pubdate", "dc.date", "dcterms.created")
DESC_META = ("og:description", "description", "twitter:description")
TAG_META = ("keywords", "article:tag")


# ---------------------------------------------------------------- 小工具
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def squash(text: str) -> str:
    """把任意空白（含换行、全角空格以外的 NBSP）压成单个空格。"""
    return re.sub(r"\s+", " ", text).strip()


def xml_text(text: str) -> str:
    """先剔掉 XML 1.0 不允许的控制字符，再做实体转义（& < >）。"""
    return escape(_BAD_XML.sub("", text), {"\"": "&quot;"})


def xml_attr(text: str) -> str:
    return quoteattr(_BAD_XML.sub("", text))


# ---------------------------------------------------------------- 读懂一篇随笔
class PageMeta(HTMLParser):
    """够用就好的 HTML 嗅探器：meta、title、第一个 h1、第一个 time、第一个 p。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title: str | None = None
        self.h1: str | None = None
        self.first_time: str | None = None
        self.first_p: str | None = None
        self._which: str | None = None
        self._buf: list[str] = []
        self._p_depth = 0
        self._p_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").strip().lower()
            content = a.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag == "time":
            if self.first_time is None and a.get("datetime", "").strip():
                self.first_time = a["datetime"].strip()
        elif tag in ("title", "h1"):
            if self._which is None and getattr(self, tag) is None:
                self._which, self._buf = tag, []
        elif tag == "p":
            if self._p_depth:
                self._p_depth += 1
            elif self.first_p is None:
                self._p_depth, self._p_buf = 1, []

    def handle_endtag(self, tag):
        if tag == self._which:
            value = squash("".join(self._buf))
            if value:
                setattr(self, tag, value)
            self._which, self._buf = None, []
        elif tag == "p" and self._p_depth:
            self._p_depth -= 1
            if self._p_depth == 0 and self.first_p is None:
                self.first_p = squash("".join(self._p_buf)) or None

    def handle_data(self, data):
        if self._which:
            self._buf.append(data)
        if self._p_depth:
            self._p_buf.append(data)


def parse_date(raw: str) -> datetime | None:
    s = raw.strip()
    if not s:
        return None
    for fmt in ("%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=DEFAULT_TZ)
        except ValueError:
            pass
    iso = s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=DEFAULT_TZ)


def git_added_date(site: Path, rel: str) -> str | None:
    """该文件第一次被 git 添加的时间；不在仓库里或没有 git 就返回 None。"""
    try:
        r = subprocess.run(
            ["git", "-C", str(site), "log", "--diff-filter=A", "--follow", "--format=%cI", "--", rel],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    return lines[-1] if r.returncode == 0 and lines else None


def http_date(dt: datetime) -> str:
    return format_datetime(dt.astimezone(DEFAULT_TZ))


def read_post(site: Path, path: Path) -> dict | None:
    rel = path.relative_to(site).as_posix()
    try:
        html = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        print(f"  [跳过] {rel}: 读不了 ({e})", file=sys.stderr)
        return None
    if "data-no-feed" in html or re.search(r"""<meta[^>]+http-equiv=["']?refresh""", html, re.I):
        print(f"  [跳过] {rel}: 迁移跳转页不进 feed")
        return None
    p = PageMeta()
    try:
        p.feed(html)
        p.close()
    except Exception as e:  # HTMLParser 极少抛错，兜底不让一篇坏稿拖垮整个 feed
        print(f"  [跳过] {rel}: HTML 解析失败 ({e})", file=sys.stderr)
        return None

    title = next((p.meta[k] for k in TITLE_META if p.meta.get(k)), None) or p.h1 or p.title or path.stem

    raw_date = p.first_time or next((p.meta[k] for k in DATE_META if p.meta.get(k)), None)
    dt = parse_date(raw_date) if raw_date else None
    if dt is None:
        dt = parse_date(git_added_date(site, rel) or "") or datetime.fromtimestamp(path.stat().st_mtime, DEFAULT_TZ)

    desc = next((p.meta[k] for k in DESC_META if p.meta.get(k)), None) or p.first_p or ""
    desc = squash(desc)
    if len(desc) > MAX_DESC:
        desc = desc[:MAX_DESC].rstrip() + "…"

    tags = [squash(t) for t in re.split(r"[,，;；]", p.meta.get("keywords", "")) if squash(t)]

    rel_url = rel
    if path.name == "index.html" and path.parent != site:
        rel_url = path.parent.relative_to(site).as_posix() + "/"
    url = SITE_URL + quote(rel_url, safe="/")

    return {"title": squash(title), "url": url, "dt": dt, "desc": desc, "tags": tags, "rel": rel}


def discover_posts(site: Path) -> list[dict]:
    notes = site / POSTS_DIR
    if not notes.is_dir():
        return []
    posts = []
    for path in sorted(notes.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in POST_SUFFIXES:
            continue
        parts = path.relative_to(notes).parts
        if any(part.startswith(("_", ".")) for part in parts):
            continue  # 草稿 / 隐藏目录不进 feed
        if path.name in ("index.html", "index.htm"):
            continue  # notes/index.html 是目录页，不是一篇随笔，不进订阅源
        post = read_post(site, path)
        if post:
            posts.append(post)
    seen, uniq = set(), []
    for post in posts:  # 同一篇随笔的短链副本（标题+时间都一样）只保留先扫到的那份
        key = (post["title"], post["dt"])
        if key not in seen:
            seen.add(key)
            uniq.append(post)
    posts = uniq
    posts.sort(key=lambda x: (x["dt"], x["title"]), reverse=True)
    return posts


# ---------------------------------------------------------------- 拼 XML
def build_rss(posts: list[dict], feed_url: str) -> str:
    built = posts[0]["dt"] if posts else datetime.now(timezone.utc)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{xml_text(CHANNEL_TITLE)}</title>",
        f"    <link>{xml_text(CHANNEL_LINK)}</link>",
        f"    <description>{xml_text(CHANNEL_DESC)}</description>",
        f"    <language>{CHANNEL_LANG}</language>",
        f"    <managingEditor>{xml_text(EDITOR)}</managingEditor>",
        f"    <lastBuildDate>{http_date(built)}</lastBuildDate>",
        "    <generator>gen_rss.py (Python stdlib)</generator>",
        f'    <atom:link href={xml_attr(feed_url)} rel="self" type="application/rss+xml"/>',
    ]
    for post in posts:
        out += [
            "    <item>",
            f"      <title>{xml_text(post['title'])}</title>",
            f"      <link>{xml_text(post['url'])}</link>",
            f'      <guid isPermaLink="true">{xml_text(post["url"])}</guid>',
            f"      <pubDate>{http_date(post['dt'])}</pubDate>",
            f"      <description>{xml_text(post['desc'])}</description>",
        ]
        out += [f"      <category>{xml_text(tag)}</category>" for tag in post["tags"]]
        out.append("    </item>")
    out += ["  </channel>", "</rss>", ""]
    return "\n".join(out)


def verify(xml_file: Path) -> bool:
    """用 xml.dom.minidom 重新解析磁盘上的文件，核对频道必填项与条目。"""
    try:
        doc = minidom.parse(str(xml_file))
    except Exception as e:
        print(f"XML 解析失败: {e}")
        return False
    root = doc.documentElement
    channel = root.getElementsByTagName("channel")[0]
    print(f"XML 合法: <{root.tagName} version={root.getAttribute('version')}> <{channel.tagName}>")
    for field in ("title", "link", "description"):
        node = channel.getElementsByTagName(field)[0]
        print(f"  channel/{field}: {node.firstChild.data if node.firstChild else ''}")
    items = channel.getElementsByTagName("item")
    print(f"  条目数: {len(items)}")
    for i, it in enumerate(items, 1):
        get = lambda tag: (it.getElementsByTagName(tag)[0].firstChild or type("x", (), {"data": ""})).data
        print(f"  {i}. {get('title')}  |  {get('pubDate')}  |  {get('link')}")
    return True


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="给「大肥狗的小破站」的 notes/ 随笔生成 RSS 2.0 feed")
    ap.add_argument("--site", type=Path, default=DEFAULT_SITE, help=f"站点仓库根目录（默认 {DEFAULT_SITE}）")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().with_name(FEED_FILE), help="输出的 XML 文件（默认脚本旁的 feed.xml）")
    ap.add_argument("--base-url", default=SITE_URL, help="频道与 atom:self 链接用的站点地址")
    ap.add_argument("--feed-url", default=None, help="atom:self 的完整地址（默认 <base-url>/feed.xml）")
    args = ap.parse_args(argv)

    site: Path = args.site.resolve()
    if not (site / "index.html").is_file():
        print(f"找不到站点：{site} 下没有 index.html", file=sys.stderr)
        return 2
    posts = discover_posts(site)
    notes = site / POSTS_DIR
    print(f"站点: {site}")
    print(f"扫描: {notes}" + ("" if notes.is_dir() else "  （目录不存在）"))
    print(f"找到随笔: {len(posts)} 篇" + ("" if posts else "  → 生成的 feed 是合法的空频道，等 notes/ 里有了文章再重跑"))
    xml = build_rss(posts, args.feed_url or args.base_url.rstrip("/") + "/" + FEED_FILE)
    out: Path = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(xml, encoding="utf-8", newline="\n")
    print(f"已写入: {out}  ({out.stat().st_size} 字节)")
    return 0 if verify(out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
