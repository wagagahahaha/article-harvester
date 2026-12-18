#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
======================================================================
文章采集器 · 统一入口 (harvest.py)
======================================================================
把三条路线的优点融合成一个命令，随时可调用：

  路线 1 · URL 直出正文（最稳，免凭证）
      harvest extract <url> [<url> ...] / --links-file links.txt
      → 标题 / 来源号 / 时间 / 分段正文 / 图片，导出 json+md+xlsx
  路线 2 · 关键词搜索（免凭证，可抓正文+评分排序）
      harvest search "关键词/账号名" --pages 3 --keywords "AI:2,教育:1" --fetch 5
      → 验证码自动重试、代理、随机频控、空响应诊断、前 N 条自动取正文
      （--fetch N：把前 N 条搜到的文章再走路线 1 取全文 → 一条龙）
  路线 3 · 本地个人客户端（数据最全：含阅读量/点赞/评论/转发/在看）
      harvest local mainlink --article-url <任意一篇该号文章链接>
      harvest local list    --token "<抓包复制的链接>" [--pages 0]
      harvest local content --nickname "<来源号名>" [--save-img]
      harvest local details --token "<新抓的链接>"
      harvest merge --nickname "<来源号名>" [--md-dir <全文 md 目录>] [--out 统一采集表.xlsx]

  辅助：
      harvest rank <articles.json> --keywords "AI:2,教育:1"
      harvest status          环境体检
      harvest selftest        离线自检（不依赖网络）

设计原则：不重写上游，只做统一编排；所有结果落到 output/<时间>-<主题>/。
合规：仅学习研究，控速；凭证属敏感信息，不打印、不外传。
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime

HOME_DIR = os.path.dirname(os.path.abspath(__file__))
WORK_DIR = os.path.join(HOME_DIR, "harvester")
PIPELINE = os.path.join(WORK_DIR, "pipeline")
UPSTREAM = os.path.join(WORK_DIR, "upstream")
OUTPUT = os.path.join(WORK_DIR, "output")
VENV_PY = os.path.join(WORK_DIR, ".venv", "Scripts", "python.exe")
if not os.path.exists(VENV_PY):
    VENV_PY = os.path.join(WORK_DIR, ".venv", "bin", "python")


def _fix_stdout():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_fix_stdout()


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _ensure_deps():
    """若当前解释器没装依赖，自动切到项目 venv 重新执行。"""
    try:
        import requests  # noqa: F401
        import bs4  # noqa: F401
        return
    except ImportError:
        if os.path.exists(VENV_PY) and os.path.abspath(sys.executable) != os.path.abspath(VENV_PY):
            os.execv(VENV_PY, [VENV_PY, "-X", "utf8", os.path.abspath(__file__)] + sys.argv[1:])
        sys.exit("[harvest] 缺少依赖：请先运行 install.py 重建环境")


_ensure_deps()
sys.path.insert(0, PIPELINE)
try:
    import evolve  # noqa: E402
except Exception as _e:  # pragma: no cover
    sys.exit(f"[harvest] 无法加载 pipeline/evolve.py：{_e}")


# ----------------------------------------------------------------------
# 输出与导出（统一 json + md + xlsx）
# ----------------------------------------------------------------------
def _slug(text, n=20):
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", str(text or "result").strip())
    return text[:n].strip("_") or "result"


def default_out_dir(tag):
    d = os.path.join(OUTPUT, f"{datetime.now():%Y%m%d-%H%M%S}-{_slug(tag)}")
    os.makedirs(d, exist_ok=True)
    return d


def _pub(it):
    return it.get("publish_time") or it.get("time") or ""


def _link(it):
    return it.get("news_url") or it.get("real_url") or it.get("search_url") or ""


def _body(it):
    return "\n".join(it.get("texts") or [])


def export_all(items, out_dir, formats=("json", "md", "xlsx"), name="articles"):
    os.makedirs(out_dir, exist_ok=True)
    written = []
    if "json" in formats:
        p = os.path.join(out_dir, name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        written.append(p)
    if "md" in formats:
        p = os.path.join(out_dir, name + ".md")
        lines = [f"# 采集结果（{len(items)} 条）\n", f"> 生成时间：{datetime.now():%Y-%m-%d %H:%M}\n"]
        for i, it in enumerate(items, 1):
            lines.append(f"## {i}. {it.get('title', '')}\n")
            if it.get("_score"):
                lines.append(f"- 评分：{it.get('_score')}　命中：{it.get('_hits', {})}\n")
            if it.get("account"):
                lines.append(f"- 来源号：{it['account']}\n")
            if _pub(it):
                lines.append(f"- 时间：{_pub(it)}\n")
            if _link(it):
                lines.append(f"- 链接：{_link(it)}\n")
            body = _body(it)
            if body:
                for para in body.split("\n"):
                    lines.append(f"\n{para}\n")
            elif it.get("summary"):
                lines.append(f"\n{it['summary']}\n")
            lines.append("\n---\n")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        written.append(p)
    if "xlsx" in formats:
        try:
            import pandas as pd
            p = os.path.join(out_dir, name + ".xlsx")
            rows = []
            for it in items:
                body = _body(it)
                imgs = it.get("images") or []
                rows.append({
                    "序号": len(rows) + 1,
                    "标题": it.get("title", ""),
                    "来源号": it.get("account", ""),
                    "发布时间": _pub(it),
                    "链接": _link(it),
                    "评分": it.get("_score", ""),
                    "摘要": it.get("summary", ""),
                    "正文": body,
                    "正文字数": len(body),
                    "图片数": len(imgs),
                    "图片链接": "\n".join(imgs),
                })
            cols = ["序号", "标题", "来源号", "发布时间", "链接", "评分", "摘要", "正文", "正文字数", "图片数", "图片链接"]
            pd.DataFrame(rows, columns=cols).to_excel(p, index=False)
            written.append(p)
        except Exception as e:
            log(f"Excel 导出跳过：{e}")
    return written


def _formats(arg):
    if arg in ("all", "both"):
        return ("json", "md", "xlsx")
    out = []
    for x in arg.split(","):
        x = x.strip().lower()
        if x == "excel":
            x = "xlsx"
        if x and x not in out:
            out.append(x)
    return tuple(out) or ("json", "md", "xlsx")


def _proxies(proxy):
    return {"http": proxy, "https": proxy} if proxy else None


# ----------------------------------------------------------------------
# 路线 1 · extract：URL 直出结构化正文
# ----------------------------------------------------------------------
def extract_one(url, proxies=None, retries=1, sleep=1.5):
    last = None
    for attempt in range(retries + 1):
        try:
            art = evolve.extract(url, proxies)
            if art.get("title") or art.get("texts"):
                return art
            last = "页面无标题且无正文（可能需要验证/已删）"
        except Exception as e:
            last = str(e)
        if attempt < retries and sleep:
            time.sleep(sleep)
    raise RuntimeError(last or "提取失败")


def cmd_extract(args):
    urls = list(args.url or [])
    if args.links_file:
        with open(args.links_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    urls.append(line)
        try:
            with open(args.links_file, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                for it in data:
                    if isinstance(it, str):
                        urls.append(it)
                    elif isinstance(it, dict):
                        u = _link(it)
                        if u:
                            urls.append(u)
        except Exception:
            pass
    urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
    if not urls:
        log("用法：harvest extract <url> [<url> ...] 或 --links-file links.txt")
        return 2
    out_dir = args.out or default_out_dir(urls[0])
    proxies = _proxies(args.proxy)
    items = []
    for i, u in enumerate(urls, 1):
        log(f"[{i}/{len(urls)}] 提取 {u}")
        try:
            art = extract_one(u, proxies, retries=1, sleep=args.delay)
            art["source"] = evolve.ARTICLE_HOST
            items.append(art)
            log(f"   OK：{art.get('title', '')[:40]}（{len(art.get('texts', []))} 段 / {len(art.get('images', []))} 图）")
        except Exception as e:
            items.append({"title": "", "account": "", "publish_time": "", "news_url": u,
                          "texts": [], "images": [], "contents": [], "error": str(e)})
            log(f"   失败：{e}")
        if i < len(urls) and args.delay:
            time.sleep(args.delay + random.uniform(0, 0.8))
    ok = sum(1 for x in items if not x.get("error"))
    written = export_all(items, out_dir, _formats(args.format))
    log(f"完成：成功 {ok}/{len(urls)} 条")
    for p in written:
        log(f"输出：{p}")
    return 0 if ok else 1


# ----------------------------------------------------------------------
# 路线 2 · search：关键词搜索（可一键取正文 = 一条龙）
# ----------------------------------------------------------------------
def enrich(items, top_n, proxies, delay):
    n = 0
    for i, it in enumerate(items[:top_n], 1):
        u = it.get("real_url") or ""
        if evolve.ARTICLE_HOST not in u:
            log(f"[取正文 {i}/{top_n}] 跳过（无直连文章链接）：{it.get('title', '')[:30]}")
            continue
        try:
            art = extract_one(u, proxies, retries=1, sleep=1.0)
            it["texts"] = art.get("texts", [])
            it["images"] = art.get("images", [])
            if not it.get("title"):
                it["title"] = art.get("title", "")
            if not it.get("account"):
                it["account"] = art.get("account", "")
            if not _pub(it):
                it["publish_time"] = art.get("publish_time", "")
            n += 1
            log(f"[取正文 {i}/{top_n}] OK：{it.get('title', '')[:36]}（{len(it.get('texts', []))} 段）")
        except Exception as e:
            it["extract_error"] = str(e)
            log(f"[取正文 {i}/{top_n}] 失败：{e}")
        if i < top_n and delay:
            time.sleep(delay + random.uniform(0, 1.0))
    return n


def cmd_search(args):
    out_dir = args.out or default_out_dir(args.query)
    proxies = _proxies(args.proxy)
    log(f"关键词搜索：{args.query}（pages={args.pages}, delay={args.delay}s）")
    items = evolve.search(args.query, pages=args.pages, delay=args.delay, proxies=proxies,
                          captcha_retry=args.captcha_retry, resolve_real=not args.no_resolve)
    log(f"搜索完成：{len(items)} 条")
    if args.keywords:
        items = evolve.rank(items, args.keywords)
        log(f"已按关键词评分排序：{args.keywords}")
    fetched = 0
    if args.fetch and items:
        fetched = enrich(items, args.fetch, proxies, args.delay)
    written = export_all(items, out_dir, _formats(args.format))
    log(f"完成：{len(items)} 条" + (f"，其中 {fetched} 条带正文" if args.fetch else ""))
    for p in written:
        log(f"输出：{p}")
    return 0 if items else 1


def cmd_rank(args):
    with open(args.input, encoding="utf-8") as f:
        items = json.load(f)
    ranked = evolve.rank(items, args.keywords)
    out_dir = args.out or default_out_dir("ranked")
    written = export_all(ranked, out_dir, _formats(args.format))
    log(f"排序完成：{len(ranked)} 条（{args.keywords}）")
    for p in written:
        log(f"输出：{p}")
    return 0


# ----------------------------------------------------------------------
# 路线 3 · local：本地个人客户端（互动数据） + merge（统一表）
# ----------------------------------------------------------------------
def _run_script(script, argv):
    cmd = [sys.executable, "-X", "utf8", script] + argv
    return subprocess.call(cmd)


def cmd_local(args):
    script = os.path.join(PIPELINE, "run_local.py")
    argv = ["--mode", args.mode]
    if getattr(args, "article_url", None):
        argv += ["--article-url", args.article_url]
    if getattr(args, "token", None):
        argv += ["--token", args.token]
    if getattr(args, "nickname", None):
        argv += ["--nickname", args.nickname]
    if getattr(args, "pages", None) is not None:
        argv += ["--pages", str(args.pages)]
    if getattr(args, "save_img", False):
        argv += ["--save-img"]
    rc = _run_script(script, argv)
    if rc == 0:
        log("local 步骤完成。输出在 harvester/upstream/account-source/all_data/ 下。")
    return rc


def cmd_merge(args):
    script = os.path.join(PIPELINE, "merge.py")
    argv = []
    if args.detail:
        argv += ["--detail", args.detail]
    if args.nickname:
        argv += ["--nickname", args.nickname]
    if args.md_dir:
        argv += ["--md-dir", args.md_dir]
    out = args.out or os.path.join(default_out_dir(args.nickname or args.detail or "merge"), "统一采集表.xlsx")
    argv += ["--out", out]
    rc = _run_script(script, argv)
    if rc == 0:
        log(f"输出：{out}")
    return rc


# ----------------------------------------------------------------------
# status / selftest
# ----------------------------------------------------------------------
def cmd_status(_args):
    checks = []
    checks.append(("入口", os.path.abspath(__file__), True))
    checks.append(("venv python", VENV_PY, os.path.exists(VENV_PY)))
    deps_ok = True
    for mod in ("requests", "bs4", "pandas", "openpyxl", "lxml", "mitmproxy"):
        try:
            __import__(mod)
        except Exception:
            deps_ok = False
            checks.append((f"依赖 {mod}", "缺失", False))
    checks.append(("核心依赖(requests/bs4/pandas/openpyxl/lxml/mitmproxy)", "OK" if deps_ok else "部分缺失", deps_ok))
    for name in ("evolve.py", "merge.py", "run_local.py"):
        checks.append((f"脚本 {name}", os.path.join(PIPELINE, name), os.path.exists(os.path.join(PIPELINE, name))))
    for repo in ("account-source", "fulltext-source"):
        p = os.path.join(UPSTREAM, repo)
        checks.append((f"上游 {repo}", p, os.path.isdir(p) and bool(os.listdir(p))))
    checks.append(("输出目录", OUTPUT, os.path.isdir(OUTPUT)))
    print("=== 文章采集器 · 运行状态 ===")
    for name, val, ok in checks:
        print(f"[{'OK' if ok else '!!'}] {name}: {val}")
    n_out = len(os.listdir(OUTPUT)) if os.path.isdir(OUTPUT) else 0
    print(f"[信息] 历史输出 {n_out} 个批次，目录：{OUTPUT}")
    print("[能力] extract 直出正文 | search 关键词搜索(+--fetch取正文+评分) | local 互动数据 | merge 统一Excel")
    return 0


def cmd_selftest(_args):
    rc = 0
    log("1/4 自检 evolve（评分/JSON/MD）")
    rc |= evolve.selftest()
    log("2/4 自检 merge（统一 Excel 合并）")
    rc |= _run_script(os.path.join(PIPELINE, "merge.py"), ["--selftest"])
    log("3/4 自检统一导出（xlsx）")
    try:
        import tempfile
        sample = [
            {"title": "测试A", "account": "测试号", "time": "2026-01-01", "summary": "摘要A", "real_url": "https://example.com/a", "texts": ["正文A"]},
            {"title": "测试B", "account": "测试号", "publish_time": "2026-02-01", "real_url": "https://example.com/b", "texts": ["正文B1", "正文B2"], "images": ["https://img"]},
        ]
        d = tempfile.mkdtemp(prefix="harvest_selftest_")
        files = export_all(sample, d, ("json", "md", "xlsx"))
        assert len(files) == 3 and all(os.path.getsize(f) > 0 for f in files), files
        print(f"[自检通过] 三种格式导出正常：{d}")
    except Exception as e:
        print(f"[自检失败] 导出：{e}")
        rc = 1
    log("4/4 自检 路径就位")
    for p in (os.path.join(PIPELINE, "evolve.py"), os.path.join(PIPELINE, "merge.py"),
              os.path.join(PIPELINE, "run_local.py"), os.path.join(WORK_DIR, "cloud", "cloud_search.py")):
        if not os.path.exists(p):
            print(f"[自检失败] 缺少 {p}")
            rc = 1
    if rc == 0:
        print("=== [统一自检通过] harvest 可用 ===")
    return rc


# ----------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------
def build_parser():
    ap = argparse.ArgumentParser(prog="harvest", description="文章采集器 · 统一入口")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("extract", help="给文章链接，直出结构化正文（最稳，免凭证）")
    p.add_argument("url", nargs="*", help="一条或多条文章链接")
    p.add_argument("--links-file", help="txt（每行一个链接）或 articles.json")
    p.add_argument("--out", help="输出目录（默认 output/<时间>-<主题>/）")
    p.add_argument("--format", default="all", help="json,md,xlsx 组合，默认 all")
    p.add_argument("--proxy", help="代理，如 http://127.0.0.1:7890")
    p.add_argument("--delay", type=float, default=1.5, help="多条链接间隔秒")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("search", help="关键词搜索（免凭证，可 --fetch 自动取正文、可评分排序）")
    p.add_argument("query", help="关键词或账号名")
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--delay", type=float, default=5.0)
    p.add_argument("--proxy")
    p.add_argument("--captcha-retry", type=int, default=2)
    p.add_argument("--no-resolve", action="store_true", help="不解析真实链接（更快）")
    p.add_argument("--keywords", help="评分排序，如 \"AI:2,教育:1\"")
    p.add_argument("--fetch", type=int, default=0, help="对前 N 条自动提取全文（一条龙）")
    p.add_argument("--out")
    p.add_argument("--format", default="all")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("auto", help="search 的别名（一条龙：搜索+评分+取前 N 条正文+导出）")
    p.add_argument("query")
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--delay", type=float, default=5.0)
    p.add_argument("--proxy")
    p.add_argument("--captcha-retry", type=int, default=2)
    p.add_argument("--no-resolve", action="store_true")
    p.add_argument("--keywords")
    p.add_argument("--fetch", type=int, default=5)
    p.add_argument("--out")
    p.add_argument("--format", default="all")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("rank", help="对已有 JSON 按关键词加权排序")
    p.add_argument("input")
    p.add_argument("--keywords", required=True)
    p.add_argument("--out")
    p.add_argument("--format", default="all")
    p.set_defaults(func=cmd_rank)

    p = sub.add_parser("local", help="本地个人客户端路线（互动数据）")
    p.add_argument("mode", choices=["mainlink", "list", "content", "details"])
    p.add_argument("--article-url")
    p.add_argument("--token")
    p.add_argument("--nickname")
    p.add_argument("--pages", default=None)
    p.add_argument("--save-img", action="store_true")
    p.set_defaults(func=cmd_local)

    p = sub.add_parser("merge", help="合并为统一采集表.xlsx")
    p.add_argument("--detail")
    p.add_argument("--nickname")
    p.add_argument("--md-dir")
    p.add_argument("--out")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("status", help="环境体检")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("selftest", help="离线自检")
    p.set_defaults(func=cmd_selftest)

    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
