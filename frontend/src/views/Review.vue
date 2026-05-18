<template>
  <div class="review-page">
    <header class="review-header">
      <div class="header-left">
        <el-button @click="goBack" :icon="ArrowLeft">返回</el-button>
        <h2 class="page-title">
          <el-icon><Document /></el-icon>
          {{ currentFileName || '合同审查' }}
        </h2>
      </div>
      <div class="header-right">
        <div class="risk-stats">
          <el-tag v-if="riskStats.total > 0" type="danger" size="large" effect="dark">
            <el-icon><Warning /></el-icon>
            风险 {{ riskStats.total }} 项
          </el-tag>
          <el-tag v-if="riskStats.critical > 0" type="danger" size="large">
            严重 {{ riskStats.critical }}
          </el-tag>
          <el-tag v-if="riskStats.high > 0" type="warning" size="large">
            高 {{ riskStats.high }}
          </el-tag>
          <el-tag v-if="riskStats.medium > 0" type="warning" size="large">
            中 {{ riskStats.medium }}
          </el-tag>
          <el-tag v-if="riskStats.low > 0" type="info" size="large">
            低 {{ riskStats.low }}
          </el-tag>
        </div>
        <el-button type="primary" @click="exportReport" :icon="Download">
          导出报告
        </el-button>
      </div>
    </header>

    <div class="review-body">
      <div class="panel left-panel">
        <div class="panel-header">
          <el-icon><Document /></el-icon>
          <span>原始合同文本</span>
          <el-tag size="small" type="info" effect="plain" class="edit-hint">
            <el-icon><EditPen /></el-icon>
            双击条款可编辑
          </el-tag>
        </div>
        <div class="panel-content contract-content" ref="contractContentRef">
          <div v-if="!fullText" class="empty-state">
            <el-empty description="加载中..." />
          </div>
          <div v-else class="contract-text">
            <p
              v-for="(segment, index) in displaySegments"
              :key="segment.id"
              :class="getSegmentClass(segment)"
              :data-segment-id="segment.id"
              @mouseenter="handleSegmentHover(segment)"
              @mouseleave="handleSegmentLeave"
              @click="handleSegmentClick(segment)"
              @dblclick="handleSegmentDblClick(segment)"
            >
              <span v-if="showLineNumbers" class="line-number">{{ index + 1 }}</span>
              <span v-html="highlightTextInSegment(segment)"></span>
            </p>
          </div>
        </div>
      </div>

      <div class="connection-layer" ref="connectionLayerRef">
        <svg class="connection-svg" ref="svgRef">
          <defs>
            <marker
              id="arrowhead"
              markerWidth="10"
              markerHeight="7"
              refX="9"
              refY="3.5"
              orient="auto"
            >
              <polygon points="0 0, 10 3.5, 0 7" fill="#f56c6c" />
            </marker>
          </defs>
          <path
            v-for="conn in activeConnections"
            :key="conn.id"
            :d="conn.path"
            :stroke="conn.color"
            :stroke-width="2"
            fill="none"
            :marker-end="'url(#arrowhead)'"
            class="connection-path"
            :class="{ 'active': conn.active }"
          />
        </svg>
      </div>

      <div class="panel right-panel">
        <div class="panel-header">
          <el-icon><Warning /></el-icon>
          <span>风险条款分析</span>
          <el-badge :value="risks.length" :max="99" class="risk-badge" />
          <el-tag size="small" type="info" effect="plain" class="edit-hint">
            <el-icon><EditPen /></el-icon>
            双击条款可编辑
          </el-tag>
        </div>
        <div class="panel-content risks-content">
          <div v-if="risks.length === 0" class="empty-state">
            <el-empty description="暂无风险项" />
          </div>
          <div v-else class="risk-list">
            <div
              v-for="risk in risks"
              :key="risk.id"
              :class="['risk-item', `risk-${risk.risk_level}`, { 'selected': selectedRiskId === risk.id, 'hovered': hoveredRiskId === risk.id }]"
              :data-risk-id="risk.id"
              @mouseenter="handleRiskHover(risk.id)"
              @mouseleave="handleRiskLeave"
              @click="handleRiskClick(risk.id)"
            >
              <div class="risk-header">
                <el-tag :type="getRiskTagType(risk.risk_level)" size="small" effect="dark">
                  {{ getRiskLevelText(risk.risk_level) }}
                </el-tag>
                <span class="risk-type">{{ risk.risk_type }}</span>
                <el-tag v-if="isClauseEdited(risk.clause_id)" size="small" type="success" effect="light">
                  <el-icon><Check /></el-icon>
                  已修正
                </el-tag>
              </div>
              <div
                class="risk-clause"
                @dblclick.stop="startEditClause(risk)"
                :title="'双击编辑条款：' + risk.clause_text"
              >
                <span v-if="!isEditingRisk(risk.id)">{{ getDisplayClauseText(risk) }}</span>
                <textarea
                  v-else
                  ref="editTextareaRef"
                  v-model="editingClauseText"
                  class="clause-edit-textarea"
                  @click.stop
                  @blur="handleEditBlur"
                  @keydown.esc="cancelEdit"
                  @keydown.ctrl.enter="saveEdit"
                />
              </div>
              <div v-if="isEditingRisk(risk.id)" class="edit-actions">
                <el-button size="small" type="primary" @click.stop="saveEdit" :loading="isSaving">
                  <el-icon><Check /></el-icon>
                  保存 (Ctrl+Enter)
                </el-button>
                <el-button size="small" @click.stop="cancelEdit">
                  <el-icon><Close /></el-icon>
                  取消 (Esc)
                </el-button>
              </div>
              <div class="risk-description">
                <el-icon><InfoFilled /></el-icon>
                {{ risk.description }}
              </div>
              <div class="risk-suggestion">
                <el-icon><Tips /></el-icon>
                {{ risk.suggestion }}
              </div>
              <div v-if="risk.matched_knowledge" class="risk-matched">
                <el-icon><Link /></el-icon>
                匹配规则：{{ risk.matched_knowledge }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <el-drawer
      v-model="showDetailDrawer"
      title="风险详情"
      direction="rtl"
      size="500px"
    >
      <div v-if="selectedRisk" class="risk-detail">
        <div class="detail-section">
          <h4>风险等级</h4>
          <el-tag :type="getRiskTagType(selectedRisk.risk_level)" size="large" effect="dark">
            {{ getRiskLevelText(selectedRisk.risk_level) }}
          </el-tag>
        </div>
        <div class="detail-section">
          <h4>风险类型</h4>
          <p>{{ selectedRisk.risk_type }}</p>
        </div>
        <div class="detail-section">
          <h4>条款原文</h4>
          <div class="clause-box">{{ getDisplayClauseText(selectedRisk) }}</div>
        </div>
        <div class="detail-section">
          <h4>风险描述</h4>
          <p>{{ selectedRisk.description }}</p>
        </div>
        <div class="detail-section">
          <h4>修改建议</h4>
          <div class="suggestion-box">{{ selectedRisk.suggestion }}</div>
        </div>
        <div v-if="selectedRisk.matched_knowledge" class="detail-section">
          <h4>匹配合规规则</h4>
          <div class="knowledge-box">{{ selectedRisk.matched_knowledge }}</div>
        </div>
        <div class="detail-section edit-section">
          <el-button type="primary" @click="editFromDrawer" :icon="EditPen">
            编辑此条款
          </el-button>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, Download, EditPen, Check, Close } from '@element-plus/icons-vue'
import { useContractStore } from '@/stores/contract'

const route = useRoute()
const router = useRouter()
const contractStore = useContractStore()

const showLineNumbers = ref(true)
const hoveredSegmentId = ref('')
const hoveredRiskId = ref('')
const showDetailDrawer = ref(false)
const editingRiskId = ref('')
const editingClauseId = ref('')
const editingClauseText = ref('')
const editingOriginalText = ref('')
const isSaving = ref(false)
const editedClauses = ref(new Map())
const editTextareaRef = ref(null)

const contractContentRef = ref(null)
const connectionLayerRef = ref(null)
const svgRef = ref(null)

const currentFileName = computed(() => contractStore.currentFileName)
const fullText = computed(() => contractStore.fullText)
const segments = computed(() => contractStore.segments)
const risks = computed(() => contractStore.risks)
const selectedRiskId = computed(() => contractStore.selectedRiskId)
const selectedRisk = computed(() => contractStore.selectedRisk)
const riskStats = computed(() => contractStore.riskStats)

const activeConnections = ref([])

const displaySegments = computed(() => {
  return segments.value
})

function getSegmentClass(segment) {
  const relatedRisks = risks.value.filter(r => r.start_index !== undefined &&
    r.start_index >= segment.start_index && r.start_index < segment.end_index)

  const hasRisk = relatedRisks.length > 0
  const hasHover = hoveredSegmentId.value === segment.id ||
    relatedRisks.some(r => r.id === hoveredRiskId.value || r.id === selectedRiskId.value)
  const hasEdited = relatedRisks.some(r => isClauseEdited(r.clause_id))

  let maxLevel = 0
  relatedRisks.forEach(r => {
    const level = { critical: 4, high: 3, medium: 2, low: 1 }[r.risk_level] || 0
    if (level > maxLevel) maxLevel = level
  })

  const levelClass = maxLevel > 0 ? `has-risk-${maxLevel}` : ''

  return {
    'segment': true,
    'has-risk': hasRisk,
    'hovered': hasHover,
    'edited': hasEdited,
    'selected': relatedRisks.some(r => r.id === selectedRiskId.value),
    [levelClass]: true
  }
}

function highlightTextInSegment(segment) {
  let text = segment.text

  const relatedRisks = risks.value.filter(r =>
    r.start_index !== undefined &&
    r.start_index >= segment.start_index &&
    r.end_index <= segment.end_index
  )

  if (relatedRisks.length === 0) {
    return escapeHtml(text)
  }

  for (const risk of relatedRisks) {
    const localStart = risk.start_index - segment.start_index
    const localEnd = risk.end_index - segment.start_index

    if (localStart >= 0 && localEnd <= text.length) {
      const before = text.substring(0, localStart)
      const highlight = text.substring(localStart, localEnd)
      const after = text.substring(localEnd)

      let riskLevelClass = `highlight-risk-${risk.risk_level}`
      if (isClauseEdited(risk.clause_id)) {
        riskLevelClass += ' risk-edited'
      }

      text = `${before}<span class="risk-highlight ${riskLevelClass}" data-risk-id="${risk.id}">${escapeHtml(highlight)}</span>${after}`
    }
  }

  return text
}

function escapeHtml(text) {
  const div = document.createElement('div')
  div.textContent = text
  return div.innerHTML
}

function getRiskTagType(level) {
  const map = {
    critical: 'danger',
    high: 'danger',
    medium: 'warning',
    low: 'info'
  }
  return map[level] || 'info'
}

function getRiskLevelText(level) {
  const map = {
    critical: '严重',
    high: '高',
    medium: '中',
    low: '低'
  }
  return map[level] || level
}

function isClauseEdited(clauseId) {
  return editedClauses.value.has(clauseId)
}

function getDisplayClauseText(risk) {
  if (isClauseEdited(risk.clause_id)) {
    return editedClauses.value.get(risk.clause_id)
  }
  return risk.clause_text
}

function isEditingRisk(riskId) {
  return editingRiskId.value === riskId
}

function handleSegmentHover(segment) {
  hoveredSegmentId.value = segment.id
  updateConnections()
}

function handleSegmentLeave() {
  hoveredSegmentId.value = ''
  updateConnections()
}

function handleSegmentClick(segment) {
  if (editingRiskId.value) return

  const relatedRisks = risks.value.filter(r =>
    r.start_index !== undefined &&
    r.start_index >= segment.start_index &&
    r.start_index < segment.end_index
  )

  if (relatedRisks.length > 0) {
    contractStore.selectRisk(relatedRisks[0].id)
    showDetailDrawer.value = true
    updateConnections()
  }
}

function handleSegmentDblClick(segment) {
  const relatedRisks = risks.value.filter(r =>
    r.start_index !== undefined &&
    r.start_index >= segment.start_index &&
    r.start_index < segment.end_index
  )

  if (relatedRisks.length > 0) {
    startEditClause(relatedRisks[0])
  }
}

function startEditClause(risk) {
  editingRiskId.value = risk.id
  editingClauseId.value = risk.clause_id
  editingOriginalText.value = getDisplayClauseText(risk)
  editingClauseText.value = editingOriginalText.value

  nextTick(() => {
    if (editTextareaRef.value && editTextareaRef.value[0]) {
      editTextareaRef.value[0].focus()
      editTextareaRef.value[0].select()
    }
  })
}

function editFromDrawer() {
  if (selectedRisk.value) {
    showDetailDrawer.value = false
    nextTick(() => {
      startEditClause(selectedRisk.value)
      const riskEl = document.querySelector(`.risk-item[data-risk-id="${selectedRisk.value.id}"]`)
      if (riskEl) {
        riskEl.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    })
  }
}

function cancelEdit() {
  editingRiskId.value = ''
  editingClauseId.value = ''
  editingClauseText.value = ''
  editingOriginalText.value = ''
}

function handleEditBlur() {
  setTimeout(() => {
    if (editingRiskId.value && !isSaving.value) {
    }
  }, 200)
}

async function saveEdit() {
  if (!editingClauseId.value || !editingClauseText.value.trim()) {
    ElMessage.warning('条款内容不能为空')
    return
  }

  const trimmedText = editingClauseText.value.trim()
  if (trimmedText === editingOriginalText.value) {
    ElMessage.info('内容未修改')
    cancelEdit()
    return
  }

  isSaving.value = true
  try {
    const updatedClause = await contractStore.updateClause(
      editingClauseId.value,
      trimmedText
    )

    editedClauses.value.set(editingClauseId.value, trimmedText)

    const riskIndex = risks.value.findIndex(r => r.clause_id === editingClauseId.value)
    if (riskIndex !== -1) {
      risks.value[riskIndex].clause_text = trimmedText
    }

    ElMessage.success('条款更新成功，向量数据库已同步')
    cancelEdit()
    nextTick(() => {
      updateConnections()
    })
  } catch (e) {
    ElMessage.error('保存失败，请稍后重试')
  } finally {
    isSaving.value = false
  }
}

function handleRiskHover(riskId) {
  hoveredRiskId.value = riskId
  updateConnections()
}

function handleRiskLeave() {
  hoveredRiskId.value = ''
  updateConnections()
}

function handleRiskClick(riskId) {
  if (editingRiskId.value && editingRiskId.value !== riskId) {
    cancelEdit()
  }

  contractStore.selectRisk(riskId)
  showDetailDrawer.value = true
  updateConnections()
  scrollToRiskSegment(riskId)
}

function scrollToRiskSegment(riskId) {
  const risk = risks.value.find(r => r.id === riskId)
  if (!risk) return

  const segment = segments.value.find(s =>
    risk.start_index !== undefined &&
    risk.start_index >= s.start_index &&
    risk.start_index < s.end_index
  )

  if (segment && contractContentRef.value) {
    const segmentEl = contractContentRef.value.querySelector(`[data-segment-id="${segment.id}"]`)
    if (segmentEl) {
      segmentEl.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }
}

function updateConnections() {
  nextTick(() => {
    if (!svgRef.value || !contractContentRef.value) return

    const connections = []
    const activeRiskIds = new Set()

    if (selectedRiskId.value) activeRiskIds.add(selectedRiskId.value)
    if (hoveredRiskId.value) activeRiskIds.add(hoveredRiskId.value)

    const svgRect = svgRef.value.getBoundingClientRect()

    activeRiskIds.forEach(riskId => {
      const risk = risks.value.find(r => r.id === riskId)
      if (!risk) return

      const riskEl = document.querySelector(`.risk-item[data-risk-id="${riskId}"]`)
      if (!riskEl) return

      const riskRect = riskEl.getBoundingClientRect()
      const riskY = riskRect.top + riskRect.height / 2 - svgRect.top

      const segment = segments.value.find(s =>
        risk.start_index !== undefined &&
        risk.start_index >= s.start_index &&
        risk.start_index < s.end_index
      )

      if (!segment) return

      const segmentEl = contractContentRef.value.querySelector(`[data-segment-id="${segment.id}"]`)
      if (!segmentEl) return

      const segmentRect = segmentEl.getBoundingClientRect()
      const segmentY = segmentRect.top + segmentRect.height / 2 - svgRect.top

      const startX = 0
      const endX = svgRect.width
      const midX = svgRect.width / 2

      const path = `M ${startX} ${segmentY} C ${midX} ${segmentY}, ${midX} ${riskY}, ${endX} ${riskY}`

      const color = {
        critical: '#f56c6c',
        high: '#e6a23c',
        medium: '#f56c6c',
        low: '#909399'
      }[risk.risk_level] || '#409eff'

      connections.push({
        id: riskId,
        path,
        color,
        active: riskId === selectedRiskId.value || riskId === hoveredRiskId.value
      })
    })

    activeConnections.value = connections
  })
}

function goBack() {
  contractStore.clearAll()
  router.push('/')
}

function exportReport() {
  ElMessage.info('报告导出功能开发中...')
}

let resizeObserver = null

onMounted(async () => {
  const taskId = route.params.taskId
  if (taskId && (!contractStore.fullText || contractStore.currentTaskId !== taskId)) {
    contractStore.currentTaskId = taskId
    await contractStore.fetchTaskResult()
  }

  await nextTick()
  updateConnections()

  resizeObserver = new ResizeObserver(() => {
    updateConnections()
  })

  if (connectionLayerRef.value) {
    resizeObserver.observe(connectionLayerRef.value)
  }
  if (contractContentRef.value) {
    contractContentRef.value.addEventListener('scroll', updateConnections)
  }
})

onUnmounted(() => {
  if (resizeObserver) {
    resizeObserver.disconnect()
  }
  if (contractContentRef.value) {
    contractContentRef.value.removeEventListener('scroll', updateConnections)
  }
})

watch([risks, segments], () => {
  nextTick(() => {
    updateConnections()
  })
}, { deep: true })
</script>

<style scoped>
.review-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: #f5f7fa;
  overflow: hidden;
}

.review-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 24px;
  background: white;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 100;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.page-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #303133;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.risk-stats {
  display: flex;
  gap: 8px;
}

.risk-badge {
  margin-left: 8px;
}

.edit-hint {
  margin-left: auto;
}

.review-body {
  flex: 1;
  display: flex;
  overflow: hidden;
  position: relative;
}

.panel {
  display: flex;
  flex-direction: column;
  background: white;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  overflow: hidden;
}

.left-panel {
  flex: 1;
  margin: 16px 8px 16px 16px;
}

.right-panel {
  width: 500px;
  margin: 16px 16px 16px 8px;
}

.panel-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 16px 20px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
  background: #fafafa;
  border-bottom: 1px solid #ebeef5;
}

.panel-content {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.contract-text {
  line-height: 2;
  font-size: 15px;
  color: #303133;
}

.contract-text p {
  margin: 0 0 16px 0;
  padding: 12px 16px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s ease;
  position: relative;
}

.contract-text p:hover {
  background: #ecf5ff;
}

.contract-text p.has-risk {
  border-left: 4px solid #f56c6c;
  background: #fef0f0;
}

.contract-text p.has-risk.edited {
  border-left-color: #67c23a;
  background: #f0f9eb;
}

.contract-text p.has-risk-4 {
  border-left-color: #f56c6c;
  background: #fef0f0;
}

.contract-text p.has-risk-3 {
  border-left-color: #e6a23c;
  background: #fdf6ec;
}

.contract-text p.has-risk-2 {
  border-left-color: #f56c6c;
  background: #fef0f0;
}

.contract-text p.has-risk-1 {
  border-left-color: #909399;
  background: #f4f4f5;
}

.contract-text p.hovered {
  background: #d9ecff !important;
  box-shadow: 0 0 0 2px #409eff;
}

.contract-text p.selected {
  background: #ecf5ff !important;
  box-shadow: 0 0 0 2px #409eff;
}

.line-number {
  display: inline-block;
  width: 36px;
  color: #c0c4cc;
  font-size: 13px;
  margin-right: 12px;
  user-select: none;
}

.risk-highlight {
  background: linear-gradient(120deg, #ffe9e9 0%, #ffd5d5 100%);
  border-radius: 3px;
  padding: 2px 4px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.risk-highlight:hover {
  background: linear-gradient(120deg, #ffd5d5 0%, #ffb8b8 100%);
}

.risk-highlight.risk-edited {
  background: linear-gradient(120deg, #f0f9eb 0%, #d4edda 100%);
}

.highlight-risk-critical,
.highlight-risk-high {
  background: linear-gradient(120deg, #fef0f0 0%, #fde2e2 100%);
}

.highlight-risk-medium {
  background: linear-gradient(120deg, #fdf6ec 0%, #faecd8 100%);
}

.highlight-risk-low {
  background: linear-gradient(120deg, #f4f4f5 0%, #e9e9eb 100%);
}

.connection-layer {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  pointer-events: none;
  z-index: 10;
}

.connection-svg {
  width: 100%;
  height: 100%;
}

.connection-path {
  opacity: 0;
  transition: opacity 0.2s ease;
  pointer-events: none;
}

.connection-path.active {
  opacity: 0.8;
}

.risk-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.risk-item {
  padding: 16px;
  border-radius: 8px;
  border: 1px solid #ebeef5;
  cursor: pointer;
  transition: all 0.2s ease;
}

.risk-item:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  transform: translateX(-4px);
}

.risk-item.selected {
  border-color: #409eff;
  background: #ecf5ff;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.2);
}

.risk-item.hovered {
  border-color: #409eff;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.15);
}

.risk-critical {
  border-left: 4px solid #f56c6c;
}

.risk-high {
  border-left: 4px solid #f56c6c;
}

.risk-medium {
  border-left: 4px solid #e6a23c;
}

.risk-low {
  border-left: 4px solid #909399;
}

.risk-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.risk-type {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.risk-clause {
  font-size: 14px;
  color: #606266;
  line-height: 1.6;
  margin-bottom: 12px;
  padding: 12px;
  background: #fafafa;
  border-radius: 4px;
  font-family: 'SF Mono', Monaco, monospace;
  cursor: text;
  user-select: text;
  transition: all 0.2s ease;
  border: 1px solid transparent;
}

.risk-clause:hover {
  background: #f0f9eb;
  border-color: #67c23a;
}

.clause-edit-textarea {
  width: 100%;
  min-height: 100px;
  padding: 12px;
  border: 2px solid #409eff;
  border-radius: 4px;
  font-family: 'SF Mono', Monaco, monospace;
  font-size: 14px;
  line-height: 1.6;
  resize: vertical;
  outline: none;
  box-sizing: border-box;
}

.clause-edit-textarea:focus {
  box-shadow: 0 0 0 3px rgba(64, 158, 255, 0.2);
}

.edit-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.risk-description,
.risk-suggestion,
.risk-matched {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  line-height: 1.6;
  margin-top: 8px;
}

.risk-description {
  color: #f56c6c;
}

.risk-suggestion {
  color: #67c23a;
}

.risk-matched {
  color: #909399;
  font-size: 12px;
  padding-top: 8px;
  border-top: 1px dashed #ebeef5;
}

.risk-detail .detail-section {
  margin-bottom: 24px;
}

.risk-detail h4 {
  font-size: 14px;
  color: #909399;
  margin-bottom: 8px;
}

.risk-detail p {
  color: #303133;
  line-height: 1.8;
  margin: 0;
}

.clause-box,
.suggestion-box,
.knowledge-box {
  padding: 12px 16px;
  border-radius: 6px;
  line-height: 1.8;
}

.clause-box {
  background: #fafafa;
  font-family: 'SF Mono', Monaco, monospace;
  font-size: 13px;
  color: #606266;
}

.suggestion-box {
  background: #f0f9eb;
  color: #67c23a;
  border: 1px solid #e1f3d8;
}

.knowledge-box {
  background: #ecf5ff;
  color: #409eff;
  border: 1px solid #d9ecff;
}

.edit-section {
  padding-top: 16px;
  border-top: 1px solid #ebeef5;
}

@media (max-width: 1200px) {
  .right-panel {
    width: 400px;
  }
}

@media (max-width: 992px) {
  .review-body {
    flex-direction: column;
  }

  .left-panel,
  .right-panel {
    margin: 8px;
    width: auto;
    flex: 1;
    min-height: 300px;
  }

  .connection-layer {
    display: none;
  }
}
</style>
