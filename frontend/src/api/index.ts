import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({ baseURL: '/' })

http.interceptors.response.use(
  (resp) => resp.data,
  (err) => {
    const msg = err?.response?.data?.detail || err.message || '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    return Promise.reject(err)
  },
)

export interface TemplateNode {
  id?: number
  subject: string
  category: string
  workitem_type_identifier?: string
  space_identifier?: string
  assigned_to?: string
  description?: string
  field_values?: { fieldIdentifier: string; value: string }[]
  children?: TemplateNode[]
}

export interface Template {
  id: number
  name: string
  description: string
  variables: string[]
  nodes: TemplateNode[]
  created_at?: string
  updated_at?: string
}

export interface PushRule {
  id?: number
  name: string
  enabled: boolean
  space_identifier: string
  parent_identifier?: string
  track_task?: boolean
  track_bug?: boolean
  expire_days?: number
  conditions?: Record<string, unknown> | null
  cron: string
  dingtalk_webhook?: string
  dingtalk_secret?: string
  title?: string
}

export const api = {
  // 模板
  listTemplates: (): Promise<Template[]> => http.get('/api/templates'),
  getTemplate: (id: number): Promise<Template> => http.get(`/api/templates/${id}`),
  createTemplate: (t: Partial<Template>): Promise<Template> => http.post('/api/templates', t),
  updateTemplate: (id: number, t: Partial<Template>): Promise<Template> =>
    http.put(`/api/templates/${id}`, t),
  deleteTemplate: (id: number) => http.delete(`/api/templates/${id}`),
  seedExampleTemplates: (): Promise<Template[]> => http.post('/api/templates/seed-examples'),

  // 批量创建
  batchCreate: (payload: {
    template_id: number
    variables: Record<string, string>
    parent_workitem_id?: string | null
    space_identifier?: string | null
    dry_run?: boolean
  }): Promise<{ status: string; nodes: any[] }> => http.post('/api/batch/create', payload),

  // 推送规则
  listPushRules: (): Promise<PushRule[]> => http.get('/api/push-rules'),
  createPushRule: (r: PushRule): Promise<PushRule> => http.post('/api/push-rules', r),
  updatePushRule: (id: number, r: PushRule): Promise<PushRule> =>
    http.put(`/api/push-rules/${id}`, r),
  deletePushRule: (id: number) => http.delete(`/api/push-rules/${id}`),
  testPushRule: (id: number): Promise<any> => http.post(`/api/push-rules/${id}/test`),

  // 设置
  getSettings: (): Promise<any> => http.get('/api/settings'),
  updateSettings: (s: Record<string, string>): Promise<any> => http.put('/api/settings', s),

  // 日志
  logs: (kind?: string): Promise<any[]> =>
    http.get('/api/logs', { params: kind ? { kind } : {} }),
}
