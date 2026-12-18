# 文章采集器 · Article Harvester

> 一个命令（`harvest`），把文章采集的 **正文提取 / 关键词搜索 / 互动数据采集 / 统一 Excel 导出** 全串起来。
> 专为 **AI Agent（OpenCode / WorkBuddy / Claude Code 等）零代码调用** 设计，也可以纯命令行使用。

![License](https://img.shields.io/badge/License-MIT-green)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![PRs](https://img.shields.io/badge/PRs-welcome-brightgreen)

如果这个项目帮到了你，**点个 Star ⭐** 就是最大的支持～

---

## ✨ 它能做什么

| 路线 | 你手里有什么 | 一条命令 | 拿到什么 | 需要登录凭证吗 |
|---|---|---|---|---|
| ① **链接直出正文**（最稳） | 一条或多条文章分享链接 | `harvest extract <url...>` | 标题 / 来源号 / 发布时间 / 分段正文 / 图片链接 | ❌ 不需要 |
| ② **关键词搜索** | 关键词或来源号名 | `harvest search "<词>" --fetch 5` | 搜索结果 + 前 N 条自动取全文 + 关键词加权评分 | ❌ 不需要 |
| ③ **本地客户端采集**（数据最全） | 已登录的桌面客户端 + Fiddler | `harvest local ...` → `harvest merge` | 该来源号历史文章 + **阅读量 / 点赞 / 转发 / 在看 / 评论数** → 统一 Excel | ✅ 需人工抓一次凭证 |

所有路线统一导出 **`articles.json` + `articles.md` + `articles.xlsx`** 三种格式，落到 `harvester/output/<时间>-<主题>/`。

### 亮点

- 🧩 **三条路线融合为一个入口**：`extract` / `search` / `local` / `merge` / `rank`，互相可串联
- 🤖 **自带 Agent 技能**：`SKILL.md` 写好决策表、SOP、排错与合规，AI 读完就能替你跑
- 🛡️ **反爬细节内置**：验证码自动重试（递增等待）、随机频控、UA 轮换、代理支持、空响应诊断
- 📊 **开箱即用的 Excel**：统一列名、正文字数、图片数量、评分排序
- 📦 **一键安装**：`python install.py` 自动建虚拟环境、装依赖、下载上游项目、离线自检
- 🚫 **上游项目运行时获取**：不随仓库分发第三方代码，许可证边界干净（详见文末）

---

## 🚀 快速开始

### 1. 克隆并安装

```bash
git clone https://github.com/wagagahahaha/article-harvester.git
cd article-harvester
python install.py
```

安装脚本会自动完成：建目录 → 下载两个上游开源项目（支持多渠道镜像加速）→ 创建 `.venv` 并装依赖 → 把技能写入 `~/.agents/skills/article-harvester/` → 跑离线自检。

> 环境要求：Python 3.9+，能联网。Windows / macOS / Linux 均可。

### 2. 体检

```bash
# Windows
harvest.cmd status
# macOS / Linux
./harvest status
# 或
python harvest.py status
```

看到全部 `[OK]` 即可使用。（可选）把项目目录加入 `PATH` 后就能直接敲 `harvest`。

---

## 📖 用法示例

### ① 给链接 → 直出结构化正文（最稳，推荐）

```bash
harvest extract "https://<文章分享链接>"
harvest extract URL1 URL2 URL3 --out ./my_out
harvest extract --links-file links.txt        # 每行一个链接，也支持 articles.json
```

输出：`articles.json` / `articles.md` / `articles.xlsx`（含标题、来源号、发布时间、链接、分段正文、字数、图片链接）。

### ② 关键词搜索（可一条龙取正文 + 评分排序）

```bash
harvest search "人工智能" --pages 3 --delay 5
harvest search "人工智能" --pages 3 --keywords "AI:2,大模型:1" --fetch 5
harvest auto "人工智能" --pages 3 --fetch 5 --keywords "AI:2,教育:1"
```

- `--keywords "词:权重,..."`：`得分 = Σ(关键词在标题+摘要出现次数 × 权重)`，按得分降序
- `--fetch N`：自动对前 N 条结果提取全文（搜索 + 正文一步到位）
- `--proxy http://127.0.0.1:7890`：搜索接口返回空/被封时挂代理
- ⚠️ 搜索是**关键词级覆盖**，不是某来源号 100% 历史；也**拿不到阅读量/点赞**

### ③ 本地客户端路线（要阅读量/点赞/评论/全量历史）

> 需要 Windows + 已登录的桌面客户端 + Fiddler Classic（信任其 CA 证书）。凭证几分钟过期，每次现场抓。

```bash
# 1. 取来源号主页链接（给任意一篇该号文章链接即可）
harvest local mainlink --article-url "https://<文章分享链接>"

# 2. 在客户端打开主页链接；在 Fiddler 找对应文章域名、含 action=getmsg 的请求，
#    Ctrl+U 复制整条链接，然后：
harvest local list --token "<粘贴的链接>" --pages 0

# 3. 下载正文（无需凭证）
harvest local content --nickname "<来源号名>" --save-img

# 4. 重新抓一次最新链接后取阅读/点赞/评论等详情
harvest local details --token "<新链接>"

# 5. 合并为统一采集表
harvest merge --nickname "<来源号名>" --out "统一采集表.xlsx"
```

合并表列：`来源号, 标题, 发布时间, 直连链接, 阅读量, 点赞数, 转发数, 在看数, 评论数, 评论点赞数, 正文来源, 正文`。

### ④ 对已有结果重新评分排序

```bash
harvest rank articles.json --keywords "就业:3,考研:2,竞赛:1"
```

### ⑤ 离线自检

```bash
harvest selftest
```

---

## 🤖 作为 AI Agent 技能使用（OpenCode / WorkBuddy 等）

`install.py` 会自动把技能装到 `~/.agents/skills/article-harvester/SKILL.md`（同时写入项目内的 `.workbuddy/skills/`）。

装好后直接对 Agent 说人话即可：

- “把这篇分享链接提取成正文和表格：`https://...`”
- “搜一下‘人工智能’相关的文章，取前 5 篇全文，按 AI 权重排个序”
- “采集这个来源号的往期文章和阅读量，导出 Excel”

Agent 会按 `SKILL.md` 的决策表选路线、自动执行并把 Excel/Markdown 路径交给你，**全程零代码**。

---

## 🗂️ 项目结构

```
article-harvester/
├── harvest.py                    # 统一入口（extract / search / auto / rank / local / merge / status / selftest）
├── harvest.cmd / harvest         # Windows / Unix 启动脚本
├── install.py                    # 一键安装（venv + 依赖 + 上游项目 + 技能 + 自检）
└── harvester/
    ├── pipeline/
    │   ├── evolve.py             # 核心：extract / search / rank / 多格式导出
    │   ├── merge.py              # 合并详情表 + 全量正文 → 统一采集表.xlsx
    │   └── run_local.py          # 本地客户端采集的非交互命令行驱动
    ├── cloud/
    │   └── cloud_search.py       # 纯 requests 的云端关键词搜索（兼容保留）
    ├── skill/article-harvester/SKILL.md   # Agent 技能说明
    ├── upstream/                 # 运行时下载的上游项目（不随仓库分发）
    └── output/                   # 采集结果（按时间批次存放）
```

---

## ❓ 常见问题

**Q：`harvest search` 返回 0 条 / 提示响应为空？**
搜索接口在当前网络被拦截或触发反爬。换网络重试，或挂代理：`--proxy http://127.0.0.1:7890`；并调大 `--delay`。

**Q：`extract` 失败？**
文章可能已删除或需要验证。可加 `--proxy` 重试；失败详情会写入结果的 `error` 字段。

**Q：`local` 报凭证失效？**
凭证几分钟就过期，重新在 Fiddler 里抓一次最新的 `action=getmsg` 链接再跑。

**Q：上游项目下载失败？**
`install.py` 已内置 `gh-proxy.com` / `ghfast.top` / `ghproxy.net` 镜像与 `git clone` 回退。即使失败，`extract`、`search`、`evolve` 仍可正常使用（只有本地客户端/全量正文路线需要上游）。

**Q：不想每次敲 `harvest`？**
把项目目录加入 `PATH`；或让 AI Agent 通过技能直接调用。

---

## ⚖️ 合规声明与许可

- 本项目仅供 **个人学习与研究** 使用，请控制请求频率，**勿用于商业用途或大规模抓取**。
- 采集自己/已授权的内容最稳妥；采集他人内容涉及著作权，请勿转发全文、保留出处。
- 登录凭证 / Cookie 属于敏感信息：本项目不打印、不落盘、不外传。
- 本项目代码采用 **MIT License**。
- 运行时由 `install.py` 下载的两个第三方开源项目保留各自许可证（CC BY-NC-SA 4.0 非商用 / MIT），不随本仓库分发，详见各自上游仓库。

---

## ⭐ 支持一下

如果它对你有用：
1. 点个 **Star** ⭐
2. 提个 Issue 或 PR 一起改进
3. 分享给同样需要整理文章的朋友
