import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Tabs,
  Input,
  Button,
  Typography,
  Upload,
  Space,
  Tag,
  Tooltip,
  Collapse,
  Spin,
} from 'antd';
import {
  SendOutlined,
  PaperClipOutlined,
  ToolOutlined,
  CodeOutlined,
  RocketOutlined,
} from '@ant-design/icons';
import { useAppState } from '../state/AppContext';
import { apiPost } from '../api/client';
import type { Message, SessionState, ToolCallInfo } from '../types';

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

function generateSessionId(): string {
  // AgentCore Runtime requires runtimeSessionId min length 33
  return `sess-${Date.now()}-${crypto.randomUUID()}`;
}

function generateMessageId(): string {
  return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

/** Renders a single tool call as a collapsible block */
function ToolCallBlock({ tc }: { tc: ToolCallInfo }) {
  const policyColor = tc.policyResult === 'denied' ? 'red' : 'green';
  return (
    <Collapse
      size="small"
      style={{ marginTop: 4 }}
      items={[
        {
          key: tc.toolName,
          label: (
            <Space size={4}>
              <ToolOutlined />
              <Text strong style={{ fontSize: 12 }}>{tc.toolName}</Text>
              {tc.policyResult && (
                <Tag color={policyColor} style={{ fontSize: 10 }}>
                  {tc.policyResult}
                </Tag>
              )}
            </Space>
          ),
          children: (
            <div style={{ fontSize: 12 }}>
              <Text type="secondary">Input:</Text>
              <pre style={{ margin: '4px 0', whiteSpace: 'pre-wrap', fontSize: 11 }}>
                {JSON.stringify(tc.input, null, 2)}
              </pre>
              <Text type="secondary">Output:</Text>
              <pre style={{ margin: '4px 0', whiteSpace: 'pre-wrap', fontSize: 11 }}>
                {JSON.stringify(tc.output, null, 2)}
              </pre>
            </div>
          ),
        },
      ]}
    />
  );
}

/** Code preview block with optional deploy button */
function CodePreviewBlock({
  code,
  language,
  deployable,
  onDeploy,
  deploying,
}: {
  code: string;
  language: string;
  deployable: boolean;
  onDeploy: () => void;
  deploying: boolean;
}) {
  return (
    <div style={{ marginTop: 8 }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 4,
        }}
      >
        <Space size={4}>
          <CodeOutlined />
          <Text type="secondary" style={{ fontSize: 12 }}>{language}</Text>
        </Space>
        {deployable && (
          <Button
            type="primary"
            size="small"
            icon={<RocketOutlined />}
            loading={deploying}
            onClick={onDeploy}
          >
            部署
          </Button>
        )}
      </div>
      <pre
        style={{
          background: '#1e1e1e',
          color: '#d4d4d4',
          padding: 12,
          borderRadius: 6,
          fontSize: 12,
          overflow: 'auto',
          maxHeight: 400,
        }}
      >
        {code}
      </pre>
    </div>
  );
}

/** Single chat message bubble */
function MessageBubble({
  msg,
  onDeploy,
  deploying,
}: {
  msg: Message;
  onDeploy: (code: string) => void;
  deploying: boolean;
}) {
  const isUser = msg.role === 'user';
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: isUser ? 'flex-end' : 'flex-start',
        marginBottom: 12,
        padding: '0 16px',
      }}
    >
      <div
        style={{
          maxWidth: '75%',
          background: isUser ? '#1677ff' : '#f5f5f5',
          color: isUser ? '#fff' : '#000',
          padding: '8px 12px',
          borderRadius: 8,
        }}
      >
        {isUser ? (
          <Paragraph
            style={{
              margin: 0,
              color: 'inherit',
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-word',
            }}
          >
            {msg.content}
          </Paragraph>
        ) : (
          <div style={{ margin: 0, wordBreak: 'break-word' }} className="chat-markdown">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
          </div>
        )}
        {msg.toolCalls?.map((tc, i) => <ToolCallBlock key={i} tc={tc} />)}
        {msg.codePreview && (
          <CodePreviewBlock
            code={msg.codePreview.code}
            language={msg.codePreview.language}
            deployable={msg.codePreview.deployable}
            onDeploy={() => onDeploy(msg.codePreview!.code)}
            deploying={deploying}
          />
        )}
        <Text
          style={{
            fontSize: 10,
            color: isUser ? 'rgba(255,255,255,0.6)' : '#8c8c8c',
            display: 'block',
            textAlign: 'right',
            marginTop: 4,
          }}
        >
          {new Date(msg.timestamp).toLocaleTimeString()}
        </Text>
      </div>
    </div>
  );
}

/** Chat window for a single session */
function ChatWindow({
  session,
  agentId,
  isKnowledgeAgent,
}: {
  session: SessionState | undefined;
  agentId: string;
  isKnowledgeAgent: boolean;
}) {
  const { dispatch } = useAppState();
  const [inputValue, setInputValue] = useState('');
  const [sending, setSending] = useState(false);
  const [deploying, setDeploying] = useState(false);
  const [thinkingSeconds, setThinkingSeconds] = useState(0);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  // Thinking timer
  useEffect(() => {
    if (!sending) {
      setThinkingSeconds(0);
      return;
    }
    setThinkingSeconds(0);
    const timer = setInterval(() => setThinkingSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [sending]);

  const handleSend = async () => {
    if (!inputValue.trim() || !session) return;
    const userMsg: Message = {
      id: generateMessageId(),
      role: 'user',
      content: inputValue.trim(),
      timestamp: new Date().toISOString(),
    };
    dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: userMsg });
    setInputValue('');
    setSending(true);
    setTimeout(scrollToBottom, 50);

    try {
      const res = await apiPost<{
        sessionId: string;
        message: string;
        toolCalls?: ToolCallInfo[];
        liveView?: { presignedUrl: string; sessionId: string };
        codePreview?: { code: string; language: string; deployable: boolean };
      }>('/api/chat', {
        agentId,
        sessionId: session.sessionId,
        message: userMsg.content,
      });

      const assistantMsg: Message = {
        id: generateMessageId(),
        role: 'assistant',
        content: res.message,
        timestamp: new Date().toISOString(),
        toolCalls: res.toolCalls,
        liveView: res.liveView,
        codePreview: res.codePreview,
      };
      dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: assistantMsg });

      // Handle live view
      if (res.liveView) {
        dispatch({
          type: 'SET_LIVE_VIEW',
          sessionId: session.sessionId,
          url: res.liveView.presignedUrl,
          active: true,
        });
      }
    } catch {
      const errMsg: Message = {
        id: generateMessageId(),
        role: 'assistant',
        content: '抱歉，发送消息时出现错误，请重试。',
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: errMsg });
    } finally {
      setSending(false);
      setTimeout(scrollToBottom, 50);
    }
  };

  const handleFileUpload = async (file: File) => {
    if (!session) return false;
    const reader = new FileReader();
    reader.onload = async () => {
      const base64 = (reader.result as string).split(',')[1] ?? '';
      const userMsg: Message = {
        id: generateMessageId(),
        role: 'user',
        content: `[上传文件: ${file.name}]`,
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: userMsg });
      setSending(true);

      try {
        const res = await apiPost<{ sessionId: string; message: string }>('/api/chat', {
          agentId,
          sessionId: session.sessionId,
          message: `请处理上传的文件: ${file.name}`,
          attachments: [{ filename: file.name, content: base64, mimeType: file.type }],
        });
        const assistantMsg: Message = {
          id: generateMessageId(),
          role: 'assistant',
          content: res.message,
          timestamp: new Date().toISOString(),
        };
        dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: assistantMsg });
      } catch {
        const errMsg: Message = {
          id: generateMessageId(),
          role: 'assistant',
          content: '文件上传失败，请重试。',
          timestamp: new Date().toISOString(),
        };
        dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: errMsg });
      } finally {
        setSending(false);
      }
    };
    reader.readAsDataURL(file);
    return false; // prevent default upload
  };

  const handleDeploy = async (code: string) => {
    if (!session) return;
    setDeploying(true);
    try {
      const res = await apiPost<{ message: string }>('/api/deploy', { code });
      const deployMsg: Message = {
        id: generateMessageId(),
        role: 'assistant',
        content: res.message || '部署成功！新 Agent 已添加到列表中。',
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: deployMsg });
      // Refresh agent list
      const { apiGet } = await import('../api/client');
      const agents = await apiGet<import('../types').AgentMeta[]>('/api/agents');
      dispatch({ type: 'SET_AGENTS', agents });
    } catch {
      const errMsg: Message = {
        id: generateMessageId(),
        role: 'assistant',
        content: '部署失败，请重试。',
        timestamp: new Date().toISOString(),
      };
      dispatch({ type: 'ADD_MESSAGE', sessionId: session.sessionId, message: errMsg });
    } finally {
      setDeploying(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const messages = session?.messages ?? [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0 }}>
      {/* Session ID bar */}
      <div style={{
        padding: '4px 16px',
        background: '#fafafa',
        borderBottom: '1px solid #f0f0f0',
        fontSize: 11,
        color: '#8c8c8c',
        fontFamily: 'monospace',
      }}>
        Session: {session?.sessionId ?? '—'}
      </div>
      {/* Messages area */}
      <div style={{ flex: 1, overflow: 'auto', padding: '16px 0', minHeight: 0 }}>
        {messages.length === 0 && (
          <div style={{ textAlign: 'center', padding: 48 }}>
            <Text type="secondary">发送消息开始对话</Text>
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            msg={msg}
            onDeploy={handleDeploy}
            deploying={deploying}
          />
        ))}
        {sending && (
          <div style={{ padding: '0 16px', marginBottom: 12 }}>
            <Spin size="small" />
            <Text type="secondary" style={{ marginLeft: 8, fontSize: 12 }}>
              思考中... {thinkingSeconds}s
            </Text>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input area */}
      <div
        style={{
          padding: '8px 16px 12px',
          borderTop: '1px solid #f0f0f0',
          background: '#fff',
        }}
      >
        <div style={{ display: 'flex', gap: 8, alignItems: 'flex-end' }}>
          {isKnowledgeAgent && (
            <Upload
              beforeUpload={handleFileUpload}
              showUploadList={false}
              accept=".pdf,.txt,.md,.doc,.docx"
            >
              <Tooltip title="上传文档">
                <Button icon={<PaperClipOutlined />} />
              </Tooltip>
            </Upload>
          )}
          <TextArea
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入消息... (Shift+Enter 换行)"
            autoSize={{ minRows: 1, maxRows: 4 }}
            style={{ flex: 1 }}
            disabled={sending}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            onClick={handleSend}
            loading={sending}
            disabled={!inputValue.trim()}
          />
        </div>
      </div>
    </div>
  );
}

/** Main ChatView with tabs */
export function ChatView() {
  const { state, dispatch } = useAppState();
  const { selectedAgentId, sessions, activeSessionId, agents } = state;

  // Get sessions for the selected agent
  const agentSessions = useMemo(() => {
    if (!selectedAgentId) return [];
    return Array.from(sessions.values()).filter(
      (s) => s.agentId === selectedAgentId,
    );
  }, [sessions, selectedAgentId]);


  const selectedAgent = agents.find((a) => a.agent_id === selectedAgentId);
  const isKnowledgeAgent = selectedAgent?.name?.toLowerCase().includes('knowledge') ?? false;

  const handleNewTab = () => {
    if (!selectedAgentId) return;
    const newSession: SessionState = {
      sessionId: generateSessionId(),
      agentId: selectedAgentId,
      messages: [],
    };
    dispatch({ type: 'CREATE_SESSION', session: newSession });
  };

  const handleTabChange = (key: string) => {
    dispatch({ type: 'SET_ACTIVE_SESSION', sessionId: key });
  };

  // Auto-create first session when agent is selected and no sessions exist
  if (selectedAgentId && agentSessions.length === 0) {
    handleNewTab();
    return null;
  }

  if (!selectedAgentId) {
    return (
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          height: '100%',
        }}
      >
        <Text type="secondary">请从左侧选择一个 Agent 开始对话</Text>
      </div>
    );
  }

  const tabItems = agentSessions.map((s, idx) => ({
    key: s.sessionId,
    label: `会话 ${idx + 1}`,
    children: (
      <ChatWindow
        session={s}
        agentId={selectedAgentId}
        isKnowledgeAgent={isKnowledgeAgent}
      />
    ),
  }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Tabs
        type="editable-card"
        activeKey={activeSessionId ?? undefined}
        onChange={handleTabChange}
        onEdit={(targetKey, action) => {
          if (action === 'add') handleNewTab();
          if (action === 'remove' && typeof targetKey === 'string') {
            dispatch({ type: 'DELETE_SESSION', sessionId: targetKey });
          }
        }}
        items={tabItems}
        hideAdd={false}
        style={{ flex: 1, display: 'flex', flexDirection: 'column' }}
        tabBarStyle={{ margin: 0, paddingLeft: 12 }}
      />
    </div>
  );
}
