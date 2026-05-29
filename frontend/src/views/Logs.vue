<template>
  <el-card>
    <div style="margin-bottom: 12px; display: flex; gap: 8px; align-items: center">
      <el-radio-group v-model="kind" @change="load">
        <el-radio-button label="">全部</el-radio-button>
        <el-radio-button label="batch_create">批量创建</el-radio-button>
        <el-radio-button label="push">推送</el-radio-button>
      </el-radio-group>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <el-table :data="logs" border>
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="kind" label="类型" width="120" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="summary" label="摘要" />
      <el-table-column prop="created_at" label="时间" width="180" />
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { api } from '../api'

const logs = ref<any[]>([])
const kind = ref('')

function statusType(s: string) {
  return ({ success: 'success', partial: 'warning', failed: 'danger', preview: 'info' } as any)[s] || 'info'
}

async function load() {
  logs.value = await api.logs(kind.value || undefined)
}

onMounted(load)
</script>
