<template>
  <div class="node-editor">
    <div v-for="(node, idx) in nodes" :key="idx" class="node">
      <div class="row">
        <el-select v-model="node.category" style="width: 100px">
          <el-option label="需求 Req" value="Req" />
          <el-option label="任务 Task" value="Task" />
          <el-option label="缺陷 Bug" value="Bug" />
          <el-option label="主题 Topic" value="Topic" />
        </el-select>
        <el-input v-model="node.subject" placeholder="标题，可用 {占位符}" style="flex: 1" />
        <el-input v-model="node.assigned_to" placeholder="负责人 ID" style="width: 140px" />
        <el-button size="small" :icon="Plus" @click="addChild(node)">子项</el-button>
        <el-button size="small" type="danger" :icon="Delete" @click="nodes.splice(idx, 1)" />
      </div>
      <el-input v-model="node.workitem_type_identifier" placeholder="workitemTypeIdentifier（类型ID）"
        size="small" class="type-id" />
      <div v-if="node.children && node.children.length" class="children">
        <node-editor :nodes="node.children" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Plus, Delete } from '@element-plus/icons-vue'
import type { TemplateNode } from '../api'

defineProps<{ nodes: TemplateNode[] }>()

function addChild(node: TemplateNode) {
  if (!node.children) node.children = []
  node.children.push({
    subject: '', category: 'Task', assigned_to: '',
    workitem_type_identifier: '', space_identifier: '', children: [],
  })
}
</script>

<style scoped>
.node { border: 1px solid #ebeef5; border-radius: 6px; padding: 8px; margin-bottom: 8px; background: #fafafa; }
.row { display: flex; gap: 6px; align-items: center; }
.type-id { margin-top: 6px; }
.children { margin-top: 8px; margin-left: 20px; border-left: 2px solid #dcdfe6; padding-left: 12px; }
</style>
