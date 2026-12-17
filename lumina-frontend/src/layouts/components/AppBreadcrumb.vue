<template>
  <div class="app-breadcrumb">
    <el-breadcrumb separator="/">
      <el-breadcrumb-item v-if="userStore.canViewDashboard" :to="{ path: '/' }">
        {{ t('menu.dashboard') }}
      </el-breadcrumb-item>
      <el-breadcrumb-item
        v-for="item in breadcrumbList"
        :key="item.path"
        :to="{ path: item.path }"
      >
        {{ item.meta?.title }}
      </el-breadcrumb-item>
    </el-breadcrumb>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useUserStore } from '@/stores'

const { t } = useI18n()
const route = useRoute()
const userStore = useUserStore()

const breadcrumbList = computed(() =>
  route.matched.filter(item => item.meta?.title && item.name !== 'Dashboard')
)
</script>

<style scoped lang="scss">
.app-breadcrumb {
  padding: 16px 20px;
  background-color: var(--el-bg-color);
  border-bottom: 1px solid var(--el-border-color-light);
}
</style>
