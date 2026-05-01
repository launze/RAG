import { http } from './index'

export function monitorStatus() {
  return http.get('/system/monitor').then((res) => res.data)
}

export function health() {
  return http.get('/system/health').then((res) => res.data)
}

export function getSystemSettings() {
  return http.get('/system/settings').then((res) => res.data)
}

export function updateSystemSettings(payload) {
  return http.patch('/system/settings', payload).then((res) => res.data)
}

export function updateSystemModel(modelId, payload) {
  return http.patch(`/system/models/${encodeURIComponent(modelId)}`, payload).then((res) => res.data)
}
