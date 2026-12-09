export const WEALTH_ADVISOR_PATH = '/wealth-advisor/'
export const LOGIN_RETURN_KEY = 'lumina-login-return'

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
  if (url?.pathname === WEALTH_ADVISOR_PATH) return url.pathname + url.search + url.hash
  if (url?.pathname === '/apps/wealth-pilot') return wealthPilotDestination(url.searchParams.get('next'))
  return '/'
}
