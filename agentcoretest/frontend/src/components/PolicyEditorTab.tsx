import { useState, useCallback } from 'react';
import {
  Card,
  Select,
  Button,
  Input,
  List,
  message,
  Spin,
  Row,
  Col,
  Typography,
  Space,
} from 'antd';
import Editor from '@monaco-editor/react';
import { apiPost } from '../api/client';

const { TextArea } = Input;
const { Title, Text } = Typography;

// --- Cedar preset templates (Req 6.3) ---

interface CedarTemplate {
  name: string;
  description: string;
  code: string;
}

const PRESET_TEMPLATES: CedarTemplate[] = [
  {
    name: '只读权限',
    description: '仅允许查询类操作，禁止修改',
    code: `permit(
  principal,
  action == Action::"InvokeTool",
  resource
) when {
  resource in [Tool::"query_products", Tool::"get_product_detail", Tool::"query_orders"]
};`,
  },
  {
    name: '禁止取消订单',
    description: '禁止所有用户取消订单',
    code: `forbid(
  principal,
  action == Action::"InvokeTool",
  resource == Tool::"cancel_order"
);`,
  },
  {
    name: '限制订单金额',
    description: '单笔订单金额不超过 10000 元',
    code: `permit(
  principal,
  action == Action::"InvokeTool",
  resource == Tool::"create_order"
) when {
  context.input.total_amount <= 10000
};`,
  },
];

// --- Hardcoded gateway list (Req 6.2) ---

const GATEWAY_OPTIONS = [
  { label: 'E-Commerce Gateway (默认)', value: 'ecommerce-gateway' },
  { label: 'Custom Gateway', value: 'custom-gateway' },
];

const DEFAULT_GATEWAY_ID =
  import.meta.env.VITE_AGENTCORE_GATEWAY_ID ?? 'ecommerce-gateway';

// --- Props ---

export interface PolicyEditorTabProps {
  /** Pre-fill for editing an existing policy */
  policyId?: string;
  name?: string;
  cedarCode?: string;
  gatewayId?: string;
}

export function PolicyEditorTab(props: PolicyEditorTabProps) {
  const [gatewayId, setGatewayId] = useState(
    props.gatewayId ?? DEFAULT_GATEWAY_ID,
  );
  const [cedarCode, setCedarCode] = useState(props.cedarCode ?? '');
  const [policyName, setPolicyName] = useState(props.name ?? '');
  const [nlDescription, setNlDescription] = useState('');
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);

  // --- NL → Cedar generation (Req 6.5) ---

  const handleGenerate = useCallback(async () => {
    if (!nlDescription.trim()) {
      message.warning('请输入自然语言描述');
      return;
    }
    setGenerating(true);
    try {
      const resp = await apiPost<{ cedarCode: string }>(
        '/api/policy/generate',
        { description: nlDescription, gatewayId },
      );
      setCedarCode(resp.cedarCode);
      message.success('Cedar 代码已生成');
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : '生成失败';
      message.error(msg);
    } finally {
      setGenerating(false);
    }
  }, [nlDescription, gatewayId]);

  // --- Save & apply (Req 6.6) ---

  const handleSave = useCallback(async () => {
    if (!policyName.trim()) {
      message.warning('请输入 Policy 名称');
      return;
    }
    if (!cedarCode.trim()) {
      message.warning('Cedar 代码不能为空');
      return;
    }
    setSaving(true);
    try {
      const body: Record<string, string> = {
        name: policyName,
        gatewayId,
        cedarCode,
      };
      if (props.policyId) body.policyId = props.policyId;

      await apiPost<{ policyId: string; message: string }>(
        '/api/policy',
        body,
      );
      message.success('Policy 已保存并生效');
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : '保存失败';
      message.error(msg);
    } finally {
      setSaving(false);
    }
  }, [policyName, cedarCode, gatewayId, props.policyId]);

  return (
    <div style={{ padding: 16 }}>
      {/* Gateway selector (Req 6.2) */}
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space align="center">
          <Text strong>Gateway:</Text>
          <Select
            value={gatewayId}
            onChange={setGatewayId}
            options={GATEWAY_OPTIONS}
            style={{ width: 280 }}
          />
        </Space>
      </Card>

      <Row gutter={16}>
        {/* Left column: templates + NL input */}
        <Col xs={24} md={10} lg={8}>
          {/* Preset templates (Req 6.3) */}
          <Card
            title="预设模板"
            size="small"
            style={{ marginBottom: 16 }}
          >
            <List
              dataSource={PRESET_TEMPLATES}
              renderItem={(tpl) => (
                <List.Item
                  style={{ cursor: 'pointer', padding: '8px 0' }}
                  onClick={() => setCedarCode(tpl.code)}
                >
                  <List.Item.Meta
                    title={tpl.name}
                    description={tpl.description}
                  />
                </List.Item>
              )}
            />
          </Card>

          {/* NL input + generate button (Req 6.5) */}
          <Card title="自然语言生成" size="small">
            <TextArea
              rows={4}
              placeholder="用自然语言描述你想要的 Policy，例如：只允许查询商品和订单，禁止创建和取消订单"
              value={nlDescription}
              onChange={(e) => setNlDescription(e.target.value)}
              style={{ marginBottom: 12 }}
            />
            <Button
              type="primary"
              block
              loading={generating}
              onClick={handleGenerate}
            >
              生成 Cedar
            </Button>
          </Card>
        </Col>

        {/* Right column: Monaco Editor + save (Req 6.4, 6.6) */}
        <Col xs={24} md={14} lg={16}>
          <Card
            title={
              <Space>
                <Title level={5} style={{ margin: 0 }}>
                  Cedar Policy 编辑器
                </Title>
              </Space>
            }
            size="small"
          >
            <Spin spinning={generating} tip="正在生成...">
              <div
                style={{
                  border: '1px solid #d9d9d9',
                  borderRadius: 6,
                  overflow: 'hidden',
                  marginBottom: 16,
                }}
              >
                <Editor
                  height="380px"
                  defaultLanguage="plaintext"
                  value={cedarCode}
                  onChange={(v) => setCedarCode(v ?? '')}
                  options={{
                    minimap: { enabled: false },
                    fontSize: 13,
                    lineNumbers: 'on',
                    scrollBeyondLastLine: false,
                    wordWrap: 'on',
                    tabSize: 2,
                  }}
                />
              </div>
            </Spin>

            <Space direction="vertical" style={{ width: '100%' }}>
              <Input
                placeholder="Policy 名称"
                value={policyName}
                onChange={(e) => setPolicyName(e.target.value)}
              />
              <Button
                type="primary"
                block
                loading={saving}
                onClick={handleSave}
              >
                保存并生效
              </Button>
            </Space>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
