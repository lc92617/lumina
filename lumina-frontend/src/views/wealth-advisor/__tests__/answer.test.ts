import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkbenchAnswer from '../WorkbenchAnswer.vue'

function answer(text: string, streaming = false) {
  return mount(WorkbenchAnswer, { props: { text, streaming } })
}
describe('慧投回复展示 V1.1', () => {
  it('保留原文和换行，不执行 HTML 或不安全链接', () => {
    const raw = '<b style="color:red">🔍</b>\n<script>alert(0)</script>\n[x](javascript:alert(1))'
    const page = answer(raw)
    expect(page.find('script,b,a').exists()).toBe(false)
    expect(page.text()).toContain('<b style="color:red">🔍</b>')
    expect(page.findAll('br')).toHaveLength(2)
  })
  it('压平深层标题和列表，保留内容，来源与提示使用图标', () => {
    const page = answer(
      '###### 分析\n\n- 一\n  - 二\n    - 三\n\n风险提示：测试\n\n建议：测试\n\n参考资料：\n- [原文](https://example.com)',
    )
    expect(page.get('h3').text()).toBe('分析')
    expect(page.find('ul ul ul').exists()).toBe(false)
    expect(page.text()).toContain('三')
    expect(page.findAll('.callout svg')).toHaveLength(2)
    expect(page.get('.src-list ol a').text()).toBe('原文')
  })
  it('流式输出不提前渲染未完成的表格和列表', async () => {
    const text = '已完成段落\n\n|a|b|\n|---|---|\n|1|2|'
    const page = answer(text, true)
    expect(page.text()).toBe('已完成段落')
    await page.setProps({ text: text + '\n\n- 一\n- 二' })
    expect(page.get('table').text()).toContain('12')
    expect(page.find('ul').exists()).toBe(false)
    await page.setProps({ streaming: false })
    expect(page.findAll('li')).toHaveLength(2)
  })
  it('结构化数据共用长表、长列表和状态组件，异常字段不影响其他内容', () => {
    const page = answer(
      JSON.stringify([
        { type: 'table', head: [1, 2, 3, 4, 5, 6], rows: Array(11).fill([1, 2, 3, 4, 5, '成功']) },
        { type: 'list', items: Array(13).fill('条目') },
        { type: 'source', items: null },
        { type: 'tool_status', name: '接口', detail: '内部堆栈' },
        { type: 'heading', level: 6, text: '结束' },
      ]),
    )
    expect(page.findAll('.md-table.wide .success')).toHaveLength(11)
    expect(page.get('.table-block summary').text()).toBe('查看完整表格')
    expect(page.findAll('details ul li')).toHaveLength(5)
    expect(page.get('.tool-fail').text()).not.toContain('内部堆栈')
    expect(page.get('h3').text()).toBe('结束')
  })
  it('未知对象和代码块不套用业务样式', () => {
    const raw = '{"unknown":"<img src=x>"}'
    expect(answer(raw).text()).toBe(raw)
    const page = answer('```js\n风险提示：<script>\n```')
    expect(page.get('pre code').text()).toBe('风险提示：<script>')
    expect(page.find('.callout').exists()).toBe(false)
  })
})
