# StockPit 开发日志 & 踩坑记录

> 投研 H5 应用 — 修复要点沉淀，保证团队共享，下次不再犯。

---

## 1. K线图 + 雷达图不显示

### 症状
- 诊断页面 K线图区域完全空白，无任何渲染
- 雷达图同样空白
- 控制台报错：`Cannot read properties of undefined (reading 'type')`

### 根因
**ECharts 5.5.0 的 candlestick 组件在双grid布局中，每个 yAxis 必须明确指定 `gridIndex`。**

`buildOption()` 返回的 option 中：
- 第一个 yAxis（主K线）有 `gridIndex: 0`
- 第二个 yAxis（底部指标面板：成交量/MACD/RSI/KDJ）**缺少 `gridIndex: 1`**

ECharts 内部在 `reset` 阶段遍历 yAxis 数组时，找不到与第二个grid关联的坐标轴，触发 `getAxesOnZeroOf is not a function` → 级联为 `Cannot read properties of undefined (reading 'type')`。

### 解决方案
给4个底部指标分支的 `bottomYAxis` 全部添加 `gridIndex: 1`：

```javascript
// 修复前
bottomYAxis = [{ type:'value', axisLabel:{fontSize:8}, ... }];

// 修复后
bottomYAxis = [{ type:'value', axisLabel:{fontSize:8}, ..., gridIndex:1 }];
```

涉及文件：`app/templates/diagnosis.html`，volume/MACD/RSI/KDJ 共4个分支。

### 验证方法
1. Playwright 截图确认 K线图 + 成交量柱状 + dataZoom 均正常渲染
2. 控制台 0 个 JS 错误
3. 切换指标按钮（量能→MACD→RSI→KDJ）全部正常

### 教训
- ECharts 5.x 多grid场景下，**所有坐标轴都必须显式指定 gridIndex**
- 单grid场景下可以省略，但多grid时必须补齐
- 调试时用 Playwright 在浏览器中执行 `echarts.getInstanceByDom(dom).getOption()` 检查实际 option 结构

---

## 2. 基本面诊断展示原始JSON

### 症状
基本面诊断的 `detail` 字段直接输出 `[object Object]` 或原始 JSON 字符串。

### 根因
`fundamental.detail` 是3层嵌套dict：
```python
{"industry": {"score":50, "detail":{"sector":"未知", ...}}, "valuation": {...}, "growth": {...}}
```

模板直接遍历 dict values，遇到嵌套对象时 Jinja2 将其转为 `[object Object]`。

### 解决方案
两层遍历 + Jinja2 类型过滤：
```jinja2
{% for dim_name, dim_data in fund.detail.items() %}
  {% if dim_data is mapping %}
    {# 外层：维度名 + 评分 #}
    {% set inner = dim_data.get('detail', {}) %}
    {% for dk, dv in inner.items() %}
      {% if dv is not none and dv is not mapping and dv is not sequence %}
        {# 内层：具体字段 #}
      {% endif %}
    {% endfor %}
  {% endif %}
{% endfor %}
```

关键过滤条件：`dv is not mapping and dv is not sequence` — 排除嵌套对象和数组。

### 教训
- Jinja2 模板中遍历未知结构的 JSON 时，必须加 `mapping`/`sequence` 类型检查
- 数据预处理比模板处理更可靠 — 考虑在 Python 层先 flatten

---

## 3. 自选股重复 + 诊断重复

### 症状
- 首页出现两个"建投能源"
- 数据库中存在 `(user_id, symbol)` 重复

### 根因
1. 应用层 `add_stock` 没有去重检查
2. 数据库层没有唯一约束
3. 诊断表使用 `delete + add` 模式，存在竞态条件

### 解决方案
**三层防护**：
1. **应用层**：`add_stock` 先 `EXISTS` 查询，存在则更新而非新增
2. **数据库层**：创建 `UNIQUE INDEX` 约束
   ```sql
   CREATE UNIQUE INDEX idx_stocks_user_symbol ON stocks(user_id, symbol);
   CREATE UNIQUE INDEX idx_diagnoses_user_symbol ON diagnoses(user_id, symbol);
   ```
3. **Upsert 模式**：诊断写入改用 update-or-insert，避免 delete+add 竞态

### 教训
- 数据库约束是最后防线，不能只依赖应用层检查
- 批量操作前先评估数据量
- Upsert 比 delete+add 更安全

---

## 4. 诊断缓存 + 跨用户共享

### 需求
不同用户诊断同一标的时，直接从数据库加载（24h TTL），避免重复调用 VSignals API。提供"强制刷新"按钮。

### 实现
- `_get_cached_diagnosis(db, symbol)` — 按 symbol 查询最近24h内的诊断，跨用户共享
- `force=True` 查询参数跳过缓存
- 缓存命中时模板显示 `from_cache` 指示器和时间戳
- 页面顶部和底部各一个强制刷新入口

涉及文件：`app/routers/diagnosis.py`、`app/templates/diagnosis.html`

### 教训
- 缓存 TTL 要配合业务场景 — 日线数据每天更新，24h 合理
- 缓存命中时务必给用户可见提示（时间戳 + 强制刷新入口）

---

## 5. 股票名称乱码

### 症状
首页自选股列表中所有股票名称显示为乱码（如 `è´µå·žèŒ…å°`）

### 根因
**UTF-8 双重编码**：VSignals API 返回 UTF-8 中文 → 写入 SQLite 时被错误以 Latin-1 解码后再编码 → 存储为乱码字节。

具体原因：之前某次表单提交时，前端 JS 的 `item.name` 可能在传输过程中被错误编码处理。

### 解决方案
1. **修复存量**：脚本遍历 stocks 表，通过 VSignals `resolve_security()` 重新获取正确名称并更新
2. **预防增量**：`add_stock` 中如果 name 为空或包含非中文字符，自动调用 VSignals 补充

### 验证
```sql
SELECT id, symbol, name FROM stocks;  -- 确认中文正常显示
```

---

## 6. ECharts CDN 选择

### 问题
`fastly.jsdelivr.net` 在国内访问不稳定，K线图 CDN 加载超时。

### 解决
切换到 `cdn.jsdelivr.net`（国内有节点）。

```html
<!-- 修复前 -->
<script src="https://fastly.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
<!-- 修复后 -->
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
```

### 教训
- 面向国内用户的 H5 应用，CDN 选型要考虑国内节点覆盖
- jsdelivr 的 `cdn.` 子域名在国内比 `fastly.` 更稳定

---

## 7. Chat 模块语法错误

### 症状
服务器启动失败，`chat_service.py` 语法错误。

### 根因
f-string 中包含中文引号 `"诊断"`，与 Python 字符串引号冲突：
```python
# 错误
parts.append("您持有" + str(len(stocks)) + "只自选股，但尚未进行诊断。请先点击"诊断"获取分析。")
```

### 解决
```python
# 修复
parts.append(f"您持有{len(stocks)}只自选股，但尚未进行诊断。请先点击「诊断」获取分析。")
```

### 教训
- 中文引号 `""` 在 Python 字符串中极易引发语法错误
- 使用 `「」` 替代 `""`，或用转义

---

## 通用开发守则

1. **修复后必验证**：每次代码修改后，用 Playwright 截图 + 控制台检查，确认无新增错误
2. **先确认框架再推细节**：复杂改动前先用 Plan 模式确认方案
3. **数据库操作必加约束**：UNIQUE INDEX + 应用层检查双保险
4. **中文编码永远用 UTF-8**：API→Python→SQLite→Jinja2 全链路统一
5. **ECharts 多grid场景必加 gridIndex**：所有坐标轴显式声明归属
6. **Jinja2 遍历未知JSON必加类型过滤**：`is mapping`/`is sequence`/`is not none`
7. **Git 提交粒度**：每个独立修复一个 commit，便于回溯
8. **A股颜色规范**：红涨绿跌。所有股价图（ECharts）、收益率文本等，涉及上涨的必须使用红色（--up: #e25656），涉及下跌的必须使用绿色（--down: #0aa36c）。

---

## Git 协作规则（强制）

1. **每次修复完成后必须立即推送 Gitee**，不留积压
2. **远程仓库名是 `gitee`**（不是 origin），推送命令：`git push gitee master`
3. **Commit 注释必须使用中文**
4. **流程**：`git add -A` → `git commit -m "中文注释"` → `git push gitee master`

---

## AI 编码助手适配

项目包含 `.codex/` 和 `.gemini/` 两个目录，供不同 AI 编码助手快速理解项目：

- `.codex/PROJECT.md` + `.codex/NOTES.md` → Codex / Claude 用
- `.gemini/PROJECT.md` + `.gemini/NOTES.md` → Gemini 用

两个目录已纳入 Git 版本控制，修改后需一并推送。

---

## 开发与热更新 (Uvicorn 404 Not Found 规避)

### 症状
- 在开发新页面或添加新路由（如 `/feedback`, `/profile`）后，通过浏览器访问新 URL 提示 `404 Not Found`。

### 根因
- 后台启动的 `uvicorn` 服务如果没有加 `--reload` 参数，它是不会自动检测到 Python 代码变更（如 `main.py` 或 `app/routers/` 目录里的新增代码）的，因此新路由实际上并没有被加载生效。

### 规避方案
1. **优先使用热更新模式开发**：以后由 Agent 或开发者启动 uvicorn 时，**务必带上 `--reload` 参数**：`uvicorn main:app --reload --host 0.0.0.0 --port 8443`。
2. **非热更模式下的代码修改**：如果是正常生产模式（没加 `--reload`）运行，在添加了新路由或者修改了 `main.py` 里的 `include_router` 后，必须主动杀掉该 uvicorn 进程，并重新启动它，否则新路由永远不会生效。
