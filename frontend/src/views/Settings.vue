<template>
  <el-card>
    <el-alert
      title="云效令牌与钉钉密钥保存在服务端数据库，覆盖 .env 配置。已填写的密钥不会回显。"
      type="info" :closable="false" style="margin-bottom: 16px"
    />
    <el-form :model="form" label-width="160px" style="max-width: 640px">
      <el-divider content-position="left">云效</el-divider>
      <el-form-item label="组织 ID (orgId)">
        <el-input v-model="form.yunxiao_org_id" placeholder="云效 organizationId" />
      </el-form-item>
      <el-form-item label="访问令牌">
        <el-input v-model="form.yunxiao_token" type="password" show-password
          :placeholder="status.yunxiao_token_set ? '已配置（留空则不变）' : '请输入 x-yunxiao-token'" />
      </el-form-item>
      <el-divider content-position="left">钉钉机器人</el-divider>
      <el-form-item label="Webhook">
        <el-input v-model="form.dingtalk_webhook"
          :placeholder="status.dingtalk_webhook_set ? '已配置（留空则不变）' : 'https://oapi.dingtalk.com/robot/send?access_token=...'" />
      </el-form-item>
      <el-form-item label="加签 Secret">
        <el-input v-model="form.dingtalk_secret" type="password" show-password
          :placeholder="status.dingtalk_secret_set ? '已配置（留空则不变）' : 'SEC 开头的密钥'" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="save">保存</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const form = reactive<Record<string, string>>({
  yunxiao_org_id: '', yunxiao_token: '', dingtalk_webhook: '', dingtalk_secret: '',
})
const status = reactive<any>({})

async function load() {
  const s = await api.getSettings()
  Object.assign(status, s)
  form.yunxiao_org_id = s.yunxiao_org_id || ''
}

async function save() {
  const payload: Record<string, string> = {}
  for (const k of Object.keys(form)) if (form[k]) payload[k] = form[k]
  await api.updateSettings(payload)
  ElMessage.success('已保存')
  form.yunxiao_token = ''; form.dingtalk_webhook = ''; form.dingtalk_secret = ''
  await load()
}

onMounted(load)
</script>
