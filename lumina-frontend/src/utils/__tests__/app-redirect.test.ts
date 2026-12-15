// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { loginDestination, wealthPilotDestination } from '../app-redirect'

describe('legacy Wealth Pilot bookmarks', () => {
  it('opens the Vue report for a supported symbol', () => {
    const target = '/wealth-pilot/diagnosis/report/600436.SH?from_cache=1'
    const destination = '/wealth-advisor/?tab=wealth-pilot&pilotSymbol=600436.SH'
    expect(wealthPilotDestination(target)).toBe(destination)
    expect(loginDestination('/apps/wealth-pilot?next=' + encodeURIComponent(target))).toBe(destination)
  })

  it('falls back to the Wealth Pilot tab for non-report or external destinations', () => {
    const destination = '/wealth-advisor/?tab=wealth-pilot'
    expect(wealthPilotDestination('//outside.example/wealth-pilot/')).toBe(destination)
    expect(wealthPilotDestination('/wealth-pilot/%2e%2e/system/user')).toBe(destination)
    expect(loginDestination('/system/user')).toBe('/')
  })
})

describe('Wealth workspace login return', () => {
  it.each(['/wealth-advisor-vue', '/wealth-advisor-react'])('keeps the selected UI at %s', path => {
    const query = '?tab=stock-analysis&analysisSymbol=600519.SH#report'
    expect(loginDestination(path + query)).toBe(path + '/' + query)
    expect(loginDestination(path + '/' + query)).toBe(path + '/' + query)
    expect(loginDestination(path + '/other')).toBe('/')
    expect(loginDestination('//' + 'outside.example' + path + '/')).toBe('/')
  })

  it('preserves the authorized application path and shared report date', () => {
    const target = '/wealth-advisor/?tab=fear-greed&date=2026-12-09'
    expect(loginDestination(target)).toBe(target)
    expect(loginDestination('/apps/wealth-advisor?tab=fear-greed&date=2026-12-09')).toBe(target)
    expect(loginDestination('/apps/wealth-advisor')).toBe('/wealth-advisor/')
    expect(loginDestination('//outside.example/wealth-advisor/')).toBe('/')
    expect(loginDestination('/wealth-advisor/%2e%2e/system/user')).toBe('/')
  })
})
