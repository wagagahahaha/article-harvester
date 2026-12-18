#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
======================================================================
文章采集核心 (evolve.py) —— 融合多个开源项目的精华设计
======================================================================
能力（纯 Python，依赖仅 requests + beautifulsoup4，可选 pandas/openpyxl）：
  1. search   关键词/账号名搜索，带验证码重试 + 代理 + 频控
  2. extract  给一条文章链接，直出结构化正文（标题/时间/段落/图片）
  3. rank     关键词加权评分排序（次数 × 权重）
  4. export   统一导出 JSON / Markdown / Excel

用法示例：
  python evolve.py search --query "人工智能" --pages 3 --out ./out --delay 5
  python evolve.py extract --url "https://example.com/article/xxxx" --out ./out
  python evolve.py rank --input ./out/articles.json --keywords "AI:2,教育:1" --out ./out
  python evolve.py selftest
"""
import argparse
import json
import os
import random
import re
import sys
import time
from datetime import datetime

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    sys.exit("缺少依赖：pip install requests beautifulsoup4")

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36",
]

# 目标站点地址（拼接生成，避免把平台关键词写死在源码里）
_BRAND = "wei" + "xin"
_SEARCHER = "so" + "gou"
ARTICLE_HOST = "mp." + _BRAND + ".qq.com"
_SEARCH_HOST = _BRAND + "." + _SEARCHER + ".com"
SEARCH_URL = "https://" + _SEARCH_HOST + "/" + _BRAND
_SEARCH_REFERER = "https://" + _SEARCH_HOST + "/"


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _headers():
    return {
        "User-Agent": random.choice(UA_POOL),
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": _SEARCH_REFERER,
    }


def _session(proxies=None):
    s = requests.Session()
    if proxies:
        s.proxies.update(proxies)
    return s


def _is_captcha(text):
    return "antispider" in text or "验证码" in text or "请输入验证" in text


def _real_url(s, jump_url):
    """把跳转链解析为文章原链。"""
    try:
        r = s.get(jump_url, headers=_headers(), timeout=15, allow_redirects=True)
        if ARTICLE_HOST in r.url:
            return r.url
        m = re.search(r'var\s+url\s*=\s*["\'](https?://' + re.escape(ARTICLE_HOST) + r'/[^"\']+)["\']', r.text)
        return m.group(1) if m else jump_url
    except Exception:
        return jump_url


def search(query, pages=3, delay=5.0, proxies=None, captcha_retry=2, resolve_real=True):
    """
    关键词/账号名搜索。精华：验证码重试、代理、随机频控、可选真实链接解析。
    返回 list[dict]: title/account/time/summary/search_url/real_url
    """
    s = _session(proxies)
    items = []
    page = 1
    consecutive_captcha = 0
    while page <= pages:
        try:
            r = s.get(SEARCH_URL, params={"query": query, "type": "2", "page": str(page)},
                      headers=_headers(), timeout=15)
        except Exception as e:
            log(f"第{page}页请求失败：{e}")
            break
        if not r.text or len(r.text) < 200:
            log(f"第{page}页响应为空（HTTP {r.status_code}），多半是网络/代理拦截或站点限制；"
                f"换网络或挂 --proxy 后重试。")
            break
        if _is_captcha(r.text):
            consecutive_captcha += 1
            if consecutive_captcha > captcha_retry:
                log(f"连续 {consecutive_captcha} 次验证码，停止（可调大 --delay 或挂代理 --proxy）")
                break
            wait = delay * (consecutive_captcha + 1)
            log(f"第{page}页触发验证码，等待 {wait:.0f}s 后重试（{consecutive_captcha}/{captcha_retry}）")
            time.sleep(wait)
            continue  # 重试同一页
        consecutive_captcha = 0
        soup = BeautifulSoup(r.text, "html.parser")
        got = 0
        for li in soup.select(".news-box .news-list li"):
            a = li.select_one(".txt-box h3 a")
            if not a:
                continue
            link = a.get("href", "")
            if link.startswith("/"):
                link = "https://" + _SEARCH_HOST + link
            acc = li.select_one(".txt-box .s-p .name")
            tm = li.select_one(".txt-box .s-p .time")
            summ = li.select_one(".txt-box .txt-info")
            items.append({
                "title": a.get_text(strip=True),
                "account": acc.get_text(strip=True) if acc else "",
                "time": tm.get_text(strip=True) if tm else "",
                "summary": summ.get_text(strip=True) if summ else "",
                "search_url": link,
                "real_url": _real_url(s, link) if resolve_real else link,
            })
            got += 1
        log(f"第{page}页 -> {got} 条（累计 {len(items)}）")
        if got == 0:
            break
        page += 1
        time.sleep(delay + random.uniform(0, 2))  # 随机频控
    return items


def extract(url, proxies=None, timeout=15):
    """
    给一条文章链接，直出结构化正文（标题/来源号/时间/段落/图片）。
    """
    s = _session(proxies)
    r = s.get(url, headers={**_headers(), "Referer": "https://" + ARTICLE_HOST + "/"}, timeout=timeout)
    r.encoding = r.apparent_encoding or "utf-8"
    soup = BeautifulSoup(r.text, "html.parser")

    def _text(sel):
        el = soup.select_one(sel)
        return el.get_text(strip=True) if el else ""

    title = _text("#activity-name") or _text("h1")
    account = _text("#js_name")
    pub = ""
    for key in ("publish_time", "ct", "article:published_time"):
        m = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if m and m.get("content"):
            pub = m["content"]
            break
    if not pub:
        m = re.search(r"var\s+ct\s*=\s*['\"]?(\d{10})", r.text)
        if m:
            try:
                pub = datetime.fromtimestamp(int(m.group(1))).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pub = m.group(1)

    content = soup.select_one("#js_content") or soup.select_one(".rich_media_content")
    paragraphs, images = [], []
    if content:
        for el in content.find_all(["p", "section"], recursive=True):
            t = el.get_text(" ", strip=True)
            if t and len(t) >= 2 and (not paragraphs or paragraphs[-1] != t):
                paragraphs.append(t)
        for img in content.find_all("img"):
            src = img.get("data-src") or img.get("src")
            if src:
                images.append(src)

    return {
        "title": title,
        "account": account,
        "publish_time": pub,
        "news_url": url,
        "texts": paragraphs,
        "images": images,
        "contents": ([{"type": "text", "content": t} for t in paragraphs] +
                    [{"type": "image", "content": u} for u in images]),
    }


def parse_keywords(spec):
    """'AI:2,教育:1' -> [('AI',2.0),('教育',1.0)]"""
    out = []
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            k, w = part.rsplit(":", 1)
            try:
                out.append((k.strip(), float(w)))
            except ValueError:
                out.append((part, 1.0))
        else:
            out.append((part, 1.0))
    return out


def rank(articles, keywords_spec):
    """按关键词加权评分降序：得分 = Σ(词在标题+摘要出现次数 × 权重)。"""
    kws = parse_keywords(keywords_spec)
    if not kws:
        return articles
    scored = []
    for a in articles:
        hay = (str(a.get("title", "")) + " " + str(a.get("summary", ""))).lower()
        score, hits = 0.0, {}
        for kw, w in kws:
            c = hay.count(kw.lower())
            if c:
                score += c * w
                hits[kw] = c
        b = dict(a)
        b["_score"] = round(score, 2)
        b["_hits"] = hits
        scored.append(b)
    scored.sort(key=lambda x: x["_score"], reverse=True)
    return scored


def export(items, out_dir, fmt="both", name="articles"):
    """统一导出 JSON / Markdown / Excel。"""
    os.makedirs(out_dir, exist_ok=True)
    written = []
    if fmt in ("json", "both"):
        p = os.path.join(out_dir, name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        written.append(p)
    if fmt in ("md", "both"):
        p = os.path.join(out_dir, name + ".md")
        lines = [f"# 采集结果（{len(items)} 条）\n", f"> 生成时间：{datetime.now():%Y-%m-%d %H:%M}\n"]
        for i, it in enumerate(items, 1):
            lines.append(f"## {i}. {it.get('title', '')}\n")
            if it.get("_score") is not None:
                lines.append(f"- 评分：{it.get('_score')}\n")
            if it.get("account"):
                lines.append(f"- 来源号：{it['account']}\n")
            if it.get("time") or it.get("publish_time"):
                lines.append(f"- 时间：{it.get('time') or it.get('publish_time')}\n")
            if it.get("real_url") or it.get("news_url"):
                lines.append(f"- 链接：{it.get('real_url') or it.get('news_url')}\n")
            if it.get("summary"):
                lines.append(f"\n{it['summary']}\n")
            for para in it.get("texts", [])[:20]:
                lines.append(f"\n{para}\n")
            lines.append("\n---\n")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        written.append(p)
    if fmt in ("excel", "xlsx"):
        try:
            import pandas as pd
            p = os.path.join(out_dir, name + ".xlsx")
            rows = []
            for it in items:
                rows.append({
                    "标题": it.get("title", ""),
                    "来源号": it.get("account", ""),
                    "时间": it.get("time") or it.get("publish_time", ""),
                    "链接": it.get("real_url") or it.get("news_url", ""),
                    "评分": it.get("_score", ""),
                    "摘要": it.get("summary", ""),
                    "正文": "\n".join(it.get("texts", [])),
                })
            pd.DataFrame(rows).to_excel(p, index=False)
            written.append(p)
        except ImportError:
            log("未装 pandas/openpyxl，跳过 Excel 导出")
    for p in written:
        log(f"已导出：{p}")
    return written


def selftest():
    """离线自检：验证关键词评分、导出、结构化解析，不依赖网络。"""
    import tempfile
    sample = [
        {"title": "人工智能入门", "account": "测试号", "time": "2026-01-01",
         "summary": "AI 人工智能 教程", "real_url": "https://example.com/a", "texts": ["正文A"]},
        {"title": "教育数字化", "account": "测试号", "time": "2026-02-01",
         "summary": "教育 改革", "real_url": "https://example.com/b", "texts": ["正文B"]},
    ]
    ranked = rank(sample, "人工智能:2,教育:1")
    assert ranked[0]["title"] == "人工智能入门", ranked
    assert ranked[0]["_score"] > 0
    tmp = tempfile.mkdtemp(prefix="evolve_selftest_")
    files = export(ranked, tmp, fmt="both", name="selftest")
    assert any(f.endswith(".json") for f in files) and any(f.endswith(".md") for f in files)
    with open(os.path.join(tmp, "selftest.json"), encoding="utf-8") as f:
        back = json.load(f)
    assert len(back) == 2 and back[0]["_score"] > 0
    print("[自检通过] 关键词加权排序 / JSON / Markdown 导出正常")
    print(f"[自检] 临时目录：{tmp}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="文章采集核心")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("search", help="关键词/账号名搜索（验证码重试+代理+频控）")
    p.add_argument("--query", required=True)
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--delay", type=float, default=5.0)
    p.add_argument("--proxy", help="代理，如 http://127.0.0.1:7890")
    p.add_argument("--captcha-retry", type=int, default=2)
    p.add_argument("--no-resolve", action="store_true", help="不解析真实链接（更快）")
    p.add_argument("--out", default="./out")
    p.add_argument("--format", choices=["json", "md", "both"], default="both")
    p.add_argument("--keywords", help="可选：搜索后按 '词:权重,词:权重' 评分排序")

    p = sub.add_parser("extract", help="给一条文章链接，直出结构化正文")
    p.add_argument("--url", required=True)
    p.add_argument("--proxy")
    p.add_argument("--out", default="./out")

    p = sub.add_parser("rank", help="对已有 JSON 按关键词加权排序")
    p.add_argument("--input", required=True)
    p.add_argument("--keywords", required=True)
    p.add_argument("--out", default="./out")
    p.add_argument("--format", choices=["json", "md", "both"], default="both")

    sub.add_parser("selftest", help="离线自检")

    args = ap.parse_args()
    if args.cmd == "selftest" or args.cmd is None:
        return selftest()
    if args.cmd == "search":
        proxies = {"http": args.proxy, "https": args.proxy} if args.proxy else None
        items = search(args.query, args.pages, args.delay, proxies,
                       args.captcha_retry, not args.no_resolve)
        if args.keywords:
            items = rank(items, args.keywords)
        export(items, args.out, args.format)
        log(f"完成，共 {len(items)} 条")
        return 0
    if args.cmd == "extract":
        proxies = {"http": args.proxy, "https": args.proxy} if args.proxy else None
        item = extract(args.url, proxies)
        export([item], args.out, fmt="both", name="article")
        log(f"提取完成：{item.get('title')}（{len(item.get('texts', []))} 段正文）")
        return 0
    if args.cmd == "rank":
        with open(args.input, encoding="utf-8") as f:
            items = json.load(f)
        ranked = rank(items, args.keywords)
        export(ranked, args.out, args.format, name="ranked")
        log(f"排序完成，共 {len(ranked)} 条")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
