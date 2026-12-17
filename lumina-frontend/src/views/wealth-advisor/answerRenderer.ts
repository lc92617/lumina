import MarkdownIt from 'markdown-it'
import { h, type VNodeChild } from 'vue'
import { Document, Warning, InfoFilled, CircleClose, ChatLineRound } from '@element-plus/icons-vue'

const md = new MarkdownIt({ html: false, breaks: true })
md.disable('image')
type Token = ReturnType<typeof md.parse>[number]
type Block = { token: Token; children: Block[] }

// 只读取解析后的语义，模型提供的标签、属性和代码始终作为文本节点。
function tree(tokens: Token[]) {
  const root: Block[] = []
  const stack = [root]
  for (const token of tokens) {
    if (token.nesting === -1) {
      stack.pop()
      continue
    }
    const children: Block[] = token.children ? tree(token.children) : []
    stack[stack.length - 1].push({ token, children })
    if (token.nesting === 1) stack.push(children)
  }
  return root
}
function textOf(block: Block): string {
  return block.children.length ? block.children.map(textOf).join('') : block.token.content
}
function tone(text: string) {
  if (/失败|错误|不可用|超时/.test(text)) return 'err'
  if (/风险提示|注意事项|警告|^【?(风险|注意)/.test(text)) return 'warn'
  if (/建议|^【?提示/.test(text)) return 'tip'
  return 'info'
}
function callout(kind: string, body: VNodeChild) {
  const icon =
    kind === 'err' ? CircleClose : kind === 'warn' ? Warning : kind === 'tip' ? ChatLineRound : InfoFilled
  return h('aside', { class: ['callout', 'callout-' + kind] }, [h(icon), h('div', [body])])
}
function sources(items: VNodeChild[]) {
  return h('section', { class: 'src-list' }, [h(Document), h('div', ['参考来源', list(items, true)])])
}
function list(items: VNodeChild[], ordered: boolean, start = 1) {
  const tag = ordered ? 'ol' : 'ul'
  const rows = items.map((item) => h('li', [item]))
  const el = h(tag, ordered ? { start } : {}, rows.slice(0, items.length > 12 ? 8 : undefined))
  if (items.length <= 12) return el
  return h('div', [
    el,
    h('details', [h('summary', '展开剩余'), h(tag, ordered ? { start: start + 8 } : {}, rows.slice(8))]),
  ])
}
type Cell = { value: VNodeChild; text: string }
function table(head: Cell[], rows: Cell[][]) {
  const row = (cells: Cell[], tag: string) =>
    h(
      'tr',
      cells.map(({ value, text }) => {
        const change = /^[+-][\d,.]+%$/.test(text.trim())
        const status = ['成功', '失败'].includes(text)
        return h(tag, { class: change ? (text.startsWith('+') ? 'up' : 'down') : undefined }, [
          status ? h('span', { class: ['badge', text === '成功' ? 'success' : 'failed'] }, text) : value,
        ])
      }),
    )
  return h('div', { class: 'table-block' }, [
    h('div', { class: 'table-wrap' }, [
      h('table', { class: ['md-table', { wide: head.length > 5 }] }, [
        h('thead', [row(head, 'th')]),
        h(
          'tbody',
          rows.map((cells) => row(cells, 'td')),
        ),
      ]),
    ]),
    rows.length > 10 ? h('details', [h('summary', '查看完整表格')]) : null,
  ])
}

const sourcePattern = /^(?:引用来源|数据来源|来源|参考(?:来源|资料|文献)?)\s*[：:]\s*/
function paragraph(raw: string, nested: () => VNodeChild[], quote = false): VNodeChild {
  if (/^[\[{]/.test(raw)) {
    const data = structuredText(raw)
    if (data) return data
  }
  const lines = raw.split('\n')
  if (!lines.some((line) => sourcePattern.test(line) || /^工具状态[：:]/.test(line))) {
    const kind = tone(raw)
    return kind === 'info' && !quote ? h('p', nested()) : callout(kind, nested())
  }
  const parts: VNodeChild[] = []
  for (let i = 0; i < lines.length;) {
    const line = lines[i]
    const tool = line.match(/^工具状态[：:]\s*([^|｜]+)[|｜](.*)$/)
    if (tool) {
      parts.push(
        structured({
          type: 'tool_status',
          name: tool[1],
          status: /成功|完成/.test(tool[2]) ? '成功' : '失败',
        }),
      )
      i++
    } else if (sourcePattern.test(line)) {
      const items: VNodeChild[] = []
      while (i < lines.length && sourcePattern.test(lines[i])) {
        items.push(inlineText(lines[i++].replace(sourcePattern, '')))
      }
      parts.push(sources(items))
    } else {
      const kind = tone(line)
      parts.push(kind === 'info' && !quote ? h('p', inlineText(line)) : callout(kind, inlineText(line)))
      i++
    }
  }
  return parts
}

function render(block: Block, depth = 0, inline = false): VNodeChild {
  const { token, children } = block
  const nested = () => children.map((child) => render(child, depth, inline))
  const text = () => textOf(block).trim()
  switch (token.type) {
    case 'inline':
      return nested()
    case 'heading_open':
      return h('h' + Math.min(3, Number(token.tag[1])), nested())
    case 'paragraph_open': {
      const raw = children[0].token.content
      if (depth) return token.hidden ? nested() : h('p', nested())
      return paragraph(raw, nested)
    }
    case 'blockquote_open':
      // Markdown 允许引用后紧接普通文本，把工具状态行从引用正文中分离。
      if (children.length === 1 && children[0].token.type === 'paragraph_open') {
        const raw = children[0].children[0].token.content
        if (/^工具状态[：:]/m.test(raw)) return paragraph(raw, nested, true)
      }
      return callout(
        tone(text()),
        children.map((child) => render(child, 1)),
      )
    case 'bullet_list_open':
    case 'ordered_list_open': {
      const items = children.map((item) => item.children.map((child) => render(child, depth + 1)))
      if (depth >= 2) return items.map((item) => h('div', item))
      return list(items, token.tag === 'ol', Number(token.attrGet('start') ?? 1))
    }
    case 'table_open': {
      const cells = (row: Block) =>
        row.children.map((cell) => ({
          value: cell.children.map((child) => render(child)),
          text: textOf(cell),
        }))
      return table(cells(children[0].children[0]), children[1]?.children.map(cells) ?? [])
    }
    case 'softbreak':
    case 'hardbreak':
      return h('br')
    case 'hr':
      return h('hr')
    case 'code_block':
    case 'fence':
      return h('pre', [h('code', token.content)])
    case 'code_inline':
      return inline ? token.content : h('code', token.content)
    case 'link_open': {
      const href = token.attrGet('href') || ''
      if (inline || typeof href !== 'string' || !md.validateLink(href)) return nested()
      return h(
        'a',
        { href, rel: 'noopener noreferrer', target: '_blank' },
        children.map((child) => render(child, depth, true)),
      )
    }
    case 'strong_open':
    case 'em_open':
    case 's_open':
      return inline
        ? nested()
        : h(
            token.tag,
            children.map((child) => render(child, depth, true)),
          )
    default:
      return token.content
  }
}
function inlineText(value: string) {
  return tree(md.parseInline(value, {})).map((block) => render(block))
}
function plain(value: unknown): string {
  return value == null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value)
}
function structured(value: unknown): VNodeChild {
  const fallback = () => h('p', { class: 'plain' }, plain(value))
  if (!value || typeof value !== 'object') return fallback()
  const b = value as Record<string, unknown>
  const text = plain(b.text ?? b.content)
  switch (b.type) {
    case 'heading':
      return h('h' + Math.max(1, Math.min(3, parseInt(plain(b.level), 10) || 2)), inlineText(text))
    case 'paragraph':
      return tone(text) === 'info' ? h('p', inlineText(text)) : callout(tone(text), inlineText(text))
    case 'list':
    case 'source': {
      if (!Array.isArray(b.items)) return fallback()
      const items = b.items.filter((item) => item != null).map((item) => inlineText(plain(item)))
      return b.type === 'source' ? sources(items) : list(items, b.ordered === true)
    }
    case 'table': {
      if (!Array.isArray(b.head) || !Array.isArray(b.rows) || !b.head.length) return fallback()
      const cells = (row: unknown[]) => row.map((item) => ({ value: plain(item) || '—', text: plain(item) }))
      return table(cells(b.head), b.rows.filter(Array.isArray).map(cells))
    }
    case 'notice':
      return callout('info', plain(b.detail) || text)
    case 'callout': {
      const kind = ['warn', 'err', 'tip', 'info'].includes(plain(b.tone)) ? plain(b.tone) : tone(text)
      return callout(kind, [h('strong', plain(b.title)), inlineText(text)])
    }
    case 'tool_status': {
      const ok = b.status === 'success' || b.status === '成功'
      return h('details', { class: 'tool-fail' }, [
        h('summary', [
          plain(b.name) || '数据源',
          h('span', { class: ['badge', ok ? 'success' : 'failed'] }, ok ? '成功' : '失败'),
        ]),
        ok ? '数据已获取。' : '暂未获取到数据，请稍后重试。',
      ])
    }
    default:
      return fallback()
  }
}

function structuredText(raw: string): VNodeChild {
  try {
    const data = JSON.parse(raw)
    const blocks = Array.isArray(data) ? data : [data]
    if (blocks.some((b) => b?.type)) return blocks.map(structured)
    return h('p', { class: 'plain' }, raw)
  } catch {
    return null
  }
}

export function renderAnswer(raw: string, streaming: boolean): VNodeChild {
  const fallback = () => h('p', { class: 'plain' }, raw)
  try {
    if (/^[\[{]/.test(raw.trimStart())) {
      const data = structuredText(raw)
      if (data) return data
      if (streaming && /^\s*(?:\[\s*)?\{/.test(raw) && !raw.trim().includes('\n\n')) return []
    }
    const blocks = tree(md.parse(raw, {}))
    const lines = raw.split(/\r?\n/)
    const result: VNodeChild[] = []
    for (let i = 0; i < blocks.length; i++) {
      const block = blocks[i]
      const { type, map } = block.token
      // 末尾未闭合的列表、表格和表头等待下一块或流结束。
      if (
        streaming &&
        i === blocks.length - 1 &&
        map &&
        map[1] >= lines.length - 1 &&
        (type === 'table_open' ||
          type.endsWith('_list_open') ||
          (type === 'paragraph_open' && textOf(block).includes('|')))
      )
        break
      if (
        (type === 'paragraph_open' || type === 'heading_open') &&
        /^(来源|参考资料|参考文献|参考来源|参考|数据来源)[：:]?$/.test(textOf(block)) &&
        blocks[i + 1]?.token.type.endsWith('_list_open')
      ) {
        const next = blocks[++i]
        if (streaming && i === blocks.length - 1) break
        result.push(sources(next.children.map((item) => item.children.map((child) => render(child, 1)))))
      } else result.push(render(block))
    }
    return result.length || streaming ? result : fallback()
  } catch {
    return fallback()
  }
}
