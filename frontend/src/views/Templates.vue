<template>
  <el-card>
    <div style="margin-bottom: 12px; display: flex; gap: 8px">
      <el-button type="primary" :icon="Plus" @click="openCreate">新建模板</el-button>
      <el-button :icon="MagicStick" @click="seedExamples">添加示例模板</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <el-alert
      v-if="!templates.length"
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 12px"
      title="还没有模板？点「添加示例模板」一键写入几个范例"
      description="模板是一棵带占位符的工作项树：标题/负责人里用 {变量名}（如 {feature_name}、{fe_owner}），批量创建时再填入具体值。先加示例，照着改最快。"
    />
    <el-table :data="templates" border>
      <el-table-column prop="name" label="名称" width="200" />
      <el-table-column prop="description" label="描述" />
      <el-table-column label="变量" width="220">
        <template #default="{ row }">
          <el-tag v-for="v in row.variables" :key="v" size="small" style="margin-right:4px">{{ v }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="节点数" width="90">
        <template #default="{ row }">{{ countNodes(row.nodes) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editing?.id ? '编辑模板' : '新建模板'" width="720px">
      <el-form label-width="90px">
        <el-form-item label="名称"><el-input v-model="editing.name" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="editing.description" /></el-form-item>
        <el-form-item label="变量">
          <el-input v-model="varsText" placeholder="逗号分隔，如 feature_name,be_owner" />
        </el-form-item>
        <el-form-item label="工作项树">
          <div style="width:100%">
            <node-editor :nodes="editing.nodes" />
            <el-button size="small" :icon="Plus" style="margin-top:8px" @click="addRoot">添加根节点</el-button>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Plus, Refresh, MagicStick } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, type Template, type TemplateNode } from '../api'
import NodeEditor from '../components/NodeEditor.vue'

const templates = ref<Template[]>([])
const dialog = ref(false)
const editing = ref<any>({ name: '', description: '', variables: [], nodes: [] })
const varsText = ref('')

function countNodes(nodes: TemplateNode[]): number {
  return nodes.reduce((acc, n) => acc + 1 + countNodes(n.children || []), 0)
}

async function load() {
  templates.value = await api.listTemplates()
}

function blankNode(): TemplateNode {
  return { subject: '', category: 'Task', assigned_to: '', workitem_type_identifier: '', space_identifier: '', children: [] }
}

function openCreate() {
  editing.value = { name: '', description: '', variables: [], nodes: [blankNode()] }
  editing.value.nodes[0].category = 'Req'
  varsText.value = ''
  dialog.value = true
}

function openEdit(row: Template) {
  editing.value = JSON.parse(JSON.stringify(row))
  varsText.value = (row.variables || []).join(',')
  dialog.value = true
}

function addRoot() {
  editing.value.nodes.push(blankNode())
}

async function save() {
  editing.value.variables = varsText.value.split(',').map((s) => s.trim()).filter(Boolean)
  if (editing.value.id) {
    await api.updateTemplate(editing.value.id, editing.value)
  } else {
    await api.createTemplate(editing.value)
  }
  ElMessage.success('已保存')
  dialog.value = false
  await load()
}

async function seedExamples() {
  const created = await api.seedExampleTemplates()
  if (created.length) {
    ElMessage.success(`已添加 ${created.length} 个示例模板`)
  } else {
    ElMessage.info('示例模板已存在，无需重复添加')
  }
  await load()
}

async function remove(row: Template) {
  await ElMessageBox.confirm(`确认删除模板「${row.name}」？`, '提示', { type: 'warning' })
  await api.deleteTemplate(row.id)
  ElMessage.success('已删除')
  await load()
}

onMounted(load)
</script>
