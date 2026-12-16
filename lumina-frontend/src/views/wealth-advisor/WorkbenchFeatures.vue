<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, type LocationQueryRaw } from 'vue-router'
import { Check, Download, Plus, Right } from '@element-plus/icons-vue'
import { trialTools, type WorkspaceTab } from './scenes'

const props = defineProps<{ allowed: WorkspaceTab[]; mentions: string[] }>()
const emit = defineEmits<{ reference: [name: string] }>()
const route = useRoute()
const stock = computed(() => props.allowed.find((tab) => tab.key === 'stock-analysis'))
const features = computed(() =>
  props.allowed.filter((tab) => tab.key !== 'agent' && tab.key !== 'stock-analysis'),
)
// 从工作台进入搜索或持仓首页时，不沿用上次打开的个股报告。
function destination(tab: WorkspaceTab['key']) {
  const query: LocationQueryRaw = { ...route.query, tab }
  if (tab === 'stock-analysis') delete query.analysisSymbol
  if (tab === 'wealth-pilot') delete query.pilotSymbol
  return { query }
}
</script>

<template>
  <div class="features">
    <section v-if="stock || features.length">
      <h2>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M12 2l1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9L12 2z" />
        </svg>
        已有功能 <small>点击直接进入对应页面</small>
      </h2>
      <div class="feature-strip">
        <RouterLink v-if="stock" class="stock" :to="destination(stock.key)">
          <span class="chart">
            <svg width="17" height="17" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M4 18V9M9 18V5M14 18v-6M19 18V7" />
            </svg>
          </span>
          <span>
            <b>AI 个股分析</b>
            <small>{{ stock.description }}</small>
          </span>
          <el-icon><Right /></el-icon>
        </RouterLink>
        <div v-if="features.length" class="feature-list">
          <RouterLink v-for="item in features" :key="item.key" :to="destination(item.key)">
            <b>{{ item.label }}</b>
            <small>{{ item.description }}</small>
          </RouterLink>
        </div>
      </div>
    </section>
    <section>
      <h2>
        <el-icon :size="15"><Download /></el-icon>
        试用功能 <small>点击后在上方输入框引用，再输入问题</small>
      </h2>
      <div class="trial-grid">
        <button
          v-for="tool in trialTools"
          :key="tool.mention"
          :aria-pressed="mentions.includes(tool.mention)"
          @click="emit('reference', tool.mention)"
        >
          <span class="source">{{ tool.source }}</span>
          <el-icon :size="15"><Check v-if="mentions.includes(tool.mention)" /><Plus v-else /></el-icon>
          <b>{{ tool.name }}</b>
          <span class="description">{{ tool.description }}</span>
          <span class="topics">
            <span v-for="topic in tool.topics" :key="topic">{{ topic }}</span>
          </span>
          <span class="example">{{ tool.example }} →</span>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
.features {
  max-width: 1080px;
  margin: var(--lumina-spacing-lg) auto 0;
}
section + section {
  margin-top: 18px;
}
h2 {
  display: flex;
  align-items: center;
  gap: var(--lumina-spacing-sm);
  margin-bottom: 9px;
  color: var(--workbench-link);
  font: 700 var(--lumina-font-size-sm)/1.6 var(--lumina-font-body);
  svg, .el-icon {
    color: var(--lumina-accent);
  }
  small {
    padding: 2px var(--lumina-spacing-sm);
    color: var(--lumina-text-secondary);
    background: color-mix(in srgb, var(--lumina-bg-card) 45%, transparent);
    font-weight: 500;
    border-radius: var(--lumina-radius-full);
  }
}
small {
  display: block;
  font-size: 10.5px;
}
.feature-strip,
.feature-list {
  display: flex;
}
.feature-strip {
  background: var(--lumina-bg-card);
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-lg);
  box-shadow: var(--lumina-shadow-sm);
  overflow: hidden;
  a:focus-visible {
    outline-offset: -3px;
  }
}
.stock {
  flex: none;
  width: 260px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px var(--lumina-spacing-md);
  color: var(--lumina-text-on-brand);
  background: linear-gradient(120deg, var(--lumina-primary), var(--lumina-accent));
  &:hover {
    filter: brightness(1.08);
  }
  &:focus-visible {
    outline-color: currentColor;
  }
  .chart {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: var(--lumina-radius-md);
    background: color-mix(in srgb, currentColor 18%, transparent);
  }
  .el-icon {
    margin-left: auto;
  }
}
.feature-list {
  flex: 1;
  min-width: 0;
  flex-wrap: wrap;
  gap: 1px;
  background: var(--lumina-border);
  a {
    flex: 1 1 116px;
    padding: 9px var(--lumina-spacing-sm);
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: var(--lumina-spacing-xs);
    background: var(--lumina-bg-card);
    color: var(--lumina-text-secondary);
    &:hover {
      background: var(--workbench-soft);
    }
    &:nth-child(4n+2) { --dot: var(--lumina-warning); }
    &:nth-child(4n+3) { --dot: var(--lumina-success); }
    &:nth-child(4n) { --dot: var(--lumina-accent); }
  }
  small {
    font-size: 10px;
  }
  b {
    color: var(--lumina-text-regular);
    font-size: var(--lumina-font-size-xs);
    font-weight: 600;
    &::before {
      content: '';
      display: inline-block;
      margin-right: 6px;
      width: 7px;
      height: 7px;
      border-radius: var(--lumina-radius-circle);
      background: var(--dot, var(--lumina-info));
      vertical-align: middle;
    }
  }
}
.trial-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  button {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: start;
    text-align: left;
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px dashed color-mix(in srgb, var(--lumina-primary-light) 32%, var(--lumina-border));
    background: color-mix(in srgb, var(--lumina-bg-card) 98%, var(--lumina-primary-light));
    color: var(--workbench-link);
    font: inherit;
    cursor: pointer;
    &:hover, &[aria-pressed='true'] {
      border-color: var(--lumina-primary-light);
      background: var(--lumina-bg-card);
    }
    &[aria-pressed='true'] {
      border-style: solid;
    }
  }
  .el-icon {
    position: absolute;
    top: 12px;
    right: 12px;
  }
}
.source {
  background: var(--workbench-soft);
  font-size: 10px;
  padding: 2px var(--lumina-spacing-sm);
  margin-bottom: 6px;
  border-radius: var(--lumina-radius-full);
}
.description {
  margin: var(--lumina-spacing-xs) 0 var(--lumina-spacing-sm);
  color: var(--lumina-text-secondary);
  font-size: 10.5px;
}
.topics {
  display: flex;
  flex-wrap: wrap;
  gap: var(--lumina-spacing-xs);
  span {
    font-size: 10px;
    line-height: 1.45;
    padding: 2px 5px;
    color: var(--lumina-text-regular);
    border-radius: var(--lumina-spacing-xs);
    border: 1px solid var(--lumina-border);
    background: var(--lumina-bg-selected);
  }
}
.example {
  margin-top: auto;
  padding-top: var(--lumina-spacing-sm);
  font-size: 10.5px;
  font-weight: 600;
}
@media (prefers-reduced-motion: no-preference) {
  a, button {
    transition: background-color var(--lumina-transition-fast), border-color var(--lumina-transition-fast);
  }
}
@media (max-width: 1015px) {
  .feature-strip {
    flex-direction: column;
  }
  .stock {
    width: auto;
  }
}
@media (max-width: 900px) {
  .trial-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 768px) {
  .feature-list a {
    flex-basis: 32%;
    padding-inline: 12px;
  }
  .topics span, .description, .example, .feature-list small {
    font-size: 11px;
  }
}
@media (max-width: 480px) {
  .feature-list a {
    flex-basis: 49%;
  }
}
</style>
