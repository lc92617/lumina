# Locally served browser dependencies

Pinned distributions, served from the application's own `/static/vendor/` path:

- Chart.js 4.4.7 — `https://registry.npmjs.org/chart.js/-/chart.js-4.4.7.tgz`, `package/dist/chart.umd.js`
- Apache ECharts 5.5.0 — `https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js`
- Vant 4.9.21 CSS — `https://fastly.jsdelivr.net/npm/vant@4.9.21/lib/index.css`

Runtime does not contact these CDNs. Versioned filenames allow existing cached
assets to coexist with subsequent upgrades. Preserve upstream license notices.
