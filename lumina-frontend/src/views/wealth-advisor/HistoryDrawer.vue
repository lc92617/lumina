<script setup lang="ts">
import { ref, onUnmounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { authorizedFetch, API_BASE, listPiConversations, listPiMessages, loadThreadMessages } from '@/api/modules/wealth-advisor'
import { tabs, type Scene } from './scenes'
import { newThread, type Thread } from './useChat'
interface Summary {
  agent_id?: string
  tab_type: Scene
  thread_id: string
  customer_id?: string
  first_message?: string
  last_active: string
  message_count: number
}
const props = defineProps<{ scenes: Scene[]; agentId?: string }>()
const emit = defineEmits<{ close: []; restore: [Scene, Thread] }>()
const rows = ref<Summary[]>([]),
  loading = ref(false)
const controller = new AbortController()
onUnmounted(() => controller.abort())
async function run(action: () => Promise<void>) {
  loading.value = true
  try {
    await action()
  } catch {
    if (!controller.signal.aborted) ElMessage.error('历史对话操作失败，请重试')
  } finally {
    loading.value = false
  }
}
function refresh() {
  void run(async () => {
    const agentId = props.agentId
    const [legacy, pi] = await Promise.allSettled([
      props.scenes.some((scene) => scene !== 'agent')
        ? authorizedFetch(API_BASE + '/conversations', { signal: controller.signal }).then(async (res) => {
          if (!res.ok) throw new Error()
          return (await res.json() as Summary[]).filter((row) => row.tab_type !== 'agent')
        })
        : Promise.resolve([]),
      agentId ? listPiConversations(agentId, controller.signal) : Promise.resolve([]),
    ])
    if (agentId !== props.agentId || controller.signal.aborted) return
    rows.value = [
      ...(pi.status === 'fulfilled' ? pi.value.map((row): Summary => ({
        agent_id: agentId, tab_type: 'agent', thread_id: row.id, first_message: row.title ?? undefined,
        last_active: row.updatedAt, message_count: row.messageCount,
      })) : []),
      ...(legacy.status === 'fulfilled' ? legacy.value : []),
    ]
    if (pi.status === 'rejected' || legacy.status === 'rejected') throw new Error()
  })
}
function open(row: Summary) {
  void run(async () => {
    const messages = row.agent_id
      ? await listPiMessages(row.agent_id, row.thread_id, controller.signal)
      : await loadThreadMessages(row.thread_id)
    if (!controller.signal.aborted)
      emit('restore', row.tab_type, {
        ...newThread(row.agent_id),
        runtimeSessionId: row.agent_id ? row.thread_id : undefined,
        id: row.thread_id,
        customer: row.customer_id || 'customer1',
        messages,
      })
  })
}
async function remove(row: Summary) {
  if (!(await ElMessageBox.confirm('删除这条历史对话？').catch(() => false))) return
  void run(async () => {
    const res = await authorizedFetch(API_BASE + '/conversations/' + encodeURIComponent(row.thread_id), {
      method: 'DELETE',
    })
    if (!res.ok) throw Error()
    rows.value = rows.value.filter((r) => r !== row)
  })
}
watch(() => props.agentId, refresh, { immediate: true })
</script>
<template>
  <el-drawer :model-value="true" title="历史对话" size="min(400px,100%)" @close="emit('close')">
    <div v-loading="loading">
      <article v-for="row in rows.filter((r) => props.scenes.includes(r.tab_type))" :key="row.thread_id">
        <button @click="open(row)">{{ row.first_message || row.tab_type }}</button>
        <small
          >{{ tabs.find((t) => t.key === row.tab_type)?.label }} · {{ row.message_count }} 条 ·
          {{ row.last_active }}</small
        >
        <el-button v-if="!row.agent_id" text type="danger" @click="remove(row)">删除</el-button>
      </article>
      <el-empty
        v-if="!loading && !rows.some((r) => props.scenes.includes(r.tab_type))"
        description="暂无历史对话"
      />
    </div>
    <template #footer><el-button :loading="loading" @click="refresh">刷新</el-button></template>
  </el-drawer>
</template>
<style scoped>
article {
  padding: 12px 0;
  border-bottom: 1px solid var(--lumina-border);
}
button:first-child {
  display: block;
  text-align: left;
  width: 100%;
  text-overflow: ellipsis;
  overflow: hidden;
  white-space: nowrap;
  border: none;
  background: none;
  cursor: pointer;
  color: var(--lumina-primary);
}
</style>
