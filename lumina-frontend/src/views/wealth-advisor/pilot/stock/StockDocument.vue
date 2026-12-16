<template>
  <main ref="root" class="report-redesign" data-theme="light" data-vsignals-page>
    <!-- Prominent Top Progress Bar -->
    <div class="loading-overlay" id="loadingOverlay">
      <div class="progress-bar-fill" id="progressBarFill"></div>
    </div>
    <div class="loading-progress-badge hide" id="loadingProgressBadge" style="display: none !important">
      <div class="pulse-dot"></div>
      <span id="loadingStepText"></span>
    </div>
    <div class="report-navigation">
      <nav class="section-nav" id="sectionNav">
        <a class="section-nav-link active" href="#advisorSummary">投顾结论</a>
        <a class="section-nav-link" href="#fundamental">基本面</a>
        <a class="section-nav-link" href="#finance">财务估值</a>
        <a class="section-nav-link" href="#broker-view">券商观点</a>
        <a class="section-nav-link" href="#tech-shape">技术形态</a>
        <a class="section-nav-link" href="#events">事件风险</a>
        <a class="section-nav-link" href="#score">风险评分</a>
        <a class="section-nav-link" href="#strategy">策略工具</a>
      </nav>
      <StockSwitcher :name="String(name)" @navigate="emit('navigate', $event)" />
    </div>
    <!-- ====== HEADER ====== -->
    <div class="page-meta-line" id="reportMetaLine">
      数据截至：{{ data_date }}；报告生成：{{ generated_at }}；截图或转述前请确认模块状态均已更新。
    </div>
    <div class="header">
      <div class="header-top">
        <div class="header-left">
          <h1 id="headerName">{{ name }}</h1>
          <div class="code" id="headerSub">
            {{ symbol }} &nbsp;|&nbsp;
            {{
              industry_levels.level3 ||
              industry_levels.level2 ||
              industry_levels.level1 ||
              quote.industry ||
              '行业待确认'
            }}
          </div>
        </div>
        <div class="header-right">
          <div>
            <div class="price" id="headerPrice" :style="{ color: positive ? 'var(--red)' : 'var(--green)' }">
              ¥{{ quote.price || '--' }}
            </div>

            <div
              class="change"
              id="headerChange"
              :style="{ color: positive ? 'var(--red)' : 'var(--green)' }"
            >
              {{ positive ? '▲ +' : '▼' }}{{ quote.change_pct || '0.00' }}%
            </div>
          </div>
        </div>
      </div>
      <div class="header-tags">
        <span id="tagCap">总市值 {{ quote.market_cap || '--' }}</span>
        <span id="tagPE">{{ quote.pe ? 'PE(TTM) ' + quote.pe + 'x' : 'PE(TTM) --' }}</span>
        <span id="tagTurnover">换手率 {{ quote.turnover_rate || '--' }}%</span>
        <span id="tagFlow">20日主力净流 {{ market_snapshot.main_net_flow_20d_text || '--' }}</span>
        <span id="tagTarget"> {{ targetText }}</span>
      </div>
    </div>
    <div class="container">
      <div class="advisor-summary" id="advisorSummary" data-section-anchor="decision">
        <div class="advisor-summary-head">
          <div>
            <div class="advisor-eyebrow">投顾决策摘要</div>
            <div class="advisor-title">
              <span class="advisor-confidence" id="advisorConfidence">等待策略模块</span>
            </div>
          </div>
          <div class="advisor-meta" id="advisorMeta">状态更新后可用于内部沟通口径草拟。</div>
          <div class="advisor-status" id="advisorDataStatus" aria-label="报告模块更新进度"></div>
        </div>
        <div class="advisor-overview">
          <span class="advisor-action watch" id="advisorAction">观察</span>
          <div class="advisor-overview-text" id="advisorOverviewText">
            核心数据尚未完整，本报告暂不可用于客户沟通。
          </div>
          <a class="advisor-evidence-link" href="#score">查看依据</a>
        </div>
        <div class="advisor-grid">
          <div class="advisor-block primary">
            <span class="advisor-label"
              >客户沟通要点（需投顾审核）
              <button
                type="button"
                class="refresh-icon-btn"
                id="advisorCommunicationRefresh"
                title="重新生成客户沟通要点"
                aria-label="重新生成客户沟通要点"
                @click="actions?.loadAdvisorCommunication(true)"
              >
                ↻
              </button></span
            >
            <div class="advisor-text" id="advisorConclusion">
              核心数据尚未完整，本报告暂不可用于客户沟通。
            </div>
            <div class="quick-actions">
              <button class="quick-action-btn" type="button" data-ai-question="我现在有仓位，怎么处理？">
                持仓怎么处理
              </button>
              <button
                class="quick-action-btn"
                type="button"
                data-ai-question="这只股票现在最大的风险是什么？"
              >
                最大风险
              </button>
              <button class="quick-action-btn" type="button" data-ai-question="是否需要考虑换股？">
                换股判断
              </button>
              <button class="quick-action-btn" type="button" data-ai-question="目标价和止损怎么看？">
                目标/止损
              </button>
            </div>
          </div>
          <div class="advisor-block">
            <span class="advisor-label">核心依据</span>
            <ul class="advisor-list" id="advisorReasons">
              <li>行情快照已更新，等待策略模块补充短线与换股依据。</li>
            </ul>
          </div>
          <div class="advisor-block">
            <span class="advisor-label">主要风险</span>
            <ul class="advisor-list" id="advisorRisks">
              <li>新闻、财务风险和关注事项加载完成后自动补充。</li>
            </ul>
          </div>
        </div>
        <div class="decision-strip" aria-label="投顾决策条件">
          <div class="decision-cell">
            <div class="decision-key">适配客户</div>
            <div class="decision-value" id="advisorSuitability">等待数据确认</div>
            <span class="decision-source">AI判断 · 需适当性审核</span>
          </div>
          <div class="decision-cell">
            <div class="decision-key">参考仓位</div>
            <div class="decision-value" id="advisorPosition">--</div>
            <span class="decision-source">策略模型</span>
          </div>
          <div class="decision-cell">
            <div class="decision-key">关键区间</div>
            <div class="decision-value" id="advisorLevels">--</div>
            <span class="decision-source">行情事实 / 技术计算</span>
          </div>
          <div class="decision-cell">
            <div class="decision-key">观点失效条件</div>
            <div class="decision-value" id="advisorInvalidation">等待技术数据</div>
            <span class="decision-source">AI推断</span>
          </div>
          <div class="decision-cell">
            <div class="decision-key">复核时点</div>
            <div class="decision-value" id="advisorReview">T+7交易日或重大事件后</div>
            <span class="decision-source">投顾纪律</span>
          </div>
        </div>
        <div class="advisor-foot">
          <div>
            <span class="advisor-label">换股提示</span>
            <span class="advisor-swap-hint" id="advisorSwapHint">等待换股候选与收益对比曲线更新。</span>
          </div>
        </div>
      </div>

      <div class="report-ai-float" id="reportAiFloat">
        <button class="report-ai-robot" id="reportAiRobot" type="button" aria-label="打开慧投AI对话">
          <img src="./huitou-ai.png" alt="" />
          <span>慧投AI</span>
        </button>
        <div class="report-ai-card" id="reportAiCard">
          <div class="report-ai-head">
            <div>
              <div class="report-ai-title">慧投AI</div>
              <div class="report-ai-sub">
                围绕当前个股报告提问，可结合行情、财务风险扫描、行业配置、新闻、换股候选与收益曲线回答。
              </div>
            </div>
            <button class="report-ai-close" id="reportAiClose" type="button" aria-label="收起 AI 对话">
              ×
            </button>
          </div>
          <div class="report-ai-engine">VSignals 大模型支持 · 智能规划 · Tavily 联网补充</div>
          <!-- 客户高频预设提问 -->
          <div class="report-ai-presets-box">
            <div class="report-ai-presets-label">💡 客户关注焦点（点击快捷提问）：</div>
            <div class="report-ai-presets">
              <button
                class="preset-chip"
                type="button"
                @click="
                  actions?.askPresetQuestion(
                    '若当前位置被套，该如何制定解套与仓位管理策略？建议补仓还是止损？',
                  )
                "
              >
                🛡️ 如何解套与仓位控制
              </button>
              <button
                class="preset-chip"
                type="button"
                @click="actions?.askPresetQuestion('这只股票当前应该继续持有，还是换到推荐的调优候选标的？')"
              >
                🔄 继续持有还是换股
              </button>
              <button
                class="preset-chip"
                type="button"
                @click="
                  actions?.askPresetQuestion(
                    '结合财务风险扫描与近期新闻，这只股票目前最大的隐患或风险是什么？',
                  )
                "
              >
                ⚠️ 核心风险与隐患排查
              </button>
              <button
                class="preset-chip"
                type="button"
                @click="
                  actions?.askPresetQuestion('结合当前行业配置与主力资金流向，这只股票未来有何利好催化因素？')
                "
              >
                📈 资金流向与行业催化
              </button>
              <button
                class="preset-chip"
                type="button"
                @click="
                  actions?.askPresetQuestion('对比换股候选标的与当前股票的相对收益曲线，调仓的性价比高吗？')
                "
              >
                📊 换股收益与对比分析
              </button>
            </div>
          </div>
          <div class="report-ai-input-row">
            <textarea
              id="reportAiQuestion"
              class="report-ai-input"
              maxlength="500"
              placeholder="例如：这只股票现在最大的风险是什么？是否需要看换股候选？近期新闻会影响短线判断吗？"
            ></textarea>
            <div class="report-ai-actions">
              <label class="report-ai-toggle"
                ><input type="checkbox" id="reportAiUseSearch" checked /> 联网补充</label
              >
              <button class="report-ai-btn" id="reportAiAskBtn" type="button">确定</button>
            </div>
          </div>
          <div class="report-ai-status" id="reportAiStatus">
            优先使用当前报告已获取数据；勾选联网时会尝试补充近期公开资料。
          </div>
          <div class="report-ai-trace" id="reportAiTrace"></div>
          <div class="report-ai-answer" id="reportAiAnswer"></div>
          <div class="report-ai-charts" id="reportAiCharts"></div>
          <div class="report-ai-sources" id="reportAiSources"></div>
        </div>
      </div>
      <!-- ====== 模块一：基础概览 ====== -->
      <div class="section" id="fundamental">
        <div class="section-title">一、基础概览</div>
        <!-- KPI：4个核心指标 -->
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="label">
              最新价<template v-if="quote_time"
                ><span style="font-size: 11px; font-weight: normal; color: var(--muted); margin-left: 6px">{{
                  quote_time
                }}</span></template
              >
            </div>
            <div class="value" id="kpiPrice">¥{{ quote.price || '--' }}</div>
          </div>
          <div class="kpi-card">
            <div class="label">
              昨收<template v-if="quote_time"
                ><span style="font-size: 11px; font-weight: normal; color: var(--muted); margin-left: 6px">{{
                  quote_time
                }}</span></template
              >
            </div>
            <div class="value" id="kpiPrevClose">¥{{ quote.prev_close || '--' }}</div>
          </div>
          <div class="kpi-card">
            <div class="label">
              涨跌幅<template v-if="quote_time"
                ><span style="font-size: 11px; font-weight: normal; color: var(--muted); margin-left: 6px">{{
                  quote_time
                }}</span></template
              >
            </div>
            <div class="value" :class="positive ? 'red' : 'green'" id="kpiChange">
              {{ quote.change_pct || '0.00' }}%
            </div>
          </div>
          <div class="kpi-card">
            <div class="label">
              换手率<template v-if="quote.date"
                ><span style="font-size: 11px; font-weight: normal; color: var(--muted); margin-left: 6px">{{
                  quote.date
                }}</span></template
              >
            </div>
            <div class="value" id="kpiTurnover">{{ quote.turnover_rate || '--' }}%</div>
          </div>
          <div class="kpi-card">
            <div class="label">
              PE (TTM)<template v-if="quote.date"
                ><span style="font-size: 11px; font-weight: normal; color: var(--muted); margin-left: 6px">{{
                  quote.date
                }}</span></template
              >
            </div>
            <div class="value" id="kpiPE">
              <template v-if="quote.pe">{{ quote.pe }}x</template><template v-else>--</template>
            </div>
          </div>
        </div>
        <!-- 公司简介 + 所属题材/行业 -->
        <div class="intro-row">
          <div class="intro-box">
            <div class="intro-label">公司简介</div>
            <div class="intro-text" id="companyIntro">
              <template v-if="hasAnalysis"> {{ ai.company_intro }} </template
              ><template v-else> 数据加载中... </template>
            </div>
            <div class="intro-label" style="margin-top: 20px">主营业务</div>
            <div class="intro-text" id="businessScope">
              <template v-if="hasAnalysis"> {{ ai.business_scope }} </template
              ><template v-else> 数据加载中... </template>
            </div>
          </div>
          <div class="intro-box">
            <div class="intro-label">所属行业与题材</div>
            <div style="margin-bottom: 14px">
              <span class="intro-label" style="font-size: 12px; display: inline-block; margin-bottom: 4px"
                >行业分类（申万三级）</span
              ><br />
              <span class="tag-pill" id="indLevel1">{{
                industry_levels.level1 || quote.industry || '通用行业'
              }}</span>
              <template v-if="industry_levels.level2"
                >{{ ' ' }}<span class="tag-pill" id="indLevel2">{{ industry_levels.level2 }}</span></template
              >
              <template v-if="industry_levels.level3"
                >{{ ' ' }}<span class="tag-pill" id="indLevel3">{{ industry_levels.level3 }}</span></template
              >
              {{ ' ' }}<span class="tag-src">来源：申万行业分类</span>
            </div>
            <div>
              <span class="intro-label" style="font-size: 12px; display: inline-block; margin-bottom: 4px"
                >概念题材</span
              ><br />
              <div id="conceptBox">
                <template v-if="hasAnalysis">
                  <template v-for="c in ai.concepts" :key="c">
                    <span class="tag-pill">{{ c }}</span>
                  </template> </template
                ><template v-else>
                  <span class="tag-pill">大模型</span><span class="tag-pill">人工智能</span>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- ====== 模块二：主营与财务拆解 ====== -->
      <div class="section" id="finance">
        <div class="section-title">二、财务估值</div>
        <div class="finance-toolbar">
          <span>财务总览 · 累计报告口径</span
          ><label
            >报告期
            <select id="financeReportSelect" aria-label="财务概览报告期">
              <option>加载中</option>
            </select></label
          >
        </div>
        <div class="finance-overview" id="financeOverview">
          <div class="finance-empty">财务指标加载中…</div>
        </div>
        <div class="research-grid">
          <div class="research-card">
            <div class="research-head">
              <div>
                <div class="research-title">主营构成</div>
                <div class="research-sub" id="businessCompositionSub">分产品收入、占比、同比与毛利率</div>
              </div>
              <div class="business-controls">
                <div class="finance-tabs" id="businessKindTabs">
                  <button type="button" data-business-kind="product" class="active">按产品</button
                  ><button type="button" data-business-kind="region">按地区</button>
                </div>
                <div class="year-tabs" id="businessCompositionYearTabs">
                  <button class="year-tab active" type="button">加载中</button>
                </div>
              </div>
            </div>
            <div class="metric-strip" id="businessMetricStrip">
              <div class="metric-tile">
                <div class="mk">最大收入来源</div>
                <div class="mv">--</div>
              </div>
              <div class="metric-tile">
                <div class="mk">收入占比</div>
                <div class="mv">--</div>
              </div>
              <div class="metric-tile">
                <div class="mk">毛利率</div>
                <div class="mv">--</div>
              </div>
            </div>
            <div class="chart-panel">
              <canvas id="businessMixChart"></canvas>
            </div>
            <table class="mini-table">
              <thead>
                <tr>
                  <th>业务</th>
                  <th>收入</th>
                  <th>占比</th>
                  <th>同比</th>
                  <th>毛利率</th>
                </tr>
              </thead>
              <tbody id="businessMixTable">
                <tr>
                  <td colspan="5" style="text-align: center; color: var(--muted)">主营构成加载中...</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="research-card">
            <div class="research-head">
              <div>
                <div class="research-title">财务趋势</div>
                <div class="research-sub">年度趋势 · 最新报告期单独展示</div>
              </div>
              <div class="research-badge" id="financeTrendPeriod">加载中</div>
            </div>
            <div class="metric-strip" id="financeMetricStrip">
              <div class="metric-tile">
                <div class="mk">最新收入</div>
                <div class="mv">--</div>
              </div>
              <div class="metric-tile">
                <div class="mk">收入同比</div>
                <div class="mv">--</div>
              </div>
              <div class="metric-tile">
                <div class="mk">净利润同比</div>
                <div class="mv">--</div>
              </div>
            </div>
            <div class="finance-tabs" id="financeTrendTabs"></div>
            <div class="chart-panel">
              <canvas id="financeTrendChart"></canvas>
            </div>
            <div class="finance-latest-report" id="financeLatestReport"></div>
            <div class="data-note" id="financeTrendNote">多期财务数据加载中...</div>
          </div>
        </div>
        <div class="finance-lower-grid">
          <div class="research-card">
            <div class="research-title">三、关键财务指标</div>
            <div class="finance-tabs" id="financeIndicatorTabs"></div>
            <div class="finance-table-scroll">
              <table class="mini-table" id="financeIndicatorTable"></table>
            </div>
          </div>
          <div class="research-card">
            <div class="research-title">四、当前估值</div>
            <div class="research-sub" id="financeValuationDate">行情估值快照</div>
            <div class="finance-valuation" id="financeValuation"></div>
          </div>
        </div>
      </div>
      <!-- ====== 模块三：券商观点与一致预期 ====== -->
      <div class="section" id="broker-view">
        <div class="section-title">三、券商观点与一致预期</div>
        <div class="research-card full">
          <div class="research-head">
            <div>
              <div class="research-title">近一月券商研报观点</div>
              <div class="research-sub">原始研报先展示，AI共识与分歧后台生成</div>
            </div>
            <div class="research-badge" id="brokerReportBadge">加载中</div>
            <button
              type="button"
              class="refresh-icon-btn"
              id="brokerRefreshBtn"
              title="刷新研报"
              aria-label="刷新研报"
              @click="actions?.loadBrokerReports(true)"
            >
              <svg
                viewBox="0 0 24 24"
                width="18"
                height="18"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                aria-hidden="true"
              >
                <path d="M20 7v5h-5" />
                <path d="M19 12a7 7 0 1 0-2 5M20 12a8 8 0 0 0-2-6" />
              </svg>
            </button>
          </div>
          <div class="broker-summary" id="brokerSummary">
            <div class="broker-summary-head">
              <span class="broker-stance">AI总结</span><strong>等待研报事实数据</strong>
            </div>
            <div class="broker-summary-text">
              研报列表到达后，慧投AI将总结机构共识、观点分歧、催化剂和风险。
            </div>
          </div>
          <div class="broker-report-list" id="brokerReportList">
            <div class="data-note">正在查询近一月券商研报...</div>
          </div>
        </div>
      </div>
      <!-- ====== 模块四：技术形态分析 ====== -->
      <div class="section" id="tech-shape">
        <div class="section-title">四、技术形态分析</div>
        <div class="research-card full tech-shape-card">
          <div class="research-head">
            <div>
              <div class="research-title">TechMaster 九宫格</div>
              <div class="research-sub">日线九大宗师矩阵，点击卡片切换 K 线辅助点位</div>
            </div>
            <div class="research-badge" id="techMasterBadge">日线加载中</div>
          </div>
          <div class="tech-verdict" id="techMasterConclusion">正在读取 TechMaster 日线技术形态数据...</div>
          <div class="tech-chart-panel">
            <div id="techMasterChart"></div>
          </div>
          <div class="tech-master-grid" id="techMasterGrid">
            <template v-for="[dimension, description] in dimensions" :key="dimension">
              <div class="tech-dimension-group">
                <div class="tech-dimension-head">
                  <div>
                    <div class="tech-dimension-title">{{ dimension }}</div>
                    <div class="tech-dimension-desc">{{ description }}</div>
                  </div>
                  <span class="tech-dimension-count">3位宗师</span>
                </div>
                <div class="tech-dimension-items">
                  <template v-for="_i in 3" :key="_i">
                    <div class="tech-master-tile loading">
                      <div class="tech-master-head">
                        <span>加载中</span><span class="tech-master-signal neutral">--</span>
                      </div>
                      <div class="tech-master-category">{{ dimension }}</div>
                      <div class="tech-master-value">等待分析</div>
                      <div class="tech-master-summary">宗师模型数据加载中...</div>
                    </div>
                  </template>
                </div>
              </div>
            </template>
          </div>
        </div>
      </div>
      <!-- ====== 模块五：公司看点 ====== -->
      <div class="section" id="events">
        <div class="section-title">五、公司看点</div>
        <div class="hl-risk-row">
          <!-- 亮点（≤3条）-->
          <div class="hl-card highlight">
            <div class="hl-title">近期亮点</div>
            <div id="hlBox">
              <template v-if="hasAnalysis">
                <template v-for="item in ai.highlights" :key="item.title">
                  <div class="hl-item">
                    <div class="hl-icon">{{ item.icon }}</div>
                    <div class="hl-body">
                      <div class="hl-meta">
                        <span class="hl-chip">{{ item.category || '综合扫描' }}</span>
                        <span class="hl-chip source">{{ item.source || '数据源待确认' }}</span>
                        <span class="hl-chip source">{{ item.date || '日期待确认' }}</span>
                      </div>
                      <div class="hl-label">{{ item.title }}</div>
                      <div class="hl-desc">{{ item.desc }}</div>
                    </div>
                  </div>
                </template> </template
              ><template v-else>
                <div style="text-align: center; color: var(--muted); padding: 20px">亮点加载中...</div>
              </template>
            </div>
          </div>
          <!-- 风险点（≤3条）-->
          <div class="hl-card weakness">
            <div class="hl-title">近期风险点</div>
            <div id="riskBox">
              <template v-if="hasAnalysis">
                <template v-for="item in ai.risks" :key="item.title">
                  <div class="hl-item">
                    <div class="hl-icon">{{ item.icon }}</div>
                    <div class="hl-body">
                      <div class="hl-meta">
                        <span class="hl-chip">{{ item.category || '综合扫描' }}</span>
                        <span class="hl-chip source">{{ item.source || '数据源待确认' }}</span>
                        <span class="hl-chip source">{{ item.date || '日期待确认' }}</span>
                      </div>
                      <div class="hl-label">{{ item.title }}</div>
                      <div class="hl-desc">{{ item.desc }}</div>
                    </div>
                  </div>
                </template> </template
              ><template v-else>
                <div style="text-align: center; color: var(--muted); padding: 20px">风险点加载中...</div>
              </template>
            </div>
          </div>
        </div>
      </div>
      <!-- ====== 模块六：风险扫描与投顾评分 ====== -->
      <div class="section" id="score">
        <div class="section-title">六、财务风险扫描与投顾评分</div>
        <div class="card" style="margin-bottom: 20px">
          <div class="card-sub">VSignals 财务风险扫描</div>
          <div
            style="
              padding: 12px 16px;
              background: var(--accent-light);
              border-left: 4px solid var(--accent);
              margin-bottom: 14px;
              line-height: 1.7;
            "
          >
            <strong>行业特点与风险解析</strong>
            <div id="financialRiskInsightsText">正在结合行业特点核验风险告警...</div>
            <div id="financialRiskPeriod" class="data-note"></div>
          </div>
          <div class="risk-scan-grid">
            <div class="risk-scan-summary" id="riskScanSummary">
              <div class="risk-scan-tile">
                <div class="rk">风险标签</div>
                <div class="rv">{{ risk_summary.label || '加载中' }}</div>
              </div>
              <div class="risk-scan-tile">
                <div class="rk">风险分</div>
                <div class="rv">{{ risk_summary.score || '--' }}</div>
              </div>
              <div class="risk-scan-tile">
                <div class="rk">风险项</div>
                <div class="rv">{{ risk_summary.risk_count ?? '--' }}</div>
              </div>
              <div class="risk-scan-tile">
                <div class="rk">重点/中等</div>
                <div class="rv">
                  {{
                    risk_summary.items
                      ? (risk_summary.high_count || 0) + '/' + (risk_summary.medium_count || 0)
                      : '--'
                  }}
                </div>
              </div>
            </div>
            <div class="risk-scan-list" id="riskScanList">
              <template v-if="risk_summary.items?.length">
                <template v-for="item in risk_summary.items" :key="item.name">
                  <div class="risk-scan-row">
                    <strong>{{ item.name }}</strong>
                    <span>{{ item.period }}</span>
                    <span
                      class="risk-level"
                      :class="item.level >= 4 ? 'high' : item.level >= 3 ? 'mid' : ''"
                      >{{ item.level_text }}</span
                    >
                    <span>{{ item.description }}</span>
                  </div>
                </template> </template
              ><template v-else>
                <div class="risk-scan-row">
                  <strong>扫描中</strong><span>--</span><span class="risk-level">--</span
                  ><span>等待 VSignals 财务风险扫描返回。</span>
                </div>
              </template>
            </div>
          </div>
        </div>
        <div class="chart-row">
          <!-- 雷达图：六维综合评分 -->
          <div class="chart-box">
            <canvas id="radarChart" width="300" height="300"></canvas>

            <div
              class="factor-insights-box"
              id="factorInsightsBox"
              style="
                margin-top: 14px;
                padding: 14px 16px;
                background: var(--accent-light);
                border: 1px solid rgba(47, 99, 255, 0.15);
                border-radius: 10px;
              "
            >
              <div style="font-size: 13px; font-weight: 800; color: var(--accent); margin-bottom: 10px">
                💡 六维因子 AI 研判与含义解读
              </div>
              <div
                class="factor-grid"
                id="factorInsightsGrid"
                style="
                  display: grid;
                  grid-template-columns: 1fr 1fr;
                  gap: 10px;
                  font-size: 12.5px;
                  color: var(--text);
                  line-height: 1.6;
                "
              >
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>📊 估值：</strong><span id="fiValuation">加载中...</span>
                </div>
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>🏆 质量：</strong><span id="fiQuality">加载中...</span>
                </div>
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>🛡️ 安全：</strong><span id="fiSafety">加载中...</span>
                </div>
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>🚀 成长：</strong><span id="fiGrowth">加载中...</span>
                </div>
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>📈 预期：</strong><span id="fiExpectation">加载中...</span>
                </div>
                <div
                  style="
                    padding: 8px 10px;
                    background: var(--card);
                    border: 1px solid var(--border);
                    border-radius: 6px;
                  "
                >
                  <strong>⚡ 趋势：</strong><span id="fiTrend">加载中...</span>
                </div>
              </div>
            </div>
            <!-- 雷达图指标说明 -->
            <div class="radar-desc">
              <div class="rd-title">投顾六维评分指标说明</div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span
                  ><strong>估值因子：</strong>分析当前估值相对于历史分位数及行业中枢的性价比与安全边际</span
                >
              </div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span><strong>质量因子：</strong>评估企业ROE、毛利率、资产使用效率及财报科目的健康度</span>
              </div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span><strong>安全因子：</strong>评测偿债能力、杠杆率水平以及公司财务层面的安全垫</span>
              </div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span><strong>成长因子：</strong>考量主营营业收入、净利润的增长潜力与业绩爆发性</span>
              </div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span><strong>预期因子：</strong>跟踪分析师一致预期、业绩超预期幅度以及未来的上修空间</span>
              </div>
              <div class="rd-item">
                <span class="rd-dot">●</span
                ><span
                  ><strong>趋势因子：</strong>结合近期技术面走势、量价配合度与主力资金流向进行动能评估</span
                >
              </div>
              <div
                class="rd-item"
                style="margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--border)"
              >
                <span class="rd-dot">★</span
                ><span id="radarSummary">
                  <strong>综合评分 {{ display_score || '--' }}/100：</strong>
                  <template v-if="display_score">
                    对应实时六维图中的安全评分；不代表单独的财务或技术风险结论。 </template
                  ><template v-else> 数据整理中... </template>
                </span>
              </div>
            </div>
          </div>
          <!-- 关注事项 Top5 -->
          <div
            class="card"
            style="margin-bottom: 0; display: flex; flex-direction: column; justify-content: space-between"
          >
            <div>
              <div class="card-sub">关注事项 Top 5</div>
              <ul id="top5Box" style="list-style: none">
                <template v-if="hasAnalysis">
                  <template v-for="(it, index) in ai.top5" :key="index">
                    <li
                      :style="issueStyle(it.level)"
                      style="
                        padding: 10px 14px;
                        margin-bottom: 8px;
                        border-radius: 8px;
                        font-size: 14px;
                        display: flex;
                        align-items: flex-start;
                        gap: 10px;
                        border: 1px solid rgba(255, 255, 255, 0.03);
                      "
                    >
                      <span style="font-weight: 700; min-width: 20px; text-align: center">{{
                        index + 1
                      }}</span>
                      <span
                        ><strong>{{ it.title.split(' — ')[0] }}</strong>
                        <template v-if="it.title.includes(' — ')">— {{ it.title.split(' — ')[1] }}</template>
                        <span class="tag" :class="it.level === '重点关注' ? 'tag-neg' : 'tag-neu'">{{
                          it.level
                        }}</span></span
                      >
                    </li>
                  </template> </template
                ><template v-else>
                  <div style="text-align: center; color: var(--muted); padding: 20px">关注事项加载中...</div>
                </template>
              </ul>
              <div class="news-top10">
                <div class="news-top10-title">近期新闻 Top 10</div>
                <div class="news-ai-summary" id="newsAiSummary">
                  <div class="news-ai-head">
                    <span class="news-sentiment">AI研判</span>
                    <span>原始新闻优先展示，客观数据就绪后自动生成摘要</span>
                  </div>
                </div>
                <div id="recentNewsBox">
                  <template v-if="cached_news.length">
                    <template v-for="(news, index) in cached_news.slice(0, 10)" :key="index">
                      <a class="news-row" :href="safeLink(news.url)" target="_blank" rel="noopener">
                        <span class="news-rank">{{ index + 1 }}</span>
                        <span class="news-body">
                          <span class="news-title">{{ news.title }}</span>
                          <span class="news-meta"
                            >{{ news.src || '腾讯新闻' }} · {{ news.time || '--' }}</span
                          >
                        </span>
                      </a>
                    </template> </template
                  ><template v-else>
                    <div class="data-note">近期新闻加载中...</div>
                  </template>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- ====== 模块七：投资策略 ====== -->
      <div class="section" id="strategy">
        <div class="section-title">七、投资策略建议</div>
        <div class="card" style="margin-bottom: 20px">
          <!-- 结合短中长期的统一持股策略 AI 结论 -->
          <div
            style="
              font-size: 14px;
              line-height: 1.8;
              padding: 16px 18px;
              background: var(--accent-light);
              border: 1px solid rgba(47, 99, 255, 0.2);
              border-radius: 10px;
              margin-bottom: 16px;
              color: var(--text);
            "
            id="strategyConclusionBox"
          >
            <template v-if="strat.conclusion">
              <span style="white-space: pre-line">{{ strat.conclusion }}</span> </template
            ><template v-else>
              <strong>【综合持股结论】</strong>：<span style="color: var(--muted)">加载中...</span>
            </template>
          </div>
          <!-- 建议仓位提示 -->
          <div
            style="
              display: flex;
              align-items: center;
              justify-content: space-between;
              padding: 12px 16px;
              background: var(--card);
              border: 1px solid var(--border);
              border-radius: 8px;
            "
          >
            <span style="font-size: 13.5px; font-weight: 700; color: var(--text)">建议整体控制仓位：</span>
            <span style="font-size: 16px; font-weight: 900; color: var(--accent)" id="stratPosVal">{{
              strat.band?.pos || '20-30%'
            }}</span>
          </div>
        </div>
        <!-- ====== 当前市场分析卡片 ====== -->
        <div class="card" style="margin-bottom: 20px">
          <div class="card-sub">当前市场分析</div>

          <div
            style="
              background: var(--accent-light);
              border-radius: 10px;
              padding: 16px;
              border: 1px solid rgba(47, 99, 255, 0.15);
              margin-bottom: 18px;
            "
          >
            <div
              style="
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 12px;
                flex-wrap: wrap;
              "
            >
              <div>
                <div style="font-size: 13.5px; color: var(--accent); margin-bottom: 4px; font-weight: 800">
                  行业配置风格研判
                </div>
                <div style="font-size: 12.5px; color: var(--muted); line-height: 1.6">
                  以行业配置网站推荐行业为市场风格主口径，结合 VSignals 行业内评分筛选调优标的。
                </div>
              </div>
              <a
                id="allocationSourceLink"
                :href="
                  safeLink(allocation_view.url) || 'https://www.vsignals.cn/index/industry-allocation-new'
                "
                target="_blank"
                rel="noopener noreferrer"
                style="color: var(--accent); font-weight: 800; text-decoration: none; font-size: 12.5px"
                >查看行业配置原始依据</a
              >
            </div>
            <button
              type="button"
              class="refresh-icon-btn"
              title="同步行业配置"
              aria-label="同步行业配置"
              @click="actions?.syncIndustryAllocation($event.currentTarget)"
            >
              <svg
                viewBox="0 0 24 24"
                width="18"
                height="18"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                aria-hidden="true"
              >
                <path d="M20 7v5h-5" />
                <path d="M19 12a7 7 0 1 0-2 5M20 12a8 8 0 0 0-2-6" />
              </svg>
            </button>
            <div class="allocation-grid" id="allocationGrid">
              <template v-if="allocation_items.length">
                <template v-for="item in allocation_items.slice(0, 3)" :key="item.name">
                  <div class="allocation-card">
                    <div class="name">{{ item.name }}</div>
                    <div class="meta">
                      {{ item.rating || '--' }} · {{ item.tactic || '--' }} · 综合{{
                        item.total_score || '--'
                      }}
                    </div>
                    <div class="reason">
                      {{ item.opinion || item.headline || '行业景气、估值和交易确认相对占优。' }}
                    </div>
                  </div>
                </template> </template
              ><template v-else>
                <div class="allocation-card">
                  <div class="name">行业配置读取中</div>
                  <div class="meta">等待 VSignals 最新行业配置</div>
                  <div class="reason">推荐行业返回后会同步生成市场风格和调优候选。</div>
                </div>
              </template>
            </div>
          </div>
          <div class="market-grid">
            <!-- 市场走势与成交风格 -->
            <div
              style="
                background: var(--bg);
                border-radius: 10px;
                padding: 18px;
                border: 1px solid var(--border);
              "
            >
              <div style="font-size: 13.5px; color: var(--muted); margin-bottom: 8px; font-weight: 700">
                📈 市场走势与成交风格
              </div>
              <div style="font-size: 13.5px; line-height: 1.75; color: var(--text)" id="marketTrend">
                <template v-if="hasAnalysis">{{ market.trend }}</template
                ><template v-else>加载中...</template>
              </div>
            </div>
            <!-- 短期趋势与主线 -->
            <div
              style="
                background: var(--bg);
                border-radius: 10px;
                padding: 18px;
                border: 1px solid var(--border);
              "
            >
              <div style="font-size: 13.5px; color: var(--muted); margin-bottom: 8px; font-weight: 700">
                短期趋势与主线预判
              </div>
              <div style="font-size: 13.5px; line-height: 1.75; color: var(--text)">
                <div style="margin-bottom: 6px">
                  <strong style="color: var(--red)">运行趋势：</strong>调整探底阶段
                </div>
                <div style="margin-bottom: 6px">
                  <strong>主线①：</strong
                  ><span style="color: var(--accent); font-weight: 700" id="marketMain1"
                    ><template v-if="hasAnalysis">{{ market.main1 }}</template
                    ><template v-else>--</template></span
                  >
                </div>
                <div style="margin-bottom: 6px">
                  <strong>主线②：</strong
                  ><span style="color: var(--accent); font-weight: 700" id="marketMain2"
                    ><template v-if="hasAnalysis">{{ market.main2 }}</template
                    ><template v-else>--</template></span
                  >
                </div>
                <div style="margin-bottom: 6px">
                  <strong>防御线：</strong
                  ><span style="color: var(--green); font-weight: 700" id="marketDefense"
                    ><template v-if="hasAnalysis">{{ market.defense }}</template
                    ><template v-else>--</template></span
                  >
                </div>
              </div>
            </div>
          </div>
          <!-- 仓位建议 -->
          <div
            style="
              background: var(--accent-light);
              border-radius: 10px;
              padding: 20px;
              border: 1px solid rgba(47, 99, 255, 0.15);
            "
          >
            <div style="font-size: 15px; font-weight: 700; color: var(--accent); margin-bottom: 14px">
              💰 仓位建议
            </div>
            <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px">
              <div style="text-align: center">
                <div style="font-size: 28px; font-weight: 800; color: var(--green)" id="posControl">
                  <template v-if="hasAnalysis">{{ market.position_control }}</template
                  ><template v-else>--</template>
                </div>
                <div style="font-size: 13px; color: var(--muted); margin-top: 4px">总仓位控制</div>
              </div>
              <div style="text-align: center">
                <div style="font-size: 28px; font-weight: 800; color: var(--accent)" id="posMain">
                  <template v-if="hasAnalysis">{{ market.position_ai }}</template
                  ><template v-else>--</template>
                </div>
                <div style="font-size: 13px; color: var(--muted); margin-top: 4px">核心/科技主线</div>
              </div>
              <div style="text-align: center">
                <div style="font-size: 28px; font-weight: 800; color: var(--gold)" id="posDefense">
                  <template v-if="hasAnalysis">{{ market.position_dividend }}</template
                  ><template v-else>--</template>
                </div>
                <div style="font-size: 13px; color: var(--muted); margin-top: 4px">防守/高股息配置</div>
              </div>
            </div>
            <div
              id="addCondition"
              style="
                margin-top: 16px;
                padding: 12px 16px;
                background: rgba(231, 76, 60, 0.04);
                border-radius: 6px;
                font-size: 12.5px;
                color: var(--red);
                line-height: 1.6;
                border-left: 3px solid var(--red);
              "
            >
              <strong>⚠️ 加仓条件：</strong><template v-if="hasAnalysis">{{ market.add_condition }}</template
              ><template v-else>加载中...</template>
            </div>
          </div>
        </div>
        <!-- 换股策略单列卡片：两个子模块 -->
        <div class="card">
          <div class="card-sub">换股策略参考</div>
          <div class="swap-tabs">
            <button
              class="swap-tab-btn active-swap"
              id="swapBtn"
              @click="actions?.switchSwapTab('swap-exchange', $event.currentTarget)"
            >
              申万同行业内换股
            </button>
            <button
              class="swap-tab-btn"
              id="optBtn"
              @click="actions?.switchSwapTab('swap-optimize', $event.currentTarget)"
            >
              市场推荐行业标的
            </button>
          </div>
          <!-- 子模块①：换股 -->
          <div id="swap-exchange" class="swap-panel active">
            <div class="st-card swap">
              <h4>申万同行业内换股参考</h4>
              <table style="font-size: 13.5px; margin-bottom: 16px">
                <thead>
                  <tr>
                    <th>标的</th>
                    <th>代码</th>
                    <th>PE(TTM)</th>
                    <th>成长/预期</th>
                    <th>市值</th>
                    <th>换股逻辑</th>
                  </tr>
                </thead>
                <tbody id="swapTableBody">
                  <template v-if="hasAnalysis">
                    <template v-if="ai.swap?.length">
                      <template v-for="s in ai.swap.slice(0, 4)" :key="s.code">
                        <tr class="selectable-row swap-candidate-row" :data-code="s.code" :data-name="s.name">
                          <td>
                            <strong>{{ s.name }}</strong>
                          </td>
                          <td>{{ s.code }}</td>
                          <td>{{ s.pe }}</td>
                          <td>{{ s.growth }}</td>
                          <td>{{ s.cap }}</td>
                          <td class="swap-reason" :data-code="s.code">
                            {{ s.logic }}
                            <div class="candidate-actions">
                              <button
                                class="candidate-btn primary"
                                type="button"
                                :data-compare-code="s.code"
                                :data-compare-name="s.name"
                                data-compare-kind="swap"
                              >
                                查看对比
                              </button>
                              <button
                                class="candidate-btn"
                                type="button"
                                :data-ai-question="`对比${name}和${s.name}，是否需要考虑换股？`"
                              >
                                问慧投AI
                              </button>
                            </div>
                          </td>
                        </tr>
                      </template> </template
                    ><template v-else>
                      <tr>
                        <td colspan="6" style="text-align: center; color: var(--muted); padding: 20px">
                          暂无可用申万同行业候选，优先按仓位和止损纪律管理当前持仓。
                        </td>
                      </tr>
                    </template> </template
                  ><template v-else>
                    <tr>
                      <td colspan="6" style="text-align: center; color: var(--muted)">加载中...</td>
                    </tr>
                  </template>
                </tbody>
              </table>
              <div
                style="
                  padding: 14px 18px;
                  background: rgba(142, 68, 173, 0.04);
                  border-radius: 8px;
                  font-size: 13.5px;
                  line-height: 1.7;
                  border-left: 3px solid #8e44ad;
                "
                id="swapAdvice"
              >
                <strong>投顾建议：</strong
                ><span id="swapAdviceText">{{
                  ai.swap_advice || 'AI 正在比较当前标的与候选标的，稍后给出明确换股结论。'
                }}</span>
              </div>
              <div style="margin-top: 16px">
                <div style="font-size: 13.5px; color: var(--muted); margin-bottom: 8px; font-weight: 700">
                  换股后一年收益曲线对比
                </div>
                <div class="curve-status" id="swapCurveStatus">
                  点击上方候选标的后，曲线将切换到对应标的。
                </div>
                <div class="chart-panel">
                  <canvas id="swapCurveChart"></canvas>
                </div>
              </div>
            </div>
          </div>
          <!-- 子模块②：调优 -->
          <div id="swap-optimize" class="swap-panel">
            <div class="st-card opt">
              <h4>市场推荐行业 · 调优标的参考</h4>
              <div style="font-size: 13px; color: var(--muted); margin-bottom: 16px">
                当前推荐逻辑：读取行业配置网站推荐行业，再结合 VSignals 行业内股票评分筛选可观察标的。
                <a
                  href="https://www.vsignals.cn/index/industry-allocation-new"
                  target="_blank"
                  rel="noopener noreferrer"
                  style="color: var(--accent); font-weight: 700; text-decoration: none"
                  >查看最新行业配置依据</a
                >
              </div>
              <div class="rec-grid" id="optGrid">
                <template v-if="hasAnalysis">
                  <template v-if="ai.optimize?.length">
                    <template v-for="it in ai.optimize.slice(0, 4)" :key="it.code">
                      <div
                        class="rec-card score-high selectable-card opt-candidate-card"
                        :data-code="it.code"
                        :data-name="it.name"
                      >
                        <div class="rec-name">
                          {{ it.name }}
                          <span class="rec-badge rb-green">{{ it.badge }}</span>
                        </div>
                        <div class="rec-code">{{ it.code }} · {{ it.industry }}</div>
                        <div class="rec-row">
                          <span class="rk">智选50</span><span class="rv">{{ it.score }}/100</span>
                        </div>
                        <div class="rec-row">
                          <span class="rk">技术评分</span
                          ><span class="rv" style="color: var(--green)">{{ it.tech_score }}</span>
                        </div>
                        <div class="rec-row">
                          <span class="rk">PE(TTM)</span><span class="rv">{{ it.pe }}</span>
                        </div>
                        <div class="rec-row">
                          <span class="rk">成长/预期</span><span class="rv">{{ it.growth }}</span>
                        </div>
                        <div class="rec-row">
                          <span class="rk">推荐理由</span
                          ><span
                            class="rv opt-reason"
                            :data-code="it.code"
                            style="font-size: 12px; line-height: 1.6; padding-top: 4px"
                            >{{ it.reason }}</span
                          >
                        </div>
                        <div class="candidate-actions">
                          <button
                            class="candidate-btn primary"
                            type="button"
                            :data-compare-code="it.code"
                            :data-compare-name="it.name"
                            data-compare-kind="opt"
                          >
                            查看对比
                          </button>
                          <button
                            class="candidate-btn"
                            type="button"
                            :data-ai-question="`对比${name}和${it.name}，市场风格调优是否应该切换？`"
                          >
                            问慧投AI
                          </button>
                        </div>
                      </div>
                    </template> </template
                  ><template v-else>
                    <div style="text-align: center; color: var(--muted); padding: 20px; width: 100%">
                      暂无可用行业配置候选，等待行业推荐与 VSignals 评分返回。
                    </div>
                  </template> </template
                ><template v-else>
                  <div style="text-align: center; color: var(--muted); padding: 20px; width: 100%">
                    调优标的加载中...
                  </div>
                </template>
              </div>
              <div style="margin-top: 16px">
                <div style="font-size: 13.5px; color: var(--muted); margin-bottom: 8px; font-weight: 700">
                  市场推荐行业标的一年收益曲线对比
                </div>
                <div class="curve-status" id="optCurveStatus">
                  点击上方行业配置候选标的后，曲线将切换到对应标的。
                </div>
                <div class="chart-panel">
                  <canvas id="optCurveChart"></canvas>
                </div>
              </div>
              <div
                style="
                  padding: 14px 18px;
                  background: rgba(230, 126, 34, 0.04);
                  border-radius: 8px;
                  font-size: 13.5px;
                  line-height: 1.7;
                  border-left: 3px solid #e67e22;
                "
                id="optAdvice"
              >
                <strong>调优建议：</strong
                ><span id="optAdviceText">{{
                  ai.optimize_advice || 'AI 正在比较当前标的与市场风格候选，稍后给出明确调优结论。'
                }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="footer">
        <div class="extension-grid">
          <div class="extension-item">
            <strong>客户持仓批量诊断</strong
            ><span>同一框架可扩展到客户组合，批量识别高风险持仓和换股候选。</span>
          </div>
          <div class="extension-item">
            <strong>股票池动态筛选</strong
            ><span>基于六维评分、财务风险、行业配置和相对收益生成可维护股票池。</span>
          </div>
          <div class="extension-item">
            <strong>投顾沟通口径生成</strong
            ><span>慧投AI 可把报告事实转成客户沟通摘要，并保留数据口径和风险边界。</span>
          </div>
          <div class="extension-item">
            <strong>企微/APP/API 接入</strong
            ><span>当前单股报告能力可封装为接口，供投顾工作台和客户触达场景复用。</span>
          </div>
        </div>
        <div style="margin-top: 18px">
          慧投AI 投顾赋能系统自动生成 &nbsp;|&nbsp; 数据截至当前最新交易日 &nbsp;|&nbsp;
          下次评估建议：T+7交易日后
        </div>
      </div>
    </div>
  </main>
</template>
<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { mountReport, type StockSnapshot } from './interactions.js'
import StockSwitcher from './StockSwitcher.vue'
import './report.css'

// The parent keys this document by snapshot. After first paint the report owns its live regions.
const props = defineProps<{ snapshot: StockSnapshot }>()
const emit = defineEmits<{ navigate: [symbol: string]; refresh: [] }>()
const root = ref<HTMLElement>()
let actions: ReturnType<typeof mountReport> | undefined
onMounted(() => {
  actions = mountReport(root.value!, props.snapshot, () => emit('refresh'))
})
onBeforeUnmount(() => actions?.dispose())

const {
  symbol,
  quote,
  analysis: ai = {},
  market: market_snapshot = {},
  industry: industry_levels = {},
} = props.snapshot
const name = quote.name || symbol
const positive = Number(quote.change_pct ?? 0) >= 0
const quote_time = quote.datetime || quote.date
const stamp = props.snapshot.updated_at?.replace('T', ' ').slice(0, 16)
const data_date = market_snapshot.datetime || quote.datetime || market_snapshot.date || quote.date || stamp
const generated_at = market_snapshot.generated_at || stamp
const hasAnalysis = Object.keys(ai).length > 0
const display_score = ai.radar?.[2]
const risk_summary = ai.financial_risk_summary || {}
const cached_news = props.snapshot.facts?.news || ai.recent_news || []
const strat = ai.strategy || {}
const market = ai.market || {}
const allocation_view = ai.market_allocation_view || {}
const allocation_items = allocation_view.recommended || []
const dimensions = [
  ['趋势方向', '判断趋势与所处阶段'],
  ['结构位置', '识别形态与关键区间'],
  ['动能指标', '衡量强弱与交易节奏'],
]
const target = (key: string) => quote[key] || market_snapshot[key]
const price = (n: string | number) => '¥' + Number(n).toFixed(2)
const low = target('target_low'),
  high = target('target_high'),
  avg = target('target_avg')
const range =
  low && high && Number(low) !== Number(high)
    ? price(low) + '–' + Number(high).toFixed(2)
    : low || high
      ? price(low || high)
      : avg
        ? '均值' + price(avg)
        : '暂无'
const count = target('forecast_institutions')
const targetText =
  (target('target_source') || '目标价参考') + ' ' + range + (count ? ' · ' + count + '家' : '')
function safeLink(url?: string) {
  return url && /^https?:\/\//i.test(url) ? url : undefined
}
function issueStyle(level: string) {
  const severe = level === '重点关注'
  return {
    background: severe ? 'rgba(231,76,60,.08)' : 'rgba(243,156,18,.08)',
    color: severe ? '#e74c3c' : '#f39c12',
  }
}
</script>
