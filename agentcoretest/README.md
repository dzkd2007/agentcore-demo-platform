# AgentCore Demo Platform

基于 AWS Bedrock AgentCore 的全无服务器演示平台，通过 Web Portal 展示 Agent 能力，集成 AgentCore Runtime、Gateway、Memory、Policy、Evaluations 等服务。

## 架构概览

- 前端：React + Vite + Ant Design，托管在 S3 + CloudFront
- 后端：Lambda Gateway（VPC 内）通过 A2A 协议与 AgentCore Runtime 通信
- Agent：Strands Agents SDK (Python)，部署在 AgentCore Runtime
- IaC：CDK (Python)，部署到 us-east-1
- 模型：Claude Sonnet 4 via Bedrock

## 核心 Agent

| Agent | 功能 | Tool 协议 |
|-------|------|-----------|
| E-Commerce Order Agent | 商品查询、订单管理、网页浏览 | MCP Gateway + AgentCore Browser |
| Knowledge Chat Agent | 普通聊天、RAG 知识库检索 | Bedrock KB |
| Agent Builder | A2A Orchestrator，协调 5 个子 Agent 生成新 Agent | A2A + MCP |

## 项目结构

```
agentcoretest/
├── cdk/                    # CDK Stack 定义
│   ├── network_stack.py    # VPC + Endpoints
│   ├── auth_stack.py       # Cognito
│   ├── data_stack.py       # DynamoDB + S3 + OpenSearch + KB
│   ├── api_stack.py        # API Gateway + Lambda Gateway + Tool Lambdas
│   ├── agent_stack.py      # AgentCore Runtime/Gateway/Memory 配置
│   └── frontend_stack.py   # S3 + CloudFront
├── backend/
│   └── lambda_gateway/     # Lambda Gateway 统一入口 + 路由
│       ├── handler.py      # 入口、RBAC、错误处理
│       └── routes/         # chat, memory, policy, eval, monitor, guardrail, deploy
├── backend/tool_lambdas/   # 7 个电商 Tool Lambda
├── runtime_packages/       # AgentCore Runtime 部署包（每个 Agent 独立）
├── frontend/               # React + Vite SPA
│   └── src/components/     # ChatView, MemoryPanel, PolicyView, EvalView, MonitorView 等
├── agents/                 # Agent 工厂模块（本地开发用）
├── scripts/                # 运维脚本（部署、诊断、测试）
└── app.py                  # CDK App 入口
ecommerce_agent_deploy/     # E-Commerce Agent 独立部署目录（agentcore CLI）
```

## 关键修复与改进记录

### Session ID 与 Memory 集成

- **Handler 签名修复**：所有 Runtime handler 从 `def handler(payload, session_id=None, **kwargs)` 改为 `def handler(payload, context=None)`。`BedrockAgentCoreApp._takes_context()` 检查第二个参数名是否为 `context`，旧签名导致 session_id 永远为 None。
- **Memory Session Manager**：使用 `with AgentCoreMemorySessionManager(...) as session_manager` 上下文管理器确保对话消息 flush。配置 `RetrievalConfig` 启用 LTM 检索。
- **Actor ID 动态化**：从 Cognito JWT 提取 username 作为 actor_id（通过 payload 传递），不再硬编码。
- **IAM 权限**：Runtime Role 需要 `bedrock-agentcore:ListEvents/CreateEvent/DeleteEvent/RetrieveMemoryRecords` 等 Memory 权限。

### Memory Namespace Per-Session 隔离

所有 LTM strategy 的 namespace 模板改为包含 `{actorId}/{sessionId}`：
- `preference/{actorId}/{sessionId}`
- `semantic/{actorId}/{sessionId}`
- `summary/{actorId}/{sessionId}`

使用 `scripts/update_memory_namespaces.py` 更新 Memory 配置。

### Web Portal Memory 面板

- 后端 `memory.py` 使用 `bedrock-agentcore` 客户端（非 `bedrock-agent-runtime`）
- Short-term：解析嵌套 JSON payload（`conversational.content.text` 内的 `message.content[].text`），跳过 agent state blob
- Long-term：按 session 查询（`sessionId` 参数），支持 `type` 过滤（summary/preference/semantic）
- Delete：event ID 包含 `#` 字符，前端 `encodeURIComponent`，后端 `unquote` 处理
- 右侧面板可拖动调整宽度（200px-800px）
- 聊天窗口顶部显示 Session ID

### Browser LiveView 集成

- Agent 端添加 `AgentCoreBrowser` 提供 `web_browser` tool
- 后端解析 Agent 响应中的 `browser_session_id`，生成 AWS Console link URL
- 前端 RightPanel 在 liveView 数据存在时切换为 LiveViewPanel

### Monitor Dashboard（指标 + 日志）

- CloudWatch 指标查询：namespace `AWS/Bedrock-AgentCore`，三维度匹配 `Resource`（完整 ARN）、`Operation=InvokeAgentRuntime`、`Name=<runtime_base_name>::DEFAULT`
- Runtime 名称解析：`_runtime_name_from_arn()` 从 ARN 中提取 runtime 名称并剥离 `-<10char_hash>` 后缀
- 指标项：Invocations（调用次数）、Latency（平均延迟）、Errors（错误率）、TokenCount
- 日志查询：动态发现 `/aws/bedrock-agentcore/runtimes/` 前缀下的 log groups，使用 CloudWatch Logs Insights 查询
- 日志支持按 Agent、Session ID、日志级别、时间范围过滤
- 前端 MonitorView：指标卡片 + 日志表格 + 日志详情 Drawer
- Period 设置：使用 `Period=3600`（1 小时粒度），避免过大 period 导致数据丢失

## 部署

### 前置条件

- AWS CLI 配置好 us-east-1 区域的凭证
- Node.js 18+、Python 3.10+、uv
- AgentCore CLI (`@aws/agentcore-cli`)

### CDK 基础设施

```bash
cd agentcoretest
uv sync
uv run cdk deploy --all --require-approval never
```

### Agent Runtime（E-Commerce Agent）

```bash
cd ecommerce_agent_deploy/ecommerceagent
agentcore deploy
```

### 前端

```bash
cd agentcoretest/frontend
npm install && npm run build
cd ..
uv run cdk deploy AgentCoreDemoFrontend --require-approval never
```

### 本地开发

```bash
# 前端 dev server
cd agentcoretest/frontend && npm run dev

# 本地测试 Memory
cd agentcoretest && uv run python scripts/test_memory_local.py

# 本地测试 Session 隔离
cd agentcoretest && uv run python scripts/test_session_isolation.py

# 本地测试 Monitor 指标和日志
cd agentcoretest && uv run python scripts/test_monitor_local.py
```

### CloudFront 缓存刷新

前端部署后需要 invalidate CloudFront 缓存才能看到最新页面：

```bash
aws cloudfront create-invalidation --distribution-id <CLOUDFRONT_DIST_ID> --paths "/*"
```

## 关键资源

| 资源 | 标识 |
|------|------|
| E-Commerce Runtime ARN | `arn:aws:bedrock-agentcore:us-east-1:<ACCOUNT_ID>:runtime/<ECOMMERCE_RUNTIME_ID>` |
| Memory ID | `<MEMORY_ID>` |
| Runtime Role | `<RUNTIME_ROLE>` |
| Agent Registry Table | `agentcoredemodata-agent-registry` |
| CloudFront Distribution | `<CLOUDFRONT_DIST_ID>` |
| API Gateway | `https://<API_GATEWAY_ID>.execute-api.us-east-1.amazonaws.com/prod/` |
| Cognito User Pool | `<COGNITO_USER_POOL_ID>` |

## 诊断

参考 `.kiro/skills/agentcore-debug-diagnostics.md` 中的诊断流程，包括：
- Memory 配置检查、Actor/Session 查询
- Agent Runtime CloudWatch 日志查看
- IAM 权限验证

## 认证

- Cognito User Pool，两个用户组：admin（全部权限）、user（仅 Agent 聊天）
- 前端 Amplify Auth 集成
- Lambda Gateway RBAC 校验 admin-only 路由（`/api/policy`、`/api/eval`、`/api/monitor`、`/api/guardrail`）
- Agent → Gateway 使用 OAuth 2LO (client_credentials) 认证

## 已知注意事项

- CloudWatch 指标有 5-10 分钟延迟，刚发送的对话不会立即出现在 Monitor Dashboard
- Memory namespace 使用 per-session 隔离，跨 session 的 LTM 不共享
- 前端部署后必须做 CloudFront invalidation 才能看到更新
- Runtime handler 签名必须是 `def handler(payload, context=None)`，不能用 `session_id` 参数名
