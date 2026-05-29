<template>
  <el-card>
    <div style="margin-bottom: 12px; display: flex; gap: 8px">
      <el-button type="primary" :icon="Plus" @click="openCreate">新建规则</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <el-table :data="rules" border>
      <el-table-column prop="name" label="名称" width="150" />
      <el-table-column label="范围" width="120">
        <template #default="{ row }">
          <el-tag v-if="row.track_task" size="small" style="margin-right:4px">任务</el-tag>
          <el-tag v-if="row.track_bug" size="small" type="danger">缺陷</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="space_identifier" label="项目空间" />
      <el-table-column label="指定需求" width="130">
        <template #default="{ row }">{{ row.parent_identifier || '—' }}</template>
      </el-table-column>
      <el-table-column prop="expire_days" label="过期阈值" width="90">
        <template #default="{ row }">{{ row.expire_days }}天</template>
      </el-table-column>
      <el-table-column prop="cron" label="Cron" width="130" />
      <el-table-column label="启用" width="70">
        <template #default="{ row }">
          <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '是' : '否' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="230">
        <template #default="{ row }">
          <el-button size="small" :loading="testing === row.id" @click="test(row)">立即试推</el-button>
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editing.id ? '编辑规则' : '新建规则'" width="640px">
      <el-form :model="editing" label-width="130px">
        <el-form-item label="名称"><el-input v-model="editing.name" /></el-form-item>
        <el-form-item label="消息标题"><el-input v-model="editing.title" /></el-form-item>
        <el-form-item label="项目空间ID">
          <el-input v-model="editing.space_identifier" placeholder="spaceIdentifier（项目ID）" />
        </el-form-item>
        <el-form-item label="指定需求ID">
          <el-input v-model="editing.parent_identifier" placeholder="可选：只统计该需求下的任务/缺陷" />
        </el-form-item>
        <el-form-item label="统计范围">
          <el-checkbox v-model="editing.track_task">任务</el-checkbox>
          <el-checkbox v-model="editing.track_bug">缺陷</el-checkbox>
        </el-form-item>
        <el-form-item label="快过期阈值(天)">
          <el-input-number v-model="editing.expire_days" :min="0" :max="60" />
          <span style="margin-left:8px;color:#909399">未完成且截止日≤今天+N天（含已逾期）</span>
        </el-form-item>
        <el-form-item label="Cron 表达式">
          <el-input v-model="editing.cron" placeholder="如 0 18 * * 1-5（工作日18点）" />
        </el-form-item>
        <el-form-item label="额外过滤(JSON)">
          <el-input v-model="conditionsText" type="textarea" :rows="3"
            placeholder='可留空。如限定负责人，可粘贴云效过滤器的 conditions JSON' />
        </el-form-item>
        <el-form-item label="钉钉Webhook">
          <el-input v-model="editing.dingtalk_webhook" placeholder="留空则用全局设置" />
        </el-form-item>
        <el-form-item label="钉钉Secret">
          <el-input v-model="editing.dingtalk_secret" placeholder="留空则用全局设置" />
        </el-form-item>
        <el-form-item label="启用"><el-switch v-model="editing.enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, type PushRule } from '../api'

const rules = ref<PushRule[]>([])
const dialog = ref(false)
const editing = ref<any>({})
const conditionsText = ref('')
const testing = ref<number | null>(null)

async function load() {
  rules.value = await api.listPushRules()
}

function openCreate() {
  editing.value = {
    name: '', title: '云效任务进度日报', space_identifier: '', parent_identifier: '',
    track_task: true, track_bug: true, expire_days: 3,
    cron: '0 18 * * 1-5', dingtalk_webhook: '', dingtalk_secret: '', enabled: true,
  }
  conditionsText.value = ''
  dialog.value = true
}

function openEdit(row: PushRule) {
  editing.value = { ...row }
  conditionsText.value = row.conditions ? JSON.stringify(row.conditions, null, 2) : ''
  dialog.value = true
}

async function save() {
  try {
    editing.value.conditions = conditionsText.value.trim()
      ? JSON.parse(conditionsText.value)
      : null
  } catch {
    return ElMessage.error('额外过滤不是合法 JSON')
  }
  if (!editing.value.track_task && !editing.value.track_bug) {
    return ElMessage.warning('统计范围至少选择任务或缺陷之一')
  }
  if (editing.value.id) {
    await api.updatePushRule(editing.value.id, editing.value)
  } else {
    await api.createPushRule(editing.value)
  }
  ElMessage.success('已保存')
  dialog.value = false
  await load()
}

async function remove(row: PushRule) {
  await ElMessageBox.confirm(`确认删除规则「${row.name}」？`, '提示', { type: 'warning' })
  await api.deletePushRule(row.id!)
  ElMessage.success('已删除')
  await load()
}

async function test(row: PushRule) {
  testing.value = row.id!
  try {
    const r = await api.testPushRule(row.id!)
    const parts = Object.entries(r.summary || {}).map(
      ([k, v]: any) => `${k === 'Task' ? '任务' : '缺陷'} 完成${v.today_done}/剩余${v.remaining}/快过期${v.expiring}`,
    )
    const prefix = r.sent ? '已推送钉钉' : '仅预览(未配钉钉)'
    ElMessage.success(`${prefix}：${parts.join('，') || '完成'}`)
  } finally {
    testing.value = null
  }
}

onMounted(load)
</script>
