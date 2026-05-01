import { http } from './index'

export function listAppLogs(params = {}) {
  return http.get('/logs/', { params }).then((res) => res.data)
}
