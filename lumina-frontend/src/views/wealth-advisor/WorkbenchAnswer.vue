<script setup lang="ts">
import { renderAnswer } from './answerRenderer'
import { computed } from 'vue'
const props = defineProps<{ text: string; streaming: boolean }>()
const fold = computed(() => !props.streaming && props.text.length > 1200)
const AnswerContent = () => renderAnswer(props.text, props.streaming)
</script>
<template>
  <component :is="fold ? 'details' : 'div'" class="answer">
    <summary v-if="fold">展开全文</summary>
    <AnswerContent />
  </component>
</template>
