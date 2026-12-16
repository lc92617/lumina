// Wealth Pilot report.html interactions. Each mount owns its DOM, charts and asynchronous work.
import Chart from './chart.js'
import * as echarts from 'echarts'
import { authorizedFetch } from '@/api/modules/wealth-advisor'
import { WEALTH_ADVISOR_PATH } from '@/utils/app-redirect'

export function mountReport(root, snapshot, refresh) {
  const lifecycle = new AbortController()
  const state = {}
  const byId = (id) => root.querySelector('#' + id)
  const timers = new Set()
  const intervals = new Set()
  function setTimeout(fn, ms) {
    if (lifecycle.signal.aborted) return
    const id = window.setTimeout(() => {
      timers.delete(id)
      fn()
    }, ms)
    timers.add(id)
    return id
  }
  function setInterval(fn, ms) {
    if (lifecycle.signal.aborted) return
    const id = window.setInterval(fn, ms)
    intervals.add(id)
    return id
  }
  function fetch(url, options = {}) {
    if (lifecycle.signal.aborted) return Promise.reject(lifecycle.signal.reason)
    const signal = options.signal ? AbortSignal.any([lifecycle.signal, options.signal]) : lifecycle.signal
    return authorizedFetch(url, { ...options, signal })
  }
  const {
    symbol,
    quote = {},
    analysis: cachedReportAi = {},
    market: marketSnapshot = {},
    facts: cachedDeepFacts = {},
  } = snapshot
  const isLoggedIn = true
  const needsCalc = snapshot.needs_calc
  const reportGeneratedAt = marketSnapshot.generated_at || snapshot.updated_at
  const fallbackPeText = quote.pe || '--'
  const advisorInitialScore = cachedReportAi.radar?.[2] || 0
  const appBasePath = WEALTH_ADVISOR_PATH + 'api/wealth-pilot'
  const usageStockName = quote.name || symbol
  let observer
  /* Financial statement and official factor-ID report adapter. */
  const financeDashboardState = {
    trend: null,
    chart: null,
    metric: 'revenue',
    category: '盈利能力',
    period: null,
  }

  function renderFinanceDashboard(data) {
    const root = byId('finance')
    const trend = data?.financial_trend
    if (!root || !trend?.income?.periods?.length) return
    financeDashboardState.trend = trend
    const state = financeDashboardState
    const periods = trend.income.periods
    const meta = trend.income.period_meta || []
    const metrics = trend.indicators?.metrics || {}
    const definitions = {
      revenue: { name: '营业总收入', section: 'income', field: '营业总收入' },
      profit: {
        name: '归母净利润',
        section: 'income',
        field: '归属于母公司股东的净利润',
      },
      gross: {
        name: '毛利率',
        section: 'indicators',
        field: '毛利率',
        ratio: true,
      },
      roe: { name: 'ROE', section: 'indicators', field: 'ROE', ratio: true },
      cash: {
        name: '经营现金流',
        section: 'cashflow',
        field: '经营活动产生的现金流量净额',
      },
    }
    const annual = periods.map((p, i) => i).filter((i) => meta[i]?.type === 'FY')
    if (!periods.includes(state.period)) state.period = periods[annual.at(-1) ?? periods.length - 1]
    const valueText = (value, ratio = false) =>
      value === null || value === undefined
        ? '--'
        : ratio
          ? formatPct(value, 1).replace(/^\+/, '')
          : formatMoneyCN(value)
    const select = root.querySelector('#financeReportSelect')
    select.innerHTML = periods
      .map(
        (p) =>
          `<option value="${escapeHtml(p)}" ${p === state.period ? 'selected' : ''}>${escapeHtml(p)}</option>`,
      )
      .reverse()
      .join('')
    select.onchange = () => {
      state.period = select.value
      renderFinanceDashboard(data)
    }
    const current = periods.indexOf(state.period)
    root.querySelector('#financeOverview').innerHTML = Object.values(definitions)
      .map((def) => {
        const metric = trend[def.section]?.metrics?.[def.field] || {}
        const series = metric.values || []
        const value = series[current]
        const yoy = metric.yoy?.[current]
        const samples = series
          .slice(0, current + 1)
          .filter((v) => v !== null && Number.isFinite(Number(v)))
          .slice(-6)
        const maximum = Math.max(...samples.map(Math.abs), 1)
        const bars = samples
          .map(
            (v, i) =>
              `<rect x="${i * 11}" y="${44 - (Math.abs(v) / maximum) * 38}" width="7" height="${(Math.abs(v) / maximum) * 38}" rx="1" fill="${i === samples.length - 1 ? '#5691ff' : '#c2d7ff'}"/>`,
          )
          .join('')
        return `<div class="finance-stat"><div class="finance-stat-label">${def.name}（${escapeHtml(state.period)}）</div><div class="finance-stat-value">${valueText(value, def.ratio)}</div><div class="finance-stat-note">${!def.ratio && yoy !== null && yoy !== undefined ? `<span class="${metricClass(yoy)}">${formatPct(yoy, 1)}</span> 同比` : def.ratio ? (metric.calculated === false ? 'VSignals' : '报表比率') : ''}</div><svg viewBox="0 0 70 46" aria-hidden="true">${bars}</svg></div>`
      })
      .join('')
    const tabs = root.querySelector('#financeTrendTabs')
    tabs.innerHTML = Object.entries(definitions)
      .map(
        ([key, def]) =>
          `<button type="button" data-metric="${key}" class="${state.metric === key ? 'active' : ''}">${def.name}</button>`,
      )
      .join('')
    tabs.querySelectorAll('button').forEach(
      (button) =>
        (button.onclick = () => {
          state.metric = button.dataset.metric
          renderFinanceDashboard(data)
        }),
    )
    const def = definitions[state.metric]
    const selectedMetric = trend[def.section]?.metrics?.[def.field] || {}
    const indexes = annual.length ? annual : periods.map((p, i) => i)
    const series = indexes.map((i) => selectedMetric.values?.[i] ?? null)
    const yoys = indexes.map((i) => selectedMetric.yoy?.[i] ?? null)
    root.querySelector('#financeTrendPeriod').textContent = indexes.map((i) => periods[i]).join(' / ')
    root.querySelector('#financeMetricStrip').innerHTML =
      `<div class="metric-tile"><div class="mk">最新展示年度</div><div class="mv">${escapeHtml(periods[indexes.at(-1)])}</div></div><div class="metric-tile"><div class="mk">${def.name}</div><div class="mv">${valueText(series.at(-1), def.ratio)}</div></div><div class="metric-tile"><div class="mk">同比</div><div class="mv">${def.ratio ? '不适用' : formatPct(yoys.at(-1), 1)}</div></div>`
    if (state.chart) state.chart.destroy()
    const datasets = [
      {
        label: def.name,
        data: series.map((v) => (v === null ? null : Number(v) * (def.ratio ? 100 : 1e-8))),
        backgroundColor: '#377bff',
        borderRadius: 4,
        yAxisID: 'amount',
      },
    ]
    state.chart = new Chart(root.querySelector('#financeTrendChart'), {
      type: 'bar',
      data: { labels: indexes.map((i) => periods[i]), datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { boxWidth: 10 } },
          tooltip: {
            callbacks: {
              label: (c) =>
                `${c.dataset.label}：${c.raw === null ? '--' : Number(c.raw).toFixed(1)}${c.dataset.yAxisID === 'growth' || def.ratio ? '%' : '亿元'}`,
            },
          },
        },
        scales: {
          amount: {
            grid: { color: '#edf2f8' },
            title: { display: true, text: def.ratio ? '%' : '亿元' },
          },
          x: { grid: { color: '#edf2f8' } },
        },
      },
    })
    root.querySelector('#financeTrendNote').textContent = '年度趋势 · 最新报告期单独展示'
    const latest = periods.length - 1
    root.querySelector('#financeLatestReport').innerHTML =
      `<div><span>最新报告期 · ${escapeHtml(periods[latest])}</span><strong>${def.name} ${valueText(selectedMetric.values?.[latest], def.ratio)}</strong></div><div><span>${def.ratio ? '数据口径' : '去年同期比较'}</span><strong>${def.ratio ? (selectedMetric.calculated === false ? 'VSignals' : '报表比率') : formatPct(selectedMetric.yoy?.[latest], 1) + ' 同比'}</strong></div>`
    const categories = ['盈利能力', '成长能力', '营运能力', '偿债能力', '现金流', '资产负债']
    const indicatorTabs = root.querySelector('#financeIndicatorTabs')
    indicatorTabs.innerHTML = categories
      .map((c) => `<button type="button" class="${state.category === c ? 'active' : ''}">${c}</button>`)
      .join('')
    indicatorTabs.querySelectorAll('button').forEach(
      (b) =>
        (b.onclick = () => {
          state.category = b.textContent
          renderFinanceDashboard(data)
        }),
    )
    let rows = Object.entries(metrics)
      .filter(([, m]) => m.category === state.category)
      .map(([name, m]) => ({
        name,
        formula: m.formula,
        values: m.values,
        unit: m.unit,
      }))
    if (state.category === '成长能力')
      rows = Object.values(definitions)
        .filter((d) => !d.ratio)
        .map((d) => ({
          name: d.name + '同比',
          formula: '与去年相同报告期比较',
          values: trend[d.section]?.metrics?.[d.field]?.yoy || [],
          unit: 'ratio',
        }))
    if (state.category === '资产负债')
      rows = ['资产总计', '负债合计', '归属于母公司所有者权益合计', '货币资金', '存货', '应收账款'].map(
        (name) => ({
          name,
          formula: '原始资产负债表科目，报告期末时点',
          values: trend.balance?.metrics?.[name]?.values || [],
          unit: 'money',
        }),
      )
    root.querySelector('#financeIndicatorTable').innerHTML =
      `<thead><tr><th>指标</th>${periods.map((p) => `<th>${escapeHtml(p)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr><td title="${escapeHtml(row.formula || '')}">${escapeHtml(row.name)}</td>${periods.map((p, i) => `<td>${row.unit === 'ratio' ? valueText(row.values[i], true) : row.unit === 'money' ? valueText(row.values[i]) : row.values[i] === null || row.values[i] === undefined ? '--' : Number(row.values[i]).toFixed(2) + (row.unit === 'turnover' ? '次' : '倍')}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${periods.length + 1}">暂无数据</td></tr>`}</tbody>`
    const valuation = trend.valuation || {}
    root.querySelector('#financeValuationDate').textContent = valuation.date
      ? `数据截至 ${valuation.date}`
      : ''
    root.querySelector('#financeValuation').innerHTML = [
      { name: 'PE(TTM)', key: 'pe_ttm' },
      { name: 'PB(TTM)', key: 'pb' },
      { name: 'EV/EBITDA', key: 'ev_ebitda' },
    ]
      .map(
        (v) =>
          `<div class="finance-valuation-tile"><span>${v.name}</span><strong>${valuation[v.key] === null || valuation[v.key] === undefined ? '--' : Number(valuation[v.key]).toFixed(2)}<small>倍</small></strong>${!valuation.date && valuation.dates?.[v.key] ? `<span>${escapeHtml(valuation.dates[v.key])}</span>` : ''}</div>`,
      )
      .join('')
  }
  function appPath(path) {
    return appBasePath + path
  }
  const usageVisitId = Array.from(crypto.getRandomValues(new Uint8Array(16)), (value) =>
    value.toString(16).padStart(2, '0'),
  ).join('')

  function recordReportUsage(action, section = '') {
    if (!isLoggedIn) return
    fetch(appPath('/api/usage/event'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      keepalive: true,
      body: JSON.stringify({
        action,
        section,
        symbol: symbol.toUpperCase(),
        stock_name: usageStockName.slice(0, 70),
        visit_id: usageVisitId,
      }),
    }).catch(() => {})
  }
  recordReportUsage('report')
  byId('sectionNav')?.addEventListener('click', (event) => {
    const link = event.target.closest('a[href^="#"]')
    if (link) recordReportUsage('section', link.hash.slice(1))
  })
  byId('recentNewsBox')?.addEventListener('click', (event) => {
    if (event.target.closest('.news-row')) recordReportUsage('section', 'recentNewsBox')
  })
  async function refreshReportQuote() {
    try {
      const response = await fetch(appPath('/api/quote/' + encodeURIComponent(symbol)), { cache: 'no-store' })
      const payload = await response.json()
      const quote = payload?.data || payload
      const price = Number(quote?.price)
      if (!payload?.ok || !Number.isFinite(price) || price <= 0) return
      const changePct = Number(quote?.change_pct || 0)
      const color = changePct >= 0 ? 'var(--red)' : 'var(--green)'
      const sign = changePct >= 0 ? '▲ +' : '▼ '
      const setText = (id, text) => {
        const node = byId(id)
        if (node) node.textContent = text
      }
      const liveDatetime = quote.datetime || [quote.date, quote.time].filter(Boolean).join(' ') || quote.date
      Object.assign(marketSnapshot, quote, {
        date: quote.date || marketSnapshot.date,
        time: quote.time || marketSnapshot.time,
        datetime: liveDatetime || marketSnapshot.datetime,
      })
      const reportMetaLine = byId('reportMetaLine')
      if (reportMetaLine && marketSnapshot.datetime) {
        reportMetaLine.textContent = `数据截至：${marketSnapshot.datetime}；报告生成：${reportGeneratedAt}；截图或转述前请确认模块状态均已更新。`
      }
      setText('headerPrice', `¥${price.toFixed(2)}`)
      setText('headerChange', `${sign}${Math.abs(changePct).toFixed(2)}%`)
      setText('kpiPrice', `¥${price.toFixed(2)}`)
      setText(
        'kpiPrevClose',
        Number.isFinite(Number(quote.prev_close)) ? `¥${Number(quote.prev_close).toFixed(2)}` : '¥--',
      )
      setText('kpiChange', `${changePct.toFixed(2)}%`)
      const headerChange = byId('headerChange')
      const kpiChange = byId('kpiChange')
      if (headerChange) headerChange.style.color = color
      if (kpiChange) {
        kpiChange.classList.toggle('red', changePct >= 0)
        kpiChange.classList.toggle('green', changePct < 0)
      }
      if (quote.name) setText('headerName', quote.name)
      if (quote.market_cap && quote.market_cap !== '--') setText('tagCap', `总市值 ${quote.market_cap}`)
      if (quote.main_net_flow_20d_text && quote.main_net_flow_20d_text !== '--') {
        setText('tagFlow', `20日主力净流 ${quote.main_net_flow_20d_text}`)
      }
      if (quote.pe !== undefined && quote.pe !== null) {
        setText('tagPE', `PE(TTM) ${quote.pe}x`)
        setText('kpiPE', `${quote.pe}x`)
      }
      if (quote.turnover_rate !== undefined && quote.turnover_rate !== null) {
        setText('tagTurnover', `换手率 ${quote.turnover_rate}%`)
        setText('kpiTurnover', `${quote.turnover_rate}%`)
      }
      renderAdvisorSummary()
    } catch (error) {
      console.warn('报告实时行情刷新失败，保留最近有效价格', error)
    }
  }
  const reportCacheDay = () =>
    new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
  const reportCacheFresh = (stamp, seconds) =>
    Number.isFinite(Number(stamp)) &&
    Number(stamp) > 0 &&
    Date.now() / 1000 >= Number(stamp) &&
    Date.now() / 1000 - Number(stamp) < seconds
  const hasBasicCache =
    cachedReportAi.company_intro &&
    !['数据加载中...', '加载中...'].includes(cachedReportAi.company_intro) &&
    cachedReportAi.business_scope &&
    cachedReportAi.concepts?.length &&
    cachedReportAi.basic_cache_day === reportCacheDay()
  const hasHighlightsCache =
    cachedReportAi.highlights?.length &&
    cachedReportAi.risks?.length &&
    cachedReportAi.highlights_version === 2 &&
    cachedReportAi.highlights_cache_hour === Math.floor(Date.now() / 3600000)
  const hasMarketSwapCache =
    cachedReportAi.market_metrics_version === 5 &&
    cachedReportAi.market &&
    cachedReportAi.swap?.length &&
    cachedReportAi.allocation_cache_day === reportCacheDay()
  const hasResearchFactsCache =
    cachedDeepFacts.business_composition &&
    cachedDeepFacts.financial_trend?.schema_version === 3 &&
    reportCacheFresh(cachedDeepFacts.research_facts_fetched_at, 3600)
  const hasPriceHistoryCache =
    cachedDeepFacts.price_history && reportCacheFresh(cachedDeepFacts.price_history_fetched_at, 300)
  const hasDeepFactsCache = hasResearchFactsCache && hasPriceHistoryCache
  const cachedTechMaster = cachedDeepFacts.techmaster_day
  const cachedSwapCurve = cachedDeepFacts.swap_curve
  const cachedBrokerReports = cachedDeepFacts.broker_reports
  const hasSwapCurveCache =
    cachedSwapCurve?.series?.length >= 2 && reportCacheFresh(cachedSwapCurve.fetched_at, 300)
  const hasTechMasterCache = Boolean(
    cachedTechMaster &&
    cachedTechMaster.schema_version === 4 &&
    cachedTechMaster.chart_data?.length &&
    Date.now() / 1000 - cachedTechMaster.fetched_at < 300,
  )
  let radarChartInstance = null
  let businessMixChartInstance = null
  let techMasterChartInstance = null
  let activeTechMasterLayer = 'overview'
  let deferredBrokerLoader = null
  let advisorState = {
    reportAi: cachedReportAi || {},
    marketReady: hasMarketSwapCache,
    highlightsReady: hasHighlightsCache,
    deepFactsReady: hasDeepFactsCache,
    adviceReady: Boolean(cachedReportAi?.swap_advice || cachedReportAi?.optimize_advice),
    score: advisorInitialScore,
  }

  function initTheme() {
    const savedTheme = localStorage.getItem('report-theme') || 'light'
    root.setAttribute('data-theme', savedTheme)
  }

  function initSectionNav() {
    const links = Array.from(root.querySelectorAll('.section-nav-link'))
    if (!links.length) return
    const targets = links.map((link) => root.querySelector(link.getAttribute('href'))).filter(Boolean)
    const setActive = (id) => {
      links.forEach((link) => link.classList.toggle('active', link.getAttribute('href') === `#${id}`))
    }

    if (window.IntersectionObserver)
      observer = new IntersectionObserver(
        (entries) => {
          const visible = entries
            .filter((entry) => entry.isIntersecting)
            .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0]
          if (visible?.target?.id) setActive(visible.target.id)
        },
        {
          root,
          rootMargin: '-120px 0px -60% 0px',
          threshold: [0.08, 0.18, 0.35],
        },
      )
    targets.forEach((target) => observer?.observe(target))
    links.forEach((link) => {
      link.addEventListener('click', (event) => {
        event.preventDefault()
        const id = link.hash.slice(1)
        setActive(id)
        byId(id)?.scrollIntoView?.({ block: 'start' })
      })
    })
  }

  // ===== Tab Switch: 换股策略子模块 =====
  function switchSwapTab(id, btn) {
    root.querySelectorAll('.swap-panel').forEach((p) => p.classList.remove('active'))
    byId(id).classList.add('active')
    root.querySelectorAll('.swap-tab-btn').forEach((b) => b.classList.remove('active-swap', 'active-opt'))
    if (id === 'swap-exchange') btn.classList.add('active-swap')
    else btn.classList.add('active-opt')
  }

  // ===== Radar Chart =====
  function drawRadarChart(scores) {
    state.lastRadarData = scores
    renderFactorInsights(state.currentFactorInsights)
    renderScoreBreakdown(scores)
    const ctx = byId('radarChart').getContext('2d')

    // Get style variables based on current theme
    const isDark = root.getAttribute('data-theme') === 'dark'
    const gridColor = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)'
    const labelColor = isDark ? '#8e9bb5' : '#7f8c8d'
    const textColor = isDark ? '#f1f5f9' : '#2c3e50'

    if (radarChartInstance) {
      radarChartInstance.destroy()
    }

    radarChartInstance = new Chart(ctx, {
      type: 'radar',
      data: {
        labels: ['估值因子', '质量因子', '安全因子', '成长因子', '预期因子', '趋势因子'],
        datasets: [
          {
            label: '综合评分',
            data: scores,
            backgroundColor: isDark ? 'rgba(47, 99, 255, 0.15)' : 'rgba(21, 101, 192, 0.12)',
            borderColor: isDark ? '#2f63ff' : '#1565c0',
            borderWidth: 2,
            pointBackgroundColor: isDark ? '#2f63ff' : '#1565c0',
            pointHoverBackgroundColor: '#fff',
            pointRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: true,
        plugins: {
          legend: { display: false },
        },
        scales: {
          r: {
            grid: { color: gridColor },
            angleLines: { color: gridColor },
            pointLabels: {
              color: textColor,
              font: { size: 12, weight: 'bold' },
            },
            ticks: {
              stepSize: 20,
              color: labelColor,
              backdropColor: 'transparent',
            },
            min: 0,
            max: 100,
          },
        },
      },
    })
  }

  function renderScoreBreakdown(scores) {
    if (!Array.isArray(scores)) return
    const safetyScore = asNumber(scores[2])
    advisorState.score = safetyScore
    const summary = byId('radarSummary')
    if (summary)
      summary.textContent = `综合评分 ${safetyScore ?? '--'}/100：对应实时六维图中的安全评分；不代表单独的财务或技术风险结论。`
    renderAdvisorSummary()
  }

  function renderFactorInsights(insights) {
    state.currentFactorInsights = insights || state.currentFactorInsights || {}
    const scores = state.lastRadarData || cachedReportAi?.radar || [60, 55, 50, 50, 55, 50]
    const fallback = {
      valuation: `估值${scores[0] ?? 60}分，反映当前估值相对行业的吸引力。`,
      quality: `质量${scores[1] ?? 55}分，反映盈利能力与经营质量。`,
      safety: `安全${scores[2] ?? 50}分，反映偿债能力与财务安全垫。`,
      growth: `成长${scores[3] ?? 50}分，反映收入与利润增长动能。`,
      expectation: `预期${scores[4] ?? 55}分，反映机构预期与资金偏好。`,
      trend: `趋势${scores[5] ?? 50}分，反映近期量价与技术动能。`,
    }
    insights = state.currentFactorInsights
    const matches =
      Array.isArray(insights._scores) &&
      insights._scores.length === 6 &&
      insights._scores.every((score, index) => Number(score) === Number(scores[index]))
    if (!matches) insights = {}
    const map = {
      fiValuation: insights.valuation || fallback.valuation,
      fiQuality: insights.quality || fallback.quality,
      fiSafety: insights.safety || fallback.safety,
      fiGrowth: insights.growth || fallback.growth,
      fiExpectation: insights.expectation || fallback.expectation,
      fiTrend: insights.trend || fallback.trend,
    }
    for (const [index, [id, text]] of Object.entries(map).entries()) {
      const el = byId(id)
      const description = String(text || '')
        .replace(/(?:估值|质量|安全|成长|预期|趋势)?\s*\d+(?:\.\d+)?\s*分[，,:：]?/g, '')
        .trim()
      if (el) el.textContent = `${scores[index] ?? '--'}分 · ${description}`
    }
  }

  function formatMoneyCN(value) {
    const n = Number(value)
    if (!Number.isFinite(n)) return '--'
    const abs = Math.abs(n)
    if (abs >= 1e12) return (n / 1e12).toFixed(2) + '万亿'
    if (abs >= 1e8) return (n / 1e8).toFixed(2) + '亿'
    if (abs >= 1e4) return (n / 1e4).toFixed(2) + '万'
    return n.toFixed(2)
  }

  function formatPct(value, digits = 1) {
    const n = Number(value)
    if (!Number.isFinite(n)) return '--'
    return (n > 0 ? '+' : '') + (n * 100).toFixed(digits) + '%'
  }

  function chartTheme() {
    const isDark = root.getAttribute('data-theme') === 'dark'
    return {
      grid: isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)',
      text: isDark ? '#f1f5f9' : '#2c3e50',
      muted: isDark ? '#8e9bb5' : '#7f8c8d',
      accent: isDark ? '#2f63ff' : '#1565c0',
    }
  }

  function asNumber(value) {
    if (value === null || value === undefined || value === '') return null
    const n = Number(value)
    return Number.isFinite(n) ? n : null
  }

  function parsePercentNumber(value) {
    const n = Number(
      String(value ?? '')
        .replace('%', '')
        .replace('+', '')
        .trim(),
    )
    return Number.isFinite(n) ? n : null
  }

  function firstUsefulText(items, fields = ['desc', 'title']) {
    for (const item of items || []) {
      for (const field of fields) {
        const text = String(item?.[field] ?? '').trim()
        if (text && text !== '--' && !text.includes('加载中')) return text
      }
    }
    return ''
  }

  function advisorScore() {
    const explicit = asNumber(advisorState.score)
    if (explicit !== null) return explicit
    const scores = state.lastRadarData || cachedReportAi?.radar || []
    if (!Array.isArray(scores) || !scores.length) return null
    return asNumber(scores[2])
  }

  function isWeakStrategy(text) {
    return /下|弱|空|回撤|承压|调整|谨慎/.test(String(text || ''))
  }

  function buildAdvisorStatus() {
    const items = [
      ['行情', true],
      ['公司', hasBasicCache || Boolean(advisorState.reportAi?.company_intro)],
      ['风险', advisorState.highlightsReady],
      ['策略', advisorState.marketReady],
      ['换股', advisorState.marketReady && Array.isArray(advisorState.reportAi?.swap)],
      ['深度', advisorState.deepFactsReady],
      ['AI理由', advisorState.adviceReady],
    ]
    return items.map(([label, done]) => {
      const cls = done ? 'done' : 'loading'
      const suffix = label === 'AI理由' && advisorState.adviceError ? '暂不可用' : done ? '已更新' : '加载中'
      return { label, done, cls, text: `${label}${suffix}` }
    })
  }

  function advisorCoreDataReady() {
    return (
      Boolean(hasBasicCache || advisorState.reportAi?.company_intro) &&
      Boolean(advisorState.highlightsReady) &&
      Boolean(advisorState.marketReady && Array.isArray(advisorState.reportAi?.swap)) &&
      Boolean(advisorState.deepFactsReady)
    )
  }

  function setTextList(el, items) {
    if (!el) return
    el.replaceChildren()
    ;(items || []).forEach((text) => {
      const li = document.createElement('li')
      li.textContent = String(text || '')
      el.appendChild(li)
    })
  }

  function renderAdvisorStatus(el) {
    if (!el) return
    el.replaceChildren()
    const blocked = !advisorCoreDataReady()
    buildAdvisorStatus().forEach((item) => {
      const span = document.createElement('span')
      span.className = `advisor-status-chip ${item.cls}`
      span.textContent = item.text
      el.appendChild(span)
    })
    if (blocked) {
      const span = document.createElement('span')
      span.className = 'advisor-status-chip blocked'
      span.textContent = '客户沟通暂不可用'
      el.appendChild(span)
    }
  }

  function buildAdvisorSummary() {
    const ai = advisorState.reportAi || {}
    const market = ai.market || {}
    const strategy = ai.strategy || {}
    const short = strategy.short || {}
    const band = strategy.band || {}
    const tech = ai.techmaster || {}
    const techVerdict = tech.verdict || {}
    const score = advisorScore()
    const mainFlow = asNumber(marketSnapshot?.main_net_flow_20d)
    const flowText = marketSnapshot?.main_net_flow_20d_text || '--'
    const peText = marketSnapshot?.pe || fallbackPeText
    const dataDate = marketSnapshot?.date || quote.date || snapshot.updated_at
    const swapList = Array.isArray(ai.swap) ? ai.swap : []
    const topSwap = swapList[0] || {}
    const riskSummary = ai.financial_risk_summary || {}
    const allocationItems = ai.market_allocation_view?.recommended || market.allocation_industries || []
    const weakShort = isWeakStrategy(short.dir) || isWeakStrategy(short.signal) || isWeakStrategy(short.eval)
    const coreReady = advisorCoreDataReady()

    if (!coreReady) {
      return {
        action: '待确认',
        actionClass: 'pending',
        confidence: '数据未完整',
        conclusion:
          '核心数据尚未完整，本报告暂不可用于客户沟通。请等待公司基础、风险关注、策略换股和深度事实模块全部更新后，再生成客户沟通口径。',
        reasons: [
          `行情数据已读取，数据截至${dataDate}。`,
          '公司基础、风险关注、策略换股或深度事实仍有模块未完成。',
          '当前仅可用于内部预览，不应转述为正式结论。',
        ],
        risks: [
          '旧缓存和新行情可能尚未完全收敛。',
          '风险、新闻、财务或换股数据未完整前，模型观点置信度不足。',
          '请以下方模块状态全部“已更新”为准。',
        ],
        swapHint: '换股和调优候选未完整前，只展示加载状态，不形成调仓建议。',
        suitability: '仅供投顾内部预览',
        position: '--',
        levels: '等待技术与策略数据',
        invalidation: '核心数据未完整，不形成有效观点',
        review: '数据完整后立即复核',
      }
    }

    let action = '观察'
    let actionClass = 'watch'
    let confidence = advisorState.marketReady ? '谨慎跟踪' : '等待策略模块'
    if (score !== null && score >= 65 && !weakShort && (mainFlow === null || mainFlow >= 0)) {
      action = '持有跟踪'
      actionClass = 'hold'
      confidence = '结论较明确'
    } else if ((score !== null && score < 40) || (weakShort && mainFlow !== null && mainFlow < 0)) {
      action = '降低仓位观察'
      actionClass = 'reduce'
      confidence = '风险优先'
    } else if (weakShort || (score !== null && score < 55) || (mainFlow !== null && mainFlow < 0)) {
      action = '谨慎持有'
      actionClass = 'caution'
      confidence = advisorState.marketReady ? '等待确认' : '等待策略模块'
    }

    const reasons = []
    reasons.push(
      `行情截至${dataDate}，PE(TTM) ${peText}${peText === '--' || String(peText).endsWith('x') ? '' : 'x'}，20日主力净流${flowText}。`,
    )
    if (score !== null)
      reasons.push(`六维综合评分约${Math.round(score)}/100，当前拖累项可在评分拆解和雷达图中复核。`)
    if (allocationItems.length)
      reasons.push(
        `行业配置主线：${allocationItems
          .slice(0, 3)
          .map((x) => x.name)
          .filter(Boolean)
          .join('、')}，用于判断市场调优方向。`,
      )
    if (short.signal && short.signal !== '--')
      reasons.push(`短线信号：${short.signal}；趋势方向：${short.dir || '--'}。`)
    const topConcern = firstUsefulText(ai.top5 || [], ['title', 'desc'])
    if (topConcern) reasons.push(`首要关注：${topConcern}。`)

    const risks = []
    const riskText = firstUsefulText(ai.risks || [], ['desc', 'title'])
    if (riskText) risks.push(riskText)
    if (riskSummary.risk_count !== undefined && riskSummary.risk_count !== null)
      risks.push(
        `VSignals 财务风险扫描识别风险项${riskSummary.risk_count}个，标签：${riskSummary.label || '--'}。`,
      )
    if (mainFlow !== null && mainFlow < 0) risks.push(`资金面仍承压，20日主力净流为${flowText}。`)
    if (weakShort) risks.push(`短线趋势或信号偏弱，需等待放量修复后再提高仓位。`)
    if (!risks.length)
      risks.push(
        advisorState.highlightsReady
          ? '暂无高强度风险项，仍需跟踪公告、新闻和财务风险更新。'
          : '新闻、财务风险和关注事项仍在加载，转述前需等待状态更新。',
      )

    let conclusion = `当前对${symbol}的客户沟通要点建议先按“${action}”处理，需投顾审核后使用。`
    if (actionClass === 'hold') {
      conclusion += '趋势和评分未触发明显降仓信号，可围绕既定目标位与止损位做跟踪。'
    } else if (actionClass === 'reduce') {
      conclusion += '评分、资金或短线信号存在压力，应先控制仓位，等待资金流和趋势修复。'
    } else if (actionClass === 'caution') {
      conclusion += '核心矛盾未完全解除，适合保留观察仓并严格执行止损纪律。'
    } else {
      conclusion += '核心数据虽已完成，但信号仍需继续观察，先不要包装为确定性操作口径。'
    }

    let swapHint = topSwap.code
      ? `可比较${topSwap.name || topSwap.code}的估值、成长、趋势和流动性，候选不构成直接换仓建议。`
      : advisorState.marketReady
        ? '暂无明确换股候选，先按仓位与止损纪律管理。'
        : '换股候选加载中。'

    const position =
      techVerdict.position_rec || band.pos || market.position_control || '维持现有仓位，避免追涨'
    const support = techVerdict.stop_loss || short.support || band.stop
    const resistance = techVerdict.take_profit_t1 || short.resistance || band.target1
    const priceText = (value) => {
      const number = Number(value)
      return Number.isFinite(number) ? `¥${number.toFixed(2)}` : String(value || '--')
    }
    const levels =
      support || resistance
        ? `支撑/风控 ${priceText(support)} · 压力/目标 ${priceText(resistance)}`
        : '等待技术结构确认'
    const suitability =
      actionClass === 'hold'
        ? '中高风险、可承受波动的中长期客户'
        : actionClass === 'reduce'
          ? '不建议新增；存量客户优先控制风险'
          : '已有认知且可承受波动的存量客户'
    const invalidation = support
      ? `有效跌破${priceText(support)}或基本面出现重大不利变化`
      : '资金与趋势继续走弱，或出现重大不利公告'
    const triggerParts = []
    if (resistance) triggerParts.push(`突破${priceText(resistance)}`)
    if (support) triggerParts.push(`跌破${priceText(support)}`)
    triggerParts.push('发生重大事件')
    const review = `T+7交易日；${triggerParts.join('、')}后立即复核`

    return {
      action,
      actionClass,
      confidence,
      conclusion,
      reasons: reasons.slice(0, 4),
      risks: risks.slice(0, 3),
      swapHint,
      suitability,
      position,
      levels,
      invalidation,
      review,
    }
  }

  const communicationState = {
    text: '',
    key: '',
    errorKey: '',
    inFlight: false,
    timer: null,
  }

  function renderCommunicationCards(node, text) {
    if (!node) return
    const sections = Array.from(
      String(text || '').matchAll(
        /(综合建议|短期|中期|长期)[：:]([\s\S]*?)(?=(?:综合建议|短期|中期|长期)[：:]|$)/g,
      ),
    )
    if (sections.length !== 4) {
      node.textContent = text
      return
    }
    node.replaceChildren()
    for (const [index, section] of sections.entries()) {
      const card = document.createElement('div')
      card.className = 'communication-card' + (index === 0 ? ' communication-primary' : '')
      const label = document.createElement('span')
      label.className = 'communication-period'
      label.textContent = section[1]
      const content = section[2].trim()
      const split = content.match(/^(.+?[。；！!?？])([\s\S]*)$/)
      const action = document.createElement('strong')
      action.className = 'communication-action'
      action.textContent = split ? split[1] : content
      const reason = document.createElement('p')
      reason.className = 'communication-reason'
      reason.textContent = split ? split[2].trim() : ''
      card.append(label, action)
      if (reason.textContent) card.append(reason)
      node.append(card)
    }
  }

  function communicationKey(report) {
    // Intraday quote ticks must not repeatedly consume LLM calls or replace a finished draft.
    const snapshot = report.market_snapshot || {}
    return JSON.stringify({
      ...report,
      market_snapshot: {
        date: snapshot.date,
        pe: snapshot.pe,
        main_net_flow_20d: snapshot.main_net_flow_20d,
      },
    })
  }

  function communicationReport() {
    const ai = advisorState.reportAi || {}
    const risk = ai.financial_risk_summary || {}
    const finance = state.lastDeepFacts?.financial_trend || {}
    const latestIndex = (finance.income?.periods || []).length - 1
    const financialFacts = { period: finance.income?.periods?.[latestIndex] }
    for (const [section, name] of [
      ['income', '营业总收入'],
      ['income', '归属于母公司股东的净利润'],
      ['cashflow', '经营活动产生的现金流量净额'],
    ]) {
      const metric = finance[section]?.metrics?.[name] || {}
      financialFacts[name] = {
        value: metric.values?.[latestIndex],
        yoy: metric.yoy?.[latestIndex],
      }
    }
    return {
      market_snapshot: marketSnapshot,
      radar: state.lastRadarData || ai.radar || [],
      highlights: ai.highlights || [],
      risks: ai.risks || [],
      strategy: ai.strategy || {},
      market: ai.market || {},
      research_context: {
        broker: communicationState.broker || cachedReportAi.broker_summary || {},
        news: communicationState.news || cachedReportAi.news_summary || {},
        business: state.lastDeepFacts?.business_composition?.product,
      },
      financial_risk_summary: {
        label: risk.label,
        risk_count: risk.risk_count,
        items: risk.items,
        industry_insights: risk.industry_insights,
      },
      market_allocation_view: ai.market_allocation_view || {},
      techmaster: ai.techmaster || {},
      swap: (ai.swap || []).slice(0, 4),
      optimize: (ai.optimize || []).slice(0, 4),
      rule_action: buildAdvisorSummary().action,
      financial_facts: financialFacts,
    }
  }

  async function loadAdvisorCommunication(refresh = false) {
    if (!advisorCoreDataReady() || communicationState.inFlight) return
    const report = communicationReport()
    const key = communicationKey(report)
    if (!refresh && (communicationState.key === key || communicationState.errorKey === key)) return
    const node = byId('advisorConclusion')
    const button = byId('advisorCommunicationRefresh')
    communicationState.inFlight = true
    if (button) {
      button.disabled = true
      button.setAttribute('aria-busy', 'true')
    }
    if (node) {
      node.textContent = '正在结合报告事实、客户画像与持仓生成建议…'
      node.setAttribute('aria-busy', 'true')
    }
    try {
      const response = await fetch(
        appPath(
          '/diagnosis/api/report-ai/customer-communication/' +
            encodeURIComponent(symbol) +
            (refresh ? '?refresh=true' : ''),
        ),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ report, refresh }),
          signal: AbortSignal.timeout(90000),
        },
      )
      const payload = await response.json()
      if (!payload.ok || !payload.data?.text) throw new Error(payload.error || '生成失败')
      communicationState.key = key
      communicationState.text = payload.data.text
      communicationState.errorKey = ''
      renderCommunicationCards(node, payload.data.text)
      if (button)
        button.title = payload.data.personalized
          ? '已结合当前客户画像与持仓，点击重新生成'
          : '未登录，当前为条件性参考，点击重新生成'
    } catch (error) {
      communicationState.errorKey = key
      if (node)
        node.textContent =
          '客户沟通要点生成暂不可用，请点击右侧刷新图标重试。报告事实仍可查看，暂不形成个性化操作建议。'
    } finally {
      communicationState.inFlight = false
      if (button) {
        button.disabled = false
        button.removeAttribute('aria-busy')
      }
      if (node) node.removeAttribute('aria-busy')
      renderAdvisorSummary()
    }
  }

  let conceptRequestKey = ''
  function renderSelectedConcepts(labels, industry) {
    const box = byId('conceptBox')
    if (!box) return
    const key = JSON.stringify({ labels, industry })
    if (key === conceptRequestKey) return
    conceptRequestKey = key
    box.title = '原始标签：' + labels.join('、')
    const display = (selected) => {
      box.replaceChildren()
      selected.forEach((label) => {
        const node = document.createElement('span')
        node.className = 'tag-pill'
        node.textContent = label
        box.append(node)
      })
    }
    display(labels.slice(0, 6))
    if (!labels.length) return
    box.setAttribute('aria-busy', 'true')
    fetch(appPath('/diagnosis/api/report-ai/concept-selection/' + encodeURIComponent(symbol)), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ labels, industry }),
      signal: AbortSignal.timeout(45000),
    })
      .then((r) => r.json())
      .then((payload) => {
        if (key === conceptRequestKey && payload.ok) display(payload.data.selected || [])
      })
      .catch(() => {})
      .finally(() => {
        if (key === conceptRequestKey) box.removeAttribute('aria-busy')
      })
  }

  function renderAdvisorSummary() {
    syncModuleLoading()
    const root = byId('advisorSummary')
    if (!root) return
    const summary = buildAdvisorSummary()
    const actionEl = byId('advisorAction')
    const confidenceEl = byId('advisorConfidence')
    const conclusionEl = byId('advisorConclusion')
    const reasonsEl = byId('advisorReasons')
    const risksEl = byId('advisorRisks')
    const swapHintEl = byId('advisorSwapHint')
    const statusEl = byId('advisorDataStatus')
    const suitabilityEl = byId('advisorSuitability')
    const positionEl = byId('advisorPosition')
    const levelsEl = byId('advisorLevels')
    const invalidationEl = byId('advisorInvalidation')
    const reviewEl = byId('advisorReview')
    if (actionEl) {
      actionEl.className = `advisor-action ${summary.actionClass}`
      actionEl.textContent = summary.action
    }
    if (confidenceEl) confidenceEl.textContent = summary.confidence
    if (conclusionEl) {
      if (!advisorCoreDataReady())
        conclusionEl.textContent = '核心报告事实尚未就绪，完成后将结合客户画像与持仓生成建议。'
      else {
        const key = communicationKey(communicationReport())
        if (communicationState.key === key) renderCommunicationCards(conclusionEl, communicationState.text)
        else if (!communicationState.inFlight && communicationState.errorKey !== key) {
          conclusionEl.textContent = '正在准备客户沟通建议…'
          clearTimeout(communicationState.timer)
          communicationState.timer = setTimeout(() => loadAdvisorCommunication(), 1500)
        }
      }
    }
    const overviewEl = byId('advisorOverviewText')
    if (overviewEl) overviewEl.textContent = summary.conclusion
    setTextList(reasonsEl, summary.reasons)
    setTextList(risksEl, summary.risks)
    if (swapHintEl) swapHintEl.textContent = summary.swapHint
    if (suitabilityEl) suitabilityEl.textContent = summary.suitability
    if (positionEl) positionEl.textContent = summary.position
    if (levelsEl) levelsEl.textContent = summary.levels
    if (invalidationEl) invalidationEl.textContent = summary.invalidation
    if (reviewEl) reviewEl.textContent = summary.review
    renderAdvisorStatus(statusEl)
  }

  function syncModuleLoading() {
    const states = [
      ['fundamental', hasBasicCache || Boolean(advisorState.reportAi?.company_intro), '公司资料'],
      ['events', advisorState.highlightsReady, '风险与事件'],
      ['finance', advisorState.deepFactsReady, '深度研究数据'],
      ['strategyConclusionBox', advisorState.marketReady, '策略研判'],
      ['swapAdvice', advisorState.adviceReady, 'AI换股理由'],
      ['optAdviceText', advisorState.adviceReady, 'AI调优理由'],
    ]
    for (const [id, ready, label] of states) {
      const node = byId(id)
      if (!node) continue
      node.classList.toggle('module-pending', !ready)
      node.setAttribute('aria-busy', String(!ready))
      node.dataset.loadingLabel = `${label}正在准备，请稍候`
    }
  }

  function metricClass(value) {
    const n = Number(value)
    if (!Number.isFinite(n) || n === 0) return ''
    return n > 0 ? 'red' : 'green'
  }

  function renderBusinessComposition(data) {
    const kind = root.querySelector('#businessKindTabs .active')?.dataset.businessKind || 'product'
    root.querySelectorAll('#businessKindTabs button').forEach((button) => {
      button.onclick = () => {
        root
          .querySelectorAll('#businessKindTabs button')
          .forEach((x) => x.classList.toggle('active', x === button))
        renderBusinessComposition(data)
      }
    })
    const product = data?.business_composition?.[kind] || {}
    const region = data?.business_composition?.region || {}
    const tabYears = product.tab_years || (product.years || []).slice(-3).reverse()
    const defaultYear = product.latest_year || tabYears[0] || '--'
    renderBusinessYearTabs(product, region, defaultYear)
  }

  function renderBusinessYearTabs(product, region, activeYear) {
    const tabs = byId('businessCompositionYearTabs')
    const tabYears = product.tab_years || (product.years || []).slice(-3).reverse()
    if (tabs) {
      tabs.innerHTML = tabYears.length
        ? tabYears
            .map(
              (year) =>
                `<button class="year-tab ${String(year) === String(activeYear) ? 'active' : ''}" type="button" data-business-year="${escapeHtml(year)}">${safeDisplay(year)}</button>`,
            )
            .join('')
        : '<button class="year-tab active" type="button">暂无年份</button>'
      tabs.querySelectorAll('[data-business-year]').forEach((btn) => {
        btn.addEventListener('click', () => renderBusinessYearTabs(product, region, btn.dataset.businessYear))
      })
    }
    const yearData = (product.by_year || {})[activeYear] || {}
    const items = yearData.items || product.items || []
    const regionYear = region.latest_year || ''
    byId('businessCompositionSub').textContent =
      regionYear && regionYear !== activeYear
        ? `主营构成 · ${activeYear}；分地区最新 ${regionYear}`
        : `主营构成 · ${activeYear}`
    const top = items[0] || {}
    byId('businessMetricStrip').innerHTML = `
    <div class="metric-tile"><div class="mk">最大收入来源</div><div class="mv">${safeDisplay(top.name)}</div></div>
    <div class="metric-tile"><div class="mk">收入占比</div><div class="mv">${formatPct(top.share ?? top.latest_share, 1)}</div></div>
    <div class="metric-tile"><div class="mk">毛利率</div><div class="mv">${formatPct(top.gross_margin ?? top.latest_gross_margin, 1)}</div></div>
  `
    const tbody = byId('businessMixTable')
    if (!items.length) {
      tbody.innerHTML =
        '<tr><td colspan="5" style="text-align:center;color:var(--muted);">暂无主营构成数据</td></tr>'
      return
    }
    tbody.innerHTML = items
      .map(
        (it) => `
    <tr>
      <td><strong>${safeDisplay(it.name)}</strong></td>
      <td class="num">${formatMoneyCN(it.income ?? it.latest_income)}</td>
      <td class="num">${formatPct(it.share ?? it.latest_share, 1)}</td>
      <td class="num ${metricClass(it.income_yoy ?? it.latest_income_yoy)}">${formatPct(it.income_yoy ?? it.latest_income_yoy, 1)}</td>
      <td class="num">${formatPct(it.gross_margin ?? it.latest_gross_margin, 1)}</td>
    </tr>
  `,
      )
      .join('')

    const theme = chartTheme()
    if (businessMixChartInstance) businessMixChartInstance.destroy()
    businessMixChartInstance = new Chart(byId('businessMixChart'), {
      type: 'doughnut',
      data: {
        labels: items.map((x) => x.name),
        datasets: [
          {
            data: items.map((x) => Number(x.income ?? x.latest_income ?? 0)),
            backgroundColor: ['#2f63ff', '#2ecc71', '#f3a838', '#8e44ad', '#e67e22', '#95a5a6'],
            borderColor: root.getAttribute('data-theme') === 'dark' ? '#141a29' : '#ffffff',
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: theme.text, boxWidth: 10, font: { size: 11 } },
          },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatMoneyCN(ctx.raw)}`,
            },
          },
        },
      },
    })
  }

  function renderFinanceTrend(data) {
    renderFinanceDashboard(data)
  }

  function formatTechMasterConclusion(rawText) {
    if (!rawText) return '已完成 TechMaster 日线九宫格分析。'
    let text = escapeHtml(String(rawText).replace(/\*\*/g, '').trim())
    if (!/【研判结论】|研判结论[:：]/.test(text)) {
      return (
        '<div class="tech-conclusion-box"><div class="tech-concl-item"><span class="tech-badge badge-primary">📌 核心研判结论</span><span>' +
        text.replace(/\n/g, '<br>') +
        '</span></div></div>'
      )
    }

    let formatted = text
      .replace(
        /(【研判结论】|研判结论[:：])/g,
        '<div class="tech-concl-item"><span class="tech-badge badge-primary">📌 核心研判结论</span><span>',
      )
      .replace(
        /(【信号分析】|信号分析[:：])/g,
        '</span></div><div class="tech-concl-item"><span class="tech-badge badge-info">📊 信号分析</span><span>',
      )
      .replace(
        /(【风控纪律】|风控纪律[:：])/g,
        '</span></div><div class="tech-concl-item"><span class="tech-badge badge-warning">🛡️ 风控纪律</span><span>',
      )

    return '<div class="tech-conclusion-box">' + formatted + '</span></div></div>'
  }

  function renderTechMaster(data) {
    const badge = byId('techMasterBadge')
    const conclusion = byId('techMasterConclusion')
    const grid = byId('techMasterGrid')
    if (!badge || !conclusion || !grid) return
    const masters = data?.masters || []
    const signalCount = data?.signal_count || {}
    if (!masters.length) {
      badge.textContent = '暂无数据'
      conclusion.textContent = data?.error || 'TechMaster 暂未返回可展示的日线技术形态数据。'
      grid.innerHTML = ''
      return
    }
    badge.textContent = `日线 ${safeDisplay(data?.verdict?.operation_direction || data?.advisor_summary?.direction || data?.advisor_summary?.stage_name || '形态分析')}`
    conclusion.innerHTML = data.conclusion
      ? formatTechMasterConclusion(data.conclusion)
      : techMasterFactConclusion('正在读取 VSignals 核心研判结论，请稍候。')
    state.lastTechMasterData = data
    renderTechMasterChart(data, activeTechMasterLayer || 'overview')
    const dimensions = [
      {
        name: '趋势方向',
        desc: '判断趋势与所处阶段',
        keys: ['dow', 'livermore', 'weinstein'],
      },
      {
        name: '结构位置',
        desc: '识别形态与关键区间',
        keys: ['wyckoff', 'darvas', 'elliott'],
      },
      {
        name: '动能指标',
        desc: '衡量强弱与交易节奏',
        keys: ['bollinger', 'wilder', 'schwartz'],
      },
    ]
    const renderMasterTile = (m) => {
      const sig = ['bull', 'bear'].includes(m.signal) ? m.signal : 'neutral'
      return `
      <div class="tech-master-tile ${activeTechMasterLayer === m.key ? 'active' : ''}" data-tech-layer="${escapeHtml(m.key || '')}">
        <div class="tech-master-head">
          <span>${safeDisplay(m.name)}</span>
          <span class="tech-master-signal ${sig}">${safeDisplay(m.signal_label)}</span>
        </div>
        <div class="tech-master-category">${safeDisplay(m.category)}</div>
        <div class="tech-master-value" title="${escapeHtml(m.value || '--')}">${safeDisplay(m.value)}</div>
        <div class="tech-master-summary" title="${escapeHtml(m.summary || '--')}">${safeDisplay(m.summary)}</div>
      </div>
    `
    }
    grid.innerHTML = dimensions
      .map((dimension) => {
        const members = dimension.keys
          .map((key) => masters.find((master) => master.key === key))
          .filter(Boolean)
        const fallbackMembers = masters.filter(
          (master) => master.category === dimension.name && !members.includes(master),
        )
        const groupMembers = [...members, ...fallbackMembers]
        return `
      <div class="tech-dimension-group">
        <div class="tech-dimension-head">
          <div>
            <div class="tech-dimension-title">${dimension.name}</div>
            <div class="tech-dimension-desc">${dimension.desc}</div>
          </div>
          <span class="tech-dimension-count">${groupMembers.length}位宗师</span>
        </div>
        <div class="tech-dimension-items">${groupMembers.map(renderMasterTile).join('')}</div>
      </div>
    `
      })
      .join('')
    grid.querySelectorAll('.tech-master-tile').forEach((tile) => {
      tile.addEventListener('click', () => {
        activeTechMasterLayer = tile.dataset.techLayer || 'overview'
        grid.querySelectorAll('.tech-master-tile').forEach((x) => x.classList.toggle('active', x === tile))
        renderTechMasterChart(state.lastTechMasterData, activeTechMasterLayer)
      })
    })
    advisorState.reportAi.techmaster = {
      conclusion: data.conclusion,
      signal_count: signalCount,
      verdict: data.verdict || {},
      masters: masters.map((m) => ({
        name: m.name,
        signal: m.signal_label,
        value: m.value,
        summary: m.summary,
      })),
    }
    renderAdvisorSummary()
  }

  function techMasterFactConclusion(message) {
    return `<div class="tech-conclusion-box"><div class="tech-concl-item"><span class="tech-badge badge-primary">📌 核心研判结论</span><span>${escapeHtml(message)}</span></div></div>`
  }

  function loadTechMasterConclusion(attempt = 0) {
    const node = byId('techMasterConclusion')
    if (state.lastTechMasterData?.conclusion) return Promise.resolve()
    if (node) {
      node.innerHTML = techMasterFactConclusion('正在读取 VSignals 核心研判结论，请稍候。')
    }
    const controller = new AbortController()
    const timeoutId = setTimeout(() => controller.abort(), 30000)
    return fetch(
      appPath('/diagnosis/api/report-ai/techmaster-conclusion/' + encodeURIComponent(symbol) + '?period=day'),
      {
        method: 'POST',
        signal: controller.signal,
      },
    )
      .then((r) => r.json())
      .then((r) => {
        if (!r.ok || !r.data?.conclusion) throw new Error(r.error || '融合研判暂无结果')
        if (node) typewriterStream(node, formatTechMasterConclusion(r.data.conclusion))
        if (state.lastTechMasterData) state.lastTechMasterData.conclusion = r.data.conclusion
        if (advisorState.reportAi.techmaster) {
          advisorState.reportAi.techmaster.conclusion = r.data.conclusion
        }
      })
      .catch((err) => {
        console.warn('TechMaster AI 结论后台生成失败', err)
        if (node)
          node.innerHTML = techMasterFactConclusion(
            attempt < 5
              ? 'VSignals 核心研判仍在加载，正在自动重试。'
              : `VSignals 核心研判读取失败：${err.message || '请求超时'}。请刷新后重试。`,
          )
        if (attempt < 5)
          setTimeout(() => loadTechMasterConclusion(attempt + 1), Math.min(5000 * (attempt + 1), 15000))
      })
      .finally(() => clearTimeout(timeoutId))
  }

  function drawComparisonCurve(canvasId, data, instanceName) {
    const series = data?.series || []
    const valid = series.filter((s) => (s.points || []).length > 0).slice(0, 2)
    const canvas = byId(canvasId)
    if (!canvas || valid.length === 0) return
    const labels = valid[0].points.map((p) => p.date)
    const colors = ['#2f63ff', '#2ecc71', '#f3a838', '#8e44ad']
    const theme = chartTheme()
    if (state[instanceName]) state[instanceName].destroy()
    state[instanceName] = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: valid.map((s, idx) => ({
          label: `${s.name || s.code} ${formatPct(s.change_pct, 1)}`,
          data: s.points.map((p) => (Number.isFinite(Number(p.return_pct)) ? Number(p.return_pct) : null)),
          borderColor: colors[idx % colors.length],
          backgroundColor: 'transparent',
          pointRadius: 0,
          tension: 0.2,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { labels: { color: theme.text } },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${ctx.raw?.toFixed(1)}%`,
            },
          },
        },
        scales: {
          x: {
            grid: { color: theme.grid },
            ticks: { color: theme.muted, maxTicksLimit: 8 },
          },
          y: {
            grid: { color: theme.grid },
            ticks: { color: theme.muted, callback: (v) => v + '%' },
          },
        },
      },
    })
  }

  function renderSwapCurve(data) {
    drawComparisonCurve('swapCurveChart', data, 'swapCurveChartInstance')
  }

  function renderOptCurve(data) {
    drawComparisonCurve('optCurveChart', data, 'optCurveChartInstance')
  }

  function techMA(days, rows) {
    return rows.map((_, idx) => {
      if (idx < days - 1) return '-'
      const slice = rows
        .slice(idx - days + 1, idx + 1)
        .map((r) => Number(r[2]))
        .filter(Number.isFinite)
      if (slice.length < days) return '-'
      return Number((slice.reduce((a, b) => a + b, 0) / days).toFixed(3))
    })
  }

  function techBoll(rows, days = 20) {
    const mid = techMA(days, rows)
    const upper = []
    const lower = []
    rows.forEach((_, idx) => {
      if (idx < days - 1 || mid[idx] === '-') {
        upper.push('-')
        lower.push('-')
        return
      }
      const closes = rows.slice(idx - days + 1, idx + 1).map((r) => Number(r[2]))
      const avg = Number(mid[idx])
      const variance = closes.reduce((sum, v) => sum + Math.pow(v - avg, 2), 0) / days
      const sd = Math.sqrt(variance)
      upper.push(Number((avg + 2 * sd).toFixed(3)))
      lower.push(Number((avg - 2 * sd).toFixed(3)))
    })
    return { mid, upper, lower }
  }

  function techLevelLine(price, name, color, type = 'dashed') {
    const num = Number(price)
    if (!Number.isFinite(num)) return null
    return {
      yAxis: num,
      name,
      lineStyle: { color, width: 1.5, type },
      label: {
        formatter: name,
        position: 'end',
        color,
        backgroundColor: 'rgba(255,255,255,0.92)',
        borderColor: '#d8e5f5',
        borderWidth: 1,
        borderRadius: 3,
        padding: [2, 5],
        fontSize: 10,
      },
    }
  }

  function buildTechMasterOverlays(data, layer, rows, dates, rowOffset = 0) {
    const lines = []
    const areas = []
    const series = []
    const masters = data?.masters || []
    const master = masters.find((m) => m.key === layer) || {}
    const raw = master.data || {}
    const indicators = data?.indicators || {}
    const layer1 = indicators.layer1 || {}
    const layer2 = indicators.layer2 || {}
    const layer3 = indicators.layer3 || {}
    const verdict = data?.verdict || {}
    const dateForRawIndex = (rawIndex) => dates[Number(rawIndex) - rowOffset]

    // 默认显示 TechMaster 汇总出来的关键价位，作为短线交易参考框架。
    if (layer === 'overview') {
      ;(verdict.price_table || []).slice(0, 8).forEach((item) => {
        const color = String(item.type || '').includes('支撑')
          ? '#16a34a'
          : String(item.type || '').includes('止损')
            ? '#dc2626'
            : '#d97706'
        const line = techLevelLine(
          item.price,
          item.type,
          color,
          String(item.type || '').includes('阻力') ? 'dotted' : 'dashed',
        )
        if (line) lines.push(line)
      })
      ;[
        techLevelLine(verdict.stop_loss, '止损', '#dc2626'),
        techLevelLine(verdict.take_profit_t1, '目标1', '#2563eb'),
      ]
        .filter(Boolean)
        .forEach((x) => lines.push(x))
    }

    if (layer === 'dow') {
      const metrics = raw.metrics || layer1.dow_metrics || {}
      ;[
        techLevelLine(metrics.confirmation_level, '趋势确认', '#16a34a'),
        techLevelLine(metrics.invalidation_level, '趋势防守', '#dc2626'),
      ]
        .filter(Boolean)
        .forEach((x) => lines.push(x))
      const swings = raw.dow_swings || layer1.dow_swings || []
      const points = swings
        .filter((w) => dateForRawIndex(w.index) && Number.isFinite(Number(w.price)))
        .map((w) => [dateForRawIndex(w.index), Number(w.price), w.label])
      if (points.length) {
        series.push({
          name: '道氏摆动',
          type: 'line',
          data: points.map((p) => [p[0], p[1]]),
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { color: '#2563eb', width: 1.5, type: 'dashed' },
          label: {
            show: true,
            formatter: (p) => points[p.dataIndex][2],
            fontSize: 10,
            color: '#2563eb',
          },
          z: 20,
        })
      }
    }

    if (layer === 'livermore') {
      ;(raw.key_resistance || layer1.key_resistance || []).forEach((v, i) => {
        const line = techLevelLine(v, i ? '次级阻力' : '突破确认', '#dc2626', 'dotted')
        if (line) lines.push(line)
      })
      ;(raw.key_support || layer1.key_support || []).forEach((v, i) => {
        const line = techLevelLine(v, i ? '次级支撑' : '防守支撑', '#16a34a', 'dotted')
        if (line) lines.push(line)
      })
    }

    if (layer === 'weinstein') {
      series.push({
        name: '30周均线参考',
        type: 'line',
        data: techMA(150, rows),
        showSymbol: false,
        smooth: true,
        lineStyle: { color: '#2563eb', width: 2 },
      })
    }

    if (layer === 'darvas') {
      const boxText = raw.box || layer2.darvas_box || ''
      const parts = String(boxText)
        .split('~')
        .map((x) => Number(String(x).trim()))
      if (parts.length === 2 && parts.every(Number.isFinite)) {
        areas.push([{ yAxis: parts[0], itemStyle: { color: 'rgba(37,99,235,0.06)' } }, { yAxis: parts[1] }])
        ;[
          techLevelLine(parts[1], '箱顶', '#2563eb', 'solid'),
          techLevelLine(parts[0], '箱底', '#2563eb', 'solid'),
        ]
          .filter(Boolean)
          .forEach((x) => lines.push(x))
      }
      const stop = raw.metrics?.darvas_stop_loss || layer2.darvas_metrics?.darvas_stop_loss
      const stopLine = techLevelLine(stop, '移动止损', '#dc2626')
      if (stopLine) lines.push(stopLine)
    }

    if (layer === 'wyckoff') {
      const tr = raw.tr || layer2.wyckoff_tr || {}
      const top = Number(tr.top),
        bottom = Number(tr.bottom)
      if (Number.isFinite(top) && Number.isFinite(bottom) && top > bottom && bottom > 0) {
        areas.push([{ yAxis: bottom, itemStyle: { color: 'rgba(217,119,6,0.08)' } }, { yAxis: top }])
        ;[techLevelLine(top, 'TR上沿', '#d97706'), techLevelLine(bottom, 'TR下沿', '#d97706')]
          .filter(Boolean)
          .forEach((x) => lines.push(x))
      }
      const waves = raw.waves || layer2.wyckoff_waves || []
      const points = waves
        .filter((w) => dateForRawIndex(w.index) && Number.isFinite(Number(w.price)))
        .map((w) => [dateForRawIndex(w.index), Number(w.price), w.label || ''])
      if (points.length)
        series.push({
          name: '威科夫路径',
          type: 'line',
          data: points.map((p) => [p[0], p[1]]),
          symbol: 'circle',
          symbolSize: 5,
          lineStyle: { color: '#2563eb', width: 1.5, type: 'dashed' },
          z: 18,
        })
    }

    if (layer === 'elliott') {
      const waves = raw.waves || layer2.elliott_waves || []
      const points = waves
        .filter((w) => dateForRawIndex(w.index) && Number.isFinite(Number(w.price)))
        .map((w) => [dateForRawIndex(w.index), Number(w.price), w.label || ''])
      if (points.length) {
        series.push({
          name: '艾略特波浪',
          type: 'line',
          data: points.map((p) => [p[0], p[1]]),
          symbol: 'circle',
          symbolSize: 5,
          lineStyle: { color: '#7c3aed', width: 1.5, type: 'dashed' },
          z: 20,
        })
        const labeledPoints = points.filter((p) => p[2])
        if (labeledPoints.length) {
          series.push({
            name: '艾略特节点',
            type: 'scatter',
            data: labeledPoints.map((p) => [p[0], p[1], p[2]]),
            symbol: 'pin',
            symbolSize: 28,
            itemStyle: { color: '#7c3aed' },
            label: {
              show: true,
              formatter: (p) => p.data?.[2] || '',
              color: '#fff',
              fontSize: 11,
              fontWeight: 'bold',
              position: 'inside',
            },
            z: 30,
          })
        }
      }
      const targets = raw.targets || layer2.elliott_targets || {}
      ;(targets.all || []).slice(-4).forEach((t) => {
        const line = techLevelLine(t.price, t.label, '#7c3aed', 'dotted')
        if (line) lines.push(line)
      })
    }

    if (layer === 'bollinger') {
      const boll = techBoll(rows, 20)
      series.push(
        {
          name: 'BOLL上轨',
          type: 'line',
          data: boll.upper,
          showSymbol: false,
          smooth: true,
          lineStyle: { color: '#d97706', width: 1, type: 'dashed' },
        },
        {
          name: 'BOLL中轨',
          type: 'line',
          data: boll.mid,
          showSymbol: false,
          smooth: true,
          lineStyle: { color: '#64748b', width: 1.2 },
        },
        {
          name: 'BOLL下轨',
          type: 'line',
          data: boll.lower,
          showSymbol: false,
          smooth: true,
          lineStyle: { color: '#16a34a', width: 1, type: 'dashed' },
        },
      )
    }

    if (layer === 'wilder') {
      const rsi = raw.metrics?.rsi || raw.rsi_value || layer3.rsi_value
      const last = rows[rows.length - 1]?.[2]
      const line = techLevelLine(last, `RSI ${rsi ?? '--'}`, '#7c3aed', 'dotted')
      if (line) lines.push(line)
    }

    if (layer === 'schwartz') {
      series.push({
        name: 'EMA10',
        type: 'line',
        data: techMA(10, rows),
        showSymbol: false,
        smooth: true,
        lineStyle: { color: '#2563eb', width: 2 },
      })
    }

    return { lines, areas, series }
  }

  function renderTechMasterChart(data, layer = activeTechMasterLayer) {
    const chartDom = byId('techMasterChart')
    const allRows = (data?.chart_data || []).filter((r) => Array.isArray(r) && r.length >= 5)
    const rows = allRows.slice(-260)
    if (!chartDom || !rows.length || typeof echarts === 'undefined') return
    activeTechMasterLayer = layer || 'overview'
    if (!techMasterChartInstance) techMasterChartInstance = echarts.init(chartDom)
    const dates = rows.map((r) => r[0])
    const values = rows.map((r) => [Number(r[1]), Number(r[2]), Number(r[3]), Number(r[4])])
    const rowOffset = Number(data?.chart_offset || 0) + Math.max(allRows.length - rows.length, 0)
    const overlays = buildTechMasterOverlays(data, activeTechMasterLayer, rows, dates, rowOffset)
    const zoomStart = activeTechMasterLayer === 'overview' ? 72 : 0
    const option = {
      animation: false,
      backgroundColor: '#fff',
      tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
      grid: { left: 48, right: 72, top: 28, bottom: 42 },
      dataZoom: [
        { type: 'inside', start: zoomStart, end: 100 },
        { type: 'slider', height: 18, bottom: 8, start: zoomStart, end: 100 },
      ],
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: false,
        axisLabel: { color: '#5b748d', fontSize: 10 },
        axisLine: { lineStyle: { color: '#dbe7f3' } },
        splitLine: { show: true, lineStyle: { color: '#eef4fb' } },
      },
      yAxis: {
        scale: true,
        axisLabel: { color: '#5b748d', fontSize: 10 },
        splitLine: { lineStyle: { color: '#eef4fb' } },
      },
      series: [
        {
          name: 'K线',
          type: 'candlestick',
          data: values,
          itemStyle: {
            color: '#e74c3c',
            color0: '#27ae60',
            borderColor: '#e74c3c',
            borderColor0: '#27ae60',
          },
          markLine: { symbol: ['none', 'none'], data: overlays.lines },
          markArea: { data: overlays.areas },
        },
        {
          name: 'MA10',
          type: 'line',
          data: techMA(10, rows),
          showSymbol: false,
          smooth: true,
          lineStyle: { color: '#12bdd9', width: 1 },
        },
        {
          name: 'MA20',
          type: 'line',
          data: techMA(20, rows),
          showSymbol: false,
          smooth: true,
          lineStyle: { color: '#f3a838', width: 1 },
        },
        ...overlays.series,
      ],
    }
    techMasterChartInstance.setOption(option, true)
  }

  function renderQuickTechnical(priceHistory) {
    // 使用与财务事实包同时返回的日线行情先画图和计算基础指标，
    // 无需等待 TechMaster 完成九大师结构识别。
    if (state.lastTechMasterData) return
    const records = (priceHistory?.stock?.records || []).filter(
      (x) => x?.date && [x.open, x.close, x.low, x.high].every((v) => Number.isFinite(Number(v))),
    )
    if (records.length < 20) return
    const rows = records.map((x) => [
      x.date,
      Number(x.open),
      Number(x.close),
      Number(x.low),
      Number(x.high),
      Number(x.volume || 0),
    ])
    const closes = rows.map((x) => x[2])
    const avg = (arr) => arr.reduce((s, v) => s + v, 0) / Math.max(arr.length, 1)
    const ma = (n) => avg(closes.slice(-n))
    const latest = closes.at(-1)
    const ma5 = ma(5),
      ma20 = ma(20),
      ma60 = records.length >= 60 ? ma(60) : null
    let gains = 0,
      losses = 0
    closes.slice(-15).forEach((v, i, arr) => {
      if (!i) return
      const delta = v - arr[i - 1]
      if (delta >= 0) gains += delta
      else losses -= delta
    })
    const rs = losses ? gains / losses : 99
    const rsi = 100 - 100 / (1 + rs)
    const recent20 = rows.slice(-20)
    const high20 = Math.max(...recent20.map((x) => x[4]))
    const low20 = Math.min(...recent20.map((x) => x[3]))
    const vols = rows.map((x) => x[5]).filter(Number.isFinite)
    const volRatio = vols.length >= 6 ? vols.at(-1) / avg(vols.slice(-6, -1)) : null
    const trend =
      latest > ma5 && ma5 > ma20 ? '短期多头' : latest < ma5 && ma5 < ma20 ? '短期偏弱' : '区间整理'
    const badge = byId('techMasterBadge')
    const conclusion = byId('techMasterConclusion')
    const grid = byId('techMasterGrid')
    if (badge) badge.textContent = `基础指标 ${trend}`
    if (conclusion)
      conclusion.innerHTML =
        '<div class="tech-conclusion-box"><div class="tech-concl-item"><span class="tech-badge badge-info">行情事实已就绪</span><span>' +
        `最新价 ${latest.toFixed(2)}，MA5 ${ma5.toFixed(2)}，MA20 ${ma20.toFixed(2)}，当前呈${trend}。TechMaster 结构识别继续后台增强。` +
        '</span></div></div>'
    if (grid) {
      const quickDimensions = [
        [
          '趋势方向',
          '判断趋势与所处阶段',
          [
            ['最新收盘', latest.toFixed(2), `距MA20 ${((latest / ma20 - 1) * 100).toFixed(1)}%`],
            ['均线结构', trend, `MA5 ${ma5.toFixed(2)} / MA20 ${ma20.toFixed(2)}`],
          ],
        ],
        [
          '结构位置',
          '识别形态与关键区间',
          [
            [
              '20日区间',
              `${low20.toFixed(2)}–${high20.toFixed(2)}`,
              `位置 ${(((latest - low20) / (high20 - low20 || 1)) * 100).toFixed(0)}%`,
            ],
            [
              'MA60',
              ma60 ? ma60.toFixed(2) : '--',
              ma60 ? (latest >= ma60 ? '位于中期均线上方' : '位于中期均线下方') : '样本不足',
            ],
          ],
        ],
        [
          '动能指标',
          '衡量强弱与交易节奏',
          [
            ['RSI(14)', rsi.toFixed(1), rsi >= 70 ? '偏热' : rsi <= 30 ? '偏冷' : '中性区间'],
            ['量比(5日)', volRatio ? volRatio.toFixed(2) : '--', volRatio > 1.2 ? '成交放大' : '成交平稳'],
          ],
        ],
      ]
      const renderQuickTile = ([name, value, desc]) => `
      <div class="tech-master-tile">
        <div class="tech-master-head"><span>${name}</span><span class="tech-master-signal neutral">客观</span></div>
        <div class="tech-master-category">实时计算</div>
        <div class="tech-master-value">${value}</div>
        <div class="tech-master-summary">${desc}</div>
      </div>`
      grid.innerHTML = quickDimensions
        .map(
          ([name, desc, items]) => `
      <div class="tech-dimension-group">
        <div class="tech-dimension-head">
          <div>
            <div class="tech-dimension-title">${name}</div>
            <div class="tech-dimension-desc">${desc}</div>
          </div>
          <span class="tech-dimension-count">加载中</span>
        </div>
        <div class="tech-dimension-items">
          ${items.map(renderQuickTile).join('')}
          <div class="tech-master-tile loading">
            <div class="tech-master-head"><span>宗师增强</span><span class="tech-master-signal neutral">后台</span></div>
            <div class="tech-master-category">${name}</div>
            <div class="tech-master-value">计算中</div>
            <div class="tech-master-summary">不影响客观指标查看</div>
          </div>
        </div>
      </div>`,
        )
        .join('')
    }
    renderTechMasterChart({ chart_data: rows, chart_offset: 0, indicators: {} }, 'overview')
  }

  function renderResearchFacts(data) {
    state.lastDeepFacts = { ...(state.lastDeepFacts || {}), ...(data || {}) }
    renderBusinessComposition(data || {})
    renderFinanceTrend(data || {})
    advisorState.deepFactsReady = true
    renderAdvisorSummary()
  }

  function renderPriceHistoryFacts(data) {
    state.lastDeepFacts = { ...(state.lastDeepFacts || {}), ...(data || {}) }
    renderQuickTechnical(data?.price_history || {})
  }

  async function loadTargetCurve(target, canvasKind = 'swap') {
    if (!target?.code) return
    const status = byId(canvasKind === 'opt' ? 'optCurveStatus' : 'swapCurveStatus')
    if (status) status.textContent = `正在加载 ${target.name || target.code} 的一年收益对比...`
    try {
      const url = appPath(
        '/diagnosis/api/report-ai/swap-curve/' +
          encodeURIComponent(symbol) +
          '?target_code=' +
          encodeURIComponent(target.code) +
          '&target_name=' +
          encodeURIComponent(target.name || target.code),
      )
      const res = await fetch(url)
      const json = await res.json()
      if (json.ok) {
        if (canvasKind === 'opt') renderOptCurve(json.data || {})
        else renderSwapCurve(json.data || {})
        if (status) status.textContent = `当前对比：${target.name || target.code}`
      } else if (status) {
        status.textContent = '收益曲线加载失败'
      }
    } catch (err) {
      console.warn('收益曲线加载失败', err)
      if (status) status.textContent = '收益曲线加载失败'
    }
  }

  function bindCandidateCurveInteractions() {
    root.querySelectorAll('[data-compare-code]').forEach((btn) => {
      if (btn.dataset.bound) return
      btn.dataset.bound = '1'
      btn.addEventListener('click', (evt) => {
        evt.stopPropagation()
        const kind = btn.dataset.compareKind === 'opt' ? 'opt' : 'swap'
        loadTargetCurve({ code: btn.dataset.compareCode, name: btn.dataset.compareName }, kind)
        const selector = kind === 'opt' ? '.opt-candidate-card' : '.swap-candidate-row'
        root.querySelectorAll(selector).forEach((x) => x.classList.remove('is-selected'))
        btn
          .closest(kind === 'opt' ? '.opt-candidate-card' : '.swap-candidate-row')
          ?.classList.add('is-selected')
      })
    })
    root.querySelectorAll('.swap-candidate-row').forEach((row, idx) => {
      if (!row.dataset.bound) {
        row.dataset.bound = '1'
        row.addEventListener('click', () => {
          root.querySelectorAll('.swap-candidate-row').forEach((x) => x.classList.remove('is-selected'))
          row.classList.add('is-selected')
          loadTargetCurve({ code: row.dataset.code, name: row.dataset.name }, 'swap')
        })
      }
      if (idx === 0 && !root.querySelector('.swap-candidate-row.is-selected')) {
        row.classList.add('is-selected')
        loadTargetCurve({ code: row.dataset.code, name: row.dataset.name }, 'swap')
      }
    })
    root.querySelectorAll('.opt-candidate-card').forEach((card, idx) => {
      if (!card.dataset.bound) {
        card.dataset.bound = '1'
        card.addEventListener('click', () => {
          root.querySelectorAll('.opt-candidate-card').forEach((x) => x.classList.remove('is-selected'))
          card.classList.add('is-selected')
          loadTargetCurve({ code: card.dataset.code, name: card.dataset.name }, 'opt')
        })
      }
      if (idx === 0 && !root.querySelector('.opt-candidate-card.is-selected')) {
        card.classList.add('is-selected')
        loadTargetCurve({ code: card.dataset.code, name: card.dataset.name }, 'opt')
      }
    })
  }

  async function refreshRecommendationReasons() {
    try {
      const res = await fetch(
        appPath('/diagnosis/api/report-ai/recommendation-reasons/' + encodeURIComponent(symbol)),
        { signal: AbortSignal.timeout(60000) },
      )
      const json = await res.json()
      if (!json.ok) throw new Error(json.error || 'AI理由生成失败')
      const swapReasons = json.data?.swap || {}
      const optReasons = json.data?.optimize || {}
      const advice = json.data?.advice || ''
      const optimizeAdvice = json.data?.optimize_advice || ''
      const adviceEl = byId('swapAdviceText')
      const optimizeAdviceEl = byId('optAdviceText')
      if (adviceEl && advice) adviceEl.textContent = advice
      if (optimizeAdviceEl && optimizeAdvice) optimizeAdviceEl.textContent = optimizeAdvice
      if (advice || optimizeAdvice) {
        advisorState.adviceReady = true
        advisorState.reportAi.swap_advice = advice || advisorState.reportAi.swap_advice
        advisorState.reportAi.optimize_advice = optimizeAdvice || advisorState.reportAi.optimize_advice
        renderAdvisorSummary()
      }
      Object.entries(swapReasons).forEach(([code, reason]) => {
        const el = root.querySelector(`.swap-reason[data-code="${cssEscapeValue(code)}"]`)
        if (el && reason) {
          // 只更新 LLM 推荐理由文本，保留“查看对比 / 问慧投AI”操作按钮。
          const actions = el.querySelector('.candidate-actions')
          el.innerHTML = `${escapeHtml(reason)}`
          if (actions) el.appendChild(actions)
        }
      })
      Object.entries(optReasons).forEach(([code, reason]) => {
        const el = root.querySelector(`.opt-reason[data-code="${cssEscapeValue(code)}"]`)
        if (el && reason) el.textContent = reason
      })
    } catch (err) {
      console.warn('LLM 推荐理由补写失败', err)
      advisorState.adviceError = true
      advisorState.adviceReady = true
      ;['swapAdviceText', 'optAdviceText'].forEach((id) => {
        const node = byId(id)
        if (node) node.textContent = 'AI理由暂不可用，请刷新重试；候选数据仍可查看。'
      })
      renderAdvisorSummary()
    }
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(
      /[&<>"']/g,
      (ch) =>
        ({
          '&': '&amp;',
          '<': '&lt;',
          '>': '&gt;',
          '"': '&quot;',
          "'": '&#39;',
        })[ch],
    )
  }

  function safeDisplay(value, fallback = '--') {
    const text = String(value ?? '').trim()
    return escapeHtml(text || fallback)
  }

  function renderStructuredItems(containerId, items, emptyText) {
    const box = byId(containerId)
    if (!box) return
    const list = Array.isArray(items) ? items : []
    if (!list.length) {
      box.innerHTML = `<div style="text-align:center; color:var(--muted); padding:20px;">${safeDisplay(emptyText, '暂无数据')}</div>`
      return
    }
    box.innerHTML = list
      .map(
        (item) => `
    <div class="hl-item">
      <div class="hl-icon">${safeDisplay(item.icon, '')}</div>
      <div class="hl-body">
        <div class="hl-meta">
          <span class="hl-chip">${safeDisplay(item.category, '综合扫描')}</span>
          <span class="hl-chip source">${safeDisplay(item.source, '数据源待确认')}</span>
          <span class="hl-chip source">${safeDisplay(item.date, '日期待确认')}</span>
        </div>
        <div class="hl-label">${safeDisplay(item.title)}</div>
        <div class="hl-desc">${safeDisplay(item.desc, '')}</div>
      </div>
    </div>
  `,
      )
      .join('')
  }

  function renderRecentNews(items) {
    const box = byId('recentNewsBox')
    if (!box) return
    const news = (items || []).slice(0, 10)
    if (!news.length) {
      box.innerHTML = '<div class="data-note">暂无近期新闻</div>'
      return
    }
    box.innerHTML = news
      .map((item, idx) => {
        const url = /^https?:\/\//i.test(item.url) ? item.url : ''
        const content = `
      <span class="news-rank">${idx + 1}</span>
      <span class="news-body">
        <span class="news-title" title="${escapeHtml(item.title || '')}">${safeDisplay(item.title)}</span>
        <span class="news-meta">${safeDisplay(item.src || '腾讯新闻')} · ${safeDisplay(item.time || '--')}</span>
      </span>
    `
        return url
          ? `<a class="news-row" href="${escapeHtml(url)}" target="_blank" rel="noopener">${content}</a>`
          : `<div class="news-row">${content}</div>`
      })
      .join('')
  }

  function renderNewsSummary(data) {
    communicationState.news = data
    const box = byId('newsAiSummary')
    if (!box) return
    const button = byId('newsSummaryBtn')
    if (button) button.style.display = 'none'
    const counts = data?.counts || {}
    const newsTotal = root.querySelectorAll('#recentNewsBox .news-row').length || 10
    const positiveCount = Math.max(0, Number(counts.positive || 0))
    const negativeCount = Math.max(0, Number(counts.negative || 0))
    const neutralCount = Math.max(0, newsTotal - positiveCount - negativeCount)
    const drivers = (data?.drivers || []).slice(0, 2)
    const risks = (data?.risks || []).slice(0, 2)
    box.innerHTML = `
    <div class="news-ai-head">
      <span class="news-sentiment">${safeDisplay(data?.sentiment, '中性')} ${Number(data?.score || 0) > 0 ? '+' : ''}${safeDisplay(data?.score, '0')}</span>
      <span>慧投AI 新闻情绪研判</span>
      <span class="news-ai-counts">利多 ${positiveCount} · 中性 ${neutralCount} · 利空 ${negativeCount}</span>
    </div>
    <div>${safeDisplay(data?.summary, '暂无新闻摘要')}</div>
    <div class="news-ai-points">
      <div class="news-ai-point"><strong>主要驱动：</strong>${safeDisplay(drivers.join('；'), '暂无高强度正面驱动')}</div>
      <div class="news-ai-point"><strong>风险关注：</strong>${safeDisplay(risks.join('；'), '暂无高强度负面事件')}</div>
    </div>
  `
  }

  function renderBrokerReports(data) {
    const badge = byId('brokerReportBadge')
    const list = byId('brokerReportList')
    if (!list) return
    const reports = data?.reports || []
    if (badge)
      badge.textContent = `${data?.start_date || '--'} 至 ${data?.end_date || '--'} · ${reports.length}篇 · ${data?.cache_hit ? '已缓存' : '已更新'}`
    if (!reports.length) {
      list.innerHTML =
        '<div class="data-note">近一月暂未检索到有效券商研报，当前不形成机构一致预期判断。</div>'
      return
    }
    list.innerHTML = reports
      .map((item) => {
        const content = `
      <span class="broker-report-date">${safeDisplay(item.date, '--')}</span>
      <span class="broker-report-meta">${safeDisplay(item.institution)}<br>${safeDisplay(item.analyst, '')}</span>
      <span class="broker-report-title">${safeDisplay(item.title)}</span>
      <span class="broker-rating">${safeDisplay(item.rating, '未评级')} ${safeDisplay(item.rating_change, '')}</span>`
        return /^https?:\/\//i.test(item.url)
          ? `<a class="broker-report" href="${escapeHtml(item.url)}" target="_blank" rel="noopener">${content}</a>`
          : `<div class="broker-report">${content}</div>`
      })
      .join('')
  }

  function cleanLlmMarkdown(text) {
    if (!text) return ''
    return String(text)
      .replace(/\*\*\*/g, '')
      .replace(/###\s*/g, '')
      .replace(/##\s*/g, '')
      .replace(/#\s*/g, '')
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .trim()
  }

  function typewriterStream(el, fullText, speed = 12) {
    if (!el) return
    if (!fullText) {
      el.innerHTML = '<span style="color:var(--muted)">暂无分析结论</span>'
      return
    }
    const cleaned = cleanLlmMarkdown(fullText)
    const formatted = escapeHtml(cleaned)
      .replace(/&lt;(\/?)strong&gt;/g, '<$1strong>')
      .replace(/\n/g, '<br>')
    el.innerHTML = ''
    let i = 0
    const timer = setInterval(() => {
      if (i < formatted.length) {
        if (formatted[i] === '<') {
          const closeIdx = formatted.indexOf('>', i)
          if (closeIdx !== -1) {
            i = closeIdx + 1
          } else {
            i++
          }
        } else {
          i++
        }
        el.innerHTML =
          formatted.slice(0, i) +
          '<span style="color:var(--accent); font-weight:bold; margin-left:2px;">▌</span>'
      } else {
        el.innerHTML = formatted
        clearInterval(timer)
      }
    }, speed)
  }

  function renderBrokerSummary(data) {
    communicationState.broker = data
    const box = byId('brokerSummary')
    if (!box) return
    const consensus = (data?.consensus || []).slice(0, 3)
    const catalysts = (data?.catalysts || []).slice(0, 3)
    const risks = (data?.risks || []).slice(0, 3)
    box.innerHTML = `
    <div class="broker-summary-head">
      <span class="broker-stance">${safeDisplay(data?.stance, '暂无覆盖')}</span>
      <strong>慧投AI 券商观点总结</strong>

    </div>
    <div class="broker-summary-text" style="line-height:1.6; font-size:13.5px; margin-bottom:12px;"></div>
    <div class="broker-point-grid">
      <div class="broker-point"><strong>机构共识</strong><br>${safeDisplay(consensus.join('；'), '暂无足够样本')}</div>
      <div class="broker-point"><strong>核心催化</strong><br>${safeDisplay(catalysts.join('；'), '研报标题暂未体现明确催化')}</div>
      <div class="broker-point"><strong>风险与分歧</strong><br>${safeDisplay(risks.join('；'), '需查阅研报原文复核')}</div>
    </div>`
    const textEl = box.querySelector('.broker-summary-text')
    if (textEl && data?.summary) typewriterStream(textEl, data.summary)
  }

  function loadBrokerSummary() {
    const box = byId('brokerSummary')
    if (box && box.querySelector('.broker-summary-text')) {
      box.querySelector('.broker-summary-text').innerHTML =
        '<span style="color:var(--muted);">加载中...</span>'
    }
    return fetch(appPath('/diagnosis/api/report-ai/broker-summary/' + encodeURIComponent(symbol)), {
      method: 'POST',
    })
      .then((r) => r.json())
      .then((r) => {
        if (r.ok) renderBrokerSummary(r.data || {})
        else if (box && box.querySelector('.broker-summary-text'))
          box.querySelector('.broker-summary-text').textContent = '券商观点总结暂不可用，原始研报不受影响。'
      })
      .catch(() => {
        if (box && box.querySelector('.broker-summary-text'))
          box.querySelector('.broker-summary-text').textContent = '券商观点总结暂不可用，原始研报不受影响。'
      })
  }

  function loadBrokerReports(refresh = false) {
    const button = byId('brokerRefreshBtn')
    if (button) {
      button.disabled = true
      button.setAttribute('aria-busy', 'true')
    }
    return fetch(
      appPath(
        '/diagnosis/api/report-ai/broker-reports/' +
          encodeURIComponent(symbol) +
          (refresh ? '?refresh=true' : ''),
      ),
    )
      .then((r) => r.json())
      .then((r) => {
        if (!r.ok) throw new Error(r.error || '券商研报查询失败')
        renderBrokerReports(r.data || {})
        loadBrokerSummary()
        if (refresh) {
          fetch(appPath('/diagnosis/api/report-ai/highlights-risks/' + encodeURIComponent(symbol)))
            .then((response) => response.json())
            .then((payload) => {
              if (!payload.ok) return
              renderStructuredItems('hlBox', payload.data.highlights || [], '暂无近期亮点')
              renderStructuredItems('riskBox', payload.data.risks || [], '暂无近期风险点')
              advisorState.reportAi.highlights = payload.data.highlights || []
              advisorState.reportAi.risks = payload.data.risks || []
              renderAdvisorSummary()
            })
            .catch((error) => console.warn('研报覆盖更新失败', error))
        }
      })
      .catch((err) => {
        const badge = byId('brokerReportBadge')
        const list = byId('brokerReportList')
        if (badge) badge.textContent = '暂不可用'
        if (list)
          list.innerHTML = `<div class="data-note">${safeDisplay(err.message, '券商研报查询暂不可用')}</div>`
      })
      .finally(() => {
        if (button) {
          button.disabled = false
          button.removeAttribute('aria-busy')
        }
      })
  }

  let newsSummaryPromise = null
  function loadNewsSummary() {
    if (newsSummaryPromise) return newsSummaryPromise
    const box = byId('newsAiSummary')
    const button = byId('newsSummaryBtn')
    if (button) {
      button.disabled = true
      button.textContent = '生成中...'
    }
    if (box)
      box.innerHTML =
        '<div class="news-ai-head"><span class="news-sentiment">AI研判</span><span style="color:var(--muted);">加载中...</span></div>'
    newsSummaryPromise = fetch(
      appPath('/diagnosis/api/report-ai/news-summary/' + encodeURIComponent(symbol)),
      { method: 'POST' },
    )
      .then((r) => r.json())
      .then((r) => {
        if (r.ok) {
          const data = r.data || {}
          if (box) {
            box.innerHTML = `
            <div class="news-ai-head">
              <span class="news-sentiment">${safeDisplay(data.sentiment, '中性')}</span>
              <span>慧投AI 新闻热度与情绪综述</span>
            </div>
            <div class="news-summary-body" style="margin-top:8px; line-height:1.6; font-size:13.5px; color:var(--text);"></div>`
            const bodyEl = box.querySelector('.news-summary-body')
            if (bodyEl) typewriterStream(bodyEl, data.summary)
          }
        } else if (box) box.textContent = '新闻摘要暂不可用，原始新闻列表不受影响。'
      })
      .catch(() => {
        if (box) box.textContent = '新闻摘要暂不可用，原始新闻列表不受影响。'
      })
    return newsSummaryPromise
  }

  function renderFinancialRiskScan(summary) {
    const data = summary || {}
    const industryText = byId('financialRiskInsightsText')
    if (industryText && data.industry_insights)
      industryText.innerHTML = renderMarkdownLite(data.industry_insights)
    const periodText = byId('financialRiskPeriod')
    if (periodText) periodText.textContent = data.period_scope || ''
    const summaryEl = byId('riskScanSummary')
    const listEl = byId('riskScanList')
    if (data.supported === false) {
      if (summaryEl) summaryEl.innerHTML = ''
      if (listEl) listEl.innerHTML = '<div class="risk-unavailable">VSignals 暂不支持金融行业财务分析</div>'
      return
    }
    if (summaryEl) {
      summaryEl.innerHTML = `
      <div class="risk-scan-tile"><div class="rk">风险标签</div><div class="rv">${safeDisplay(data.label, '暂无')}</div></div>
      <div class="risk-scan-tile"><div class="rk">风险分</div><div class="rv">${safeDisplay(data.score)}</div></div>
      <div class="risk-scan-tile"><div class="rk">风险项</div><div class="rv">${safeDisplay(data.risk_count)}</div></div>
      <div class="risk-scan-tile"><div class="rk">重点/中等</div><div class="rv">${safeDisplay(`${data.high_count ?? 0}/${data.medium_count ?? 0}`)}</div></div>
    `
    }
    if (listEl) {
      const items = Array.isArray(data.items) ? data.items : []
      let html = ''
      if (!items.length) {
        html +=
          '<div class="risk-scan-row"><strong>暂无明细</strong><span>--</span><span class="risk-level">--</span><span>VSignals 暂未返回可展示的财务风险明细。</span></div>'
      } else {
        html += items
          .map((item) => {
            const level = Number(item.level || 0)
            const cls = level >= 4 ? 'high' : level >= 3 ? 'mid' : ''
            return `
          <div class="risk-scan-row">
            <strong>${safeDisplay(item.name)}</strong>
            <span>${safeDisplay(item.period)}</span>
            <span class="risk-level ${cls}">${safeDisplay(item.level_text)}</span>
            <span>${safeDisplay(item.description, '')}</span>
          </div>
        `
          })
          .join('')
      }
      listEl.innerHTML = html
      if (data.industry_insights) {
        const insightEl = listEl.querySelector('.risk-insights-text')
        if (insightEl) typewriterStream(insightEl, data.industry_insights)
      }
    }
  }

  function renderAllocationView(view) {
    const grid = byId('allocationGrid')
    const link = byId('allocationSourceLink')
    const data = view || {}
    if (link && /^https?:\/\//i.test(data.url)) link.href = data.url
    if (link && data.report_date) link.textContent = `配置报告 ${data.report_date} · 查看原始依据`
    if (!grid) return
    const items = Array.isArray(data.recommended) ? data.recommended.slice(0, 3) : []
    if (!items.length) {
      grid.innerHTML =
        '<div class="allocation-card"><div class="name">行业配置暂不可用</div><div class="meta">等待 VSignals 最新行业配置</div><div class="reason">推荐行业返回后会同步生成市场风格和调优候选。</div></div>'
      return
    }
    grid.innerHTML = items
      .map(
        (item) => `
    <div class="allocation-card">
      <div class="name">${safeDisplay(item.name)}</div>
      <div class="meta">${safeDisplay(item.rating)} · ${safeDisplay(item.tactic)} · 综合${safeDisplay(item.total_score)}</div>
      <div class="reason">${safeDisplay(item.opinion || item.headline || '行业景气、估值和交易确认相对占优。')}</div>
    </div>
  `,
      )
      .join('')
  }

  async function syncIndustryAllocation(button) {
    button.disabled = true
    button.setAttribute('aria-busy', 'true')
    try {
      const response = await fetch(
        appPath('/diagnosis/api/report-ai/market-swap/' + encodeURIComponent(symbol) + '?refresh=true'),
        { method: 'POST' },
      )
      const payload = await response.json()
      if (!payload.ok) throw new Error(payload.error || '同步失败')
      refresh()
    } catch (error) {
      button.title = '同步失败，点击重试'
      button.removeAttribute('aria-busy')
      button.disabled = false
    }
  }

  function cssEscapeValue(value) {
    if (window.CSS && typeof window.CSS.escape === 'function') return window.CSS.escape(value)
    return String(value ?? '').replace(/["\\]/g, '\\$&')
  }

  function renderReportAiSources(sources, meta) {
    const box = byId('reportAiSources')
    if (!box) return
    const sourceList = Array.isArray(sources) ? sources : []
    const lines = []
    if (meta?.agent?.message) lines.push(`<div>规划：${escapeHtml(meta.agent.message)}</div>`)
    if (meta?.search_message) lines.push(`<div>检索：${escapeHtml(meta.search_message)}</div>`)
    sourceList.forEach((item, idx) => {
      const title = item.title || item.url || `来源${idx + 1}`
      const url = /^https?:\/\//i.test(item.url) ? item.url : '#'
      lines.push(
        `<a class="report-ai-source" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${idx + 1}. ${escapeHtml(title)}</a>`,
      )
    })
    if (!lines.length) {
      box.classList.remove('show')
      box.innerHTML = ''
      return
    }
    box.innerHTML = lines.join('')
    box.classList.add('show')
  }

  function renderReportAiTrace(traces) {
    const box = byId('reportAiTrace')
    if (!box) return
    const traceList = Array.isArray(traces) ? traces : []
    if (!traceList.length) {
      box.classList.remove('show')
      box.classList.remove('collapsed')
      box.innerHTML = ''
      return
    }
    const expanded = box.dataset.expanded === '1'
    box.classList.toggle('collapsed', !expanded)
    const html = [
      `<div class="report-ai-trace-title"><span>分析过程</span><button class="report-ai-trace-toggle" type="button" id="reportAiTraceToggle">${expanded ? '收起' : '展开'}</button></div>`,
    ]
    traceList.forEach((item) => {
      const subItems = Array.isArray(item.items) ? item.items.filter(Boolean) : []
      // 分析过程默认收起，避免把技术执行日志直接暴露给客户侧使用场景。
      const listHtml = subItems.length
        ? `<ul class="report-ai-trace-list">${subItems
            .slice(0, 24)
            .map((text) => `<li>${escapeHtml(String(text))}</li>`)
            .join('')}</ul>`
        : ''
      html.push(`
      <div class="report-ai-trace-item">
        <div><span class="report-ai-trace-step">${escapeHtml(item.step || '步骤')}</span><span class="report-ai-trace-status">${escapeHtml(item.status || '')}</span></div>
        ${item.detail ? `<div class="report-ai-trace-detail">${escapeHtml(item.detail)}</div>` : ''}
        ${listHtml}
      </div>
    `)
    })
    box.innerHTML = html.join('')
    const toggle = byId('reportAiTraceToggle')
    if (toggle) {
      toggle.addEventListener('click', () => {
        box.dataset.expanded = box.dataset.expanded === '1' ? '0' : '1'
        renderReportAiTrace(traceList)
      })
    }
    box.classList.add('show')
  }

  function inlineMarkdown(text) {
    return escapeHtml(text)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(
        /\[\[(\d+)\]\]\((https?:\/\/[^)\s]+)\)/g,
        '<a class="cite-link" href="$2" target="_blank" rel="noopener noreferrer">[$1]</a>',
      )
      .replace(
        /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
        '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>',
      )
  }

  function renderMarkdownLite(markdown) {
    if (!markdown) return ''
    let raw = String(markdown).replace(/\r\n/g, '\n')

    // Clean raw thought headers if present
    raw = raw.replace(/^(我来分析|好的，以下是|首先获取|根据已获取)[^\n]*\n+/g, '')

    const lines = raw.split('\n')
    const html = []
    let listType = ''
    let inTable = false
    let tableRows = []
    let inBlockquote = false
    let quoteLines = []

    function closeList() {
      if (listType) {
        html.push(`</${listType}>`)
        listType = ''
      }
    }

    function flushTable() {
      if (!inTable || !tableRows.length) return
      let tableHtml = '<div class="report-ai-table-wrap"><table class="report-ai-table">'
      let isHeader = true
      tableRows.forEach((rowStr) => {
        const cells = rowStr.split('|').map((c) => c.trim())
        if (cells.length > 0 && cells[0] === '') cells.shift()
        if (cells.length > 0 && cells[cells.length - 1] === '') cells.pop()

        if (cells.every((c) => /^:?-+:?$/.test(c))) {
          return
        }

        if (isHeader) {
          tableHtml +=
            '<thead><tr>' +
            cells.map((c) => `<th>${inlineMarkdown(c)}</th>`).join('') +
            '</tr></thead><tbody>'
          isHeader = false
        } else {
          tableHtml += '<tr>' + cells.map((c) => `<td>${inlineMarkdown(c)}</td>`).join('') + '</tr>'
        }
      })
      tableHtml += '</tbody></table></div>'
      html.push(tableHtml)
      tableRows = []
      inTable = false
    }

    function flushBlockquote() {
      if (!inBlockquote || !quoteLines.length) return
      html.push(`<blockquote>${quoteLines.map(inlineMarkdown).join('<br>')}</blockquote>`)
      quoteLines = []
      inBlockquote = false
    }

    lines.forEach((line) => {
      const text = line.trim()

      // Check Table line
      if (
        text.includes('|') &&
        (text.startsWith('|') || text.endsWith('|') || (text.match(/\|/g) || []).length >= 2)
      ) {
        closeList()
        flushBlockquote()
        inTable = true
        tableRows.push(text)
        return
      } else if (inTable && text === '') {
        return
      } else if (inTable) {
        flushTable()
      }

      // Check Blockquote line
      if (text.startsWith('>')) {
        closeList()
        flushTable()
        inBlockquote = true
        quoteLines.push(text.replace(/^>\s*/, ''))
        return
      } else if (inBlockquote) {
        flushBlockquote()
      }

      if (!text) {
        closeList()
        return
      }

      // Horizontal Rule
      if (/^---{1,}$/.test(text) || /^\*\*\*{1,}$/.test(text)) {
        closeList()
        html.push('<hr>')
        return
      }

      // Heading
      const heading = text.match(/^(#{1,3})\s+(.+)$/)
      if (heading) {
        closeList()
        html.push(`<h${heading[1].length}>${inlineMarkdown(heading[2])}</h${heading[1].length}>`)
        return
      }

      // Ordered list
      const ordered = text.match(/^\d+[.)]\s+(.+)$/)
      if (ordered) {
        if (listType !== 'ol') {
          closeList()
          listType = 'ol'
          html.push('<ol>')
        }
        html.push(`<li>${inlineMarkdown(ordered[1])}</li>`)
        return
      }

      // Unordered list
      const unordered = text.match(/^[-*]\s+(.+)$/)
      if (unordered) {
        if (listType !== 'ul') {
          closeList()
          listType = 'ul'
          html.push('<ul>')
        }
        html.push(`<li>${inlineMarkdown(unordered[1])}</li>`)
        return
      }

      closeList()
      html.push(`<p>${inlineMarkdown(text)}</p>`)
    })

    closeList()
    flushTable()
    flushBlockquote()

    return html.join('')
  }

  let reportAiChartInstances = []
  function renderReportAiCharts(charts) {
    const box = byId('reportAiCharts')
    if (!box) return
    reportAiChartInstances.forEach((chart) => chart?.dispose())
    reportAiChartInstances = []
    const items = Array.isArray(charts) ? charts.filter(Boolean) : []
    if (!items.length || typeof echarts === 'undefined') {
      box.classList.remove('show')
      box.innerHTML = ''
      return
    }
    box.innerHTML = items
      .map(
        (_, index) =>
          `<div class="report-ai-chart-card"><div class="report-ai-chart" id="reportAiChart${index}"></div></div>`,
      )
      .join('')
    box.classList.add('show')
    items.forEach((item, index) => {
      const node = byId(`reportAiChart${index}`)
      if (!node) return
      const chart = echarts.init(node)
      if (item.type === 'kline_chart') {
        const periodLabels = { day: '日线', week: '周线', month: '月线' }
        const periods = ['day', 'week', 'month']
        const controls = document.createElement('div')
        controls.className = 'report-ai-kline-tabs'
        controls.innerHTML = periods
          .map(
            (period) =>
              `<button type="button" data-period="${period}" ${Array.isArray(item[period]) && item[period].length ? '' : 'disabled'}>${periodLabels[period]}</button>`,
          )
          .join('')
        node.parentElement.insertBefore(controls, node)

        const renderKlinePeriod = (period) => {
          const records = Array.isArray(item[period]) ? item[period] : []
          if (!records.length) return
          controls.querySelectorAll('button').forEach((button) => {
            button.classList.toggle('active', button.dataset.period === period)
          })
          chart.setOption(
            {
              title: {
                text: `${item.name || item.symbol || '证券'} ${periodLabels[period]} K线`,
                subtext: item.symbol || '',
                left: 'center',
                textStyle: {
                  fontSize: 14,
                  color: getComputedStyle(root).getPropertyValue('--text').trim(),
                },
                subtextStyle: { fontSize: 10 },
              },
              tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
              grid: { left: 52, right: 24, top: 58, bottom: 42 },
              xAxis: {
                type: 'category',
                data: records.map((record) => record.date),
                boundaryGap: true,
                axisLabel: { hideOverlap: true },
              },
              yAxis: { scale: true, splitArea: { show: true } },
              dataZoom: [
                {
                  type: 'inside',
                  start: records.length > 80 ? 45 : 0,
                  end: 100,
                },
                {
                  type: 'slider',
                  height: 16,
                  bottom: 8,
                  start: records.length > 80 ? 45 : 0,
                  end: 100,
                },
              ],
              series: [
                {
                  name: 'K线',
                  type: 'candlestick',
                  data: records.map((record) => [record.open, record.close, record.low, record.high]),
                  itemStyle: {
                    color: '#e74c3c',
                    color0: '#27ae60',
                    borderColor: '#e74c3c',
                    borderColor0: '#27ae60',
                  },
                },
              ],
            },
            true,
          )
        }

        controls.addEventListener('click', (event) => {
          const button = event.target.closest('button[data-period]')
          if (button && !button.disabled) renderKlinePeriod(button.dataset.period)
        })
        const fallbackPeriod = periods.find((period) => Array.isArray(item[period]) && item[period].length)
        renderKlinePeriod(item.default_tab || fallbackPeriod)
        reportAiChartInstances.push(chart)
        return
      }
      const isPie = item.chart_type === 'pie'
      const isLine = item.chart_type === 'line'
      const suffix = item.is_percent ? '%' : ''
      const series = isPie
        ? [
            {
              type: 'pie',
              radius: ['38%', '68%'],
              data: (item.series?.[0]?.data || []).map((point) => ({
                name: point.name,
                value: point.value,
              })),
              label: { formatter: `{b}\\n{d}%` },
            },
          ]
        : (item.series || []).map((seriesItem) => ({
            name: seriesItem.name,
            type: isLine ? 'line' : 'bar',
            data: seriesItem.data || [],
            smooth: isLine,
            stack: item.chart_type === 'stacked_bar' ? 'total' : undefined,
            emphasis: { focus: 'series' },
          }))
      chart.setOption({
        title: {
          text: item.title || '数据对比',
          subtext: item.subtitle || '',
          left: 'center',
          textStyle: {
            fontSize: 14,
            color: getComputedStyle(root).getPropertyValue('--text').trim(),
          },
          subtextStyle: { fontSize: 10 },
        },
        tooltip: {
          trigger: isPie ? 'item' : 'axis',
          valueFormatter: (value) => `${value}${suffix}`,
        },
        legend: { top: item.subtitle ? 54 : 36 },
        grid: isPie ? undefined : { left: 48, right: 18, top: 78, bottom: 36 },
        xAxis: isPie ? undefined : { type: 'category', data: item.categories || [] },
        yAxis: isPie ? undefined : { type: 'value', axisLabel: { formatter: `{value}${suffix}` } },
        series,
      })
      reportAiChartInstances.push(chart)
    })
    requestAnimationFrame(() => reportAiChartInstances.forEach((chart) => chart.resize()))
  }

  async function askReportAi() {
    const input = byId('reportAiQuestion')
    const btn = byId('reportAiAskBtn')
    const status = byId('reportAiStatus')
    const answer = byId('reportAiAnswer')
    const useSearch = byId('reportAiUseSearch')
    if (!input || !btn || !status || !answer) return
    const question = input.value.trim()
    if (question.length < 2) {
      status.textContent = '请输入一个具体问题。'
      return
    }

    btn.disabled = true
    btn.textContent = '分析中'
    status.textContent = useSearch?.checked
      ? '正在读取报告数据，并尝试联网补充近期资料...'
      : '正在读取当前报告数据并生成回答...'
    answer.classList.add('show')
    answer.innerHTML = '<p>AI 正在分析...</p>'
    renderReportAiCharts([])
    renderReportAiSources([], {})
    const traceBox = byId('reportAiTrace')
    if (traceBox) traceBox.dataset.expanded = '0'
    renderReportAiTrace([])

    let fullText = ''
    let streamMeta = {}
    let traces = []
    let charts = []
    let buffer = ''
    let answerRenderTimer = null
    let lastAnswerRenderAt = 0
    const renderStreamingAnswer = (force = false) => {
      const renderNow = () => {
        answerRenderTimer = null
        lastAnswerRenderAt = performance.now()
        answer.innerHTML = renderMarkdownLite(fullText)
      }
      if (force) {
        if (answerRenderTimer) clearTimeout(answerRenderTimer)
        renderNow()
        return
      }
      if (answerRenderTimer) return
      const wait = Math.max(0, 120 - (performance.now() - lastAnswerRenderAt))
      answerRenderTimer = setTimeout(renderNow, wait)
    }
    try {
      const res = await fetch(appPath('/diagnosis/api/report-ai/ask-stream/' + encodeURIComponent(symbol)), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Report-Visit': usageVisitId,
        },
        body: JSON.stringify({
          question,
          use_search: Boolean(useSearch?.checked),
        }),
      })
      if (!res.ok || !res.body) {
        throw new Error('问答服务暂时不可用')
      }
      const reader = res.body.getReader()
      const decoder = new TextDecoder('utf-8')

      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''
        for (const line of lines) {
          if (!line.trim()) continue
          const event = JSON.parse(line)
          if (event.type === 'status') {
            status.textContent = event.message || '正在分析...'
          } else if (event.type === 'trace') {
            if (event.trace) {
              traces.push(event.trace)
              renderReportAiTrace(traces)
              const step = event.trace.step || '数据查询'
              const phase = event.trace.status || '进行中'
              status.textContent = `${step} · ${phase}`
            }
          } else if (event.type === 'search') {
            streamMeta.used_search = event.used_search
            streamMeta.search_message = event.search_message
            streamMeta.sources = event.sources || []
            renderReportAiSources(streamMeta.sources, streamMeta)
            status.textContent = event.search_message || '检索状态已更新'
          } else if (event.type === 'agent') {
            streamMeta.agent = event.agent || {}
            status.textContent = streamMeta.agent.message || '规划状态已更新'
            renderReportAiSources(streamMeta.sources || [], streamMeta)
          } else if (event.type === 'chunk') {
            fullText += event.text || ''
            // 模型可能按字词输出上千个分片。批量刷新避免每个 token 都重新解析并重绘整篇 Markdown。
            renderStreamingAnswer()
          } else if (event.type === 'chart') {
            if (event.chart) {
              charts.push(event.chart)
              renderReportAiCharts(charts)
              status.textContent = `已生成 ${charts.length} 张对比图表，正在整理结论...`
            }
          } else if (event.type === 'done') {
            streamMeta = { ...streamMeta, ...event }
            fullText = event.answer || fullText
            renderStreamingAnswer(true)
            charts = Array.isArray(event.charts) && event.charts.length ? event.charts : charts
            renderReportAiCharts(charts)
            const searchText = event.used_search ? '已结合联网资料' : '仅使用当前报告数据'
            const agentMessage = event.agent?.message || '规划状态未知'
            status.textContent = `${searchText}；${agentMessage}`
            renderReportAiSources(event.sources || [], event)
          } else if (event.type === 'error') {
            throw new Error(event.error || '问答失败')
          }
        }
      }
    } catch (err) {
      if (answerRenderTimer) clearTimeout(answerRenderTimer)
      answer.textContent = '问答暂时失败：' + (err?.message || err)
      status.textContent = '请稍后重试，或关闭联网补充后再问。'
    } finally {
      btn.disabled = false
      btn.textContent = '确定'
    }
  }

  function openReportAi(question = '') {
    const floatBox = byId('reportAiFloat')
    const input = byId('reportAiQuestion')
    floatBox?.classList.add('open')
    if (question && input) input.value = question
    setTimeout(() => input?.focus(), 80)
  }

  function askPresetQuestion(question) {
    openReportAi(question)
    setTimeout(() => askReportAi(), 120)
  }

  function initReportAiAsk() {
    const floatBox = byId('reportAiFloat')
    const robot = byId('reportAiRobot')
    const closeBtn = byId('reportAiClose')
    const input = byId('reportAiQuestion')
    const btn = byId('reportAiAskBtn')
    if (!input || !btn) return
    robot?.addEventListener('click', () => {
      openReportAi()
    })
    closeBtn?.addEventListener('click', () => {
      floatBox?.classList.remove('open')
    })
    btn.addEventListener('click', askReportAi)
    input.addEventListener('keydown', (evt) => {
      if (evt.key === 'Enter' && !evt.shiftKey) {
        evt.preventDefault()
        askReportAi()
      }
    })
    if (!root.dataset.aiQuestionBound) {
      root.dataset.aiQuestionBound = '1'
      root.addEventListener('click', (evt) => {
        const btn = evt.target.closest('[data-ai-question]')
        if (!btn) return
        evt.stopPropagation()
        askPresetQuestion(btn.dataset.aiQuestion || '')
      })
    }
  }

  // ===== Async Computation Sequence =====
  function initialize() {
    initTheme()
    initSectionNav()
    initReportAiAsk()
    refreshReportQuote()
    setInterval(refreshReportQuote, 30000)
    window.addEventListener('resize', () => techMasterChartInstance?.resize(), {
      signal: lifecycle.signal,
    })

    // Initialize the six factors from the JSON snapshot.
    const radar = snapshot.radar?.length ? snapshot.radar : cachedReportAi.radar
    if (radar?.length === 6) drawRadarChart(radar)
    // 缓存命中时也立即填充六维含义；旧缓存缺少 AI 文案则使用客观得分解释兜底。
    renderFactorInsights(cachedReportAi?.factor_insights)
    renderSelectedConcepts(
      cachedReportAi?.concepts || [],
      cachedReportAi?.industry_levels || snapshot.industry || {},
    )

    if (cachedDeepFacts.financial_trend?.schema_version === 3 && cachedDeepFacts.business_composition)
      renderResearchFacts(cachedDeepFacts)
    if (cachedDeepFacts.price_history) renderPriceHistoryFacts(cachedDeepFacts)
    if (hasTechMasterCache && cachedTechMaster) {
      renderTechMaster(cachedTechMaster)
      // 九宫格缓存不代表融合结论已生成，缺失时仍需启动独立的主观研判请求。
      if (!cachedTechMaster.conclusion) setTimeout(loadTechMasterConclusion, 1200)
    }
    if (hasSwapCurveCache && cachedSwapCurve) {
      renderSwapCurve(cachedSwapCurve)
    }
    bindCandidateCurveInteractions()
    renderAdvisorSummary()
    if (cachedReportAi?.financial_risk_summary) {
      renderFinancialRiskScan(cachedReportAi.financial_risk_summary)
    }
    if (cachedReportAi?.news_summary?.summary) {
      renderNewsSummary(cachedReportAi.news_summary)
    }
    if (cachedBrokerReports?.reports) {
      renderBrokerReports(cachedBrokerReports)
      if (cachedReportAi?.broker_summary?.summary) {
        renderBrokerSummary(cachedReportAi.broker_summary)
      }
    }
    // Persisted facts are only a first-paint snapshot. Always validate the current
    // rolling window with the backend; same-day upstream requests hit its cache.
    deferredBrokerLoader = loadBrokerReports
    if (cachedReportAi?.market_allocation_view) {
      renderAllocationView(cachedReportAi.market_allocation_view)
    }

    // 首屏内容立即可交互；耗时模块只在顶部进度条中后台更新，不再遮挡整页。
    byId('loadingOverlay')?.classList.add('hide')
    if (needsCalc) byId('loadingProgressBadge')?.classList.remove('hide')
    startAsyncReportCalculation()
  }
  let completedTasks = 0
  const totalTasks = 7

  function setReportProgress(pct, msg) {
    const bar = byId('progressBarFill')
    const badge = byId('loadingProgressBadge')
    if (bar) bar.setAttribute('aria-label', msg)
    if (bar) bar.style.width = pct + '%'
    if (badge) badge.classList.add('hide')
  }

  function notifyTaskDone(msg) {
    completedTasks++
    const pct = Math.min(95, Math.round(20 + (completedTasks / totalTasks) * 75))
    setReportProgress(pct, msg)
  }

  async function startAsyncReportCalculation() {
    completedTasks = 0
    setReportProgress(20, '正在快速加载股票行情与事实数据...')

    const swapTableBody = byId('swapTableBody')
    // init=1 只刷新需要重算的数据；已有调仓缓存时保留快照内容，
    // 避免先覆盖成占位文案、随后又因缓存命中跳过请求而永久停留。
    if (swapTableBody && !hasMarketSwapCache) {
      swapTableBody.innerHTML =
        '<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">⚡ AI 调仓与同行业对标数据后台计算中...</td></tr>'
    }
    const optGrid = byId('optGrid')
    if (optGrid && !hasMarketSwapCache) {
      optGrid.innerHTML =
        '<div style="text-align:center; color:var(--muted); padding:20px; width:100%;">⚡ AI 市场风格调优候选匹配中...</div>'
    }

    try {
      // 已有评分不因 init=1 重算；首次无评分时才在后台计算客观三大引擎。
      const shouldRecalculateScore = isLoggedIn && advisorInitialScore <= 0
      const calcPromise = shouldRecalculateScore
        ? fetch(appPath('/diagnosis/api/calc-report/' + encodeURIComponent(symbol)), { method: 'POST' })
            .then((r) => r.json())
            .then((res) => {
              if (Array.isArray(res?.data?.radar)) drawRadarChart(res.data.radar)
              notifyTaskDone('综合评分已更新')
            })
            .catch((err) => console.warn('综合评分后台更新失败', err))
        : Promise.resolve()

      const shouldFetchBasic = !hasBasicCache
      const shouldFetchHighlights = !hasHighlightsCache
      const shouldFetchMarketSwap = !hasMarketSwapCache
      const shouldFetchResearchFacts = !hasResearchFactsCache
      const shouldFetchPriceHistory = !hasPriceHistoryCache
      const shouldFetchTechMaster = !hasTechMasterCache
      const shouldFetchFinancialRisk =
        cachedReportAi?.financial_risk_summary?.schema_version !== 3 ||
        cachedReportAi?.financial_risk_summary?.scope_year !== new Date().getFullYear() ||
        !cachedReportAi?.financial_risk_summary?.industry_insights
      const marketSwapController = shouldFetchMarketSwap ? new AbortController() : null
      const marketSwapTimeoutId = marketSwapController
        ? setTimeout(() => marketSwapController.abort(), 35000)
        : null

      const p1 = shouldFetchBasic
        ? fetch(appPath('/diagnosis/api/report-ai/basic/' + encodeURIComponent(symbol)))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                const data = r.data
                byId('companyIntro').textContent = data.company_intro || '暂无公司简介'
                byId('businessScope').textContent = data.business_scope || '暂无主营业务数据'

                renderSelectedConcepts(data.concepts || [], data.industry_levels || {})

                advisorState.reportAi.company_intro = data.company_intro
                advisorState.reportAi.business_scope = data.business_scope
                advisorState.reportAi.concepts = data.concepts || []
                const levels = data.industry_levels || {}
                ;['level1', 'level2', 'level3'].forEach((key, idx) => {
                  const node = byId(`indLevel${idx + 1}`)
                  if (node && levels[key]) node.textContent = levels[key]
                })
                const industryName = levels.level3 || levels.level2 || levels.level1
                if (industryName) {
                  const headerSub = byId('headerSub')
                  if (headerSub)
                    headerSub.innerHTML = `${safeDisplay(symbol)} &nbsp;|&nbsp; ${safeDisplay(industryName)}`
                }
                renderAdvisorSummary()
                if (data.radar) {
                  drawRadarChart(data.radar)
                }
                if (data.factor_insights) {
                  renderFactorInsights(data.factor_insights)
                }
              }
            })
        : Promise.resolve()

      const p2 = shouldFetchHighlights
        ? fetch(appPath('/diagnosis/api/report-ai/highlights-risks/' + encodeURIComponent(symbol)))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                const data = r.data
                renderStructuredItems('hlBox', data.highlights || [], '亮点加载中...')
                renderStructuredItems('riskBox', data.risks || [], '风险点加载中...')
                renderFinancialRiskScan(data.financial_risk_summary || {})
                renderRecentNews(data.recent_news || [])

                advisorState.highlightsReady = true
                advisorState.reportAi.highlights = data.highlights || []
                advisorState.reportAi.risks = data.risks || []
                advisorState.reportAi.financial_risk_summary = data.financial_risk_summary || {}
                advisorState.reportAi.recent_news = data.recent_news || []
                renderAdvisorSummary()
              }
            })
        : Promise.resolve()
      p1.catch(() => {}).then(() => {
        setReportProgress(100, '首屏已就绪，深度模块继续后台更新')
        setTimeout(() => {
          byId('loadingOverlay')?.classList.add('hide')
          byId('loadingProgressBadge')?.classList.add('hide')
        }, 120)
      })

      // === Phase 2: Asynchronous Deferred Background Modules ===
      const p3 = shouldFetchMarketSwap
        ? fetch(appPath('/diagnosis/api/report-ai/market-swap/' + encodeURIComponent(symbol)), {
            signal: marketSwapController.signal,
          })
            .then((r) => r.json())
            .then((r) => {
              if (!r.ok) throw new Error(r.error || '调仓与同行业对标暂不可用')
              if (r.ok) {
                const data = r.data
                advisorState.marketReady = true
                advisorState.reportAi.top5 = data.top5 || []
                advisorState.reportAi.strategy = data.strategy || {}
                advisorState.reportAi.market = data.market || {}
                advisorState.reportAi.market_allocation_view = data.market_allocation_view || {}
                advisorState.reportAi.swap = data.swap || []
                advisorState.reportAi.optimize = data.optimize || []
                renderAllocationView(data.market_allocation_view || {})
                renderAdvisorSummary()
                const top5Box = byId('top5Box')
                top5Box.innerHTML = ''
                ;(data.top5 || []).forEach((t) => {
                  top5Box.innerHTML += `
                            <div class="hl-item">
                                <div class="hl-icon">🔄</div>
                                <div class="hl-body">
                                <div class="hl-label">${safeDisplay(t.title)} <span class="tag-pill" style="background:var(--accent);color:#fff;font-size:10px;padding:2px 6px;margin-left:6px;">${safeDisplay(t.level, '')}</span></div>
                                <div class="hl-desc">${safeDisplay(t.desc, '')}</div>
                                </div>
                            </div>
                            `
                })

                const strategy = data.strategy || {}
                const sShort = strategy.short || {}
                const sBand = strategy.band || {}

                const conclusionBox = byId('strategyConclusionBox')
                if (conclusionBox && strategy.conclusion) {
                  typewriterStream(conclusionBox, strategy.conclusion)
                }
                const posEl = byId('stratPosVal')
                if (posEl && sBand.pos) posEl.textContent = sBand.pos
                const supEl = byId('stratSupportVal')
                if (supEl && sShort.support) supEl.textContent = sShort.support
                const resEl = byId('stratResistanceVal')
                if (resEl && sShort.resistance) resEl.textContent = sShort.resistance
                const targetEl = byId('stratTarget1Val')
                if (targetEl && sBand.target1) targetEl.textContent = sBand.target1
                const stopEl = byId('stratStopVal')
                if (stopEl && sBand.stop) stopEl.textContent = sBand.stop

                if (data.market) {
                  byId('marketTrend').textContent = data.market.trend || '--'
                  byId('marketMain1').textContent = data.market.main1 || '--'
                  byId('marketMain2').textContent = data.market.main2 || '--'
                  byId('marketDefense').textContent = data.market.defense || '--'
                  byId('posControl').textContent = data.market.position_control || '--'
                  byId('posMain').textContent = data.market.position_ai || '--'
                  byId('posDefense').textContent = data.market.position_dividend || '--'
                  byId('addCondition').innerHTML =
                    `<strong>⚠️ 加仓条件：</strong>${safeDisplay(data.market.add_condition)}`
                }

                const swapTableBody = byId('swapTableBody')
                if (swapTableBody && data.swap) {
                  swapTableBody.innerHTML = ''
                  if (data.swap.length > 0) {
                    data.swap.slice(0, 4).forEach((s) => {
                      swapTableBody.innerHTML += `
                                      <tr class="selectable-row swap-candidate-row" data-code="${escapeHtml(s.code || '')}" data-name="${escapeHtml(s.name || s.code || '')}">
                                        <td><strong>${safeDisplay(s.name)}</strong></td>
                                        <td>${safeDisplay(s.code)}</td>
                                        <td>${safeDisplay(s.pe)}</td>
                                        <td>${safeDisplay(s.growth)}</td>
                                        <td>${safeDisplay(s.cap)}</td>
                                        <td class="swap-reason" data-code="${escapeHtml(s.code || '')}">
                                          ${safeDisplay(s.logic)}
                                          <div class="candidate-actions">
                                            <button class="candidate-btn primary" type="button" data-compare-code="${escapeHtml(s.code || '')}" data-compare-name="${escapeHtml(s.name || s.code || '')}" data-compare-kind="swap">查看对比</button>
                                            <button class="candidate-btn" type="button" data-ai-question="对比${safeDisplay(marketSnapshot?.name || symbol)}和${safeDisplay(s.name || s.code)}，是否需要考虑换股？">问慧投AI</button>
                                          </div>
                                        </td>
                                      </tr>
                                    `
                    })
                  } else {
                    swapTableBody.innerHTML =
                      '<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">暂无明确换股信号，优先按仓位与止损纪律管理当前持仓。</td></tr>'
                  }
                }

                const optGrid = byId('optGrid')
                if (optGrid && data.optimize) {
                  optGrid.innerHTML = ''
                  if (data.optimize.length > 0) {
                    data.optimize.slice(0, 4).forEach((it) => {
                      optGrid.innerHTML += `
                                      <div class="rec-card score-high selectable-card opt-candidate-card" data-code="${escapeHtml(it.code || '')}" data-name="${escapeHtml(it.name || it.code || '')}">
                                        <div class="rec-name">${safeDisplay(it.name)} <span class="rec-badge rb-green">${safeDisplay(it.badge, '风格匹配')}</span></div>
                                        <div class="rec-code">${safeDisplay(it.code)} · ${safeDisplay(it.industry)}</div>
                                        <div class="rec-row"><span class="rk">综合权重</span><span class="rv">${safeDisplay(it.score)}/100</span></div>
                                        <div class="rec-row"><span class="rk">技术评分</span><span class="rv" style="color:var(--green);">${safeDisplay(it.tech_score)}</span></div>
                                        <div class="rec-row"><span class="rk">PE(TTM)</span><span class="rv">${safeDisplay(it.pe)}</span></div>
                                        <div class="rec-row"><span class="rk">成长/预期</span><span class="rv">${safeDisplay(it.growth)}</span></div>
                                        <div class="rec-row"><span class="rk">推荐理由</span><span class="rv opt-reason" data-code="${escapeHtml(it.code || '')}" style="font-size:12px; line-height:1.6; padding-top:4px;">${safeDisplay(it.reason)}</span></div>
                                        <div class="candidate-actions">
                                          <button class="candidate-btn primary" type="button" data-compare-code="${escapeHtml(it.code || '')}" data-compare-name="${escapeHtml(it.name || it.code || '')}" data-compare-kind="opt">查看对比</button>
                                          <button class="candidate-btn" type="button" data-ai-question="对比${safeDisplay(marketSnapshot?.name || symbol)}和${safeDisplay(it.name || it.code)}，市场风格调优是否应该切换？">问慧投AI</button>
                                        </div>
                                      </div>
                                    `
                    })
                  } else {
                    optGrid.innerHTML =
                      '<div style="text-align:center; color:var(--muted); padding:20px; width:100%;">暂无可用行业配置候选。</div>'
                  }
                }
                bindCandidateCurveInteractions()
              }
            })
            .catch((err) => {
              if (lifecycle.signal.aborted) return
              console.warn('调仓与同行业对标加载失败', err)
              if (swapTableBody) {
                swapTableBody.innerHTML =
                  '<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:20px;">同行业对标暂未返回，请稍后刷新；当前持仓建议先依据投顾结论与风控位管理。</td></tr>'
              }
              if (optGrid) {
                optGrid.innerHTML =
                  '<div style="text-align:center;color:var(--muted);padding:20px;width:100%;">市场风格候选暂未返回，请稍后刷新。</div>'
              }
            })
            .finally(() => clearTimeout(marketSwapTimeoutId))
        : Promise.resolve()

      const p4 = shouldFetchResearchFacts
        ? fetch(appPath('/diagnosis/api/report-ai/research-facts/' + encodeURIComponent(symbol)))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                renderResearchFacts(r.data || {})
              }
            })
            .finally(() => {
              // 主营和财务到达即视为核心客观数据可用；其余模块继续局部加载。
              byId('aiGeneratingBadge')?.classList.add('hide')
              byId('loadingProgressBadge')?.classList.add('hide')
            })
        : Promise.resolve()

      // 历史行情仅用于技术图表增强，延后启动，绝不阻塞主营构成与财务趋势。
      const pPrice = shouldFetchPriceHistory
        ? fetch(appPath('/diagnosis/api/report-ai/price-history/' + encodeURIComponent(symbol)))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) renderPriceHistoryFacts(r.data || {})
            })
            .catch((err) => console.warn('历史行情后台增强失败', err))
        : Promise.resolve()

      // 财务风险扫描是客观数据，独立于新闻聚合和 LLM 行业辨析优先返回。
      const pRiskFacts = shouldFetchFinancialRisk
        ? fetch(appPath('/diagnosis/api/report-ai/financial-risk/' + encodeURIComponent(symbol)))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                renderFinancialRiskScan(r.data || {})
                advisorState.reportAi.financial_risk_summary = r.data || {}
                renderAdvisorSummary()
              }
            })
            .catch((err) => console.warn('财务风险客观扫描失败', err))
        : Promise.resolve()

      const p5 = !hasSwapCurveCache
        ? fetch(appPath('/diagnosis/api/report-ai/swap-curve/' + encodeURIComponent(symbol) + '?limit=1'))
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                renderSwapCurve(r.data || {})
              }
            })
        : Promise.resolve()

      // TechMaster 技术形态耗时可能较长，独立并行加载，避免阻塞主营和财务趋势展示。
      const p6 = shouldFetchTechMaster
        ? fetch(
            appPath(
              '/diagnosis/api/report-ai/techmaster/' +
                encodeURIComponent(symbol) +
                '?period=day&refresh=false',
            ),
          )
            .then((r) => r.json())
            .then((r) => {
              if (r.ok) {
                renderTechMaster(r.data || {})
                // 九宫格客观事实先显示，LLM 观点使用第二条独立请求更新。
                setTimeout(loadTechMasterConclusion, 3500)
              } else {
                renderTechMaster({
                  error: r.error || 'TechMaster 暂不可用',
                  masters: [],
                })
              }
            })
            .catch((err) =>
              renderTechMaster({
                error: err?.message || 'TechMaster 暂不可用',
                masters: [],
              }),
            )
        : Promise.resolve()

      // 客观模块先并行；券商总结与新闻研判稍后启动，避免和首屏数据争抢连接及 LLM RPM。
      if (deferredBrokerLoader) {
        const loader = deferredBrokerLoader
        deferredBrokerLoader = null
        setTimeout(
          () =>
            Promise.resolve()
              .then(loader)
              .catch((err) => console.warn('券商观点后台加载失败', err)),
          5000,
        )
      }
      p2.catch(() => {}).then(() => setTimeout(loadNewsSummary, 7000))
      setReportProgress(100, '客观数据已就绪，AI 观点继续后台生成')
      // 页面可用状态只取决于事实层。策略、换股、LLM 等慢任务在各自模块内继续更新，
      // 不再让全局“AI生成中”给用户造成整页仍未返回的错觉。
      byId('aiGeneratingBadge')?.classList.add('hide')
      byId('loadingProgressBadge')?.classList.add('hide')
      Promise.resolve(p3).then(() => {
        if (!lifecycle.signal.aborted && !advisorState.adviceReady) return refreshRecommendationReasons()
      })
      const allResults = await Promise.allSettled([calcPromise, p1, p2, p3, p4, p5, p6, pRiskFacts, pPrice])
      allResults.forEach((result, idx) => {
        if (!lifecycle.signal.aborted && result.status === 'rejected')
          console.warn(`报告模块 ${idx + 1} 加载失败`, result.reason)
      })
      byId('loadingOverlay')?.classList.add('hide')
    } catch (err) {
      console.error(err)
      byId('loadingOverlay')?.classList.add('error-state')
      const loadingStepText = byId('loadingStepText')
      if (loadingStepText) loadingStepText.textContent = '部分后台模块暂不可用，可稍后刷新重试'
    } finally {
      byId('aiGeneratingBadge')?.classList.add('hide')
    }
  }
  initialize()
  return {
    loadAdvisorCommunication,
    askPresetQuestion,
    loadBrokerReports,
    syncIndustryAllocation,
    switchSwapTab,
    dispose() {
      lifecycle.abort()
      observer?.disconnect()
      timers.forEach((id) => window.clearTimeout(id))
      intervals.forEach((id) => window.clearInterval(id))
      root.querySelectorAll('canvas').forEach((canvas) => Chart.getChart(canvas)?.destroy())
      techMasterChartInstance?.dispose()
      reportAiChartInstances.forEach((chart) => chart.dispose())
    },
  }
}
