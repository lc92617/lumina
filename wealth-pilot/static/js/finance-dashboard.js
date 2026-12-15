/* Financial statement and official factor-ID report adapter. */
const financeDashboardState = { trend: null, chart: null, metric: 'revenue', category: '盈利能力', period: null };

function renderFinanceDashboard(data) {
  const root = document.getElementById('finance');
  const trend = data?.financial_trend;
  if (!root || !trend?.income?.periods?.length) return;
  financeDashboardState.trend = trend;
  const state = financeDashboardState;
  const periods = trend.income.periods;
  const meta = trend.income.period_meta || [];
  const metrics = trend.indicators?.metrics || {};
  const definitions = {
    revenue: { name:'营业总收入', section:'income', field:'营业总收入' },
    profit: { name:'归母净利润', section:'income', field:'归属于母公司股东的净利润' },
    gross: { name:'毛利率', section:'indicators', field:'毛利率', ratio:true },
    roe: { name:'ROE', section:'indicators', field:'ROE', ratio:true },
    cash: { name:'经营现金流', section:'cashflow', field:'经营活动产生的现金流量净额' }
  };
  const annual = periods.map((p,i)=>i).filter(i=>meta[i]?.type === 'FY');
  if (!periods.includes(state.period)) state.period = periods[annual.at(-1) ?? periods.length - 1];
  const valueText = (value, ratio=false) => value === null || value === undefined ? '--' : ratio ? formatPct(value,1).replace(/^\+/,'') : formatMoneyCN(value);
  const select = root.querySelector('#financeReportSelect');
  select.innerHTML = periods.map(p=>`<option value="${escapeHtml(p)}" ${p===state.period?'selected':''}>${escapeHtml(p)}</option>`).reverse().join('');
  select.onchange = () => { state.period=select.value; renderFinanceDashboard(data); };
  const current = periods.indexOf(state.period);
  root.querySelector('#financeOverview').innerHTML = Object.values(definitions).map(def=>{
    const metric = trend[def.section]?.metrics?.[def.field] || {};
    const series = metric.values || [];
    const value = series[current];
    const yoy = metric.yoy?.[current];
    const samples = series.slice(0,current+1).filter(v=>v!==null && Number.isFinite(Number(v))).slice(-6);
    const maximum = Math.max(...samples.map(Math.abs),1);
    const bars = samples.map((v,i)=>`<rect x="${i*11}" y="${44-Math.abs(v)/maximum*38}" width="7" height="${Math.abs(v)/maximum*38}" rx="1" fill="${i===samples.length-1?'#5691ff':'#c2d7ff'}"/>`).join('');
    return `<div class="finance-stat"><div class="finance-stat-label">${def.name}（${escapeHtml(state.period)}）</div><div class="finance-stat-value">${valueText(value,def.ratio)}</div><div class="finance-stat-note">${!def.ratio && yoy!==null && yoy!==undefined ? `<span class="${metricClass(yoy)}">${formatPct(yoy,1)}</span> 同比` : def.ratio ? (metric.calculated===false?'VSignals':'报表比率') : ''}</div><svg viewBox="0 0 70 46" aria-hidden="true">${bars}</svg></div>`;
  }).join('');
  const tabs = root.querySelector('#financeTrendTabs');
  tabs.innerHTML = Object.entries(definitions).map(([key,def])=>`<button type="button" data-metric="${key}" class="${state.metric===key?'active':''}">${def.name}</button>`).join('');
  tabs.querySelectorAll('button').forEach(button=>button.onclick=()=>{state.metric=button.dataset.metric;renderFinanceDashboard(data);});
  const def = definitions[state.metric];
  const selectedMetric = trend[def.section]?.metrics?.[def.field] || {};
  const indexes = annual.length ? annual : periods.map((p,i)=>i);
  const series = indexes.map(i=>selectedMetric.values?.[i] ?? null);
  const yoys = indexes.map(i=>selectedMetric.yoy?.[i] ?? null);
  root.querySelector('#financeTrendPeriod').textContent = indexes.map(i=>periods[i]).join(' / ');
  root.querySelector('#financeMetricStrip').innerHTML = `<div class="metric-tile"><div class="mk">最新展示年度</div><div class="mv">${escapeHtml(periods[indexes.at(-1)])}</div></div><div class="metric-tile"><div class="mk">${def.name}</div><div class="mv">${valueText(series.at(-1),def.ratio)}</div></div><div class="metric-tile"><div class="mk">同比</div><div class="mv">${def.ratio?'不适用':formatPct(yoys.at(-1),1)}</div></div>`;
  if (state.chart) state.chart.destroy();
  const datasets = [{label:def.name, data:series.map(v=>v===null?null:Number(v)*(def.ratio?100:1e-8)),backgroundColor:'#377bff',borderRadius:4,yAxisID:'amount'}];
  state.chart = new Chart(root.querySelector('#financeTrendChart'), {type:'bar', data:{labels:indexes.map(i=>periods[i]),datasets},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{boxWidth:10}},tooltip:{callbacks:{label:c=>`${c.dataset.label}：${c.raw===null?'--':Number(c.raw).toFixed(1)}${c.dataset.yAxisID==='growth'||def.ratio?'%':'亿元'}`}}},scales:{amount:{grid:{color:'#edf2f8'},title:{display:true,text:def.ratio?'%':'亿元'}},x:{grid:{color:'#edf2f8'}}}}});
  root.querySelector('#financeTrendNote').textContent = '年度趋势 · 最新报告期单独展示';
  const latest = periods.length - 1;
  root.querySelector('#financeLatestReport').innerHTML = `<div><span>最新报告期 · ${escapeHtml(periods[latest])}</span><strong>${def.name} ${valueText(selectedMetric.values?.[latest],def.ratio)}</strong></div><div><span>${def.ratio?'数据口径':'去年同期比较'}</span><strong>${def.ratio?(selectedMetric.calculated===false?'VSignals':'报表比率'):formatPct(selectedMetric.yoy?.[latest],1)+' 同比'}</strong></div>`;
  const categories = ['盈利能力','成长能力','营运能力','偿债能力','现金流','资产负债'];
  const indicatorTabs = root.querySelector('#financeIndicatorTabs');
  indicatorTabs.innerHTML = categories.map(c=>`<button type="button" class="${state.category===c?'active':''}">${c}</button>`).join('');
  indicatorTabs.querySelectorAll('button').forEach(b=>b.onclick=()=>{state.category=b.textContent;renderFinanceDashboard(data);});
  let rows = Object.entries(metrics).filter(([name,m])=>m.category===state.category).map(([name,m])=>({name,formula:m.formula,values:m.values,unit:m.unit}));
  if(state.category==='成长能力') rows=Object.values(definitions).filter(d=>!d.ratio).map(d=>({name:d.name+'同比',formula:'与去年相同报告期比较',values:trend[d.section]?.metrics?.[d.field]?.yoy||[],unit:'ratio'}));
  if(state.category==='资产负债') rows=['资产总计','负债合计','归属于母公司所有者权益合计','货币资金','存货','应收账款'].map(name=>({name,formula:'原始资产负债表科目，报告期末时点',values:trend.balance?.metrics?.[name]?.values||[],unit:'money'}));
  root.querySelector('#financeIndicatorTable').innerHTML = `<thead><tr><th>指标</th>${periods.map(p=>`<th>${escapeHtml(p)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr><td title="${escapeHtml(row.formula||'')}">${escapeHtml(row.name)}</td>${periods.map((p,i)=>`<td>${row.unit==='ratio'?valueText(row.values[i],true):row.unit==='money'?valueText(row.values[i]):row.values[i]===null||row.values[i]===undefined?'--':Number(row.values[i]).toFixed(2)+(row.unit==='turnover'?'次':'倍')}</td>`).join('')}</tr>`).join('')||`<tr><td colspan="${periods.length+1}">暂无数据</td></tr>`}</tbody>`;
  const valuation=trend.valuation||{};
  root.querySelector('#financeValuationDate').textContent = valuation.date ? `数据截至 ${valuation.date}` : '';
  root.querySelector('#financeValuation').innerHTML = [{name:'PE(TTM)',key:'pe_ttm'},{name:'PB(TTM)',key:'pb'},{name:'EV/EBITDA',key:'ev_ebitda'}].map(v=>`<div class="finance-valuation-tile"><span>${v.name}</span><strong>${valuation[v.key]===null||valuation[v.key]===undefined?'--':Number(valuation[v.key]).toFixed(2)}<small>倍</small></strong>${!valuation.date&&valuation.dates?.[v.key]?`<span>${escapeHtml(valuation.dates[v.key])}</span>`:''}</div>`).join('');
}
