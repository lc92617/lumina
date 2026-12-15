<script setup lang="ts">
import { ref, computed } from 'vue'
interface Question {
  id: string
  question: string
  options: { label: string; score: number }[]
}

const QUESTIONS: Question[] = [
  {
    id: 'age',
    question: '您的年龄段是？',
    options: [
      { label: '25岁以下', score: 5 },
      { label: '25-35岁', score: 4 },
      { label: '36-50岁', score: 3 },
      { label: '51-60岁', score: 2 },
      { label: '60岁以上', score: 1 },
    ],
  },
  {
    id: 'income',
    question: '您的年收入水平？',
    options: [
      { label: '20万以下', score: 1 },
      { label: '20-50万', score: 2 },
      { label: '50-100万', score: 3 },
      { label: '100-300万', score: 4 },
      { label: '300万以上', score: 5 },
    ],
  },
  {
    id: 'experience',
    question: '您的投资经验如何？',
    options: [
      { label: '无投资经验', score: 1 },
      { label: '1-3年', score: 2 },
      { label: '3-5年', score: 3 },
      { label: '5-10年', score: 4 },
      { label: '10年以上', score: 5 },
    ],
  },
  {
    id: 'goal',
    question: '您的投资目标是什么？',
    options: [
      { label: '保值为主，略高于通胀', score: 1 },
      { label: '稳健增长，跑赢大盘', score: 3 },
      { label: '追求较高回报，可承受波动', score: 4 },
      { label: '追求最大回报，可承受大幅波动', score: 5 },
    ],
  },
  {
    id: 'loss',
    question: '如果投资亏损20%，您会怎么做？',
    options: [
      { label: '立即全部卖出', score: 1 },
      { label: '部分卖出，降低风险', score: 2 },
      { label: '观望等待，不做操作', score: 3 },
      { label: '逢低加仓，摊薄成本', score: 4 },
      { label: '大幅加仓，抄底机会', score: 5 },
    ],
  },
  {
    id: 'horizon',
    question: '您计划的投资期限是？',
    options: [
      { label: '1年以内', score: 1 },
      { label: '1-3年', score: 2 },
      { label: '3-5年', score: 3 },
      { label: '5-10年', score: 4 },
      { label: '10年以上', score: 5 },
    ],
  },
  {
    id: 'liquidity',
    question: '您对资金流动性的需求？',
    options: [
      { label: '随时可能需要使用', score: 1 },
      { label: '部分资金可锁定1年', score: 3 },
      { label: '大部分资金可锁定3年以上', score: 5 },
    ],
  },
]

function getRiskLevel(score: number) {
  if (score <= 12) return { level: '保守型', desc: '适合低风险、收益稳定的投资产品' }
  if (score <= 18) return { level: '稳健型', desc: '适合风险适中的平衡配置策略' }
  if (score <= 24) return { level: '平衡型', desc: '可承受一定波动，追求成长与收益平衡' }
  if (score <= 30) return { level: '成长型', desc: '追求较高回报，可承受较大波动' }
  return { level: '进取型', desc: '追求最大回报，可承受大幅波动' }
}

const step = ref(0),
  answers = ref<number[]>([])
const question = computed(() => QUESTIONS[step.value])
const score = computed(() => answers.value.reduce((a, b) => a + b, 0))
defineEmits(['close'])
</script>
<template>
  <el-dialog :model-value="true" title="风险评估问卷" width="min(440px,94%)" @close="$emit('close')">
    <template v-if="question">
      <p>{{ step + 1 }} / {{ QUESTIONS.length }} · {{ question.question }}</p>
      <el-radio-group v-model="answers[step]" style="display: grid">
        <el-radio v-for="item in question.options" :key="item.label" :value="item.score">{{
          item.label
        }}</el-radio>
      </el-radio-group>
    </template>
    <template v-else
      ><h3>{{ getRiskLevel(score).level }} · {{ score }} 分</h3>
      {{ getRiskLevel(score).desc }}</template
    >
    <template #footer>
      <el-button :disabled="!step" @click="step--">上一题</el-button>
      <el-button v-if="question" type="primary" :disabled="!answers[step]" @click="step++">{{
        step === QUESTIONS.length - 1 ? '查看结果' : '下一题'
      }}</el-button>
      <el-button v-else @click="$emit('close')">完成</el-button>
    </template>
  </el-dialog>
</template>
