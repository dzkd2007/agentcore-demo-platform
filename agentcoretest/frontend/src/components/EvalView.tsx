import { useState, useEffect, useCallback } from 'react';
import {
  Card,
  Row,
  Col,
  Switch,
  Slider,
  Select,
  Button,
  Input,
  Table,
  Tag,
  Statistic,
  Modal,
  Form,
  message,
  Space,
  Typography,
  Tooltip,
} from 'antd';
import {
  ArrowUpOutlined,
  ArrowDownOutlined,
  MinusOutlined,
  PlusOutlined,
  PlayCircleOutlined,
  SaveOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RTooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { apiGet, apiPost } from '../api/client';
import type { EvalResult, EvalScoreOverview } from '../types';

const { Text, Title } = Typography;

/** Built-in evaluator options from AgentCore */
const BUILTIN_EVALUATORS = [
  'correctness',
  'relevance',
  'safety',
  'instruction_following',
  'coherence',
  'latency',
];

/** Distinct colors for chart lines */
const DIMENSION_COLORS = [
  '#1677ff', '#52c41a', '#faad14', '#ff4d4f', '#722ed1', '#13c2c2',
  '#eb2f96', '#fa8c16', '#2f54eb', '#a0d911',
];

export function EvalView() {
  // --- Config state ---
  const [enabled, setEnabled] = useState(false);
  const [samplingRate, setSamplingRate] = useState(10);
  const [selectedEvaluators, setSelectedEvaluators] = useState<string[]>([
    'correctness',
    'relevance',
    'safety',
  ]);
  const [savingConfig, setSavingConfig] = useState(false);

  // --- On-demand state ---
  const [traceOrSessionId, setTraceOrSessionId] = useState('');
  const [idType, setIdType] = useState<'traceId' | 'sessionId'>('sessionId');
  const [demandEvaluators, setDemandEvaluators] = useState<string[]>(['correctness']);
  const [runningEval, setRunningEval] = useState(false);

  // --- Custom evaluator state ---
  const [customEvaluators, setCustomEvaluators] = useState<string[]>([]);
  const [showNewEvaluator, setShowNewEvaluator] = useState(false);
  const [newEvalForm] = Form.useForm();

  // --- Results state ---
  const [results, setResults] = useState<EvalResult[]>([]);
  const [scoreOverview, setScoreOverview] = useState<EvalScoreOverview>({});
  const [loadingResults, setLoadingResults] = useState(false);
  const [selectedDimensions, setSelectedDimensions] = useState<string[]>([]);

  // --- Fetch results ---
  const fetchResults = useCallback(async () => {
    setLoadingResults(true);
    try {
      const data = await apiGet<{ results: EvalResult[]; scoreOverview: EvalScoreOverview }>(
        '/api/eval/results',
      );
      setResults(data.results);
      setScoreOverview(data.scoreOverview);
      if (selectedDimensions.length === 0) {
        setSelectedDimensions(Object.keys(data.scoreOverview));
      }
    } catch {
      message.error('获取评估结果失败');
    } finally {
      setLoadingResults(false);
    }
  }, [selectedDimensions.length]);

  useEffect(() => {
    fetchResults();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // --- Save online config ---
  const handleSaveConfig = async () => {
    setSavingConfig(true);
    try {
      await apiPost('/api/eval/config', {
        enabled,
        samplingRate: samplingRate / 100,
        evaluators: selectedEvaluators,
      });
      message.success('评估配置已保存');
    } catch {
      message.error('保存配置失败');
    } finally {
      setSavingConfig(false);
    }
  };

  // --- Run on-demand eval ---
  const handleRunEval = async () => {
    if (!traceOrSessionId.trim()) {
      message.warning('请输入 Trace ID 或 Session ID');
      return;
    }
    setRunningEval(true);
    try {
      await apiPost('/api/eval/run', {
        [idType]: traceOrSessionId.trim(),
        evaluators: demandEvaluators,
      });
      message.success('评估已启动');
      setTimeout(fetchResults, 2000);
    } catch {
      message.error('运行评估失败');
    } finally {
      setRunningEval(false);
    }
  };

  // --- Add custom evaluator ---
  const handleAddCustomEvaluator = () => {
    newEvalForm.validateFields().then((values) => {
      setCustomEvaluators((prev) => [...prev, values.name]);
      setShowNewEvaluator(false);
      newEvalForm.resetFields();
      message.success('自定义评估器已添加');
    });
  };

  const allEvaluators = [...BUILTIN_EVALUATORS, ...customEvaluators];
  const dimensions = Object.keys(scoreOverview);

  // --- Chart data ---
  const chartData = results
    .slice()
    .sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    .map((r) => ({
      time: r.timestamp ? new Date(r.timestamp).toLocaleString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '',
      ...r.scores,
    }));

  // --- Results table columns ---
  const tableColumns = [
    { title: 'Session ID', dataIndex: 'sessionId', key: 'sessionId', width: 180, ellipsis: true },
    { title: '时间', dataIndex: 'timestamp', key: 'timestamp', width: 180,
      sorter: (a: EvalResult, b: EvalResult) => a.timestamp.localeCompare(b.timestamp),
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-',
    },
    ...dimensions.map((dim) => ({
      title: dim,
      dataIndex: ['scores', dim],
      key: dim,
      width: 100,
      sorter: (a: EvalResult, b: EvalResult) => (a.scores[dim] ?? 0) - (b.scores[dim] ?? 0),
      render: (v: number) => v?.toFixed(3) ?? '-',
    })),
    { title: '总分', dataIndex: 'totalScore', key: 'totalScore', width: 100,
      sorter: (a: EvalResult, b: EvalResult) => a.totalScore - b.totalScore,
      defaultSortOrder: 'descend' as const,
      render: (v: number) => <Text strong>{v?.toFixed(3)}</Text>,
    },
  ];

  return (
    <div style={{ padding: '16px 24px' }}>
      <Title level={4} style={{ marginBottom: 16 }}>Agent 评估</Title>

      {/* ===== Config Section ===== */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        {/* Left: Online Evaluation Config */}
        <Col span={12}>
          <Card title="Online Evaluation 配置" size="small">
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <Text>启用:</Text>
                <Switch checked={enabled} onChange={setEnabled} />
              </div>
              <div>
                <Text>采样比例: {samplingRate}%</Text>
                <Slider
                  min={0.01}
                  max={100}
                  step={0.01}
                  value={samplingRate}
                  onChange={setSamplingRate}
                  tooltip={{ formatter: (v) => `${v}%` }}
                />
              </div>
              <div>
                <Text>评估器:</Text>
                <Select
                  mode="multiple"
                  style={{ width: '100%', marginTop: 4 }}
                  value={selectedEvaluators}
                  onChange={setSelectedEvaluators}
                  options={allEvaluators.map((e) => ({ label: e, value: e }))}
                  placeholder="选择评估器"
                />
              </div>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={savingConfig}
                onClick={handleSaveConfig}
              >
                保存配置
              </Button>
            </Space>
          </Card>
        </Col>

        {/* Right: On-demand Evaluation */}
        <Col span={12}>
          <Card title="On-demand Evaluation" size="small">
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <Input.Group compact>
                <Select
                  value={idType}
                  onChange={setIdType}
                  style={{ width: 130 }}
                  options={[
                    { label: 'Session ID', value: 'sessionId' },
                    { label: 'Trace ID', value: 'traceId' },
                  ]}
                />
                <Input
                  style={{ width: 'calc(100% - 130px)' }}
                  placeholder={idType === 'sessionId' ? '输入 Session ID' : '输入 Trace ID'}
                  value={traceOrSessionId}
                  onChange={(e) => setTraceOrSessionId(e.target.value)}
                />
              </Input.Group>
              <div>
                <Text>评估器:</Text>
                <Select
                  mode="multiple"
                  style={{ width: '100%', marginTop: 4 }}
                  value={demandEvaluators}
                  onChange={setDemandEvaluators}
                  options={allEvaluators.map((e) => ({ label: e, value: e }))}
                  placeholder="选择评估器"
                />
              </div>
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                loading={runningEval}
                onClick={handleRunEval}
              >
                运行评估
              </Button>
            </Space>
          </Card>
        </Col>
      </Row>

      {/* Custom Evaluator Management */}
      <Card
        title="自定义评估器"
        size="small"
        style={{ marginBottom: 24 }}
        extra={
          <Button size="small" icon={<PlusOutlined />} onClick={() => setShowNewEvaluator(true)}>
            新建
          </Button>
        }
      >
        {customEvaluators.length === 0 ? (
          <Text type="secondary">暂无自定义评估器</Text>
        ) : (
          <Space wrap>
            {customEvaluators.map((name) => (
              <Tag key={name} color="blue">{name}</Tag>
            ))}
          </Space>
        )}
      </Card>

      <Modal
        title="新建自定义评估器"
        open={showNewEvaluator}
        onOk={handleAddCustomEvaluator}
        onCancel={() => { setShowNewEvaluator(false); newEvalForm.resetFields(); }}
        okText="添加"
        cancelText="取消"
      >
        <Form form={newEvalForm} layout="vertical">
          <Form.Item name="name" label="评估器名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="例如: domain_accuracy" />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={3} placeholder="评估器描述（可选）" />
          </Form.Item>
        </Form>
      </Modal>

      {/* ===== Results Section ===== */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
        <Title level={5} style={{ margin: 0 }}>评估结果</Title>
        <Button icon={<ReloadOutlined />} onClick={fetchResults} loading={loadingResults} size="small">
          刷新
        </Button>
      </div>

      {/* Score Overview Cards */}
      <Row gutter={[12, 12]} style={{ marginBottom: 24 }}>
        {dimensions.map((dim) => {
          const info = scoreOverview[dim];
          const avg = info?.average ?? 0;
          const trend = avg >= 0.7 ? 'up' : avg <= 0.3 ? 'down' : 'flat';
          return (
            <Col key={dim} xs={12} sm={8} md={6} lg={4}>
              <Card size="small">
                <Statistic
                  title={
                    <Tooltip title={`${info?.count ?? 0} 次评估`}>
                      <span>{dim}</span>
                    </Tooltip>
                  }
                  value={avg}
                  precision={3}
                  prefix={
                    trend === 'up' ? <ArrowUpOutlined style={{ color: '#52c41a' }} /> :
                    trend === 'down' ? <ArrowDownOutlined style={{ color: '#ff4d4f' }} /> :
                    <MinusOutlined style={{ color: '#faad14' }} />
                  }
                  valueStyle={{
                    color: trend === 'up' ? '#52c41a' : trend === 'down' ? '#ff4d4f' : '#faad14',
                  }}
                />
              </Card>
            </Col>
          );
        })}
        {dimensions.length === 0 && (
          <Col span={24}>
            <Text type="secondary">暂无评估数据</Text>
          </Col>
        )}
      </Row>

      {/* Trend Chart */}
      {chartData.length > 0 && (
        <Card
          title="得分趋势"
          size="small"
          style={{ marginBottom: 24 }}
          extra={
            <Select
              mode="multiple"
              style={{ minWidth: 200 }}
              value={selectedDimensions}
              onChange={setSelectedDimensions}
              options={dimensions.map((d) => ({ label: d, value: d }))}
              placeholder="筛选维度"
              maxTagCount={2}
            />
          }
        >
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="time" fontSize={12} />
              <YAxis domain={[0, 1]} fontSize={12} />
              <RTooltip />
              <Legend />
              {selectedDimensions.map((dim, i) => (
                <Line
                  key={dim}
                  type="monotone"
                  dataKey={dim}
                  stroke={DIMENSION_COLORS[i % DIMENSION_COLORS.length]}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </Card>
      )}

      {/* Session Detail Table */}
      <Card title="Session 评估明细" size="small">
        <Table
          dataSource={results}
          columns={tableColumns}
          rowKey={(r) => r.traceId || r.sessionId || r.timestamp}
          size="small"
          loading={loadingResults}
          pagination={{ pageSize: 20, showSizeChanger: true }}
          scroll={{ x: 'max-content' }}
          expandable={{
            expandedRowRender: (record) => (
              <div style={{ padding: 8 }}>
                {record.details ? (
                  <Space direction="vertical" style={{ width: '100%' }}>
                    <div><Text strong>输入:</Text> {record.details.input}</div>
                    <div><Text strong>输出:</Text> {record.details.output}</div>
                    <div><Text strong>推理:</Text> {record.details.reasoning}</div>
                  </Space>
                ) : (
                  <Text type="secondary">无详细信息</Text>
                )}
              </div>
            ),
          }}
        />
      </Card>
    </div>
  );
}
