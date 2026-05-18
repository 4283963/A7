import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from '@/utils/request'

export const useContractStore = defineStore('contract', () => {
  const currentTaskId = ref('')
  const currentFileName = ref('')
  const taskStatus = ref('')
  const taskProgress = ref(0)
  const taskMessage = ref('')
  const fullText = ref('')
  const segments = ref([])
  const clauses = ref([])
  const risks = ref([])
  const selectedRiskId = ref('')
  const isAnalyzing = ref(false)
  const error = ref('')

  const riskStats = computed(() => {
    const stats = { total: 0, critical: 0, high: 0, medium: 0, low: 0 }
    risks.value.forEach(r => {
      stats.total++
      if (stats[r.risk_level] !== undefined) {
        stats[r.risk_level]++
      }
    })
    return stats
  })

  const selectedRisk = computed(() => {
    return risks.value.find(r => r.id === selectedRiskId.value) || null
  })

  async function uploadFile(file) {
    const formData = new FormData()
    formData.append('file', file)

    const response = await axios.post('/api/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data'
    })

    const result = response.data

    currentTaskId.value = result.task_id
    currentFileName.value = result.file_name
    taskStatus.value = result.status
    isAnalyzing.value = true

    return result
  }

  async function fetchTaskStatus() {
    if (!currentTaskId.value) return

    try {
      const response = await axios.get(`/api/tasks/${currentTaskId.value}/status`)
      const data = response.data
      taskStatus.value = data.status
      taskProgress.value = data.progress
      taskMessage.value = data.message

      if (data.status === 'finished') {
        isAnalyzing.value = false
        await fetchTaskResult()
      } else if (data.status === 'failed') {
        isAnalyzing.value = false
        error.value = data.message || '分析失败'
      }
    } catch (e) {
      console.error('Fetch status error:', e)
    }
  }

  async function fetchTaskResult() {
    if (!currentTaskId.value) return

    try {
      const response = await axios.get(`/api/tasks/${currentTaskId.value}/result`)
      const data = response.data
      fullText.value = data.full_text
      segments.value = data.segments
      clauses.value = data.clauses
      risks.value = data.risks
      taskStatus.value = data.status
    } catch (e) {
      console.error('Fetch result error:', e)
    }
  }

  async function loadSampleContract() {
    try {
      const response = await axios.get('/api/demo/sample-contract')
      return response.data.content
    } catch (e) {
      console.error('Load sample error:', e)
      return ''
    }
  }

  async function updateClause(clauseId, correctedText, clauseType = null, editedBy = 'legal_editor') {
    try {
      const payload = {
        clause_id: clauseId,
        corrected_text: correctedText,
        edited_by: editedBy
      }
      if (clauseType) {
        payload.clause_type = clauseType
      }

      const response = await axios.patch('/api/contract/clause', payload)
      return response.data.clause
    } catch (e) {
      console.error('Update clause error:', e)
      throw e
    }
  }

  async function updateRisk(riskId, isResolved, resolutionNote = null, resolvedBy = 'legal_editor') {
    try {
      const payload = {
        risk_id: riskId,
        is_resolved: isResolved ? 1 : 0,
        resolved_by: resolvedBy
      }
      if (resolutionNote) {
        payload.resolution_note = resolutionNote
      }

      const response = await axios.patch('/api/contract/risk', payload)
      return response.data.risk
    } catch (e) {
      console.error('Update risk error:', e)
      throw e
    }
  }

  function selectRisk(riskId) {
    selectedRiskId.value = riskId
  }

  function clearAll() {
    currentTaskId.value = ''
    currentFileName.value = ''
    taskStatus.value = ''
    taskProgress.value = 0
    taskMessage.value = ''
    fullText.value = ''
    segments.value = []
    clauses.value = []
    risks.value = []
    selectedRiskId.value = ''
    isAnalyzing.value = false
    error.value = ''
  }

  return {
    currentTaskId,
    currentFileName,
    taskStatus,
    taskProgress,
    taskMessage,
    fullText,
    segments,
    clauses,
    risks,
    selectedRiskId,
    isAnalyzing,
    error,
    riskStats,
    selectedRisk,
    uploadFile,
    fetchTaskStatus,
    fetchTaskResult,
    loadSampleContract,
    selectRisk,
    updateClause,
    updateRisk,
    clearAll
  }
})
