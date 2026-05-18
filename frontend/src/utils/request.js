import axios from 'axios'
import { ElMessage } from 'element-plus'

const request = axios.create({
  baseURL: '',
  timeout: 60000
})

request.interceptors.request.use(
  config => {
    return config
  },
  error => {
    console.error('Request error:', error)
    return Promise.reject(error)
  }
)

request.interceptors.response.use(
  response => {
    const data = response.data

    if (data && typeof data === 'object' && 'success' in data) {
      if (data.success) {
        return { ...response, data: data.data }
      } else {
        const errorMessage = data.message || '请求失败'
        const errorCode = data.code || 'UNKNOWN_ERROR'

        if (errorCode === 'CIRCUIT_BREAKER_OPEN') {
          ElMessage.warning('服务暂时不可用，请稍后重试')
        } else if (errorCode !== 'TASK_NOT_FOUND') {
          ElMessage.warning(errorMessage)
        } else {
          ElMessage.error(errorMessage)
        }

        return Promise.reject(new Error(errorMessage))
      }
    }

    return response
  },
  error => {
    console.error('Response error:', error)
    if (error.response) {
      const data = error.response.data
      if (data && typeof data === 'object' && 'message' in data) {
        ElMessage.error(data.message)
      } else {
        const status = error.response.status
        if (status === 502 || status === 503 || status === 504) {
          ElMessage.error('服务暂时不可用，请稍后重试')
        } else if (status === 408 || status === 504) {
          ElMessage.error('请求超时，请稍后重试')
        } else {
          ElMessage.error(`网络错误 (${status})')
        }
      }
    } else if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
      ElMessage.error('请求超时，请检查网络连接')
    } else if (error.message === 'Network Error') {
      ElMessage.error('网络连接失败，请检查网络')
    } else {
      ElMessage.error('网络错误，请稍后重试')
    }
    return Promise.reject(error)
  }
)

export default request
