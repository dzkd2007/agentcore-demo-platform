# AgentCore + A2A/ACP Demo 项目规划

## 项目概述
- 项目目录: `agentcoretest/`
- 目标: 在 AWS 账号上创建 AgentCore demo 环境，支持 A2A 和 ACP 协议
- 技术栈: Strands Agents SDK (Python), Amazon Bedrock AgentCore Runtime
- 部署目标: AWS Bedrock AgentCore (Serverless Runtime)

## 技术背景
- A2A (Agent-to-Agent): Google 主导的开放协议，Strands SDK 原生支持
- ACP (Agent Communication Protocol): BeeAI/IBM 推出的协议，需额外集成
- AgentCore Runtime: AWS 无服务器 Agent 运行时，支持 A2A/MCP 等协议
- Strands Agents: 用于构建 Agent 的 SDK，支持 A2A Server/Client

## 已确认信息

### 前端 (Web Portal)
- CloudFront 托管静态页面
- 布局:
  - 左侧边栏: Agent 列表选择 + Eval 按钮 + 底部监控入口图标
  - 中间主区域: 聊天窗口，支持多 Tab（每个 Tab = 一个 session），支持新建 session
  - 右侧边栏: 当前 Agent 的 Memory 展示
- 视图切换:
  - 聊天视图: 三栏布局 (左侧边栏 + 中间聊天 + 右侧 Memory)
  - Eval 视图: 两栏布局 (左侧边栏 + 右侧全宽 Eval 页面, Memory 隐藏)
  - 监控视图: 两栏布局 (左侧边栏 + 右侧全宽监控 Dashboard)
  - Policy 视图: 两栏布局 (左侧边栏 + 右侧全宽 Policy 编辑页)
- 导航方式:
  - 点击左侧 Agent 名称 → 回到三栏聊天视图
  - 点击 Eval 按钮 → 切换到 Eval 视图 (toggle, 再点回到聊天)
  - 点击监控图标 → 切换到监控视图
- 监控页面 (两栏: 左侧边栏 + 右侧全宽):
  - 上半部分 Dashboard:
    - 顶部: 时间范围选择器 (1h / 6h / 24h / 7d)
    - 每个 Agent 一行卡片组，横向排列指标:
      - 总调用次数
      - Token 用量 (input / output 分开)
      - 平均响应延迟
      - 错误率
  - 下半部分 Log:
    - 筛选栏: Agent 下拉、Session ID 输入、独立时间范围、日志级别过滤 (INFO/WARN/ERROR)
    - 手动刷新按钮
    - 表格: 时间、Agent、session ID、级别、消息摘要
    - 点击某行打开详情侧面板
- Policy 页面 (两栏: 左侧边栏 + 右侧全宽):
  - 入口: 左侧边栏 Policy 按钮 (和监控、Eval 并列)
  - 呈现方式与 Eval/监控一致，返回方式一致
  - 顶部 Tab 切换 (三个 Tab):
    - Tab 1 — Policy 编辑:
      - 顶部: Gateway 选择下拉 (选择要编辑哪个 Gateway 的 Policy)
      - 左列: 预设模板列表 + 自然语言输入框 + "生成 Cedar" 按钮
      - 右列: Monaco Editor 显示 Cedar 代码 (可手动编辑)
      - 底部: "保存并生效" 按钮
    - Tab 2 — Policy 列表:
      - 表格: Policy 名称、关联 Gateway、状态 (active/inactive)、创建时间
      - 操作: 编辑 (跳转 Tab 1 并加载)、删除、启用/禁用
    - Tab 3 — Guardrail 管理 (上下分区):
      - 上半部分 — Guardrail 配置/创建区:
        - 左列: 已有 Guardrail 列表 (可选择) + "新建 Guardrail" 按钮
        - 右列: 选中时展示详情 / 新建时展示空白表单:
          - 名称 (必填) + 描述
          - 内容过滤: 6 类别 (仇恨/暴力/色情/侮辱/不当行为/提示攻击)，各有 input/output 强度下拉 (NONE/LOW/MEDIUM/HIGH)
          - 拒绝主题: 动态添加，每个填名称 + 描述
          - 词语过滤: 文本框输入屏蔽词 + 脏话过滤开关
          - PII 过滤: 常用类型勾选 (姓名/电话/邮箱/地址/信用卡等) + 动作选择 (BLOCK/ANONYMIZE)
          - 上下文接地: 开关 + 阈值滑块
          - 拦截提示消息: input 被拦截消息 + output 被拦截消息 (必填)
          - 高级参数 (自定义正则、自动推理) 不在 UI 展示，API 调用时跳过
        - 底部: "保存 Guardrail" 按钮
      - 下半部分 — Session Guardrail 绑定区:
        - Agent 选择下拉 (默认 Knowledge Chat Agent)
        - 表格: 活跃 session 列表 (session ID、创建时间、当前 Guardrail、操作)
        - 操作: 下拉选择 Guardrail / 取消绑定
        - 支持设置默认 Guardrail (新建 session 自动绑定)

### Agent 设计
- Agent 1: 知识库 Agent（RAG）
- Agent 2: 电商订单处理 Agent
- 每个 session 有独立的 memory 和 trace

### 数据库
- DynamoDB: 电商订单 mock 数据

### 架构原则
- 全无服务器架构（Serverless），不用时尽量降低成本
- 静态页面: S3 + CloudFront
- 网络安全: CloudFront 为唯一公网入口，其余服务均在私有网络
  - API Gateway: Regional 类型 + WAF + Cognito Auth，限制只接受 CloudFront 请求
  - Lambda: 部署在 VPC 私有子网
  - VPC Endpoints (PrivateLink):
    - AgentCore Runtime
    - AgentCore Gateway
    - Bedrock
    - CloudWatch
    - OpenSearch Serverless
  - VPC Gateway Endpoints:
    - DynamoDB
    - S3
  - NAT Gateway: 仅用于 AgentCore 控制面 API (低频操作: 部署、Policy 更新等)
  - 注意: AgentCore 控制面 API 目前不支持 PrivateLink

## 待确认事项

### 1. 前端技术栈 ✅
- React + Vite (构建快，生态好)
- Ant Design (组件库，省 UI 开发时间)
- Recharts (图表: 趋势图、Dashboard)
- Monaco Editor (Cedar 代码编辑器 + Agent 代码展示)
- AWS Amplify Auth (Cognito 集成)

### 2. 知识库 Agent (Agent 1) 细节 ✅
- 名称: Knowledge Chat Agent
- 功能: 三合一 — 普通聊天 + 知识库 RAG 检索 + 文档上传导入
- 部署: AgentCore Runtime (非 A2A)
- 协议: 直接通过 Lambda 网关调用，不暴露 A2A 接口
- 知识库后端: Bedrock Knowledge Base (托管 S3 + OpenSearch Serverless + Embedding)
- Tools:
  - search_knowledge_base: 调用 Bedrock KB Retrieve API 检索相关文档 (部署在 AgentCore Runtime 或 Gateway 上)
  - upload_document: 接收用户上传的文档，存入 S3，触发 KB 同步 (部署在 AgentCore Runtime 或 Gateway 上)
- 前端支持: 聊天界面支持文件上传按钮，上传文档到后台知识库
- 认证/权限: IAM Role 访问 Bedrock KB / S3，用户通过 Cognito 鉴权
- Guardrail:
  - 模型调用阶段集成 Bedrock Guardrails 进行内容过滤
  - 按 session 粒度切换 Guardrail (通过 BedrockModel.update_config() 动态设置)
  - CDK 预创建若干 Guardrail (内容安全过滤、PII 过滤、自定义拒绝主题等)
- Mock 数据: 预置几篇 demo 文档到 S3

### 3. 电商订单 Agent (Agent 2) 细节 ✅
- 名称: E-Commerce Order Agent
- 部署: AgentCore Runtime (非 A2A)
- 协议: Agent 通过 MCP 协议连接 AgentCore Gateway
- 认证:
  - Inbound (Agent → Gateway): OAuth 2LO (client credentials) + Cognito
  - Outbound (Gateway → Lambda): IAM Role
- Tools (每个 tool 一个独立 Lambda, 另加 AgentCore Browser):
  - query_products: 查询/搜索商品列表
  - get_product_detail: 获取单个商品详情(含规格参数)
  - query_orders: 查询订单(按订单号/用户名)
  - create_order: 创建订单(扣减库存)
  - update_order_status: 更新订单状态
  - cancel_order: 取消订单(恢复库存)
  - create_product: 创建新商品条目到 products 表 (用于将 web_browser 搜索到的商品信息写入数据库)
  - web_browser: AgentCore Browser 内置工具 (托管 Chrome, 浏览网页获取商品信息等)
    - Live View: 右侧 Memory 面板临时替换为 DCV Live View (AWS DCV Web Client SDK)
    - 连接方式: Lambda 生成 SigV4 presigned URL → 前端 DCV Web Client 直连 AWS 公网 endpoint (网络例外)
    - Session 结束后自动恢复 Memory 面板
- 架构:
  ```
  Agent (AgentCore Runtime)
    ↓ MCP 协议
  AgentCore Gateway (OAuth 2LO + Cognito)
    ↓ IAM
  Lambda Functions (6个, 每个 tool 一个)
    ↓
  DynamoDB (products + orders 表)
  ```
- DynamoDB 表设计:
  - products 表 (商品):
    - product_id (商品ID, PK)
    - name (商品名, 如 iPhone 16 Pro, Galaxy S25 Ultra 等)
    - manufacturer (制造商, 如 Apple, Samsung, Sony 等)
    - price (价格, 单位: 元)
    - stock (库存数量, 通过 web_browser 创建时用随机正整数填入)
    - specs (参数规格, Map 类型, 如 {屏幕: "6.7寸", 存储: "256GB", 芯片: "A18 Pro", 颜色: "黑色钛金属"})
    - category (分类: 手机/耳机/笔记本/平板/配件等)
    - description (商品描述)
    - source (来源: mock / amazon_search)
    - source_url (Amazon 商品链接, amazon_search 来源时填入)
    - image_url (商品图片链接)
  - orders 表 (订单):
    - order_id (订单号, PK)
    - user_name (用户名)
    - items (商品列表: [{product_id, quantity, unit_price}])
    - total_amount (总金额)
    - status (pending / paid / shipped / delivered / cancelled)
    - created_at (创建时间)
    - updated_at (更新时间)
- Mock 商品数据: 数码 3C 产品 (手机、耳机、笔记本、平板、充电器等)
- AgentCore Policy (Cedar):
  - Gateway 关联 Policy Engine，所有 tool 调用经过 Cedar policy 评估
  - 支持基于用户身份 (OAuth claims) 和 tool 输入参数的细粒度控制
  - 示例 policy:
    - 限制某用户只能查询不能下单
    - 限制单笔订单金额上限
    - 禁止特定用户取消订单
  - Web Portal 集成:
    - 前端提供 Policy 编辑页面
    - Cedar 语法编辑器 + 自然语言输入框 (AgentCore 自动转 Cedar)
    - 预设模板可选 (如: 只读权限、禁止取消订单、限制订单金额等)，用户选择后可微调
    - 通过 Lambda → AgentCore Policy API 实时创建/更新/删除 policy
    - 修改后立即 enforce，无需重启

### 4. Agent Builder Agent (Agent 3) 细节 ✅
- 名称: Agent Builder (Orchestrator)
- 功能: 用户通过对话描述需求 → 自动生成 Strands Agent 代码 → 一键部署到 AgentCore → 自动出现在左侧边栏
- 部署: AgentCore Runtime
- 协议: A2A (Orchestrator 通过 A2A 协调子 Agent)
- 架构:
  ```
  用户对话
    ↓
  Agent Builder (Orchestrator, A2A Client)
    ↓ A2A 协议
  ┌─────────────────────────────────────────────┐
  │  子 Agent (均为 A2A Server, AgentCore Runtime) │
  │                                               │
  │  ① Requirements Agent                        │
  │     分析用户需求，提取功能点/tools/数据源       │
  │                                               │
  │  ② Code Generator Agent                      │
  │     根据需求生成 Strands Agent Python 代码     │
  │                                               │
  │  ③ Tool Designer Agent                       │
  │     设计和生成 tool 代码 (Lambda 函数等)        │
  │                                               │
  │  ④ Reviewer Agent                            │
  │     审查代码质量和安全性                        │
  │                                               │
  │  ⑤ Deployment Agent                          │
  │     将生成的代码部署到 AgentCore Runtime        │
  │     注册到 demo 平台的 Agent 列表              │
  └─────────────────────────────────────────────┘
  ```
- 子 Agent 详情:
  - Requirements Agent: 分析自然语言需求 → 输出结构化需求文档 (JSON)
  - Code Generator Agent: 接收需求文档 → 生成 Strands Agent 主代码
  - Tool Designer Agent: 接收需求中的 tool 描述 → 生成 tool 实现代码
  - Reviewer Agent: 接收所有代码 → 审查质量/安全 → 输出审查报告和修改建议
  - Deployment Agent: 接收最终代码 → 部署到 AgentCore Runtime → 注册到平台
- 前端交互流程:
  1. 用户在聊天窗口描述需要什么 Agent
  2. Orchestrator 协调子 Agent 生成代码
  3. 聊天窗口展示生成的代码 + "部署" 按钮
  4. 用户点击部署 → Deployment Agent 执行部署
  5. 部署完成后，新 Agent 自动出现在左侧边栏
  6. 用户可以立即切换到新 Agent 开始对话
- 认证/权限: Orchestrator 和子 Agent 之间通过 A2A 通信，部署操作需要 IAM 权限
- Agent 注册表: DynamoDB 表存储所有 Agent 的元数据 (名称、描述、endpoint、状态等)
  - 包含预置 Agent (知识库/电商/Builder) + 动态创建的 Agent
  - 左侧边栏从此表读取 Agent 列表
- Tool 部署:
  - Tool Designer Agent 有权限创建 AgentCore Gateway
  - 每个新创建的 Agent 对应一个新的 Gateway
  - Tools 注册在该 Agent 专属的 Gateway 上
  - Tool 实现方式: Lambda 或 AgentCore MCP mode 均可

### 5. 后端 API 层 ✅
- 方案: 混合架构 (方案 C)
  - 前端 → API Gateway → Lambda (网关层)
  - Lambda 内部通过 A2A 协议调用 AgentCore Runtime 上的 Agent
  - Agent 之间也通过 A2A 协议互相发现和通信
  - AgentCore Runtime 托管所有 Agent

### 6. Memory 实现 ✅
- AgentCore Memory Service (AWS 托管)
- 每个 session 独立 memory
- Strands SDK 原生集成 (AgentCoreMemorySessionManager)

### 7. 监控数据存储 ✅
- CloudWatch (调用指标 + Logs)
- 原生和 Lambda / AgentCore 集成，零额外开发
- 前端通过 Lambda 查询 CloudWatch 获取统计和日志

### 8. 认证 ✅
- Amazon Cognito 简单登录
- 用户概念，区分不同用户的 session
- API Gateway 通过 Cognito Authorizer 鉴权
- 默认用户:
  - admin: 全部权限（使用 Agent、调整 Policy、查看 Eval、查看监控）
  - user: 仅使用全部三个 Agent 的权限，无 Policy/Eval/监控权限
- Cognito 用户组: admin 组、user 组
- 前端根据角色动态显示/隐藏 Policy、Eval、监控按钮
- 后端 Lambda 验证用户组权限，非 admin 返回 403

### 9. 开发语言 ✅
- 后端: Python (Strands Agents SDK)
- 前端: 纯 HTML + Vanilla JS + CSS

### 10. IaC ✅
- AWS CDK (Python)

### 11. Bedrock 模型 ✅
- Claude Sonnet 4 (或用户指定的最新 Claude 版本)
- 通过 Bedrock 调用

### 12. AWS Region ✅
- us-east-1 (Virginia)

### 13. AgentCore Evaluation ✅
- 所有 Agent 均集成 AgentCore Evaluations
- 评估模式:
  - Online Evaluation: 持续监控生产流量，按比例采样评估
  - On-demand Evaluation: 按需评估特定 session/trace
- 内置评估器: 正确性、相关性、安全性、指令遵循、一致性、延迟等 (13个)
- 配置通过 API 实时下发生效
- 前端 Eval 页面:
  - 入口: 左侧边栏 Eval 按钮
  - 布局: 左侧边栏不变，右侧为全宽页面 (memory 面板隐藏)
  - 上下分区:
    - 上半部分 — 配置区 (左右两列):
      - 左列: Online Evaluation 配置
        - 启用/禁用开关
        - 采样比例滑块 (0.01% ~ 100%)
        - 评估器多选列表 (内置 + 自定义)
        - "保存配置" 按钮 → API 实时生效
      - 右列: On-demand Evaluation
        - 输入框: trace ID 或 session ID
        - 评估器选择
        - "运行评估" 按钮 → 异步返回结果
      - 底部一行: 自定义评估器管理
        - 已有评估器列表
        - "新建评估器" 按钮 (弹窗配置 prompt、评分标准)
    - 下半部分 — 结果展示区:
      - 顶部: 得分概览卡片 (每个维度一个, 平均分 + 趋势箭头)
      - 中间: 得分趋势折线图 (X轴时间, Y轴得分, 可按维度筛选)
      - 底部: Session 评估明细表
        - 列: session ID、时间、各维度得分、总分
        - 支持排序 (按分数高低)、筛选 (低分优先)
        - 点击展开详情 (输入、输出、评估理由)
- 依赖: CloudWatch Transaction Search (OpenTelemetry traces)
