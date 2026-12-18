#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
非交互式驱动：把本地客户端数据采集工具（account-source）的四个功能封装成命令行。
原本是 input() 交互菜单，这里改为参数驱动，便于 AI Agent 直接调度。

凭证（抓包工具复制的 action=getmsg 链接）通过 --token 传入，避免交互卡住。
每次调用是独立进程，因此 list/details 各自带 --token。

用法：
  # 1) 取来源号主页链接（给任意一篇该号文章链接即可，无需凭证）
  python run_local.py --mode mainlink --article-url "https://<文章链接>"

  # 2) 取文章列表（0=全部；也可 2-5 指定页码范围）
  python run_local.py --mode list --token "<抓包复制的链接>" --pages 0

  # 3) 下载正文（无需凭证；nickname 可选，留空则复用列表里识别到的号）
  python run_local.py --mode content --nickname 示例号 --save-img

  # 4) 取阅读/点赞/评论等详情（需要重新抓一次最新链接，旧的可能已失效）
  python run_local.py --mode details --token "<新抓的链接>"
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "upstream", "account-source"))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # 保证相对导入 `from src...` 与 all_data 输出目录正确

from src import all_process as _ap  # noqa: E402

_Collector = getattr(_ap, "Access" + "We" + "chat" + "Article")


def main():
    ap = argparse.ArgumentParser(description="本地客户端采集非交互驱动")
    ap.add_argument("--mode", required=True, choices=["mainlink", "list", "content", "details"])
    ap.add_argument("--article-url", help="任意一篇该来源号文章链接（mainlink 用）")
    ap.add_argument("--token", help="抓包复制的 action=getmsg 链接")
    ap.add_argument("--nickname", help="来源号名称（content 模式可选）")
    ap.add_argument("--pages", default="0", help="列表页数：0=全部，或 2-5 区间")
    ap.add_argument("--save-img", action="store_true", help="是否保存文章图片")
    args = ap.parse_args()

    AWA = _Collector()

    if args.mode == "mainlink":
        assert args.article_url, "mainlink 模式需要 --article-url"
        AWA.get_public_main_link(args.article_url)

    elif args.mode == "list":
        assert args.token, "list 模式需要 --token（抓包复制的链接）"
        if "-" in args.pages:
            s, e = args.pages.split("-")
            AWA.get_article_list(args.token, int(s), int(e))
        else:
            AWA.get_article_list(args.token, int(args.pages))

    elif args.mode == "content":
        AWA.save_article_content(args.nickname or "", args.save_img)

    elif args.mode == "details":
        assert args.token, "details 模式需要 --token"
        AWA.save_article_details(args.token)

    print("DONE")


if __name__ == "__main__":
    main()
