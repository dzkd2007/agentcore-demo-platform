import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Card,
  Checkbox,
  Col,
  Divider,
  Form,
  Input,
  List,
  message,
  Row,
  Select,
  Slider,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from 'antd';
import { PlusOutlined, DeleteOutlined, ReloadOutlined } from '@ant-design/icons';
import { apiGet, apiPost, apiPut } from '../api/client';
import { useAppState } from '../state/AppContext';

const { TextArea } = Input;
const { Text } = Typography;

// --- Types ---

interface GuardrailItem {
  guardrailId: string;
  name: string;
  description: string;
  status: string;
  version: string;
  createdAt: string;
}

interface ContentFilter {
  category: string;
  inputStrength: string;
  outputStrength: string;
}

interface DeniedTopic {
  name: string;
  definition: string;
  examples: string[];
}

interface GuardrailFormData {
  name: string;
  description: string;
  contentFilters: ContentFilter[];
  deniedTopics: DeniedTopic[];
  wordFilters: { blockedWords: string[]; profanityFilter: boolean };
  piiFilters: { types: string[]; action: string };
  contextualGrounding: { enabled: boolean; threshold: number };
  blockedMessages: { inputMessage: string; outputMessage: string };
}

// --- Constants ---

const CONTENT_FILTER_CATEGORIES = [
  'HATE', 'VIOLENCE', 'SEXUAL', 'INSULTS', 'MISCONDUCT', 'PROMPT_ATTACK',
] as const;

const STRENGTH_OPTIONS = [
  { label: 'NONE', value: 'NONE' },
  { label: 'LOW', value: 'LOW' },
  { label: 'MEDIUM', value: 'MEDIUM' },
  { label: 'HIGH', value: 'HIGH' },
];

const PII_TYPES = [
  'NAME', 'EMAIL', 'PHONE', 'ADDRESS', 'SSN', 'CREDIT_CARD_NUMBER',
] as const;

const EMPTY_FORM: GuardrailFormData = {
  name: '',
  description: '',
  contentFilters: CONTENT_FILTER_CATEGORIES.map((c) => ({
    category: c,
    inputStrength: 'NONE',
    outputStrength: 'NONE',
  })),
  deniedTopics: [],
  wordFilters: { blockedWords: [], profanityFilter: false },
  piiFilters: { types: [], action: 'ANONYMIZE' },
  contextualGrounding: { enabled: false, threshold: 0.7 },
  blockedMessages: {
    inputMessage: 'Sorry, this request was blocked by the guardrail.',
    outputMessage: 'Sorry, the response was blocked by the guardrail.',
  },
};

// --- Sub-component: Guardrail Form ---

interface GuardrailFormProps {
  formData: GuardrailFormData;
  onChange: (data: GuardrailFormData) => void;
  onSave: () => void;
  saving: boolean;
  editingId: string | null;
}

function GuardrailForm({ formData, onChange, onSave, saving, editingId }: GuardrailFormProps) {
  const update = <K extends keyof GuardrailFormData>(key: K, value: GuardrailFormData[K]) => {
    onChange({ ...formData, [key]: value });
  };

  const updateContentFilter = (idx: number, field: 'inputStrength' | 'outputStrength', value: string) => {
    const next = [...formData.contentFilters];
    next[idx] = { ...next[idx], [field]: value };
    update('contentFilters', next);
  };

  const addDeniedTopic = () => {
    update('deniedTopics', [...formData.deniedTopics, { name: '', definition: '', examples: [] }]);
  };

  const removeDeniedTopic = (idx: number) => {
    update('deniedTopics', formData.deniedTopics.filter((_, i) => i !== idx));
  };

  const updateDeniedTopic = (idx: number, field: keyof DeniedTopic, value: string | string[]) => {
    const next = [...formData.deniedTopics];
    next[idx] = { ...next[idx], [field]: value };
    update('deniedTopics', next);
  };

  return (
    <Card title={editingId ? '编辑 Guardrail' : '新建 Guardrail'} size="small">
      <Form layout="vertical" size="small">
        {/* Name & Description */}
        <Form.Item label="名称" required>
          <Input
            value={formData.name}
            onChange={(e) => update('name', e.target.value)}
            placeholder="Guardrail 名称"
          />
        </Form.Item>
        <Form.Item label="描述">
          <TextArea
            rows={2}
            value={formData.description}
            onChange={(e) => update('description', e.target.value)}
            placeholder="Guardrail 描述"
          />
        </Form.Item>

        {/* Content Filters */}
        <Divider titlePlacement="left" plain>内容过滤 (6 类别)</Divider>
        <table style={{ width: '100%', fontSize: 12, marginBottom: 16 }}>
          <thead>
            <tr>
              <th style={{ textAlign: 'left', padding: '4px 8px' }}>类别</th>
              <th style={{ textAlign: 'left', padding: '4px 8px' }}>Input 强度</th>
              <th style={{ textAlign: 'left', padding: '4px 8px' }}>Output 强度</th>
            </tr>
          </thead>
          <tbody>
            {formData.contentFilters.map((cf, idx) => (
              <tr key={cf.category}>
                <td style={{ padding: '4px 8px' }}>
                  <Tag>{cf.category}</Tag>
                </td>
                <td style={{ padding: '4px 8px' }}>
                  <Select
                    size="small"
                    value={cf.inputStrength}
                    onChange={(v) => updateContentFilter(idx, 'inputStrength', v)}
                    options={STRENGTH_OPTIONS}
                    style={{ width: 100 }}
                  />
                </td>
                <td style={{ padding: '4px 8px' }}>
                  <Select
                    size="small"
                    value={cf.outputStrength}
                    onChange={(v) => updateContentFilter(idx, 'outputStrength', v)}
                    options={STRENGTH_OPTIONS}
                    style={{ width: 100 }}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Denied Topics */}
        <Divider titlePlacement="left" plain>拒绝主题</Divider>
        {formData.deniedTopics.map((dt, idx) => (
          <Card key={idx} size="small" style={{ marginBottom: 8 }}
            extra={<Button type="text" danger icon={<DeleteOutlined />} onClick={() => removeDeniedTopic(idx)} />}
          >
            <Input
              placeholder="主题名称"
              value={dt.name}
              onChange={(e) => updateDeniedTopic(idx, 'name', e.target.value)}
              style={{ marginBottom: 4 }}
            />
            <Input
              placeholder="定义"
              value={dt.definition}
              onChange={(e) => updateDeniedTopic(idx, 'definition', e.target.value)}
              style={{ marginBottom: 4 }}
            />
            <Input
              placeholder="示例 (逗号分隔)"
              value={dt.examples.join(', ')}
              onChange={(e) =>
                updateDeniedTopic(idx, 'examples', e.target.value.split(',').map((s) => s.trim()).filter(Boolean))
              }
            />
          </Card>
        ))}
        <Button type="dashed" block icon={<PlusOutlined />} onClick={addDeniedTopic} style={{ marginBottom: 16 }}>
          添加拒绝主题
        </Button>

        {/* Word Filters */}
        <Divider titlePlacement="left" plain>词语过滤</Divider>
        <Form.Item label="屏蔽词 (逗号分隔)">
          <Input
            value={formData.wordFilters.blockedWords.join(', ')}
            onChange={(e) =>
              update('wordFilters', {
                ...formData.wordFilters,
                blockedWords: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
              })
            }
            placeholder="word1, word2, word3"
          />
        </Form.Item>
        <Form.Item label="脏话过滤">
          <Switch
            checked={formData.wordFilters.profanityFilter}
            onChange={(v) => update('wordFilters', { ...formData.wordFilters, profanityFilter: v })}
          />
        </Form.Item>

        {/* PII Filters */}
        <Divider titlePlacement="left" plain>PII 过滤</Divider>
        <Form.Item label="PII 类型">
          <Checkbox.Group
            value={formData.piiFilters.types}
            onChange={(v) => update('piiFilters', { ...formData.piiFilters, types: v as string[] })}
          >
            <Row>
              {PII_TYPES.map((t) => (
                <Col span={8} key={t}>
                  <Checkbox value={t}>{t}</Checkbox>
                </Col>
              ))}
            </Row>
          </Checkbox.Group>
        </Form.Item>
        <Form.Item label="PII 动作">
          <Select
            value={formData.piiFilters.action}
            onChange={(v) => update('piiFilters', { ...formData.piiFilters, action: v })}
            options={[
              { label: 'BLOCK', value: 'BLOCK' },
              { label: 'ANONYMIZE', value: 'ANONYMIZE' },
            ]}
            style={{ width: 160 }}
          />
        </Form.Item>

        {/* Contextual Grounding */}
        <Divider titlePlacement="left" plain>上下文接地</Divider>
        <Form.Item label="启用">
          <Switch
            checked={formData.contextualGrounding.enabled}
            onChange={(v) => update('contextualGrounding', { ...formData.contextualGrounding, enabled: v })}
          />
        </Form.Item>
        {formData.contextualGrounding.enabled && (
          <Form.Item label={`阈值: ${formData.contextualGrounding.threshold}`}>
            <Slider
              min={0}
              max={1}
              step={0.05}
              value={formData.contextualGrounding.threshold}
              onChange={(v) => update('contextualGrounding', { ...formData.contextualGrounding, threshold: v })}
            />
          </Form.Item>
        )}

        {/* Blocked Messages */}
        <Divider titlePlacement="left" plain>拦截提示消息</Divider>
        <Form.Item label="输入拦截消息" required>
          <TextArea
            rows={2}
            value={formData.blockedMessages.inputMessage}
            onChange={(e) => update('blockedMessages', { ...formData.blockedMessages, inputMessage: e.target.value })}
          />
        </Form.Item>
        <Form.Item label="输出拦截消息" required>
          <TextArea
            rows={2}
            value={formData.blockedMessages.outputMessage}
            onChange={(e) => update('blockedMessages', { ...formData.blockedMessages, outputMessage: e.target.value })}
          />
        </Form.Item>

        <Button type="primary" block loading={saving} onClick={onSave}>
          保存 Guardrail
        </Button>
      </Form>
    </Card>
  );
}

// --- Main Component ---

export function GuardrailManagerTab() {
  const { state } = useAppState();

  // --- Guardrail list state ---
  const [guardrails, setGuardrails] = useState<GuardrailItem[]>([]);
  const [defaultGuardrailId, setDefaultGuardrailId] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // --- Form state ---
  const [formData, setFormData] = useState<GuardrailFormData>({ ...EMPTY_FORM });
  const [saving, setSaving] = useState(false);

  // --- Session binding state ---
  const [bindingAgent, setBindingAgent] = useState<string>('');
  const [defaultGrSelect, setDefaultGrSelect] = useState<string>('');
  const [settingDefault, setSettingDefault] = useState(false);

  // --- Fetch guardrails ---
  const fetchGuardrails = useCallback(async () => {
    setLoadingList(true);
    try {
      const resp = await apiGet<{ guardrails: GuardrailItem[]; defaultGuardrailId: string | null }>(
        '/api/guardrail',
      );
      setGuardrails(resp.guardrails);
      setDefaultGuardrailId(resp.defaultGuardrailId);
    } catch {
      message.error('获取 Guardrail 列表失败');
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    fetchGuardrails();
  }, [fetchGuardrails]);

  // Set default agent for binding section
  useEffect(() => {
    if (!bindingAgent && state.agents.length > 0) {
      const kca = state.agents.find((a) => a.name.toLowerCase().includes('knowledge'));
      setBindingAgent(kca?.agent_id ?? state.agents[0].agent_id);
    }
  }, [state.agents, bindingAgent]);

  // --- Select guardrail from list ---
  const handleSelectGuardrail = useCallback((item: GuardrailItem) => {
    setSelectedId(item.guardrailId);
    setFormData({
      name: item.name,
      description: item.description,
      // We can't fully reconstruct filters from the list API, so reset to defaults
      contentFilters: CONTENT_FILTER_CATEGORIES.map((c) => ({
        category: c,
        inputStrength: 'NONE',
        outputStrength: 'NONE',
      })),
      deniedTopics: [],
      wordFilters: { blockedWords: [], profanityFilter: false },
      piiFilters: { types: [], action: 'ANONYMIZE' },
      contextualGrounding: { enabled: false, threshold: 0.7 },
      blockedMessages: {
        inputMessage: 'Sorry, this request was blocked by the guardrail.',
        outputMessage: 'Sorry, the response was blocked by the guardrail.',
      },
    });
  }, []);

  // --- New guardrail ---
  const handleNewGuardrail = useCallback(() => {
    setSelectedId(null);
    setFormData({ ...EMPTY_FORM });
  }, []);

  // --- Save guardrail ---
  const handleSave = useCallback(async () => {
    if (!formData.name.trim()) {
      message.warning('请输入 Guardrail 名称');
      return;
    }
    if (!formData.blockedMessages.inputMessage.trim() || !formData.blockedMessages.outputMessage.trim()) {
      message.warning('拦截提示消息不能为空');
      return;
    }
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        name: formData.name,
        description: formData.description || undefined,
        contentFilters: formData.contentFilters,
        deniedTopics: formData.deniedTopics.length > 0 ? formData.deniedTopics : undefined,
        wordFilters: formData.wordFilters.blockedWords.length > 0 || formData.wordFilters.profanityFilter
          ? formData.wordFilters
          : undefined,
        piiFilters: formData.piiFilters.types.length > 0
          ? [{ types: formData.piiFilters.types, action: formData.piiFilters.action }]
          : undefined,
        contextualGrounding: formData.contextualGrounding.enabled
          ? formData.contextualGrounding
          : undefined,
        blockedMessages: formData.blockedMessages,
      };
      if (selectedId) {
        body.guardrailId = selectedId;
      }
      await apiPost<{ guardrailId: string; version: string; name: string; message: string }>(
        '/api/guardrail',
        body,
      );
      message.success('Guardrail 已保存');
      fetchGuardrails();
    } catch (err: unknown) {
      const msg = err && typeof err === 'object' && 'message' in err
        ? (err as { message: string }).message
        : '保存失败';
      message.error(msg);
    } finally {
      setSaving(false);
    }
  }, [formData, selectedId, fetchGuardrails]);

  // --- Session binding: change guardrail for a session ---
  const handleBindSession = useCallback(async (sessionId: string, guardrailId: string) => {
    try {
      await apiPut<{ message: string }>('/api/guardrail/session-binding', {
        sessionId,
        guardrailId,
      });
      message.success('Session Guardrail 已更新');
    } catch {
      message.error('绑定失败');
    }
  }, []);

  // --- Set default guardrail ---
  const handleSetDefault = useCallback(async () => {
    if (!defaultGrSelect) {
      message.warning('请选择默认 Guardrail');
      return;
    }
    setSettingDefault(true);
    try {
      await apiPut<{ message: string }>('/api/guardrail/session-binding', {
        guardrailId: defaultGrSelect,
        isDefault: true,
      });
      setDefaultGuardrailId(defaultGrSelect);
      message.success('默认 Guardrail 已设置');
    } catch {
      message.error('设置默认 Guardrail 失败');
    } finally {
      setSettingDefault(false);
    }
  }, [defaultGrSelect]);

  // --- Build session list for binding table ---
  const sessions = Array.from(state.sessions.values()).filter(
    (s) => s.agentId === bindingAgent,
  );

  const guardrailOptions = guardrails.map((g) => ({
    label: g.name,
    value: g.guardrailId,
  }));

  const sessionColumns = [
    {
      title: 'Session ID',
      dataIndex: 'sessionId',
      key: 'sessionId',
      ellipsis: true,
    },
    {
      title: '当前 Guardrail',
      key: 'guardrail',
      render: (_: unknown, record: { sessionId: string; guardrailId?: string }) => {
        const gr = guardrails.find((g) => g.guardrailId === record.guardrailId);
        return gr ? <Tag color="blue">{gr.name}</Tag> : <Text type="secondary">未设置</Text>;
      },
    },
    {
      title: '操作',
      key: 'action',
      render: (_: unknown, record: { sessionId: string }) => (
        <Select
          size="small"
          placeholder="选择 Guardrail"
          options={guardrailOptions}
          style={{ width: 180 }}
          onChange={(v) => handleBindSession(record.sessionId, v)}
        />
      ),
    },
  ];

  const sessionData = sessions.map((s) => ({
    sessionId: s.sessionId,
    guardrailId: s.guardrailId,
  }));

  return (
    <div style={{ padding: 16 }}>
      {/* Upper section: Guardrail Config/Create */}
      <Row gutter={16}>
        {/* Left column: Guardrail list */}
        <Col xs={24} md={8}>
          <Card
            title="Guardrail 列表"
            size="small"
            extra={
              <Space>
                <Button size="small" icon={<ReloadOutlined />} onClick={fetchGuardrails} />
                <Button size="small" type="primary" icon={<PlusOutlined />} onClick={handleNewGuardrail}>
                  新建
                </Button>
              </Space>
            }
          >
            <List
              loading={loadingList}
              dataSource={guardrails}
              renderItem={(item) => (
                <List.Item
                  style={{
                    cursor: 'pointer',
                    background: selectedId === item.guardrailId ? '#e6f4ff' : undefined,
                    padding: '8px 12px',
                  }}
                  onClick={() => handleSelectGuardrail(item)}
                >
                  <List.Item.Meta
                    title={
                      <Space>
                        {item.name}
                        {item.guardrailId === defaultGuardrailId && (
                          <Tag color="gold" style={{ fontSize: 10 }}>默认</Tag>
                        )}
                      </Space>
                    }
                    description={
                      <Tag color={item.status === 'READY' ? 'green' : 'default'}>
                        {item.status || 'DRAFT'}
                      </Tag>
                    }
                  />
                </List.Item>
              )}
            />
          </Card>
        </Col>

        {/* Right column: Guardrail form */}
        <Col xs={24} md={16}>
          <GuardrailForm
            formData={formData}
            onChange={setFormData}
            onSave={handleSave}
            saving={saving}
            editingId={selectedId}
          />
        </Col>
      </Row>

      {/* Lower section: Session Guardrail Binding */}
      <Divider />
      <Card title="Session Guardrail 绑定" size="small">
        <Row gutter={16} style={{ marginBottom: 16 }}>
          <Col span={12}>
            <Space>
              <Text strong>Agent:</Text>
              <Select
                value={bindingAgent || undefined}
                onChange={setBindingAgent}
                options={state.agents.map((a) => ({ label: a.name, value: a.agent_id }))}
                style={{ width: 240 }}
                placeholder="选择 Agent"
              />
            </Space>
          </Col>
          <Col span={12}>
            <Space>
              <Text strong>设置默认 Guardrail:</Text>
              <Select
                value={defaultGrSelect || undefined}
                onChange={setDefaultGrSelect}
                options={guardrailOptions}
                style={{ width: 200 }}
                placeholder="选择 Guardrail"
              />
              <Button type="primary" loading={settingDefault} onClick={handleSetDefault}>
                设为默认
              </Button>
            </Space>
          </Col>
        </Row>

        <Table
          rowKey="sessionId"
          columns={sessionColumns}
          dataSource={sessionData}
          pagination={false}
          size="small"
          locale={{ emptyText: '暂无活跃 Session' }}
        />
      </Card>
    </div>
  );
}
