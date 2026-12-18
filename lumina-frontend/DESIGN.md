# Lumina Design State v2 — "Studio Indigo"

> This file is the persistent source of truth for Lumina's UI design.
> The frontend design skill reads this before every UI task.
> Update this file when design tokens, patterns, or principles change.

## Brand Identity

- **Name**: Studio Indigo
- 平台名称由开发和生产配置中的 `VITE_APP_TITLE` 提供。
- **Primary**: Indigo `#4f46e5` (Tailwind Indigo-600) — professional, trustworthy, modern
- **Accent**: Indigo `#6366f1` (Indigo-500, same family — NO separate warm accent)
- **Philosophy**: 企业级、克制、专业。参考 Linear / Notion 的设计语言——单一品牌色 + 中性灰 + 语义色。
- **Themes**: 亮色默认（`#ffffff` 基底）+ 暗色可选（`<html class="dark">` 切换）

## Migration Notes (v1 → v2)

| 维度 | v1 "Luminous" | v2 "Studio Indigo" |
|---|---|---|
| 主色 | 紫 #7c3aed × 琥珀 #f59e0b | 靛蓝 #4f46e5 单色 |
| 辅色 | 琥珀到处用 | 无独立辅色，靛蓝同系 |
| 渐变 | 到处双色渐变 | 仅 logo，其余纯色 |
| 发光 glow | 大量 0 0 20px | **全砍**，改 focus ring 0 0 0 3px |
| 主题 | 暗色唯一 | **亮色默认 + 暗色可切** |
| 组件 | EP 原子 + 1800 行覆盖 | `Lum*` 业务组件封装（Phase 2） |

## Color System

### Brand Colors (Tailwind Indigo)
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-primary` | `#4f46e5` | Buttons, links, active states, focus |
| `--lumina-primary-light` | `#818cf8` | Hover accents |
| `--lumina-primary-dark` | `#3730a3` | Pressed states |
| `--lumina-accent` | `#6366f1` | Secondary brand (same family) |

### Semantic Colors (亮暗通用)
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-success` | `#10b981` | Success messages, completed status |
| `--lumina-warning` | `#f59e0b` | Warnings, pending status |
| `--lumina-danger` | `#ef4444` | Errors, delete actions |
| `--lumina-info` | `#3b82f6` | Info messages |

### Surface Palette — 亮色（默认 `:root`）
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-bg-base` | `#ffffff` | Page background |
| `--lumina-bg-elevated` | `#f8fafc` | Panels, sidebar, header |
| `--lumina-bg-card` | `#ffffff` | Cards |
| `--lumina-bg-input` | `#ffffff` | Input fields |
| `--lumina-bg-hover` | `rgba(0,0,0,0.03)` | Hover overlay |
| `--lumina-bg-active` | `rgba(79,70,229,0.06)` | Active/selected |

### Surface Palette — 暗色（`.dark` 覆盖）
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-bg-base` | `#0f172a` | Page background |
| `--lumina-bg-elevated` | `#1e293b` | Panels, sidebar |
| `--lumina-bg-card` | `#1e293b` | Cards |
| `--lumina-bg-hover` | `rgba(255,255,255,0.04)` | Hover overlay |

### Text Hierarchy — 亮色
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-text-primary` | `#0f172a` | Headlines |
| `--lumina-text-regular` | `#334155` | Body text |
| `--lumina-text-secondary` | `#64748b` | Labels |
| `--lumina-text-muted` | `#94a3b8` | Placeholders |
| `--lumina-text-on-brand` | `#ffffff` | 白字印在 primary/success/warning/danger 等饱和背景上（亮暗通用，**勿用 text-inverse**——暗色下变深色会丢对比度） |

### Border — 亮色
| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-border` | `#e2e8f0` | Default borders |
| `--lumina-border-light` | `#f1f5f9` | Subtle dividers |
| `--lumina-border-hover` | `#4f46e5` | Hover/focus borders |

## Typography

| Role | Font | Weight |
|------|------|--------|
| Display (titles) | Outfit | 600-700 |
| Body | IBM Plex Sans | 400-500 |
| Code/Mono | JetBrains Mono | 400 |

## Spacing Scale

4px (xs) → 8px (sm) → 16px (md) → 24px (lg) → 32px (xl) → 48px (2xl) → 64px (3xl)

## Motion

| Token | Duration | Usage |
|-------|----------|-------|
| `--lumina-transition-fast` | 150ms | Hover, toggle |
| `--lumina-transition-base` | 200ms | Card transitions |
| `--lumina-transition-slow` | 350ms | Page transitions |

Easing: `cubic-bezier(0.4, 0, 0.2, 1)` for all transitions.

## Shadow System (企业级 elevation — 去 glow)

| Token | Value | Usage |
|-------|-------|-------|
| `--lumina-shadow-sm` | `0 1px 2px rgba(0,0,0,0.05)` | Subtle elevation |
| `--lumina-shadow-md` | `0 4px 12px rgba(0,0,0,0.08)` | Cards, dropdowns |
| `--lumina-shadow-lg` | `0 8px 24px rgba(0,0,0,0.12)` | Modals |
| `--lumina-shadow-glow` | `0 0 0 3px rgba(79,70,229,0.12)` | Focus ring (NOT glow) |

## Theme Switching

- **默认**: 亮色（`:root` 定义所有 token）
- **暗色**: `<html class="dark">` 触发 `.dark` 选择器覆盖 token
- **切换**: `appStore.toggleTheme()` → `document.documentElement.classList.toggle('dark')`
- **持久化**: `localStorage('lumina-app')` via pinia-persist
- **初始化**: `main.ts` → `useAppStore().initTheme()` 在 mount 前应用
- **EP 暗色**: `element-plus/theme-chalk/dark/css-vars.css` 已引入

## Layout Architecture (方案 A — Flex)

- `#app { display: flex; height: 100vh; overflow: hidden }`
- `.lumina-layout { display: flex }` — Sidebar + Main 横向 flex
- `.main-container { flex: 1; min-width: 0 }` — 关键：允许收缩
- Header `position: sticky; top: 0`
- Sidebar `flex-shrink: 0; width: 220px/64px`
- **不用 fixed + margin-left 补偿**

## Component Patterns

### Sidebar
- 背景: `var(--lumina-bg-elevated)` 纯色（去渐变）
- Active indicator: 3px 左侧竖条 `var(--lumina-primary)`
- Collapse to 64px

### Header
- 背景: `var(--lumina-bg-base)` 纯色 + 1px border-bottom
- 主题切换按钮（Sun/Moon 图标）
- 语言切换 segmented button

### Tables
- Action column: 前 2 个高频按钮 + `el-dropdown` 折叠其余
- `overflow-x: auto` on page-content

### Buttons (v2 — 纯色企业级)
- Primary: `background: var(--lumina-primary)` 纯色，hover 变 `--lumina-primary-dark`
- **去渐变、去微光伪元素、去 glow shadow、去 translateY**

### 账号密码登录

- 默认只显示用户名和密码输入框。密码框下方的“切换租户”可展开租户 ID 输入框，初始值为 `0`。收起或留空时使用租户 `0`。

### 登录后模块选择

- 模块卡片使用原生按钮，整张卡片支持键盘聚焦和激活。图标、标题和简短说明帮助用户识别入口。
- 多个模块用双列表现，窄屏切换为单列。只有一个可用模块时直接进入。
- 权限加载期间展示状态，查询失败时提供重试，无可用模块时提供退出登录入口。

### Lumina 首页

- 超级管理员、系统管理员和租户管理员可在侧栏和面包屑中看到仪表盘。其他账号进入 Lumina 或直接访问 `/` 时打开个人中心，保留已授权的菜单和财富工作台入口。

### 系统管理分配弹窗

- 打开时读取分配详情，加载期间禁用保存，查询失败时可刷新。权限树按实际分配独立勾选并展开对应分支，用户角色在多选框内以标签显示。

## Implemented Components (Phase 2 ✅)

| Component | Purpose | Usage |
|-----------|---------|-------|
| `LumTablePanel` | 搜索表单 + 表格 + 分页组合 | 配置式 searchFields + default slot 表格列 |
| `LumFormDialog` | 表单对话框标准封装 | v-model + rules + auto validate |
| `LumStatCard` | 统计卡片（Dashboard） | icon + label + value + 5 色变体 |
| `LumSearchInput` | 搜索输入（防抖 + icon） | v-model + @search |
| `LumEmptyState` | 空状态 | icon + description + action slot |

使用方式：`import { LumTablePanel, type SearchField } from '@/components/common'`

### LumTablePanel 迁移模式
- 标准 CRUD 页面：searchFields 配置式 + 表格列 default slot
- 无分页：不传 `:pagination` prop
- 特殊控件（auto-refresh/input-number）：放 `toolbar-right` slot
- 迁移 7 个页面：agent/prompt/workflow/task + system/tenant/role/user

## Responsive

- **断点**：`sm:640 / md:768 / lg:1024`（mixins.scss `$breakpoints`）
- **scss 文件**：用 `@include respond-below('md')` / `respond-below('sm')`
- **css 文件**（`<style scoped>` 无 lang）：直接写 `@media (max-width: 767px)`（md-1）/ `@media (max-width: 639px)`（sm-1）
- **必断点**：任何含固定宽度面板（≥200px）或 ≥3 列 grid 的组件，必须有 `respond-below('md')` 退化方案
- **窄屏 dialog**：el-dialog 默认 `max-width: calc(100% - 30px)` 会自动收缩，固定 px width 在窄屏不溢出，无需特殊处理

## What NOT to Do

- ❌ Hardcode hex colors in `.vue` files — use `var(--lumina-*)`
- ❌ Use `transition: all` — use `@include transition-colors()` mixin
- ❌ Use `position: fixed` for Header/Sidebar — use flex
- ❌ Use `box-shadow: 0 0 20px` glow — use elevation shadow or focus ring
- ❌ Use gradient backgrounds on buttons — use solid colors
- ❌ Define scoped `:root` token overrides in page components
- ❌ Stack `overflow: hidden` on multiple ancestors
- ❌ Put 6+ buttons in a table action column — use `el-dropdown`
- ❌ Mix font families — stick to Outfit/IBM Plex/JetBrains Mono
- ❌ Use `z-index: 9999` — use `--lumina-z-*` scale
- ❌ Use `var(--lumina-text-inverse)` for text on saturated brand/semantic backgrounds — use `--lumina-text-on-brand`（inverse 在暗色下变深色，丢对比度）
- ❌ Use `var(--lumina-bg-secondary, #f5f7fa)` —— **该 token 不存在**，永远回退浅色。用 `--lumina-bg-elevated`
- ❌ Hardcode `rgba(15,23,42,*)` / `rgba(51,65,85,*)`（slate 暗色）—— 暗色残留，用 `--lumina-bg-mask` / `--lumina-border-light`

## 财富工作台

`/wealth-advisor/` 使用独立全屏布局，沿用 Lumina 主题和认证。顶栏的 Tab 紧接品牌靠左排列，操作按钮靠右。768px 及以下用靠左的下拉菜单切换功能。系统要求减少动态效果时，停用入场、平滑滚动和逐字播放，仍实时显示服务端增量。

「工作台」沿用 `agent` 路由参数与权限。首页采用纯色底，居中提问区最宽 820px，功能区最宽 1080px。已有功能与顶栏共用授权列表，突出个股分析入口。快捷问题先填入输入框，试用卡插入可移除的 @引用。900px 及以下试用卡改为单列。

进入对话后，顶部提供返回首页和定位最新消息的操作，底部保留追问框，两者最宽 880px。中间消息区最宽 860px，用户问题靠右，回答卡按身份、正文和操作分区。表格在卡内横向滚动，来源与风险提示单独标示。超过 1200 字符的回答在生成结束后默认折叠。出错时保留已生成正文并提供重试。其他问答场景保留网格背景、448px 场景卡片和 856px 对话区。

工作台、财富智库等共用问答卡遵循《慧投 · AI 回复前端展示规范 V1.1》。由前端识别 Markdown 和结构化块，使用 Vue 节点渲染，HTML 片段按文本展示。颜色、字号、间距和圆角统一使用 `answer.scss` 的 `--ai-*` 变量。标题最多三级，列表最多两层，超过 12 项先显示 8 项。表格超过 5 列可横向滚动，超过 10 行先展示 10 行。流式生成时等待表格和列表完整后再显示。工具状态默认折叠，异常时保留已有正文并展示固定提示，隐藏接口日志。

财富工作台默认入口和 `/wealth-advisor-vue/` 都使用 Vue。对照原版可直接打开 `/wealth-advisor-react/`。两个版本共享登录和接口，登录后按原入口与查询参数返回。菜单始终打开 Vue。

## Wealth Pilot 原生页面

Vue 工作台在同一全屏布局中展示客户持仓和个股报告。持仓页先展示客户与资产概览，再提供组合诊断和明细操作。明细表固定标的列，窄屏横向滑动。报告保留结论、基本面、财务、研报、技术、事件、评分与策略八个栏目，按需加载，单个栏目失败时保留行情和其他已加载的结果。图表使用 ECharts。

### 个股 AI 分析验收标准

Vue 个股 AI 分析以 **Wealth Pilot 原版视觉与交互完整还原** 为通过条件。此页以原版为准，优先于通用主题、卡片、组件和图表样式约定。栏目齐全、接口成功或单元测试通过均不足以判定通过。

**对照环境**

- 搜索页对照 `/wealth-advisor-react/?tab=stock-analysis`。报告对照同一入口携带 `&analysisSymbol=600519.SH` 后的 Wealth Pilot 嵌入态，源文件为 `wealth-pilot/app/templates/report.html`、`static/css/report-redesign.css` 和 `static/js/finance-dashboard.js`。独立站专属顶栏不计入嵌入态。
- Vue 端分别验证 `/wealth-advisor/` 和 `/wealth-advisor-vue/`。固定版本、账号权限、标的、行情与 AI 响应、浏览器、字体、缩放和设备像素比。桌面 1440×900、平板 1024×768、手机 390×844 分别对照，并检查原版响应式断点两侧。
- 每个场景核对布局顺序、宽高、间距、字体、颜色、图标、边框、阴影、图表、滚动区域、悬浮层和动效。逐个操作原版可见控件，核对触发方式、反馈、焦点、选中状态、数据和返回路径。以下为必测项，原版其他可见内容和交互也在验收范围内。

| 场景 | 必测内容 |
| --- | --- |
| 搜索与进入 | 空输入、代码、名称、回车、查找中、多个候选、无结果、失败重试、连续输入取消旧请求、深链和登录回跳 |
| 报告头部与导航 | 股票切换、数据截止与生成时间、行业、价格涨跌、行情标签、目标价与机构数、加载进度、八栏顺序与激活、滚动和浏览器前进后退 |
| 投顾结论 | 结论层级、状态、沟通要点重新生成、四个快捷提问及其对话上下文 |
| 基本面 | 基础概览、公司简介、业务与概念标签、长文本显示 |
| 财务估值 | 报告期、产品与地区、年份、财务趋势、指标切换、图表提示、单位与同比口径 |
| 券商观点 | 一致预期、研报列表、来源跳转、刷新与总结 |
| 技术形态 | 日线图、图表交互、形态信号卡与结论 |
| 事件风险 | 事件分类、新闻与风险详情、来源和摘要更新 |
| 风险评分 | 财务风险项、六维雷达、综合评分和指标说明 |
| 策略工具 | 策略建议、行业同步、换股与调优候选、收益对比、问慧投 AI |
| 悬浮问答 | 打开与收起、预设问题、自由输入、流式回复、滚动及换股后的上下文 |
| 异常与恢复 | 慢加载、缺失数据、单栏失败、重新加载、会话失效、切换股票后旧响应隔离 |

**通过条件**

每项留存原版与 Vue 同状态截图、差异图及交互录屏或自动化断言，记录版本、视口、操作、预期和实际结果。仅可标注排除不可固定的时间值或字体抗锯齿噪声，不得遮蔽组件或忽略布局变化。任一未核验项、缺失交互或未解决的可见差异均阻止通过。原版更新后重新对照受影响场景。

**Vue 实现边界**

个股 AI 分析使用 `pilot/stock/StockReport.vue` 加载 JSON 快照，`StockDocument.vue` 在同一滚动容器渲染八个锚点，`StockSwitcher.vue` 管理换股。报告采用原版 Chart.js 4.4.7 的本地模块与项目 ECharts，样式限定在报告容器。换股及离开页面时释放订阅、图表和请求。客户持仓入口继续使用独立的 `pilot/Report.vue`。不得依赖 iframe、React 服务或服务端 HTML 来完成 Vue 个股报告渲染。

## Pi 共享运行时表单

Pi 模式沿用 External Agent 的表单和工具选择器，显示模型供应商、Prompt 名称和适用的工具。

## 配置抽屉

同一资源从多个页面进入时复用配置抽屉。列表展示标识和状态，结构化配置放入编辑表单。
