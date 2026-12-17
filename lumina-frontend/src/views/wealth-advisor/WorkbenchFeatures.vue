<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, type LocationQueryRaw } from 'vue-router'
import {
  TrendCharts,
  ChatDotRound,
  Collection,
  DataAnalysis,
  User,
  Odometer,
  Wallet,
  Coin,
  Document,
  Cpu,
} from '@element-plus/icons-vue'
import { trialTools, type WorkspaceTab } from './scenes'

const props = defineProps<{ allowed: WorkspaceTab[]; mentions: string[] }>()
const emit = defineEmits<{ reference: [name: string] }>()
const route = useRoute()

const icons = {
  'fund-qa': ChatDotRound,
  'wealth-kb': Collection,
  research: DataAnalysis,
  'wealth-advisor': User,
  'fear-greed': Odometer,
  'wealth-pilot': Wallet,
  'stock-analysis': TrendCharts,
}
const toolIcons = [Coin, Document, Cpu]
const features = computed(() =>
  props.allowed
    .filter((tab) => tab.key !== 'agent')
    .sort((a, b) => Number(b.key === 'stock-analysis') - Number(a.key === 'stock-analysis')),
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
    <section v-if="features.length">
      <h2>已有功能 <small>点击进入对应分析</small></h2>
      <div class="feature-grid">
        <RouterLink
          v-for="item in features"
          :key="item.key"
          :to="destination(item.key)"
          :class="{ stock: item.key === 'stock-analysis' }"
        >
          <el-icon :size="18"><component :is="icons[item.key]" /></el-icon>
          <span v-if="item.key === 'stock-analysis'" class="badge">主推</span>
          <b>{{ item.key === 'stock-analysis' ? 'AI 个股分析' : item.label }}</b>
          <small>{{ item.description }}</small>
        </RouterLink>
      </div>
    </section>
    <section>
      <h2>试用功能 <small>点击引用到提问框</small></h2>
      <div class="trial-grid">
        <button
          v-for="(tool, i) in trialTools"
          :key="tool.mention"
          :aria-pressed="mentions.includes(tool.mention)"
          @click="emit('reference', tool.mention)"
        >
          <span class="tool-head"
            ><el-icon :size="17"><component :is="toolIcons[i]" /></el-icon>
            <span
              ><b>{{ tool.name }}</b
              ><small>{{ tool.source }}</small></span
            ></span
          >
          <span class="description">{{ tool.description }}</span>
          <span class="topics">
            <span v-for="topic in tool.topics.slice(0, 4)" :key="topic">{{ topic }}</span>
            <span class="more" :title="tool.topics.slice(4).join('、')">+{{ tool.topics.length - 4 }}</span>
          </span>
          <span class="tool-foot"
            ><small>{{ tool.note }}</small
            ><span>{{ mentions.includes(tool.mention) ? '已引用 ✓' : '引用 ↗' }}</span></span
          >
        </button>
      </div>
    </section>
  </div>
</template>
<style scoped lang="scss">
.features {
  max-width: 1080px;
  margin: 36px auto 0;
}
section + section {
  margin-top: 22px;
}
h2 {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 12px;
  font-size: 14px;
  line-height: 1.6;
  font-weight: 700;
  &:before {
    content: '';
    width: 3px;
    height: 15px;
    background: var(--lumina-accent);
    border-radius: 2px;
  }
  small {
    font-size: 11px;
  }
}
small {
  display: block;
  color: var(--lumina-text-secondary);
  font-size: 10.5px;
  font-weight: 400;
}
.feature-grid,
.trial-grid {
  display: grid;
  gap: 12px;
}
.feature-grid {
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
}
.trial-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
a,
button {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: 14px;
  border: 1px solid var(--lumina-border);
  border-radius: var(--lumina-radius-lg);
  background: var(--lumina-bg-card);
  color: var(--lumina-text-primary);
  font: inherit;
  text-align: left;
  cursor: pointer;
  &:hover,
  &[aria-pressed='true'] {
    border-color: var(--lumina-primary-light);
    box-shadow: var(--lumina-shadow-md);
  }
}
a {
  gap: 8px;
  min-height: 108px;
  font-size: 12.5px;
  line-height: 1.35;
}
.el-icon {
  width: 32px;
  height: 32px;
  background: var(--workbench-soft);
  color: var(--workbench-link);
  border-radius: var(--lumina-radius-md);
}
.stock {
  border-color: color-mix(in srgb, var(--lumina-primary-light) 35%, var(--lumina-border));
  background: linear-gradient(155deg, var(--lumina-bg-card), var(--workbench-soft));
  .el-icon {
    color: var(--lumina-text-on-brand);
    background: var(--lumina-accent);
  }
}
.badge,
.tool-foot span,
.more {
  border-radius: 7px;
  border: 1px solid color-mix(in srgb, var(--lumina-primary-light) 45%, var(--lumina-border));
  color: var(--workbench-link);
  background: var(--lumina-bg-card);
  font-weight: 600;
}
.badge {
  position: absolute;
  right: 12px;
  top: 14px;
  font-size: 10px;
  padding: 2px 6px;
}
button {
  box-shadow: var(--lumina-shadow-sm);
  gap: 9px;
}
.tool-head,
.tool-foot,
.topics {
  display: flex;
  align-items: center;
  gap: 9px;
}
.description {
  font-size: 11px;
  color: var(--lumina-text-regular);
}
.topics {
  flex-wrap: wrap;
  gap: 5px;
  font-size: 10px;
  span {
    padding: 2px 6px;
    border-radius: 6px;
  }
  span:not(.more) {
    color: var(--lumina-text-regular);
    background: var(--lumina-bg-selected);
    border: 1px solid var(--lumina-border);
  }
}
.tool-foot {
  width: 100%;
  justify-content: space-between;
  margin-top: auto;
  border-top: 1px solid var(--lumina-border);
  padding-top: 9px;
  span {
    padding: 4px 9px;
    font-size: 11px;
  }
}
button:hover .tool-foot span,
button[aria-pressed='true'] .tool-foot span {
  background: var(--lumina-primary);
  color: var(--lumina-text-on-brand);
}
@media (prefers-reduced-motion: no-preference) {
  a,
  button {
    transition:
      transform var(--lumina-transition-fast),
      box-shadow var(--lumina-transition-fast);
    &:hover {
      transform: translateY(-2px);
    }
  }
}
@media (max-width: 900px) {
  .feature-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .trial-grid {
    grid-template-columns: 1fr;
  }
}
</style>
