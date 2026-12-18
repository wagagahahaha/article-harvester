#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
文章往期数据 · 统一合并脚本
=================================
把两套采集工具的输出合并成一张「统一采集表.xlsx」：

  1) 详情表（本地客户端路线产出） -> 文章详情 (article_detiles).xlsx
     列：临时页码, 本地保存时间, 文章发布时间, 文章标题, 文章封面链接,
         文章原始链接（直接访问会提示验证）, 文章直连链接, 文章内容,
         阅读量, 点赞数, 转发数, 在看数, 评论数, 评论点赞数
     （含标题/时间/直连链接/互动数据，是主表）

  2) 全量正文包（全文采集路线产出） -> *.md（YAML frontmatter）
     列：title, nickname, created, source, status, type + 正文
     （干净的「全量正文」，关联到主表补充/覆盖正文）

输出：<out> 统一采集表.xlsx
  列：来源号, 标题, 发布时间, 直连链接, 阅读量, 点赞数, 转发数,
      在看数, 评论数, 评论点赞数, 正文来源, 正文

用法：
  python merge.py --nickname 示例号 --md-dir ../upstream/fulltext-source/output --out 统一采集表.xlsx
  python merge.py --detail "../upstream/account-source/all_data/xxx/文章详情 (article_detiles).xlsx" --out 统一采集表.xlsx
  python merge.py --selftest
"""
import argparse
import os
import re
import sys
import tempfile

import pandas as pd
import openpyxl  # noqa: F401  (pandas 写 xlsx 引擎)

# 中文表头 -> 规范字段
COL_MAP = {
    "文章标题": "标题",
    "文章发布时间": "发布时间",
    "文章直连链接": "直连链接",
    "文章原始链接（直接访问会提示验证）": "原始链接",
    "文章内容": "正文_详情表",
    "阅读量": "阅读量",
    "点赞数": "点赞数",
    "转发数": "转发数",
    "在看数": "在看数",
    "评论数": "评论数",
    "评论点赞数": "评论点赞数",
}

OUT_COLUMNS = [
    "来源号", "标题", "发布时间", "直连链接",
    "阅读量", "点赞数", "转发数", "在看数", "评论数", "评论点赞数",
    "正文来源", "正文",
]


def _norm_title(t):
    """标题归一化，用于关联两张表。"""
    if t is None:
        return ""
    t = str(t).strip().lower()
    t = re.sub(r"\s+", "", t)
    for p in "，。,.！!？?；;：:、""''「」（）()【】[]":
        t = t.replace(p, "")
    return t


def find_detail_xlsx(nickname, search_root=None):
    """在 account-source 的 all_data 目录下查找 文章详情 xlsx。"""
    roots = []
    if search_root:
        roots.append(search_root)
    here = os.path.dirname(os.path.abspath(__file__))
    cand = [
        os.path.join(here, "..", "upstream", "account-source", "all_data"),
        os.path.join(os.getcwd(), "all_data"),
    ]
    roots.extend(cand)
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, _, files in os.walk(root):
            if nickname and nickname in dirpath:
                for f in files:
                    if f.startswith("文章详情") and f.endswith(".xlsx"):
                        return os.path.join(dirpath, f)
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, _, files in os.walk(root):
            for f in files:
                if f.startswith("文章详情") and f.endswith(".xlsx"):
                    return os.path.join(dirpath, f)
    return None


def load_markdown_bodies(md_dir):
    """解析全文采集输出的 markdown，返回 {归一化标题: (正文, created, nickname)}。"""
    bodies = {}
    if not md_dir or not os.path.isdir(md_dir):
        return bodies
    for fn in os.listdir(md_dir):
        if not fn.endswith(".md"):
            continue
        path = os.path.join(md_dir, fn)
        try:
            text = open(path, encoding="utf-8").read()
        except Exception:
            try:
                text = open(path, encoding="gbk").read()
            except Exception:
                continue
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
        title, created, nickname, body = None, None, None, text
        if m:
            fm, body = m.group(1), m.group(2)
            for line in fm.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k, v = k.strip(), v.strip()
                    if k == "title":
                        title = v
                    elif k == "created":
                        created = v
                    elif k == "nickname":
                        nickname = v
        body = body.strip()
        key = _norm_title(title) if title else _norm_title(os.path.splitext(fn)[0])
        if key:
            bodies[key] = (body, created, nickname)
    return bodies


def merge(detail_path, md_dir, out_path, nickname=None):
    if not detail_path or not os.path.exists(detail_path):
        print(f"[错误] 找不到详情表：{detail_path}")
        return 1
    df = pd.read_excel(detail_path)
    rename = {k: v for k, v in COL_MAP.items() if k in df.columns}
    df = df.rename(columns=rename)

    if not nickname:
        m = re.search(r"----(.+?)[\\/]", detail_path)
        if m:
            nickname = m.group(1)
    df["来源号"] = nickname or ""

    for c in OUT_COLUMNS:
        if c not in df.columns:
            df[c] = ""

    md_bodies = load_markdown_bodies(md_dir)
    matched = 0
    src_col = "正文来源"
    body_col = "正文"
    for idx, row in df.iterrows():
        key = _norm_title(row.get("标题"))
        if key and key in md_bodies:
            body, created, md_nick = md_bodies[key]
            df.at[idx, body_col] = body
            df.at[idx, src_col] = "全量正文包(md)"
            if not df.at[idx, "发布时间"] and created:
                df.at[idx, "发布时间"] = created
            if (not nickname) and md_nick:
                df.at[idx, "来源号"] = md_nick
            matched += 1
        else:
            w = row.get("正文_详情表")
            if w is not None and str(w).strip() not in ("", "nan"):
                df.at[idx, body_col] = str(w)
                df.at[idx, src_col] = "详情表(xlsx)"
            else:
                df.at[idx, src_col] = "无"

    out_df = df[OUT_COLUMNS].copy()
    out_df.to_excel(out_path, index=False)

    print(f"[完成] 合并 {len(out_df)} 篇，关联全量正文 {matched} 篇")
    print(f"[输出] {out_path}")
    print(f"[提示] 未匹配正文的篇数：{(out_df['正文来源'] == '无').sum()}")
    return 0


def selftest():
    tmp = tempfile.mkdtemp(prefix="merge_selftest_")
    detail_dir = os.path.join(tmp, "all_data", "source----测试号")
    os.makedirs(detail_dir, exist_ok=True)
    detail_path = os.path.join(detail_dir, "文章详情 (article_detiles).xlsx")
    detail = pd.DataFrame([
        ["1", "2026-01-01 10:00", "2026-01-01", "人工智能入门", "cover1", "orig1", "url1", "详情表正文A", 100, 10, 5, 3, 2, 1],
        ["1", "2026-02-01 10:00", "2026-02-01", "大模型综述", "cover2", "orig2", "url2", "详情表正文B", 200, 20, 8, 4, 3, 2],
    ], columns=["临时页码", "本地保存时间", "文章发布时间", "文章标题", "文章封面链接",
                "文章原始链接（直接访问会提示验证）", "文章直连链接", "文章内容",
                "阅读量", "点赞数", "转发数", "在看数", "评论数", "评论点赞数"])
    detail.to_excel(detail_path, index=False)

    md_dir = os.path.join(tmp, "md_out")
    os.makedirs(md_dir, exist_ok=True)
    with open(os.path.join(md_dir, "人工智能入门.md"), "w", encoding="utf-8") as f:
        f.write("---\ntitle: 人工智能入门\nnickname: 测试号\ncreated: 2026-01-01\nsource: Platform\nstatus: draft\ntype: article\n---\n这是全量正文包A。\n")
    with open(os.path.join(md_dir, "其它文章.md"), "w", encoding="utf-8") as f:
        f.write("---\ntitle: 其它文章\nnickname: 测试号\ncreated: 2026-03-01\n---\n无关系正文。\n")

    out_path = os.path.join(tmp, "统一采集表.xlsx")
    rc = merge(detail_path, md_dir, out_path)
    if rc != 0:
        print("[自检失败] merge 返回非0")
        sys.exit(1)
    check = pd.read_excel(out_path)
    assert list(check.columns) == OUT_COLUMNS, check.columns.tolist()
    assert len(check) == 2, len(check)
    row0 = check.iloc[0]
    assert "全量正文包" in str(row0["正文来源"]), row0["正文来源"]
    assert "全量正文包A" in str(row0["正文"]), row0["正文"]
    row1 = check.iloc[1]
    assert "详情表" in str(row1["正文来源"]), row1["正文来源"]
    print(f"[自检通过] 输出列={OUT_COLUMNS}")
    print(f"[自检通过] 临时文件在: {tmp}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="文章往期数据统一合并")
    ap.add_argument("--detail", help="文章详情 xlsx 路径")
    ap.add_argument("--nickname", help="来源号名称（自动在 all_data 下查找详情表）")
    ap.add_argument("--md-dir", help="全量正文包输出的 markdown 目录")
    ap.add_argument("--out", default="统一采集表.xlsx", help="输出 xlsx 路径")
    ap.add_argument("--selftest", action="store_true", help="生成合成数据跑通整条链路")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    detail_path = args.detail
    if not detail_path and args.nickname:
        detail_path = find_detail_xlsx(args.nickname)
    if not detail_path:
        print("[错误] 请用 --detail 指定详情表，或用 --nickname 自动查找（需先跑过本地路线）。")
        return 2
    return merge(detail_path, args.md_dir, args.out, args.nickname)


if __name__ == "__main__":
    sys.exit(main())
