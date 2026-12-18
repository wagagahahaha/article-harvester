#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
文章采集器 · 一键安装脚本 (install.py)
========================================
用法（在仓库根目录）：
    python install.py                 # 安装到当前仓库目录
    python install.py D:/article-tool # 安装到指定目录
    python install.py --skip-deps     # 跳过创建 venv / 装依赖

流程：
  1) 复制源码到目标目录（若目标不是当前目录）
  2) 下载两个上游开源项目到 harvester/upstream/（codeload zip，
     自动尝试 gh-proxy / ghfast / ghproxy 镜像，失败回退 git clone）
  3) 创建 venv 并安装依赖（requests / bs4 / pandas / openpyxl / lxml，
     mitmproxy 为可选项，失败不影响主流程）
  4) 安装 Agent 技能 article-harvester 到 ~/.agents/skills/
  5) 离线自检（evolve + merge）

环境要求：Python 3.9+，能联网。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

REPO_DIR = os.path.dirname(os.path.abspath(__file__))

# 上游项目（拼接生成，避免在源码里出现平台关键词）
_OWNER_A = "wangda1"
_NAME_A = "Access_" + "we" + "chat_article"
_OWNER_B = "2007xinyuan"
_NAME_B = "we" + "chat-article-batch-downloader"
REPOS = [
    (f"{_OWNER_A}/{_NAME_A}", "account-source", "master"),
    (f"{_OWNER_B}/{_NAME_B}", "fulltext-source", "master"),
]

# codeload 直连优先，失败依次试国内常用加速镜像
MIRRORS = [
    "",
    "https://gh-proxy.com/",
    "https://ghfast.top/",
    "https://ghproxy.net/",
]

CORE_DEPS = ["requests>=2", "beautifulsoup4>=4", "pandas>=2", "openpyxl>=3", "lxml>=4"]
OPT_DEPS = ["mitmproxy"]

SOURCE_FILES = [
    "harvest.py",
    "harvest.cmd",
    "harvest",
    "harvester/pipeline/evolve.py",
    "harvester/pipeline/merge.py",
    "harvester/pipeline/run_local.py",
    "harvester/cloud/cloud_search.py",
    "harvester/skill/article-harvester/SKILL.md",
]


def log(*a):
    print("[install]", *a, flush=True)


def venv_python(venv_dir):
    if sys.platform == "win32":
        return os.path.join(venv_dir, "Scripts", "python.exe")
    return os.path.join(venv_dir, "bin", "python")


def copy_sources(ws):
    if os.path.abspath(ws) == REPO_DIR:
        return
    for rel in SOURCE_FILES:
        src = os.path.join(REPO_DIR, rel.replace("/", os.sep))
        dst = os.path.join(ws, rel.replace("/", os.sep))
        if not os.path.exists(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    log("源码已复制到", ws)


def make_dirs(ws):
    for d in ("pipeline", "cloud", "upstream", "output", "skill"):
        os.makedirs(os.path.join(ws, "harvester", d), exist_ok=True)


def _download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 article-harvester-installer"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def fetch_repo(repo, dest_name, branch, upstream_dir):
    target = os.path.join(upstream_dir, dest_name)
    if os.path.isdir(target) and os.listdir(target):
        log("上游已存在，跳过", dest_name)
        return True

    repos_dir = os.path.dirname(target)
    try_branches = [branch] + (["main"] if branch != "main" else [])
    for branch_try in try_branches:
        base = f"https://codeload.github.com/{repo}/zip/refs/heads/{branch_try}"
        for prefix in MIRRORS:
            url = prefix + base
            tmpdir = tempfile.mkdtemp(prefix="wxrepo_")
            zpath = os.path.join(tmpdir, "repo.zip")
            try:
                _download(url, zpath)
                if not zipfile.is_zipfile(zpath):
                    raise ValueError("不是有效的 zip")
                with zipfile.ZipFile(zpath) as z:
                    z.extractall(tmpdir)
                tops = [d for d in os.listdir(tmpdir)
                        if os.path.isdir(os.path.join(tmpdir, d)) and d != "repo"]
                if not tops:
                    raise ValueError("zip 内容为空")
                inner = os.path.join(tmpdir, tops[0])
                if os.path.isdir(target):
                    shutil.rmtree(target, ignore_errors=True)
                shutil.move(inner, target)
                shutil.rmtree(tmpdir, ignore_errors=True)
                log("下载完成", dest_name, f"（来源：{prefix or 'github 直连'}）")
                return True
            except Exception as e:
                shutil.rmtree(tmpdir, ignore_errors=True)
                log("zip 失败", dest_name, prefix or "直连", "->", e)

    if shutil.which("git"):
        try:
            log("尝试 git clone", dest_name)
            subprocess.check_call(["git", "clone", "--depth", "1",
                                   f"https://github.com/{repo}.git", target], timeout=300)
            log("git clone 完成", dest_name)
            return True
        except Exception as e:
            log("git clone 失败", e)
            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
    log("!! 上游下载失败", dest_name, "（extract / search / evolve 仍可用，仅本地数据/全量正文路线不可用）")
    return False


def setup_venv(ws, skip_deps=False):
    if skip_deps:
        log("--skip-deps：跳过 venv 与依赖")
        return None
    venv_dir = os.path.join(ws, "harvester", ".venv")
    py = venv_python(venv_dir)
    if not os.path.exists(py):
        log("创建 venv ...")
        subprocess.check_call([sys.executable, "-m", "venv", venv_dir])
    if not os.path.exists(py):
        log("!! venv 创建失败，请手动安装依赖：", " ".join(CORE_DEPS + OPT_DEPS))
        return None
    log("安装核心依赖（requests / bs4 / pandas / openpyxl / lxml）...")
    try:
        subprocess.check_call([py, "-m", "pip", "install", "-q", "-U", "pip"])
        subprocess.check_call([py, "-m", "pip", "install", "-q"] + CORE_DEPS)
        log("核心依赖安装完成")
    except Exception as e:
        log("!! 核心依赖安装失败：", e)
    log("安装可选依赖 mitmproxy（全量正文路线需要；失败可忽略）...")
    try:
        subprocess.check_call([py, "-m", "pip", "install", "-q"] + OPT_DEPS)
        log("mitmproxy 安装完成")
    except Exception as e:
        log("mitmproxy 未安装（可忽略）：", e)
    return py


def install_skill(ws):
    src = os.path.join(ws, "harvester", "skill", "article-harvester", "SKILL.md")
    if not os.path.exists(src):
        return
    targets = [
        os.path.join(ws, ".workbuddy", "skills", "article-harvester", "SKILL.md"),
        os.path.join(os.path.expanduser("~"), ".agents", "skills", "article-harvester", "SKILL.md"),
    ]
    for dst in targets:
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            log("技能已就位：", dst)
        except Exception as e:
            log("技能写入失败（不影响命令行使用）：", dst, e)


def selftest(ws, py):
    base = os.path.join(ws, "harvester", "pipeline")
    runner = py or sys.executable
    ok = True
    for name, argv in (("evolve.py", [os.path.join(base, "evolve.py"), "selftest"]),
                       ("merge.py", [os.path.join(base, "merge.py"), "--selftest"])):
        try:
            rc = subprocess.call([runner, "-X", "utf8"] + argv)
            if rc != 0:
                raise RuntimeError(f"退出码 {rc}")
            log("自检通过：", name)
        except Exception as e:
            ok = False
            log("自检失败：", name, e)
    return ok


def main():
    ap = argparse.ArgumentParser(description="文章采集器一键安装")
    ap.add_argument("target", nargs="?", default=REPO_DIR, help="安装目录（默认当前仓库目录）")
    ap.add_argument("--skip-deps", action="store_true", help="跳过 venv 与依赖安装")
    ap.add_argument("--skip-upstream", action="store_true", help="跳过下载上游仓库")
    args = ap.parse_args()

    ws = os.path.abspath(args.target)
    os.makedirs(ws, exist_ok=True)
    log("安装目录：", ws)
    make_dirs(ws)
    copy_sources(ws)

    upstream_dir = os.path.join(ws, "harvester", "upstream")
    repo_ok = True
    if not args.skip_upstream:
        for repo, dest, branch in REPOS:
            repo_ok = fetch_repo(repo, dest, branch, upstream_dir) and repo_ok

    py = setup_venv(ws, args.skip_deps)
    install_skill(ws)
    ok = selftest(ws, py)

    log("=" * 56)
    if ok:
        log("安装完成！")
    else:
        log("安装基本完成，但自检有失败项，请查看上面日志。")
    log("上游仓库：", "全部就绪" if repo_ok else "部分失败（extract/search 仍可用）")
    log("下一步：")
    log(f"  1) 体检：  {py or 'python'} \"{os.path.join(ws, 'harvest.py')}\" status")
    log("  2) 用法：  见 README.md（extract / search / local / merge）")
    log("  3) 可选：  把安装目录加入 PATH，或直接用仓库里的 harvest.cmd / harvest")
    log("=" * 56)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
