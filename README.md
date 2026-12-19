
# 豚豚 ONE · T02 · #15 · 派给最合适的几个豚豚

> 只邀请可能顺路的同学；逐轮展示为什么先问这个人，区分演练与双方亲自确认的正式订单。

## 一、评委速览

| 检查项 | 状态 | 说明 |
| --- | --- | --- |
| 📱 手机适配 | ✅ 达标 | 已声明 viewport，各模块 CSS 提供响应式断点；320–1360 宽无横向溢出，390 宽通过巡检 |
| 🌗 白色 / 深色双主题 | ✅ 达标 | `theme.css` + `theme.js`：右下角圆形按钮切换，首次跟随 `prefers-color-scheme`，`localStorage` 记忆 |
| 🐙 提交到 GitHub | ✅ 达标 | 即本仓库（公开），已同步豚豚ONE 新版源码 |
| 🧾 代码管理 | ✅ 达标 | Git 历史完整；另有统一仓库 `TuntunONE-SAIG-T02`（含七版）与本地 `TuntunONE.bundle` |
| 🤖 AI 模型声明 | ✅ 已写明 | 意图解析**默认离线规则引擎**；可选 DeepSeek（`deepseek-flash`，配置 `DEEPSEEK_API_KEY` 才启用，只发当前求助/订单文本）；未用其他第三方模型 |
| 🖥️ 前后端分离 | ⚠️ 同进程 | Python + FastAPI 单进程同时提供 `/api/*` JSON 接口与静态页面（原生 HTML/CSS/JS），**未拆分独立前端服务** |
| 🗄️ 数据库 | ✅ 达标 | SQLite：`%LOCALAPPDATA%\TuntunONE\15\demo.sqlite3`（或 `plus.sqlite3`），可用 `TUNTUN_ONE_DATA` 指定目录 |
| 🎬 演示视频 | ⚠️ 无独立视频 | 每个版本目录另附 5 张实拍截图 `01.png`–`05.png`、一页说明与 `验收记录.txt`；`00-本机体验.cmd` 可当场运行 |

## 二、项目亮点

- **十单作战板 + 解释卡**（本版差异化创新）：十题演练逐轮并列展示候选人四维得分与排序理由，一眼看出为什么先问这个人。
- 区分「演练」与「双方亲自确认的正式订单」。
- 离线可用；可选 DeepSeek 只做候选解析。
- 同套代码覆盖七版（完整版 + #11–#16）。

## 三、文件清单与说明

| 文件 / 目录 | 说明 |
| --- | --- |
| `README.md` | 本文件 + 原说明 |
| `index.html` | 单页入口（引入 `app.css`、`theme.css`、`theme.js` 等） |
| `app.css` / `app.js` | 主界面样式与交互逻辑（导航、服务入口、账本） |
| `one.css` / `one.js` | 本版差异化界面与逻辑 |
| `theme.css` / `theme.js` | 浅色 / 深色双主题（右下角按钮，`localStorage` 记忆，跟随系统） |
| `icons.js` | 内联 SVG 图标集 |
| `edition.json` | 版本元数据（本版编号 / 名称） |
| `classmates.json` | 虚构同学档案（演示数据） |
| `campus.svg` / `tuntun.svg` / `diary-pet.svg` | 校园与吉祥物插图 |
| `plus.html` / `plus.js` / `plus.css` | 多用户账号版页面（登录 / 账号） |
| `server.py` | FastAPI 入口：同进程提供 `/api/*` JSON 接口与静态页面 |
| `accounts.py` / `editions.py` | 账号会话 / 版本开关 |
| 业务模块 `*.py` | `guard.py` 授权守护、`dispatch.py` 智能派单、`credit.py` 互评信用、`escrow.py` 积分担保、`diary.py` 豚豚日记、`match_one.py` / `intent_model.py` / `language_one.py` 意图理解、`deepseek_one.py` 可选 DeepSeek 适配、`privacy_assistant.py` / `privacy_fields.py` 隐私检查、`pilot_*` / `enterprise.py` / `meeting_*` / `user_model.py` / `rooms.py` / `visitor_*` 通用模块 |
| 测试 `test_*.py` | 13 个单元测试（`test_credit.py`、`test_editions.py`、`test_enterprise.py`、`test_pilot.py`、`test_dispatch_one.py` 等） |
| `launcher_one.py` / `manage.py` / `build_one.py` | 启动器 / 管理脚本 / 打包脚本 |
| `00-本机体验.cmd`、`01-多用户账号版.cmd`、`15-智能派单.cmd` | Windows 启动入口 |
| `Dockerfile` / `compose.yaml` / `Caddyfile` / `.env.example` | 部署配置 |
| `requirements*.txt`、`lucide-license.txt`、`*.md`（`credit.md` 等） | 依赖清单、第三方许可与模块说明 |
| `menu.png`、`rice.png`、`rider.png` 等 | 演示图片素材 |

---

<!-- ===== 以下为原 README 正文 ===== -->

# 豚豚 ONE · T02 · #15 · 派给最合适的几个豚豚

只邀请可能顺路的同学。逐轮展示为什么先问这个人，区分演练与双方亲自确认的正式订单。

**本版差异化创新**：新增「十单作战板 + 解释卡」：十题演练逐轮并列展示候选人的四维得分与排序理由，一眼看出为什么先问这个人。

**深浅双主题**：界面支持浅色 / 深色两套主题。右下角圆形按钮一键切换（首次访问跟随系统偏好），选择仅保存在本机浏览器 localStorage，不改变业务数据与状态机。

## 运行

- Windows x64：双击本包内的 `TuntunONE.exe`；浏览器会打开 http://127.0.0.1:8215/#home 。保持控制台运行，按 Ctrl+C 停止；端口占用可追加 --port 9021。程序无需 Python 或其他项目文件夹。
- 入口：首页或「全部服务」。手机宽度可在浏览器设备模式中查看；本机体验只监听 127.0.0.1。界面使用虚构档案、地点和虚拟积分，不接入商家、真实收付款或 GPS。
- 体验库默认身份为小满，点右上角切换。普通标签页共享登录；若多人同屏，请用 Chrome、Edge 和独立隐私窗口。云朵是演示管理员。新手演练请使用新空库。
- 如需单独注册：运行 TuntunONE.exe --accounts 后访问 http://127.0.0.1:8315/ 。注册虚构账号；不同浏览器可互加好友。接单方需在接单大厅打开接单偏好。 不与体验库互通。
- 数据：%LOCALAPPDATA%\TuntunONE\15\ 下的 demo.sqlite3 或 plus.sqlite3。启动前可指定 TUNTUN_ONE_DATA 为新目录，程序在其中创建 15 子目录。更换端口不会重置账本。

## 五分钟演示

1. **准备十条求助**：先看虚构同学的出发点与空闲时间，在十题演练中每行填一条，或点「填入样例」。演练不冻结积分。
2. **核对候选**：展开任一轮。路线、时间、意愿、互助信用分别占 35%、25%、25%、15%，核对分项得分与是否通过预审。
3. **看轮次与回执**：每轮至多三人，无人接再扩大，有人接即停止。下载 JSON；十题未全部接单时不显示通过均值。
4. **实单计轮**：另开批次并正式发单，按邀请切换接单人提议，小满确认后才计入。只纳入开始后本人前十单，不用模拟回执代签。

## 开发与复测

在包含 launcher_one.py 的源码目录中执行（Python 3.11+，推荐 3.12；在独立虚拟环境安装依赖）：

~~~powershell
python -m pip install -r requirements.txt
python -B -X utf8 launcher_one.py
# 结束体验后，安装以下测试依赖。已有 Chrome 或 Edge 时可跳过 chromium 安装。
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -B -X utf8 -W ignore -m unittest discover -q
python -B -X utf8 qa_edition.py --capture ../复测
# Windows 重新构建：输出到源码的上级目录，建议在另一个副本中构建
python -m pip install -r requirements-build.txt
python -B -X utf8 build_one.py
~~~

- 代码仓库：在交付目录可执行 git clone ./TuntunONE.bundle local-src。源码目录也可直接打开。仓库不含数据库、登录会话或个人模型密钥。
- edition.json 的 id 为「15」，随程序打包。editions.py 和 suite.py 在服务端选择功能与允许的写操作。界面由 plus.js、market.js 和各业务模块呈现。账户、事务及模拟用户逻辑由本包自带；测试只用独立临时库。
- 本版使用 Python / FastAPI / SQLite 与原生 HTML、CSS、JS，前后端同进程部署（FastAPI 同时提供 JSON 接口与静态页面），数据存放在本机 SQLite。**AI 模型说明**：意图解析默认使用离线规则引擎；可选接入 DeepSeek（模型 deepseek-flash，接口 api.deepseek.com），只有配置环境变量 DEEPSEEK_API_KEY 后才会启用，且仅发送当前求助/订单文本，不发送账号、位置或日志，未配置时全程离线。未使用其他第三方大模型。**准确率自测**：规则引擎在 #12 内置 15 条套话自检中 15/15 拒答（见验收记录）；对可选 DeepSeek 模型未做准确率评测，其输出仅作候选解析，关键信息仍须本人确认与授权，不以自动判断替代本人授权。提供的源码基于原有豚豚 ONE 工程。
- 设计参考：[mpvue-meituan 的分类和订单流程](https://github.com/guangqiang-liu/mpvue-meituan) 与 [vue-meituan 的点单交互](https://github.com/redsanjin-1/vue-meituan)，未引用其代码、抓包数据或品牌素材。图标许可见 lucide-license.txt。 豚豚形象仅用于本题演示。
