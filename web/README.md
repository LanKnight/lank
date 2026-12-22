# web/ —— lank 学习中心前端

本地交互式学习网页的静态前端：**无构建步骤、无外部 CDN 依赖**，由 `lank/web_server.py`（纯标准库 HTTP 服务）直接托管。

> 设计语言与视觉风格**对齐 lankhub**（`D:\aboutWork\assignment\lankhub`，只读参考，未改动其任何文件）。
> 为了保持 `lank web` 一条命令即可离线运行（不需要 npm / Next 构建），这里仍是原生 HTML/CSS/JS；
> 样式变量与组件形态与 lankhub 的 Tailwind 体系一一对应，合并时可平滑迁移（见文末映射表）。

## 文件

| 文件 | 作用 |
|------|------|
| `index.html` | 页面骨架：sticky 顶栏（品牌 + 七页导航 + GitHub/v0.3.0）、`#view` 主容器、页脚、弹窗/Toast 挂载点 |
| `styles.css` | 纸墨风格样式（设计变量、导航、卡片、Markdown、题库、轨迹时间轴、记忆面板、评测报告、代码弹窗、响应式） |
| `diagrams.js` | 16 个课程结构可视化（SVG / HTML）：项目骨架全貌（`project-skeleton`）、轨迹事件流（`trace-flow`）、ReAct 循环、三阶段状态机、工具循环、上下文预算、记忆分层、RAG 流水线、预算恢复、安全防线、API 韧性、评测闭环、协议地图、框架对照、全栈蓝图；支持步骤高亮与自动播放 |
| `app.js` | 单页应用逻辑：hash 路由、轻量安全 Markdown 渲染（含表格）、项目蓝图与步骤页（讲义跳过一级标题、保留首条导语）、**VS Code 风格代码编辑器**（Python 词法高亮、行号/当前行、minimap canvas、资源管理器、状态栏、Tab/Enter 自动缩进、Ctrl+/ 注释切换）、测试结果（逐条通过/未过 + 失败行下方「怎么改」提示，带已完成模块草稿联动）、项目 zip 导出、16 图交互（步骤/播放）、源码弹窗、八股进度（localStorage）、轨迹轮询、Toast |

## 代码编辑器（VS Code 风格，步骤页「动手补全代码」）

深色 IDE 卡片与纸墨页面形成对比，但保留 lankhub 的圆角/描边视觉语言；零构建纯 JS 实现（`app.js` 的 `IDE_*` 常量、`ideTokenizeLine` / `ideHighlightHtml` / `ideTreeHtml` / `bindIdeEditor`）：

- **外框**：标题栏（交通灯点 + `mini-lank — 文件路径`）、活动栏（资源管理器可点击折叠/展开侧栏，其余为界面演示图标）、资源管理器（`state.course.project.files` 生成目录树：当前文件高亮、骨架文件 `◇` 点击开只读源码弹窗、已完成模块 `✓`、其他模块点击跳转对应步骤）、状态栏（`main / 0 / 0` + `行 x, 列 y` / `空格: 4` / `UTF-8` / `LF` / `Python`）。
- **编辑区**：`textarea#codeEditor` 透明文字覆盖在 `<pre id="codeHighlight">` 高亮层上（字/行高/内边距严格一致，滚动同步，`wrap="off"`）；左侧行号 gutter（当前行高亮、随滚动平移）、当前行背景条、右侧 `<canvas id="codeMinimap">` 缩略图（按 token 上色 + 视口滑块，点击跳转滚动）。
- **高亮**：`ideTokenizeLine` 逐行词法分析（关键字/控制流关键字/内置名/函数定义与调用/类名/字符串与三引号多行串/注释/数字/装饰器/变量/运算符/括号），映射 VS Code Dark+ 配色（`#569cd6`、`#c586c0`、`#ce9178`、`#6a9955`、`#b5cea8`、`#dcdcaa`、`#4ec9b0`、`#9cdcfe`）。
- **快捷键**：`Tab`（选中多行时整块缩进）、`Enter` 自动缩进（`:` 结尾多缩进 4 空格）、`Ctrl/⌘ + /` 切换行注释、`Ctrl/⌘ + Enter` 运行隐藏测试、`Ctrl/⌘ + S` 提示草稿已自动保存。
- **状态同步**：输入即写入 `state.codeDrafts` 与 localStorage，并更新高亮/行号/缩略图/脏标记（`●`）；`重置` 恢复 starter 并刷新；`运行测试` 使用 `#runCodeLabel` 切换「运行中…」。
- **参考实现并排面板**：点击「参考实现」后在编辑区右侧展开只读对照面板（`.ide.ref-open #solutionBox`：标题 + 文件名 + 关闭 `×`，行号 gutter 粘性左对齐，复用同一套 Python 高亮，`ideParseCode` / `ideHighlightHtml`；`max-width: 420px / 40%` 全屏）；打开时隐藏 minimap；窄屏（≤720px）改为右侧浮层；`#showSolutionBtn` 文案在「参考实现 / 收起参考」间切换并置 `.on`。
- **全屏模式**：`#ideFullscreenBtn` → 全局 `setIdeFullscreen()` 把 `#ideShell` 挂到 `body` 并加 `.ide-fullscreen`（`position: fixed; inset: 0; z-index: 2000`，避开页面祖先 transform 对 fixed 的影响），同时把 `#codeResult` 移入 `.ide-main` 的 `.ide-status` 之前作为底部测试面板（深色 `.test-row` / `.code-pass` 样式，`max-height: 30vh`，`flex: 1` 编辑器自适应收缩）；Esc 或切路由（`navigate()` 清理游离节点）退出并把 `#codeShell`、`#codeResult` 归位到 `#levelCodeBlock`。

## 设计语言（对齐 lankhub）

参考来源（只读）：lankhub 的 `src/app/globals.css`、`src/components/layout/Navbar.tsx`、`Footer.tsx`、`src/components/blog/ArticleCard.tsx`、`BlogHeader.tsx`、`BlogTabs.tsx`、`src/components/ui/Toast.tsx`、`CodeBlock.tsx`。

| 维度 | lankhub | 本页面实现 |
|------|---------|-----------|
| 底色 | 纯白 `#ffffff`，次级 `#f6f6f6`，暖白 `#fbfaf8` | `--bg-primary / --bg-secondary / --bg-warm` |
| 墨色文字 | `#1a1510`（主）、`#5c554d`（次）、`#7d766d`（柔）、`#a3a3a3`（弱） | `--ink / --text-secondary / --text-soft / --text-muted` |
| 描边 | `#e8e8e8`（gray-200）、`#d9d9d9`（gray-300） | `--border-soft / --border-color` |
| 字体 | 宋体栈（Noto Serif SC → 思源宋体 → Songti/SimSun 兜底）+ 等宽代码 | `--serif / --mono`（Geist Mono / JetBrains Mono 优先） |
| 顶栏 | sticky 64px、白底 90% + 毛玻璃、底部细灰线、加粗墨色下划线 | `.topbar` / `.nav a.active::after` |
| 卡片 | 白底、1px 灰边、极小阴影；hover 边框变深 + 阴影加深（无大圆角） | `.concept-card / .panel / .q-card / .stage` |
| 按钮 | 主按钮墨黑底白字 `rounded-lg`；次按钮白底灰边 | `.btn.primary / .btn.ghost` |
| 标签 | `rounded-full` 浅灰底小字 | `.pill`（含 ok / warn / bad / info 低饱和水墨色） |
| 搜索/输入 | 圆角胶囊灰边，聚焦墨色描边 + 淡墨光晕 | `.mem-form` / `input,select,textarea:focus` |
| 代码块 | 深墨底 `#1a1510`、头部 `#2a241e`、暖白等宽字 | `.md pre`、`.ev-raw`、`.mem-context pre`、源码弹窗 `.modal` |
| Toast | 深色底白字、圆角、居中/右侧浮现 | `.toast`（success 左缘绿线、error 红底） |
| 点缀 | 朱红印章 `#9e2b25` | 首屏 `hero-seal` 印章「学」、链接/代码块 hover 强调 |
| 版式 | 内容居中列（`max-w-4xl` / 文章 `max-w-3xl`），标题居中 + 灰色副标题 | `.view` 1120px、`.page-head` 居中、`.md` 78ch 居中 |

## 视图与对应函数（`app.js`）

| 路由 | 视图函数 | 内容 |
|------|----------|------|
| `#/learn` | `viewLearn` → `renderCourseMap` | **搭建路线（首页）**：项目进度（已完成 x/15 步）、继续搭建 CTA、下载项目 zip、预览全部步骤与重置；**项目蓝图**（骨架文件与 14 个待补模块，标出所属步骤与状态，点击骨架看源码、点击模块进步骤）；5 个阶段 15 步路径图（已完成/当前步骤/可开始/未解锁） |
| `#/learn/<stepId>` | `viewStepPage` → `renderStepView` | **步骤页**：左侧「施工说明（本步产出 + 可读骨架文件 + 精简讲义：做什么 / 规则速查 / 一步步写 / 易错点）→ 它在项目里的位置（结构可视化，收尾步含 2 个图）→ 动手补全代码（精简题面、隐藏测试名、提示、带分步 TODO 的 starter、编辑器 / 运行测试 / 参考实现；失败行下方直接显示「怎么改」）→ 面试怎么问（折叠八股题 + 延伸）」；右侧目标卡片（目标文件、隐藏测试状态、完成这一步、下一步） |
| `#/concepts`、`#/concepts/<slug>` | `viewConcepts` | 概念卡网格 / 概念卡正文（Markdown 渲染 + 关联源码弹窗 + 上一篇/下一篇） |
| `#/quiz` | `viewQuiz` | 59 题八股自测：概念过滤、状态筛选（全部/未作答/需复习/已掌握）、展开答案与得分点/源码/来源、本机进度 |
| `#/runs`、`#/runs/<id>` | `viewRuns` | 发起实验任务（独立工作目录、自动确认、轮询刷新）、历史 run 列表、事件时间轴（过滤、展开原始 JSON） |
| `#/memory` | `viewMemory` | 输入查询 → 各分区候选与分数构成、入选原因、最终注入上下文 |
| `#/eval` | `viewEval` | 评测集概览、最近一次报告（通过率/tokens/耗时/逐任务断言）、与上次对比 |
| `#/career` | `viewCareer` | 求职指南（目录跳转 + 全文复制） |

辅助：`renderMarkdown`（标题/列表嵌套/引用/代码块/行内格式/链接，全部先转义 HTML）、`openCodeModal`（`/api/code` 片段查看）、`copyText`、`toast`、`api`。

## 后端接口（`lank/web_server.py`）

- `GET /api/overview`、`/api/concepts`、`/api/concepts/<slug>`、`/api/quiz`、`/api/sources`、`/api/career`
- `GET /api/code?path=&start=&end=`（仓库内文本文件片段，路径边界校验 + 扩展名白名单 + 大小上限）
- `GET /api/runs?limit=`、`/api/runs/<id>`；`POST /api/runs/start`（后台单任务、隔离工作目录 `~/.lank/web_workspaces/<run_id>/`）
- `GET /api/memory/explain?q=&top_k=`
- `GET /api/eval/reports`
- `GET /api/course`、`GET /api/course/steps/<id>`（兼容旧 `/api/course/levels/<id>`）、`GET /api/course/scaffold?path=`（骨架只读文件）、`GET /api/exercises/<id>/solution`、`POST /api/code/run`（`{exercise_id, code, files?}`：把骨架 + 参考实现 + 用户已完成步骤的草稿 + 本次代码组装到临时项目目录，子进程导入目标模块逐条执行隐藏测试，返回 `results[] = {name, ok, detail, hint}`（失败时 `hint` 为中文修改提示）；拦截外部进程/网络/动态执行与危险系统调用，超时默认 10 秒）、`POST /api/project/export`（`{files?}` → `mini-lank.zip`，未完成模块用参考实现补齐并附 `PROGRESS.md`）

> 进度与草稿：项目进度 `lank.course.progress.v2`（`{steps, code, previewAll}`）、代码草稿 `lank.course.drafts.v2`、八股掌握度 `lank.quiz.progress.v1`，均只保存在浏览器 localStorage；代码步骤「完成这一步」需隐藏测试全部通过，收尾步骤读完即可。测试与导出只带上「已完成步骤」的草稿（其余模块用参考实现补齐），保证后续步骤不会因未完成的草稿被卡住。

## 合并到 lankhub 的映射建议（后续由你手动完成）

lankhub 技术栈：Next.js 16（App Router）+ React 19 + TypeScript + Tailwind 4 + `@tailwindcss/typography` + lucide-react + Prisma 7 / SQLite + Auth.js v5。

1. **路由与入口**：新增 `/learn` 路由组（`src/app/learn/page.tsx`、`concepts/[slug]/page.tsx`、`quiz/page.tsx`、`runs/page.tsx` 等），或合并为带 Tab 的单页；导航项加入 `Navbar.tsx` 的 `navLinks`。
2. **组件拆分**：`BuildRoadmap` / `ProjectBlueprint` / `StagePath` / `StepCard` / `StepPage`（施工说明 + 位置图 + 代码任务）、`DiagramViewer`（按 `step.diagram` + `extra_diagrams` 渲染 16 个图，可把 diagrams.js 迁为客户端组件或预渲染为 SVG）、`CodePlayground`（编辑器 + `POST /api/learn/exercises/[id]/run` + 测试结果）、`StepGoalCard`、`ConceptCard`、`ConceptArticle`（复用 lankhub 的 prose 排版/目录）、`QuizCard`、`RunTimeline`、`MemoryPanel`、`EvalReport`、`CareerArticle`、`CodeModal`、`Toast`（可复用 lankhub 已有 `ToastProvider` 与 `CopyButton`）。
3. **样式**：`styles.css` 的 CSS 变量与 lankhub `globals.css` 中的 `--bg-primary / --text-primary / --text-secondary / --border-color` 同名，可直接复用；Tailwind 对照：卡片 `bg-white border border-gray-200 shadow-sm hover:border-gray-400 hover:shadow-md`，主按钮 `bg-gray-900 text-white rounded-lg hover:bg-gray-700`，标签 `rounded-full bg-gray-100 text-gray-600 text-xs`，代码块 `bg-[#1a1510] border-[#2a241e] text-[#f2efe8]`，正文 `prose prose-gray` / 宋体栈。
4. **数据层**：内容（`content/`，含 `course/curriculum.json`、`course/project/` 骨架与 `lessons/`、`exercises.json`）可直接打包为服务端模块/JSON 读取，或导入 Prisma（步骤 / 骨架文件 / 题目 / 用户进度与代码草稿）；轨迹与评测报告读取 `~/.lank/runs`、`~/.lank/evals` 或由 lank 提供本地 sidecar/SSE 服务；项目进度、八股掌握度与代码草稿从 `localStorage` 改为按用户存 Prisma；代码练习需要服务端执行沙箱（独立容器/进程）与题目版本化；项目导出可按用户草稿生成 zip 提供下载。
5. **实验任务**：原型为本机 `AutoInteraction` + 独立工作目录；上线需任务队列/并发限制、API Key 托管、容器/沙箱隔离与鉴权。
6. **本次约束**：`D:\aboutWork\assignment\lankhub` 全程只读，无任何改动。
