# UI Learnings — Accumulated Discoveries

> This file is read before every UI task and updated after.
> Keep entries specific and actionable. Prune at ~80 lines.

## 2026-07-08 — Initial Setup
- Observation: Luminous theme uses 130+ CSS variables in `--lumina-*` namespace, mapped to Element Plus `--el-*` vars in `index.scss`
- Action: Always use `--lumina-*` tokens, never hardcode hex. EP components auto-inherit via remapping.
- Confidence: high

## 2026-07-08 — BOM Encoding Issue
- Observation: PowerShell `Set-Content` corrupts Chinese characters in `.vue` files, causing vue-tsc parse failures ("Could not find declaration file for module")
- Action: Use `[System.IO.File]::WriteAllBytes` with UTF8 encoding for bulk file edits, or use the Edit tool instead of PowerShell
- Confidence: high

## 2026-07-08 — vue-i18n in Tests
- Observation: Components using `useI18n()` fail in tests with "Need to install with `app.use` function" if vue-i18n isn't mocked
- Action: Add `vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key }) }))` to test files
- Confidence: high

## 2026-07-08 — Dashboard API Aggregation
- Observation: Dashboard page needed `getStats()` and `getRecentTasks()` but no backend endpoint existed
- Action: Created `src/api/dashboard.ts` that aggregates `listAgents` + `listAgentTasks` + `getCostSummary` via `Promise.allSettled`
- Confidence: high

## 2026-07-08 — Store Import Paths
- Observation: Dark theme redesign reintroduced `@/stores/app` import paths that don't resolve
- Action: Always use `@/stores` barrel export, not individual store files
- Confidence: high

## 2026-07-09 — Fixed 布局的三大陷阱（方案 C → 方案 A 迁移）
- Observation: Header/Sidebar 都用 `position: fixed` 导致：① z-index 战争（Sidebar 1001 > Header 1000 遮挡折叠按钮）② 需 margin-left + padding-top 手动补偿 ③ 三层 `overflow:hidden` 锁死横向滚动
- Action: 中后台布局统一用 **flex**（方案 A）：`.lumina-layout { display: flex }` + Sidebar `flex-shrink:0` + Header `sticky` + `.main-container { flex:1; min-width:0 }`。`min-width:0` 是允许 flex 子项收缩的关键
- Confidence: high

## 2026-07-09 — transition: all 的标准化替代
- Observation: index.scss 有 13 处 `transition: all var(--lumina-transition-xxx)`，违反 DESIGN.md 且影响性能（触发不必要的重绘）
- Action: 在 mixins.scss 加 `@mixin transition-colors($duration)` 和 `@mixin transition-interact($duration)`（含 transform），批量替换。Button 用 interact（有 translateY），其余用 colors
- Confidence: high

## 2026-07-09 — 表格操作列 dropdown 折叠模式
- Observation: prompt/workflow 主表 6 个按钮塞 280px 列，user 5 个塞 320px，英文 i18n 后更糟
- Action: 按钮 ≥ 4 时，前 2 个高频按钮直接显示 + `el-dropdown` 折叠其余。`@command="(cmd, row) => handleRowCommand(cmd, row)"` 统一分发。列宽收到 180-200px。`v-permission` 在 `el-dropdown-item` 上同样生效
- Confidence: high

## 2026-07-09 — v2 设计语言迁移 "Studio Indigo"
- Observation: v1 "Luminous"（紫×琥珀双色渐变 + 暗色唯一 + glow 泛滥）太花哨，不符合企业级定位
- Action: 整体迁移到 Tailwind Indigo #4f46e5 单色 + 亮色默认/暗色可切 + 去 glow（改 focus ring）+ 去 button 渐变（改纯色）。variables.scss 完全重写，:root 为亮色，.dark 覆盖暗色。EP 的 dark/css-vars.css 已引入配合 .dark class
- Confidence: high

## 2026-07-09 — 主题切换实现要点
- Observation: 从"暗色唯一"改"亮色默认+暗色可切"时，scoped :root 重复定义会覆盖全局 token
- Action: ① 删除 login/dashboard 的 scoped :root 重复定义（它们强制暗色）② app store 加 theme 状态 + applyTheme 操作 document.documentElement.classList ③ main.ts 在 pinia 后 initTheme() 恢复 localStorage ④ EP 的 dark/css-vars.css 配合 html.dark 自动切换 EP 组件
- Confidence: high

## 2026-07-09 — LumTablePanel 迁移的标签嵌套陷阱
- Observation: 从 el-card+el-table 迁移到 LumTablePanel 时，`</el-table></el-card>` 被替换为 `</LumTablePanel>`，但原来的最后一个 `</el-table-column>`（操作列关闭）仍保留，导致 `</el-table-column>` 出现两次，Vue SFC 编译报 "Invalid end tag"
- Action: 迁移时检查操作列的 `</el-table-column>` 是否重复。vue-tsc 不报此错，只有 vite build 会报
- Confidence: high

## 2026-07-09 — 登录页暗色→亮色重做
- Observation: 登录页整体是暗色设计（glow orbs + glass morphism + 暗色卡片/输入框 + 渐变按钮），简单替换颜色不够——整体视觉结构需要重做
- Action: 完全重写：去 glow orbs/glass/渐变/pulse 动画，改用 --lumina-bg-page 浅灰背景 + 白色实色卡片 + 标准 EP 输入框 + 纯色按钮。493→210 行。间距/字体全部 token 化
- Confidence: high

## 2026-07-09 — 废弃 CSS 清理时机
- Observation: dashboard 迁移到 LumStatCard 后，28 处 stat-card CSS 成为死代码（129 行），但不影响功能。留着增加维护噪音
- Action: 迁移组件后立即清理废弃 CSS，不要留到"以后"。用 PowerShell `[System.IO.File]::ReadAllLines` + 按行删除大范围 CSS 最可靠
- Confidence: high

## 2026-07-20 — 功能迭代期的暗色硬编码残留
- Observation: v1→v2 主题迁移做了 variables.scss 重写，但 dashboard/workflow designer 等后期加的功能页仍残留 v1 暗色硬编码（rgba(51,65,85)、rgba(15,23,42)、#dcdfe6、#fff 节点背景），亮色主题下是突兀深色横线/黑遮罩，暗色下 designer 节点是白块
- Action: 加功能时颜色必须 grep 确认用了 token。批量扫描：`node` 脚本扫 `.vue`/`.scss` 的 `#[0-9a-f]` 和 `rgba(15|51|224...` 即可定位残留。loading 遮罩用 `var(--lumina-bg-mask)`，表格边框用 `var(--lumina-border-light)`
- Confidence: high

## 2026-07-20 — 不存在的 token 与 CSS var 回退陷阱
- Observation: webhooks.vue/api-tokens.vue 写了 `var(--lumina-bg-secondary, #f5f7fa)`，但 `--lumina-bg-secondary` 从未定义，永远回退 #f5f7fa 浅灰，暗色下刺眼。CSS var 带回退值会掩盖"token 不存在"的 bug
- Action: 用 token 前先 grep variables.scss 确认存在。另外 `--lumina-text-inverse` 在暗色是 #0f172a（深色），印在饱和品牌色按钮上会丢对比度——品牌色上的白字必须用 `--lumina-text-on-brand`（亮暗同值 #fff）
- Confidence: high

## 2026-09-17 — axios 拦截器对 blob 下载的误判
- Observation: request.ts 响应拦截器统一按 R 结构解包（res.code === 200 判断），文件下载（responseType: 'blob'）没有 code 字段会掉进业务错误分支直接报"请求失败"
- Action: 下载需求必须在拦截器最前面加 `if (response.config.responseType === 'blob') return response` 直通分支，调用方用 `res.data as Blob` + URL.createObjectURL 触发下载；不要为绕过拦截器另建 axios 实例（会丢 token 注入）
- Confidence: high

## 2026-12-08 — 外部应用启动
- Observation: 应用用户可以只有应用权限，系统菜单树有独立权限。
- Action: 复用侧栏现有菜单项，按应用权限展示。独立启动路由处理会话创建与登录回跳。
- Confidence: high

## 2026-12-08 — 同域应用嵌入
- Observation: 应用会话过期时，iframe 可能导航到应用启动路由。
- Action: 在顶层完成换票，避免在 iframe 内再次创建应用页面。
- Confidence: high

## 2026-12-09 — 财富工作台导航
- Observation: 同源独立工作台需要整页导航，iframe 内的会话恢复需要保留父页与当前 Tab。
- Action: 侧栏复用 Lumina 菜单组件。登录完成后按允许的工作台路径回跳，iframe 由父页续签。
- Confidence: high

## 2026-12-10 — Wealth Pilot 原版页面嵌入
- Observation: 同源 iframe 保留原版 Jinja2 页面结构和响应式 CSS。页面导航和原生表单依赖浏览器自动发送应用会话。
- Action: 父页通过现有 Bearer 请求建立限定路径的 iframe 会话。原版模板、样式和脚本由独立服务在同一个代理前缀下提供。
- Confidence: high

## 2026-12-10 — 个股报告入口
- Observation: 同一份 Jinja2 报告可以从持仓列表或独立选股页进入。仅输入数字时，同一代码可能匹配多个市场。
- Action: 两个入口复用同源 iframe 和会话。选股页通过现有搜索 API 解析名称或短代码，遇到多条匹配时展示市场后缀供用户选择。
- Confidence: high

## 2026-12-11 — Wealth Pilot 嵌入页品牌栏
- Observation: 持仓首页和个股报告分别渲染品牌栏，嵌入路由已通过 `request.state.pilot_ui` 标识。
- Action: 在 Jinja 模板中省略嵌入页品牌栏和持仓首页的导航行，在 React Tab 中移除 iframe 上方的功能入口栏。保留报告目录和搜索。
- Confidence: high

## 2026-12-11 — 权限模块编辑
- Observation: 外部应用的权限可没有路由路径，旧表单会阻止保存。
- Action: 模块下拉框绑定稳定编码。编辑现有权限时允许路径缺省，并使用与后端一致的操作权限码。
- Confidence: high

## 2026-12-11 — 登录后模块选择
- Observation: 账号密码和 OAuth2 的用户信息加载时序不同，财富工作台还根据部署与角色权限开放 Tab。
- Action: 登录完成后共用模块页，等待实时模块归属和工作台入口检查完成后再自动跳转。用原生按钮实现整张卡片的键盘操作。
- Confidence: high

## 2026-12-15 — 财富工作台 Vue 迁移
- Observation: 智能体会在流式响应中返回会话 ID，用它作 Vue 组件 key 会在回答中途触发卸载。
- Action: 每次新建或恢复会话时分配稳定的组件 key，单独更新服务端 ID。切换标签时释放请求，保留对应标签的消息与参数。
- Confidence: high

## 2026-12-15 — 财富工作台双版本入口
- Observation: React 的静态资源和接口共享 Vite base，改动 base 会同时影响接口和嵌入报告地址。
- Action: 单独代理 React 首页与原静态资源目录。登录回跳只允许明确的入口路径，保留标签和报告参数。
- Confidence: high

## 2026-12-15 — Wealth Pilot 原生报告
- Observation: 财报同比、主营占比和 unit 为 ratio 的指标以小数返回，持仓涨跌和权重已是百分数。
- Action: 仅对小数口径乘 100，表格和图表使用同一单位。行情缺失显示破折号并提示资产计算范围。
- Confidence: high

## 2026-12-16 — 个股 AI 分析验收
- Observation: 原版根据 pilot_ui 切换顶栏。JSON 深链测试无法发现布局、悬浮问答和图表操作差异。
- Action: 以相同标的的嵌入态为基准，按 DESIGN.md 逐状态保留多视口截图与交互证据。
- Confidence: high

## 2026-12-16 — 原版报告移植
- Observation: 给原版基础规则直接增加类选择器会抬高优先级，导致原版覆盖样式失效。手机浮窗使用 vh 会多计工作台顶部导航高度。
- Action: 用 :where() 限定基础样式，保留覆盖层权重。浮窗相对报告容器使用 cqh。对照时把原版视口高度设为 Vue 报告的实际可用高度。
- Confidence: high

## 2026-12-16 — 平台名称配置
- Observation: 首屏 HTML 和路由分别设置浏览器标题。
- Action: 在 HTML 用 %VITE_APP_TITLE%，在脚本用 import.meta.env.VITE_APP_TITLE，统一两个入口的显示名称。
- Confidence: high

## 2026-12-16 — 登录页租户选择
- Observation: `v-if` 移除租户输入框后，表单对象仍保留上次输入的值。
- Action: 仅在展开时读取并校验租户 ID。收起或留空时显式提交数字 `0`，避免隐藏值影响登录。
- Confidence: high

## 2026-12-16 — 移除工作台原版链接
- Observation: 个股原版链接通过 Teleport 挂载到工作台顶栏，持仓链接直接在工具栏渲染。
- Action: 移除链接时同步清理挂载点、样式和地址计算。
- Confidence: high

## 2026-12-16 — 工作台 Tab 左对齐
- Observation: 顶栏空间不足时，选中标签滚动居中会把前面的标签移出视区。
- Action: 顶栏标签从左排列，用 `inline: 'nearest'` 将选中标签滚入视区。窄屏把自动外边距放在操作区，让下拉菜单靠左。
- Confidence: high

## 2026-12-16 — 工作台账号入口
- Observation: 顶栏账号缩写需要通过链接名称说明目的地。
- Action: 账号链接复用 `/profile`，用完整用户名和“个人中心”标注链接。
- Confidence: high

## 2026-12-16 — 工作台首页
- Observation: 全部权限开放时，个股分析与其余六个入口共用一行，1024px 视口下主入口按内容撑宽会挤走最后一项。
- Action: 桌面主入口定宽 260px，窄屏独占一行。功能链接直接复用顶栏筛选后的标签，避免分开维护个股分析与 Wealth Pilot 的授权关系。
- Confidence: high

## 2026-12-17 — 仪表盘访问权限
- Observation: 模块选择页和财富工作台的返回链接都指向 `/`，侧栏还会在动态菜单前添加仪表盘。
- Action: 首页路由、侧栏和面包屑共用 `userStore.canViewDashboard`。路由确认后再更新标题，避免显示无权访问的页面名称。
- Confidence: high

## 2026-12-17 — 分配弹窗回显
- Observation: 分页列表省略权限和角色关系。权限树的父节点也可能有独立的分配记录。
- Action: 每次打开弹窗时从详情读取已分配项，加载完成后再允许保存。权限树按实际分配独立勾选，并展开包含已分配权限的分支。
- Confidence: high

## 2026-12-17 — 工作台问答卡
- Observation: 流式回答可能先返回部分正文再报错，生成过程中折叠正文也会打断阅读。
- Action: 将错误和正文分开渲染，待流式输出结束后再判断长文折叠。宽表仅在表格容器内滚动，追问框置于消息滚动区外。
- Confidence: high

## 2026-12-17 — 慧投回复展示 V1.1
- Observation: 流式回复可能混合文本、结构化块和工具事件。相邻 JSON 对象直接拼接后难以解析，未结束的表格也会随每次增量改变列宽。
- Action: 结构化增量独占段落，复用 Markdown 的表格、列表和提示组件。通过 Vue 文本节点展示模型内容，单独处理工具状态和失败提示。用桌面、窄屏和深浅主题验证折叠、横向滚动和内容完整性。
- Confidence: high

## 2026-12-17 — 外部 Agent 配置
- Observation: Pi 运行时与远程调用协议的配置项不同。
- Action: 通过协议切换条件表单，只加载和保存所选协议需要的字段。
- Confidence: high

## 2026-12-18 — 工具目录共享抽屉
- 工具抽屉使用紧凑列表展示稳定标识和启用状态。参数 Schema 与执行配置放到编辑表单，保存后刷新目录。工具监控页和财富工作台复用同一个抽屉，Agent 表单按执行器筛选目录。

## 2026-12-18 — 工作台固定 Agent
- 固定应用入口以稳定标识读取工作台 Agent。对话和历史请求使用数据库返回的 Agent ID。

## 2026-12-18 — Agent 提示词选择
- 提示词选择项只读取当前租户与系统的已发布激活名称。下拉框按名称保存绑定，编辑时提示已失效的历史选择。
