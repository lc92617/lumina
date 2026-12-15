export const WEALTH_ADVISOR_PATH = '/wealth-advisor/'
export const WEALTH_VUE_PATH = '/wealth-advisor-vue/'
export const WEALTH_REACT_PATH = '/wealth-advisor-react/'
export const LOGIN_RETURN_KEY = 'lumina-login-return'
export const MODULE_SELECTION_PATH = '/select-module'

function sameOriginPath(value: unknown): URL | null {
  if (typeof value !== 'string' || !value.startsWith('/') ||
      value.startsWith('//') || /[\\\u0000-\u0020]/.test(value)) {
    return null
  }
  const url = new URL(value, window.location.origin)
  return url.origin === window.location.origin ? url : null
}

export function wealthPilotDestination(value: unknown): string {
  const url = sameOriginPath(value)
  const report = url?.pathname.match(/^\/wealth-pilot\/diagnosis\/report\/([A-Za-z0-9]{1,10}\.(?:SH|SZ|SS|BJ|HK))$/i)
  const query = new URLSearchParams({ tab: 'wealth-pilot' })
  if (report) query.set('pilotSymbol', report[1].toUpperCase())
  return WEALTH_ADVISOR_PATH + '?' + query
}

export function loginDestination(value: unknown): string {
  const url = sameOriginPath(value)
  if (!url) return '/'
  for (const path of [WEALTH_ADVISOR_PATH, WEALTH_VUE_PATH, WEALTH_REACT_PATH]) {
    if (url.pathname === path || url.pathname === path.slice(0, -1)) return path + url.search + url.hash
  }
  if (url.pathname === '/apps/wealth-advisor') return WEALTH_ADVISOR_PATH + url.search + url.hash
  if (url.pathname === '/apps/wealth-pilot') return wealthPilotDestination(url.searchParams.get('next'))
  return '/'
}

export function enterWealthAdvisor(value: unknown): void {
  const destination = loginDestination(value)
  window.location.replace(destination === '/' ? WEALTH_ADVISOR_PATH : destination)
}
