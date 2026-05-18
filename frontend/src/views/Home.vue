<template>
  <div class="home-page">
    <div class="hero-section">
      <div class="hero-content">
        <h1 class="title">AI 合同合规审查平台</h1>
        <p class="subtitle">智能识别合同风险，提升合规审查效率</p>
      </div>
    </div>

    <div class="upload-section">
      <el-card class="upload-card">
        <template #header>
          <div class="card-header">
            <el-icon><Document /></el-icon>
            <span>上传合同文件</span>
          </div>
        </template>

        <el-upload
          class="upload-dragger"
          drag
          :auto-upload="false"
          :on-change="handleFileChange"
          :limit="1"
          :file-list="fileList"
          accept=".pdf,.docx,.doc,.txt"
        >
          <el-icon class="upload-icon"><UploadFilled /></el-icon>
          <div class="el-upload__text">
            将文件拖到此处，或<em>点击上传</em>
          </div>
          <template #tip>
            <div class="el-upload__tip">
              支持 PDF、Word、TXT 格式，单个文件不超过 50MB
            </div>
          </template>
        </el-upload>

        <div class="demo-section">
          <el-divider>或</el-divider>
          <el-button type="success" @click="useDemoContract" :loading="loading">
            <el-icon><MagicStick /></el-icon>
            使用示例合同
          </el-button>
        </div>

        <div v-if="isAnalyzing" class="progress-section">
          <el-progress
            :percentage="taskProgress"
            :status="taskStatus === 'failed' ? 'exception' : taskStatus === 'finished' ? 'success' : undefined"
          />
          <p class="progress-text">{{ taskMessage }}</p>
        </div>
      </el-card>
    </div>

    <div class="features-section">
      <el-row :gutter="24">
        <el-col :span="8">
          <div class="feature-item">
            <el-icon class="feature-icon"><Search /></el-icon>
            <h3>智能条款提取</h3>
            <p>基于大语言模型自动提取合同关键条款要素</p>
          </div>
        </el-col>
        <el-col :span="8">
          <div class="feature-item">
            <el-icon class="feature-icon"><Warning /></el-icon>
            <h3>风险自动识别</h3>
            <p>对比合规知识库，自动识别潜在的合规风险点</p>
          </div>
        </el-col>
        <el-col :span="8">
          <div class="feature-item">
            <el-icon class="feature-icon"><DataLine /></el-icon>
            <h3>可视化对比</h3>
            <p>多栏对比展示，风险条款与原文高亮连线</p>
          </div>
        </el-col>
      </el-row>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useContractStore } from '@/stores/contract'

const router = useRouter()
const contractStore = useContractStore()

const fileList = ref([])
const loading = ref(false)

const isAnalyzing = contractStore.isAnalyzing
const taskProgress = contractStore.taskProgress
const taskMessage = contractStore.taskMessage
const taskStatus = contractStore.taskStatus

let pollTimer = null

function startPolling() {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    await contractStore.fetchTaskStatus()
    if (taskStatus.value === 'finished' || taskStatus.value === 'failed') {
      stopPolling()
      if (taskStatus.value === 'finished') {
        router.push(`/review/${contractStore.currentTaskId}`)
      }
    }
  }, 1000)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function handleFileChange(uploadFile) {
  loading.value = true
  try {
    const file = uploadFile.raw
    if (!file) return

    const maxSize = 50 * 1024 * 1024
    if (file.size > maxSize) {
      ElMessage.error('文件大小不能超过 50MB')
      fileList.value = []
      loading.value = false
      return
    }

    await contractStore.uploadFile(file)
    ElMessage.success('文件上传成功，开始分析')
    startPolling()
  } catch (e) {
    console.error('Upload error:', e)
    fileList.value = []
  } finally {
    loading.value = false
  }
}

async function useDemoContract() {
  loading.value = true
  try {
    const content = await contractStore.loadSampleContract()
    const blob = new Blob([content], { type: 'text/plain' })
    const file = new File([blob], '示例合同.txt', { type: 'text/plain' })

    await contractStore.uploadFile(file)
    ElMessage.success('示例合同加载成功，开始分析')
    startPolling()
  } catch (e) {
    console.error('Demo error:', e)
    ElMessage.error('加载示例合同失败')
  } finally {
    loading.value = false
  }
}

watch(taskStatus, (newStatus) => {
  if (newStatus === 'finished') {
    router.push(`/review/${contractStore.currentTaskId}`)
  }
})

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.home-page {
  min-height: 100%;
  padding: 40px 20px;
}

.hero-section {
  text-align: center;
  margin-bottom: 40px;
  color: white;
}

.title {
  font-size: 48px;
  font-weight: 700;
  margin-bottom: 16px;
  text-shadow: 2px 2px 4px rgba(0, 0, 0, 0.2);
}

.subtitle {
  font-size: 20px;
  opacity: 0.9;
}

.upload-section {
  max-width: 800px;
  margin: 0 auto 60px;
}

.upload-card {
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.15);
  border-radius: 12px;
}

.card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 600;
}

.upload-dragger {
  width: 100%;
}

.upload-icon {
  font-size: 67px;
  color: #409eff;
  margin: 20px 0 16px;
}

.el-upload__text em {
  color: #409eff;
  font-style: normal;
}

.el-upload__tip {
  color: #909399;
  margin-top: 7px;
  font-size: 12px;
}

.demo-section {
  text-align: center;
  margin-top: 20px;
}

.progress-section {
  margin-top: 24px;
  padding: 20px;
  background: #f5f7fa;
  border-radius: 8px;
}

.progress-text {
  margin: 12px 0 0;
  color: #606266;
  font-size: 14px;
}

.features-section {
  max-width: 1200px;
  margin: 0 auto;
}

.feature-item {
  background: rgba(255, 255, 255, 0.95);
  padding: 40px 24px;
  border-radius: 12px;
  text-align: center;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
  transition: transform 0.3s ease;
}

.feature-item:hover {
  transform: translateY(-5px);
}

.feature-icon {
  font-size: 48px;
  color: #667eea;
  margin-bottom: 16px;
}

.feature-item h3 {
  font-size: 20px;
  margin-bottom: 12px;
  color: #303133;
}

.feature-item p {
  color: #606266;
  line-height: 1.6;
}
</style>
