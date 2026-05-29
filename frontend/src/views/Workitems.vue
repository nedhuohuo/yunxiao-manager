<template>
  <el-card>
    <!-- 筛选栏 -->
    <div class="filters">
      <el-select v-model="q.space_id" placeholder="项目" style="width: 230px" @change="onSpaceChange">
        <el-option v-for="s in opt.space_ids" :key="s" :label="s" :value="s" />
      </el-select>
      <el-select v-model="q.category" placeholder="类型" clearable style="width: 110px" @change="onCategoryChange">
        <el-option label="任务" value="Task" />
        <el-option label="缺陷" value="Bug" />
      </el-select>
      <el-select v-model="q.bucket" placeholder="范围" clearable style="width: 130px" @change="reload">
        <el-option label="今日完成" value="today_done" />
        <el-option label="未完成" value="remaining" />
        <el-option label="快过期" value="expiring" />
        <el-option label="已完成" value="done" />
      </el-select>
      <el-select
        v-model="statusList"
        placeholder="状态"
        multiple
        collapse-tags
        collapse-tags-tooltip
        clearable
        filterable
        style="width: 180px"
        @change="onStatusChange"
      >
        <el-option v-for="s in opt.statuses" :key="s" :label="s" :value="s" />
      </el-select>
      <el-select v-model="q.assignee" placeholder="负责人" clearable filterable style="width: 130px" @change="reload">
        <el-option v-for="a in opt.assignees" :key="a" :label="a" :value="a" />
      </el-select>
      <el-input
        v-model="q.keyword"
        placeholder="标题/编号搜索"
        clearable
        style="width: 200px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <el-input-number
        v-if="q.bucket === 'expiring'"
        v-model="q.expire_days"
        :min="0"
        :max="60"
        controls-position="right"
        style="width: 120px"
        @change="reload"
      />
      <el-button type="primary" :icon="Search" @click="reload">查询</el-button>
      <div class="spacer" />
      <span class="sync-note">{{ syncNote }}</span>
      <el-button :icon="Refresh" :loading="syncing" @click="doSync">同步</el-button>
    </div>

    <!-- 列表 -->
    <el-table
      :data="items"
      v-loading="loading"
      border
      stripe
      size="small"
      @sort-change="onSort"
    >
      <el-table-column prop="serial_number" label="编号" width="120" sortable="custom" />
      <el-table-column label="类型" width="70">
        <template #default="{ row }">
          <el-tag :type="row.category === 'Bug' ? 'danger' : ''" size="small">
            {{ row.category === 'Bug' ? '缺陷' : '任务' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="subject" label="标题" min-width="280" sortable="custom" show-overflow-tooltip />
      <el-table-column prop="status_name" label="状态" width="110" sortable="custom">
        <template #default="{ row }">
          <el-tag
            v-if="row.status_name"
            size="small"
            effect="dark"
            :style="statusStyle(row.status_name, row.status_stage)"
          >
            {{ row.status_name }}
          </el-tag>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="assignee_name" label="负责人" width="100">
        <template #default="{ row }">{{ row.assignee_name || '—' }}</template>
      </el-table-column>
      <el-table-column prop="due_at" label="计划完成" width="130" sortable="custom">
        <template #default="{ row }">
          <span v-if="row.due_at" :class="{ overdue: row.expiring }">{{ fmtDate(row.due_at) }}</span>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="gmt_modified" label="更新时间" width="140" sortable="custom">
        <template #default="{ row }">{{ fmtDateTime(row.gmt_modified) }}</template>
      </el-table-column>
    </el-table>

    <div class="pager">
      <el-pagination
        v-model:current-page="q.page"
        v-model:page-size="q.page_size"
        :total="total"
        :page-sizes="[20, 50, 100, 200]"
        layout="total, sizes, prev, pager, next, jumper"
        @current-change="onPageChange"
        @size-change="reload"
      />
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import { api, type Workitem, type WorkitemOptions, type WorkitemQuery } from '../api'

const FILTER_KEY = 'workitems_filters_v1'

const loading = ref(false)
const syncing = ref(false)
const items = ref<Workitem[]>([])
const total = ref(0)
const syncNote = ref('')
const statusList = ref<string[]>([])

const q = reactive<WorkitemQuery>({
  space_id: '',
  category: '',
  status: '',
  assignee: '',
  keyword: '',
  bucket: '',
  expire_days: 3,
  sort_by: 'gmt_modified',
  order: 'desc',
  page: 1,
  page_size: 20,
})

const opt = reactive<WorkitemOptions>({ space_ids: [], spaces: [], statuses: [], assignees: [] })

/** 状态名 -> 背景色（与云效 UI 一致） */
const STATUS_COLORS: Record<string, string> = {
  // 阶段1 待办 — 天蓝
  待确认: '#3da8f5',
  再次打开: '#3da8f5',
  待处理: '#3da8f5',
  // 阶段2 进行中 — 绿色
  处理中: '#52c41a',
  // 阶段3 已解决 — 橙色
  已修复: '#ff9f1a',
  无效缺陷: '#ff9f1a',
  暂不修复: '#ff9f1a',
  重复缺陷: '#ff9f1a',
  // 阶段4 完成/关闭 — 灰
  已完成: '#8c8c8c',
  已关闭: '#8c8c8c',
  // 其他
  暂停: '#faad14',
  已取消: '#bfbfbf',
}

/** 阶段兜底：1 待办 2 进行中 3 已解决 4 完成 5 取消 */
const STAGE_COLORS: Record<string, string> = {
  '1': '#3da8f5',
  '2': '#52c41a',
  '3': '#ff9f1a',
  '4': '#8c8c8c',
  '5': '#bfbfbf',
}

function statusStyle(name: string, stage: string) {
  const bg = STATUS_COLORS[name] || STAGE_COLORS[stage] || '#e6a23c'
  return {
    backgroundColor: bg,
    borderColor: bg,
    color: '#fff',
  }
}

function pad(n: number) {
  return n < 10 ? `0${n}` : `${n}`
}
function fmtDate(ms: number | null) {
  if (!ms) return '—'
  const d = new Date(ms)
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
function fmtDateTime(ms: number | null) {
  if (!ms) return '—'
  const d = new Date(ms)
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function syncStatusQuery() {
  q.status = statusList.value.length ? statusList.value.join(',') : ''
}

function saveFilters() {
  syncStatusQuery()
  const payload = {
    space_id: q.space_id,
    category: q.category,
    status: statusList.value,
    assignee: q.assignee,
    keyword: q.keyword,
    bucket: q.bucket,
    expire_days: q.expire_days,
    sort_by: q.sort_by,
    order: q.order,
    page_size: q.page_size,
  }
  try {
    localStorage.setItem(FILTER_KEY, JSON.stringify(payload))
  } catch {
    /* ignore quota / private mode */
  }
}

function restoreFilters() {
  try {
    const raw = localStorage.getItem(FILTER_KEY)
    if (!raw) return
    const saved = JSON.parse(raw) as Record<string, unknown>
    if (saved.space_id != null) q.space_id = String(saved.space_id)
    if (saved.category != null) q.category = String(saved.category)
    if (Array.isArray(saved.status)) statusList.value = saved.status.map(String)
    else if (saved.status) statusList.value = String(saved.status).split(',').filter(Boolean)
    if (saved.assignee != null) q.assignee = String(saved.assignee)
    if (saved.keyword != null) q.keyword = String(saved.keyword)
    if (saved.bucket != null) q.bucket = String(saved.bucket)
    if (typeof saved.expire_days === 'number') q.expire_days = saved.expire_days
    if (saved.sort_by) q.sort_by = String(saved.sort_by)
    if (saved.order) q.order = String(saved.order)
    if (typeof saved.page_size === 'number') q.page_size = saved.page_size
    syncStatusQuery()
  } catch {
    /* ignore corrupt data */
  }
}

async function loadOptions() {
  const o = await api.workitemOptions(q.space_id || undefined, q.category || undefined)
  Object.assign(opt, o)
  if (q.space_id && o.space_ids.length && !o.space_ids.includes(q.space_id)) {
    q.space_id = o.space_ids[0]
  } else if (!q.space_id && o.space_ids.length) {
    q.space_id = o.space_ids[0]
  }
}

async function load() {
  syncStatusQuery()
  loading.value = true
  try {
    const r = await api.listWorkitems(q)
    items.value = r.items
    total.value = r.total
    saveFilters()
  } finally {
    loading.value = false
  }
}

function reload() {
  q.page = 1
  load()
}

function onPageChange() {
  load()
}

function onStatusChange() {
  reload()
}

function onSpaceChange() {
  statusList.value = []
  q.status = ''
  q.assignee = ''
  loadOptions()
  reload()
}

function onCategoryChange() {
  statusList.value = []
  q.status = ''
  q.assignee = ''
  loadOptions()
  reload()
}

const _sortMap: Record<string, string> = {
  serial_number: 'serial_number',
  subject: 'subject',
  due_at: 'due_at',
  gmt_modified: 'gmt_modified',
  status_name: 'status_stage',
}
function onSort({ prop, order }: { prop: string; order: string | null }) {
  if (!order || !_sortMap[prop]) {
    q.sort_by = 'gmt_modified'
    q.order = 'desc'
  } else {
    q.sort_by = _sortMap[prop]
    q.order = order === 'ascending' ? 'asc' : 'desc'
  }
  reload()
}

async function loadSyncNote() {
  try {
    const st = await api.syncState()
    if (st.length) {
      const latest = st
        .map((s) => s.last_incremental_at)
        .filter(Boolean)
        .sort()
        .pop()
      const counts = st.map((s) => `${s.category === 'Bug' ? '缺陷' : '任务'}${s.item_count}`).join(' / ')
      syncNote.value = latest ? `缓存：${counts}，更新于 ${fmtDateTime(new Date(latest).getTime())}` : ''
    }
  } catch {
    /* ignore */
  }
}

async function doSync() {
  syncing.value = true
  try {
    await api.runSync(false)
    ElMessage.success('已触发增量同步')
    await loadSyncNote()
    await loadOptions()
    await load()
  } finally {
    syncing.value = false
  }
}

onMounted(async () => {
  restoreFilters()
  await loadOptions()
  await Promise.all([load(), loadSyncNote()])
})
</script>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}
.filters .spacer {
  flex: 1;
}
.sync-note {
  color: #909399;
  font-size: 12px;
}
.pager {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}
.overdue {
  color: #e6a23c;
  font-weight: 600;
}
.muted {
  color: #c0c4cc;
}
</style>
