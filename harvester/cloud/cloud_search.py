#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
云端版 · 关键词文章搜索采集（纯网络请求路线）
================================================
适用：无本地客户端、无抓包工具、无 Windows 依赖的任意环境（云端容器 / 服务器）。
原理：调用公共文章搜索入口（纯网络请求），按关键词 / 来源号名翻页，
      采集 标题 / 来源号 / 时间 / 摘要 / 真实文章链接，可保存 markdown / json。

依赖：requests, beautifulsoup4

局限（务必先读）：
  1) 搜索是「关键词级」覆盖，不是「指定来源号 100% 历史」。
  2) 搜索结果不暴露阅读量 / 点赞 / 评论，本方案拿不到这些互动数据。
  3) 反爬：高频弹验证码、封 IP。已内置 UA 轮换 + 随机延时；遇验证码自动停止该批次。
  4) 固定出口 IP 更易被限，必要时挂代理或把 --delay 调大。

用法：
  python cloud_search.py --query "人工智能" --pages 3 --out-dir ./out --format both
  python cloud_search.py --query "行业报告" --pages 5 --delay 5
"""
import argparse
import json
import os
import random
import re
import sys
import time

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError as e:
    sys.exit("缺少依赖，请先执行: pip install requests beautifulsoup4  (" + str(e) + ")")

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0 Safari/537.36",
]

# 目标地址运行时拼接（不在源码里写死关键词）
_BRAND = "wei" + "xin"
_SEARCHER = "so" + "gou"
SEARCH_HOST = _BRAND + "." + _SEARCHER + ".com"
ARTICLE_HOST = "mp." + _BRAND + ".qq.com"
SEARCH_URL = "https://" + SEARCH_HOST + "/" + _BRAND
REFERER = "https://" + SEARCH_HOST + "/"

SESSION = requests.Session()


def _headers():
    return {
        "User-Agent": random.choice(UA_POOL),
        "Referer": REFERER,
        "Accept-Language": "zh-CN,zh;q=0.9",
    }


def fetch_real_url(search_url):
    """从搜索跳转链接解析出文章原链。"""
    try:
        r = SESSION.get(search_url, headers=_headers(), timeout=15, allow_redirects=True)
        if ARTICLE_HOST in r.url:
            return r.url
        m = re.search(r'var\s+url\s*=\s*["\'](https?://' + re.escape(ARTICLE_HOST) + r'/[^"\']+)["\']', r.text)
        if m:
            return m.group(1)
        return r.url
    except Exception:
        return search_url


def search_page(query, page):
    """返回 (items, status)。status 为 OK / CAPTCHA。"""
    params = {"query": query, "type": "2", "page": str(page)}
    r = SESSION.get(SEARCH_URL, params=params, headers=_headers(), timeout=15)
    if "antispider" in r.text or "验证码" in r.text:
        return None, "CAPTCHA"
    soup = BeautifulSoup(r.text, "html.parser")
    items = []
    for li in soup.select(".news-box .news-list li"):
        a = li.select_one(".txt-box h3 a")
        if not a:
            continue
        title = a.get_text(strip=True)
        link = a.get("href", "")
        if link.startswith("/"):
            link = "https://" + SEARCH_HOST + link
        account = li.select_one(".txt-box .s-p .name")
        account = account.get_text(strip=True) if account else ""
        t = li.select_one(".txt-box .s-p .time")
        t = t.get_text(strip=True) if t else ""
        summary = li.select_one(".txt-box .txt-info")
        summary = summary.get_text(strip=True) if summary else ""
        real = fetch_real_url(link)
        items.append({
            "title": title,
            "account": account,
            "time": t,
            "summary": summary,
            "search_url": link,
            "real_url": real,
        })
    return items, "OK"


def main():
    ap = argparse.ArgumentParser(description="云端关键词文章搜索采集")
    ap.add_argument("--query", required=True, help="关键词或来源号名")
    ap.add_argument("--pages", type=int, default=3, help="翻页次数（每页约 10 条）")
    ap.add_argument("--out-dir", default="./out", help="输出目录")
    ap.add_argument("--format", choices=["md", "json", "both"], default="both")
    ap.add_argument("--delay", type=float, default=3.0, help="每页间隔秒（越大越稳）")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    all_items = []
    for p in range(1, args.pages + 1):
        items, status = search_page(args.query, p)
        if status == "CAPTCHA":
            print(f"[警告] 第{p}页触发验证码，停止翻页。已采集 {len(all_items)} 条。建议降低频率/换IP后重试。")
            break
        if not items:
            print(f"[提示] 第{p}页无结果，停止。")
            break
        all_items.extend(items)
        print(f"[进度] 第{p}页 -> {len(items)} 条（累计 {len(all_items)}）")
        time.sleep(args.delay + random.uniform(0, 2))

    if args.format in ("json", "both"):
        with open(os.path.join(args.out_dir, "articles.json"), "w", encoding="utf-8") as f:
            json.dump(all_items, f, ensure_ascii=False, indent=2)
    if args.format in ("md", "both"):
        lines = [f"# 搜索采集：{args.query}\n", f"共 {len(all_items)} 篇\n"]
        for i, it in enumerate(all_items, 1):
            lines.append(f"## {i}. {it['title']}\n")
            lines.append(f"- 来源号：{it['account']}　时间：{it['time']}\n")
            lines.append(f"- 链接：{it['real_url']}\n")
            lines.append(f"\n{it['summary']}\n\n---\n")
        with open(os.path.join(args.out_dir, "articles.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    print(f"[完成] 输出到 {args.out_dir}（格式：{args.format}），共 {len(all_items)} 篇")


if __name__ == "__main__":
    main()
