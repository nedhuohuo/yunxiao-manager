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
      <el-select v-model="q.status" placeholder="状态" clearable filterable style="width: 130px" @change="reload">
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
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.done ? 'success' : 'info'" size="small" effect="plain">
            {{ row.status_name || '—' }}
          </el-tag>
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
        @current-change="load"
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

const loading = ref(false)
const syncing = ref(false)
const items = ref<Workitem[]>([])
const total = ref(0)
const syncNote = ref('')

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

async function loadOptions() {
  const o = await api.workitemOptions(q.space_id || undefined, q.category || undefined)
  Object.assign(opt, o)
  if (!q.space_id && o.space_ids.length) q.space_id = o.space_ids[0]
}

async function load() {
  loading.value = true
  try {
    const r = await api.listWorkitems(q)
    items.value = r.items
    total.value = r.total
  } finally {
    loading.value = false
  }
}

function reload() {
  q.page = 1
  load()
}

function onSpaceChange() {
  q.status = ''
  q.assignee = ''
  loadOptions()
  reload()
}

function onCategoryChange() {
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
