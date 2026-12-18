---
name: article-harvester
description: 文章采集统一入口（链接直出正文 / 关键词搜索 / 本地客户端互动数据 / 统一Excel合并）。当用户要"抓文章""提取正文""采集阅读量点赞评论""搜某来源号文章""把文章链接整理成文档/表格"时使用。所有操作由 agent 调用 `harvest` 命令完成，用户零代码。
---

# 文章采集器 · 统一入口（harvest）

> 一句话：**任何文章采集需求，先想 `harvest` 命令**。
> 命令入口：项目根目录下的 `harvest`（Linux/macOS）或 `harvest.cmd`（Windows）；已加入 PATH 时可简写 `harvest`，否则用 `python harvest.py`。
> 环境目录：`<安装目录>/harvester/`（`pipeline/`、`cloud/`、`upstream/`、`.venv/`、`output/`）。
> 结果统一落在 `<安装目录>/harvester/output/<日期时间>-<主题>/`，同时生成 `articles.json / articles.md / articles.xlsx`。

## 〇、三条路线怎么选（先判断，别乱用）

| 用户手里有什么 / 想要什么 | 用哪个 | 需要人工吗 |
|---|---|---|
| 一条或多条文章链接 → 要正文/标题/时间/图片（最稳） | `harvest extract` | 不需要，免凭证 |
| 只有关键词或来源号名 → 想搜相关文章，最好连正文一起拿 | `harvest search ... --fetch N` | 不需要（受搜索接口反爬/网络限制） |
| 要**指定来源号全部历史文章** + **阅读量/点赞/在看/转发/评论数** | `harvest local ...` → `harvest merge` | 需要：用户要在本地客户端 + 抓包工具配合抓一次凭证 |

融合关系：`search` 先走关键词搜索（验证码重试+代理+随机频控+空响应诊断+关键词评分），再用 `--fetch N` 把前 N 条自动走 `extract` 取全文 → 一条命令拿到「搜索+正文+Excel」。

## 一、最稳路线：链接直出正文（无需凭证）
```bash
harvest extract "https://<文章链接>"
harvest extract URL1 URL2 URL3 --out "C:/某个目录" --format all
harvest extract --links-file links.txt        # txt 每行一个链接，或 articles.json
```
- 每条输出：标题 / 来源号 / 时间 / 分段正文 `texts` / 图片 `images`，写入 json+md+xlsx。
- `--proxy http://127.0.0.1:7890`：正文页打不开时挂代理。
- `--delay 1.5`：多条链接之间的礼貌间隔。

## 二、关键词搜索（免凭证，关键词级覆盖）
```bash
harvest search "人工智能" --pages 3 --delay 5
harvest search "人工智能" --pages 3 --keywords "AI:2,大模型:1" --fetch 5
harvest auto "人工智能" --pages 3 --fetch 5 --keywords "AI:2,教育:1"   # 别名，默认 --fetch 5
```
- `--keywords "词:权重,词:权重"`：按关键词在标题+摘要出现次数×权重评分排序（字面匹配，不做语义）。
- `--fetch N`：对前 N 条自动取全文并写进正文列（一条龙）。
- `--proxy http://127.0.0.1:7890`：搜索接口封 IP / 返回空时用。
- `--captcha-retry 2`：验证码自动重试次数（递增等待）。
- ⚠️ 边界：搜索是关键词级覆盖，**不是单号 100% 全量**；**没有阅读量/点赞/评论**。
- ⚠️ 若得到 HTTP 200 空响应（被网络/代理拦截）：换网络或挂 `--proxy` 重试，不要反复硬刷。

## 三、本地客户端路线（数据最全，含互动数据；需用户配合抓凭证）
前置：Windows + **本地客户端已登录** + **Fiddler Classic 已装并信任 CA 证书**。凭证几分钟过期，每次都要现场抓。

1) 取来源号主页链接（无需凭证）：用户给该号任意一篇文章链接
```bash
harvest local mainlink --article-url "https://<文章链接>"
```
2) 取文章列表（需人工抓一次）：引导用户在本地客户端打开上一步的主页链接 → 在 Fiddler 找对应文章域名的 `action=getmsg` 请求 → Ctrl+U 复制整条链接 → 粘贴到对话里 → agent 运行：
```bash
harvest local list --token "<用户粘贴的链接>" --pages 0
```
（`--pages 0` = 全部；也可 `2-5`）。输出在 `harvester/upstream/account-source/all_data/.../文章列表 (article_list).xlsx`。
3) 下载正文（无需凭证，自动跑）：
```bash
harvest local content --nickname "<来源号名>" --save-img
```
4) 取阅读/点赞/评论（需重新抓一次最新链接，旧凭证可能失效）：
```bash
harvest local details --token "<新链接>"
```
→ `文章详情 (article_detiles).xlsx`。
5) 合并成统一表：
```bash
harvest merge --nickname "<来源号名>" --out "C:/.../统一采集表.xlsx"
# 若跑了全量正文包：harvest merge --nickname "<名>" --md-dir "<全量正文输出目录>" --out ...
```
输出列：来源号, 标题, 发布时间, 直连链接, 阅读量, 点赞数, 转发数, 在看数, 评论数, 评论点赞数, 正文来源, 正文。
（可选全量正文工具：`harvester/upstream/fulltext-source/scripts/` 下的批量下载脚本，会起 mitmproxy 等用户在本地客户端打开剪贴板链接；用完务必关系统代理。）

## 四、辅助
```bash
harvest rank articles.json --keywords "AI:2,教育:1"
harvest status       # 环境体检（依赖/上游是否就位）
harvest selftest     # 离线自检，不依赖网络
```

## 五、排错速查
- **搜索返回空（HTTP 200 空体）**：网络/代理拦截或频控 → 换网络/稍后再试/挂 `--proxy`；不要在原地猛刷。
- **凭证失效/返回空**：凭证几分钟过期 → 重新走步骤 2 抓最新的 `getmsg` 链接。
- **列表只拿到部分**：加大 `--pages` 或分段（1-5、6-10）多次跑。
- **Fiddler 抓不到 / mitmproxy 抓不到**：确认本地客户端走系统代理、CA 证书已信任。
- **跑完忘关代理**：务必关闭系统代理，否则客户端/浏览器异常。
- **extract 失败**：文章可能被删/需验证；换网络或挂 `--proxy` 重试；`error` 字段会写明原因。
- **需要重建环境**：重新运行 `python install.py` 即可。

## 六、合规红线
- 仅限个人学习研究，勿商用、勿大批量抓取、控速。
- 抓自己/已授权的来源号最稳妥；抓他人内容涉及著作权，勿转发全文、保留出处。
- 登录凭证/Cookie 属敏感信息：不打印、不写入文件、不外传。
- 上游开源项目保留各自许可证（CC BY-NC-SA 4.0 非商用 / MIT）。
