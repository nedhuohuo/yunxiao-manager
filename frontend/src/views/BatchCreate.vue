<template>
  <el-row :gutter="16">
    <el-col :span="10">
      <el-card header="批量创建">
        <el-form label-width="110px">
          <el-form-item label="模板">
            <el-select v-model="templateId" placeholder="选择模板" style="width:100%" @change="onTemplateChange">
              <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </el-form-item>
          <el-form-item v-for="v in currentVars" :key="v" :label="v">
            <el-input v-model="vars[v]" :placeholder="`变量 ${v} 的值`" />
          </el-form-item>
          <el-form-item label="默认项目空间">
            <el-input v-model="spaceIdentifier" placeholder="spaceIdentifier（项目ID）" />
          </el-form-item>
          <el-form-item label="挂到父工作项">
            <el-input v-model="parentId" placeholder="可选：已有需求/任务的 ID" />
          </el-form-item>
          <el-form-item>
            <el-button @click="run(true)">预览</el-button>
            <el-button type="primary" :loading="loading" @click="run(false)">创建到云效</el-button>
          </el-form-item>
        </el-form>
      </el-card>
    </el-col>
    <el-col :span="14">
      <el-card header="结果">
        <el-empty v-if="!result" description="选择模板并预览/创建" />
        <template v-else>
          <el-alert :title="`整体状态：${result.status}`" :type="statusType" :closable="false" style="margin-bottom:12px" />
          <el-table :data="result.nodes" border size="small">
            <el-table-column prop="category" label="类型" width="70" />
            <el-table-column prop="subject" label="标题" />
            <el-table-column prop="workitem_id" label="工作项ID" width="130" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="tagType(row.status)" size="small">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="error" label="错误" />
          </el-table>
        </template>
      </el-card>
    </el-col>
  </el-row>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, type Template } from '../api'

const templates = ref<Template[]>([])
const templateId = ref<number>()
const vars = reactive<Record<string, string>>({})
const spaceIdentifier = ref('')
const parentId = ref('')
const loading = ref(false)
const result = ref<{ status: string; nodes: any[] } | null>(null)

const currentVars = computed(
  () => templates.value.find((t) => t.id === templateId.value)?.variables || [],
)
const statusType = computed(() =>
  ({ success: 'success', preview: 'info', partial: 'warning', failed: 'error' } as any)[result.value?.status || ''] || 'info',
)

function tagType(s: string) {
  return ({ created: 'success', preview: 'info', failed: 'danger' } as any)[s] || 'info'
}

function onTemplateChange() {
  for (const k of Object.keys(vars)) delete vars[k]
  for (const v of currentVars.value) vars[v] = ''
}

async function run(dryRun: boolean) {
  if (!templateId.value) return ElMessage.warning('请先选择模板')
  loading.value = true
  try {
    result.value = await api.batchCreate({
      template_id: templateId.value,
      variables: { ...vars },
      parent_workitem_id: parentId.value || null,
      space_identifier: spaceIdentifier.value || null,
      dry_run: dryRun,
    })
    if (!dryRun) ElMessage.success('创建完成')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  templates.value = await api.listTemplates()
})
</script>
