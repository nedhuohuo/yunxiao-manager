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
      <el-table-column label="名称过滤" min-width="160">
        <template #default="{ row }">{{ filterSummary(row.name_filters) }}</template>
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
          <el-input
            v-model="editing.space_identifier"
            placeholder="spaceIdentifier（项目ID）"
            @change="loadFilterOptions"
          />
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
        <el-form-item label="负责人">
          <el-select
            v-model="editing.name_filters.assignees"
            multiple
            collapse-tags
            collapse-tags-tooltip
            clearable
            filterable
            placeholder="可选，按负责人名称过滤"
            style="width: 100%"
          >
            <el-option v-for="a in filterOpts.assignees" :key="a" :label="a" :value="a" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select
            v-model="editing.name_filters.statuses"
            multiple
            collapse-tags
            collapse-tags-tooltip
            clearable
            filterable
            placeholder="可选，按状态名称过滤"
            style="width: 100%"
          >
            <el-option v-for="s in filterOpts.statuses" :key="s" :label="s" :value="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="迭代">
          <el-select
            v-model="editing.name_filters.sprints"
            multiple
            collapse-tags
            collapse-tags-tooltip
            clearable
            filterable
            placeholder="可选，按迭代名称过滤"
            style="width: 100%"
          >
            <el-option v-for="s in filterOpts.sprints" :key="s" :label="s" :value="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-select
            v-model="editing.name_filters.priorities"
            multiple
            collapse-tags
            collapse-tags-tooltip
            clearable
            filterable
            placeholder="可选，按优先级名称过滤"
            style="width: 100%"
          >
            <el-option v-for="p in filterOpts.priorities" :key="p" :label="p" :value="p" />
          </el-select>
        </el-form-item>
        <el-form-item label="Cron 表达式">
          <el-input v-model="editing.cron" placeholder="如 0 18 * * 1-5（工作日18点）" />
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
import { onMounted, reactive, ref } from 'vue'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, type NameFilters, type PushRule, type WorkitemOptions } from '../api'

const emptyFilters = (): NameFilters => ({
  assignees: [],
  statuses: [],
  sprints: [],
  priorities: [],
})

const rules = ref<PushRule[]>([])
const dialog = ref(false)
const editing = ref<any>({})
const testing = ref<number | null>(null)
const filterOpts = reactive<WorkitemOptions>({
  space_ids: [],
  spaces: [],
  statuses: [],
  assignees: [],
  sprints: [],
  priorities: [],
})

function filterSummary(nf?: NameFilters | null) {
  if (!nf) return '—'
  const parts: string[] = []
  if (nf.assignees?.length) parts.push(`负责人×${nf.assignees.length}`)
  if (nf.statuses?.length) parts.push(`状态×${nf.statuses.length}`)
  if (nf.sprints?.length) parts.push(`迭代×${nf.sprints.length}`)
  if (nf.priorities?.length) parts.push(`优先级×${nf.priorities.length}`)
  return parts.length ? parts.join(' / ') : '—'
}

async function loadFilterOptions() {
  if (!editing.value.space_identifier) return
  try {
    const o = await api.workitemOptions(editing.value.space_identifier)
    Object.assign(filterOpts, o)
  } catch {
    /* ignore */
  }
}

async function load() {
  rules.value = await api.listPushRules()
}

function openCreate() {
  editing.value = {
    name: '',
    title: '云效任务进度日报',
    space_identifier: '',
    parent_identifier: '',
    track_task: true,
    track_bug: true,
    expire_days: 3,
    name_filters: emptyFilters(),
    cron: '0 18 * * 1-5',
    dingtalk_webhook: '',
    dingtalk_secret: '',
    enabled: true,
  }
  Object.assign(filterOpts, { space_ids: [], spaces: [], statuses: [], assignees: [], sprints: [], priorities: [] })
  dialog.value = true
}

function openEdit(row: PushRule) {
  editing.value = {
    ...row,
    name_filters: { ...emptyFilters(), ...(row.name_filters || {}) },
  }
  dialog.value = true
  loadFilterOptions()
}

async function save() {
  if (!editing.value.track_task && !editing.value.track_bug) {
    return ElMessage.warning('统计范围至少选择任务或缺陷之一')
  }
  const payload = {
    ...editing.value,
    name_filters: { ...emptyFilters(), ...(editing.value.name_filters || {}) },
  }
  if (editing.value.id) {
    await api.updatePushRule(editing.value.id, payload)
  } else {
    await api.createPushRule(payload)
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
