import { reactive, ref, onScopeDispose, toRefs } from 'vue'
import * as api from '@/api/modules/wealth-advisor'
import type { Scene } from './scenes'

interface Tool {
  id: string
  label: string
  args: Record<string, unknown>
  status: string
  preview?: string
}
export interface Message {
  role: string
  content: string
  tools?: Tool[]
  error?: boolean
  completedAt?: number
}
export function newThread(agentId?: string) {
  const id: string =
    crypto.randomUUID?.() ??
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, '0')).join('')
  return { key: id, id, agentId, runtimeSessionId: undefined as string | undefined, industry: '综合', horizon: '中期', customer: 'customer1', messages: [] as Message[] }
}
export type Thread = ReturnType<typeof newThread>

export function useChat(scene: Scene, thread: Thread) {
  const busy = ref(false)
  const { industry, horizon, customer } = toRefs(thread)
  const stages = ref<{ key: string; name: string; status: string }[]>([])
  let active: AbortController | undefined
  function stop() {
    if (!active) return
    active.abort()
    active = undefined
    busy.value = false
    const last = thread.messages.at(-1)
    if (last?.role === 'assistant') {
      if (!last.content) last.content = '已停止生成'
      last.tools?.forEach((t) => {
        if (t.status === '运行中') t.status = '已停止'
      })
    }
  }
  onScopeDispose(stop)
  async function send(text: string) {
    if (busy.value || !text.trim() || (scene === 'agent' && !thread.agentId)) return
    const controller = (active = new AbortController())
    const signal = controller.signal
    busy.value = true
    const answer = reactive<Message>({ role: 'assistant', content: '', tools: [] })
    thread.messages.push({ role: 'user', content: text }, answer)
    try {
      if (scene === 'agent') {
        await api.agentChatStream(
          thread.agentId!,
          text,
          thread.runtimeSessionId,
          {
            onSession: (id) => {
              if (id && !signal.aborted) thread.runtimeSessionId = id
            },
            onChunk: (delta) => {
              if (!signal.aborted) answer.content += delta
            },
            onToolUse: (t) =>
              answer.tools?.push({
                id: t.tool_call_id,
                label: t.label || t.name,
                args: t.args,
                status: '运行中',
              }),
            onToolResult: (t) => {
              const tool = answer.tools?.find((item) => item.id === t.tool_call_id)
              if (tool) Object.assign(tool, { status: t.is_error ? '失败' : '完成', preview: t.preview })
            },
          },
          signal,
        )
      } else if (scene === 'research') {
        stages.value = ['感知', '建模', '推理', '决策', '报告'].map((name, i) => ({
          name,
          key: ['perception', 'modeling', 'reasoning', 'decision', 'report'][i],
          status: '等待开始',
        }))
        function stage(key: string, name: string, status: string) {
          const item = stages.value.find((s) => s.key === key)
          if (item && !signal.aborted) Object.assign(item, { name, status })
        }
        await api.researchStream(
          text,
          industry.value,
          horizon.value,
          thread.id,
          stage,
          (k, n, msg) => stage(k, n, '✓ ' + msg),
          (report) => {
            if (!signal.aborted) answer.content = report
          },
          () => {
            if (!signal.aborted) answer.error = true
          },
          signal,
        )
      } else {
        let pending = ''
        const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
        const handlers: api.ChatStreamHandlers = {
          onMode: (mode) => {
            if (scene === 'wealth-advisor') pending += mode === 'reactive' ? '[快速响应] ' : '[深度分析] '
          },
          onChunk: (chunk) => {
            pending += chunk
          },
        }
        function flush() {
          if (signal.aborted) return
          const count = reduced ? pending.length : Math.ceil(pending.length / 10)
          answer.content += pending.slice(0, count)
          pending = pending.slice(count)
        }
        const timer = setInterval(flush, 25)
        try {
          if (scene === 'wealth-advisor')
            await api.wealthAdvisorStream(text, customer.value, thread.id, handlers, signal)
          else
            await (scene === 'wealth-kb' ? api.wealthKBStream : api.fundQAStream)(
              text,
              thread.id,
              handlers,
              signal,
            )
          while (pending && !signal.aborted) await new Promise((resolve) => setTimeout(resolve, 25))
        } finally {
          clearInterval(timer)
          if (!signal.aborted && pending) answer.content += pending
        }
      }
    } catch (error) {
      if (!signal.aborted) {
        answer.error = true
        if (scene === 'agent' && !answer.content && error instanceof Error) answer.content = error.message
        answer.tools?.forEach((tool) => {
          if (tool.status === '运行中') tool.status = '失败'
        })
      }
    } finally {
      if (!signal.aborted) answer.completedAt = Date.now()
      if (active === controller) {
        busy.value = false
        active = undefined
      }
    }
  }
  function retry() {
    const last = thread.messages.at(-2)
    if (busy.value || last?.role !== 'user' || thread.messages.at(-1)?.role !== 'assistant') return
    thread.messages.splice(-2)
    void send(last.content)
  }
  return { send, stop, retry, busy, industry, horizon, customer, stages }
}
