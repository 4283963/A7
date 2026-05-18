# AI 合同合规审查平台

一个基于大语言模型的智能合同合规审查平台，支持 PDF/Word 合同上传、智能条款提取、风险自动识别和可视化对比分析。

## 项目架构

```
A7/
├── backend/                    # 后端服务 (Python + FastAPI)
│   ├── app/
│   │   ├── main.py            # FastAPI 主入口
│   │   ├── config.py          # 配置管理
│   │   ├── schemas.py         # 数据模型定义
│   │   ├── redis_client.py    # Redis 状态管理
│   │   ├── agent_orchestrator.py  # Agent 编排器
│   │   ├── text_extractor.py  # 文本提取器 (PDF/Word/TXT)
│   │   ├── llm_analyzer.py    # LLM 分析器 (LangChain)
│   │   └── knowledge_base.py  # 合规知识库
│   ├── data/                  # 数据目录
│   ├── requirements.txt       # Python 依赖
│   └── .env.example           # 环境变量示例
├── frontend/                   # 前端应用 (Vue3 + Pinia)
│   ├── src/
│   │   ├── views/
│   │   │   ├── Home.vue       # 首页 - 文件上传
│   │   │   └── Review.vue     # 审查页 - 多栏对比
│   │   ├── stores/
│   │   │   └── contract.js    # Pinia 状态管理
│   │   ├── router/            # 路由配置
│   │   ├── utils/             # 工具函数
│   │   └── assets/            # 静态资源
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## 核心功能

### 后端 (Agent 编排)

1. **多阶段 Agent 工作流**
   - 阶段一：文本提取 (OCR/PDF/DocX 解析)
   - 阶段二：LLM 条款要素提取 (LangChain)
   - 阶段三：合规知识库对比 (向量检索)

2. **异步状态管理**
   - Redis 存储任务执行状态
   - 进度追踪 (0-100%)
   - 状态枚举：pending → extracting → analyzing → comparing → finished

3. **异常捕获与断路器机制**
   - **重试机制 (Tenacity)**: LLM API 调用失败时自动重试，指数退避策略
   - **超时控制**: 60秒超时保护，防止进程阻塞
   - **断路器 (Circuit Breaker)**: 连续失败3次后熔断60秒，保护下游服务
   - **降级策略**: LLM 不可用时自动降级到关键词匹配模式
   - **全局异常处理**: 所有异常返回 HTTP 200 + 错误码，避免 502 错误
   - **统一响应格式**: `{ success, code, message, data, timestamp }`

3. **API 接口**
   - `POST /api/upload` - 文件上传
   - `GET /api/tasks/{taskId}/status` - 状态查询
   - `GET /api/tasks/{taskId}/result` - 获取结果
   - `GET /api/tasks/{taskId}/risks` - 获取风险项
   - `PATCH /api/contract/clause` - 法务人工修正条款
   - `PATCH /api/contract/risk` - 更新风险解决状态
   - `GET /api/contracts/{taskId}` - 获取合同详情（含修正历史）
   - `GET /api/clauses/{clauseId}` - 获取条款详情

### 前端 (合规看板)

1. **文件上传页**
   - 拖拽上传支持
   - 实时进度条显示
   - 示例合同一键体验

2. **多栏对比审查页**
   - 左侧：原始合同文本，风险条款高亮
   - 右侧：风险分析列表，等级标签
   - SVG 贝塞尔曲线连线，锚点交互
   - 鼠标悬停/点击双向联动

3. **风险详情抽屉**
   - 风险等级、类型、描述
   - 修改建议、匹配规则

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + Pinia + Vue Router + Element Plus + Vite |
| 后端 | Python 3.10+ + FastAPI + LangChain |
| 数据库 | Redis (状态存储) + SQLite/MySQL (持久化) |
| 向量检索 | Chroma DB (向量数据库) |
| LLM | OpenAI GPT-4o-mini (可配置) |

## 快速开始

### 前置要求

- Python 3.10+
- Node.js 18+
- Redis 6+

### 1. 启动 Redis

```bash
# macOS
brew install redis
redis-server

# 或使用 Docker
docker run -d -p 6379:6379 redis
```

### 2. 启动后端服务

```bash
cd backend

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入 OPENAI_API_KEY (可选，不填使用 Mock 模式)

# 启动服务
uvicorn app.main:app --reload --port 8000
```

后端 API 文档：http://localhost:8000/docs

### 3. 启动前端服务

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

访问：http://localhost:5173

## 使用流程

1. 打开首页 http://localhost:5173
2. 点击「使用示例合同」快速体验，或上传自己的 PDF/Word/TXT 文件
3. 等待分析完成 (约 5-10 秒)
4. 进入审查页面：
   - 左侧查看合同原文，红色高亮表示风险条款
   - 右侧查看风险分析列表
   - 鼠标悬停在风险项上，会显示连线到原文位置
   - 点击风险项查看详情和修改建议

## Mock 模式

如果没有配置 OpenAI API Key，系统会自动使用 Mock 模式：

- 使用关键词匹配提取条款
- 使用预定义规则生成风险分析
- 分析速度更快，便于演示和开发

## 配置说明

### 后端环境变量 (.env)

```env
# LLM 配置 (可选)
OPENAI_API_KEY=sk-xxx

# Redis 配置
REDIS_HOST=localhost
REDIS_PORT=6379

# 其他配置
VECTOR_DB_PATH=./data/vector_store
UPLOAD_DIR=./data/uploads
LLM_MODEL=gpt-4o-mini
```

### 前端配置

编辑 `frontend/vite.config.js` 修改代理配置：

```javascript
proxy: {
  '/api': {
    target: 'http://localhost:8000',
    changeOrigin: true
  }
}
```

## 项目亮点

1. **Agent 编排架构**：三阶段流水线，可独立扩展每个模块
2. **实时进度追踪**：Redis 异步状态 + 前端轮询，用户体验流畅
3. **可视化交互**：SVG 连线、双向高亮、沉浸式审查体验
4. **Mock 支持**：无需 API Key 即可完整体验所有功能
5. **响应式设计**：适配不同屏幕尺寸

## 生产部署建议

1. 使用 Gunicorn + Nginx 部署后端
2. 配置 Redis 持久化
3. 使用真实向量数据库 (Pinecone/Weaviate) 替换内置关键词匹配
4. 添加用户认证和文件上传安全检查
5. 实现 WebSocket 替代轮询

## License

MIT
