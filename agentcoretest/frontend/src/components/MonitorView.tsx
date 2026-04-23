import { useState, useEffect, useCallback } from 'react';
import {
  Card,
  Row,
  Col,
  Select,
  Button,
  Input,
  Table,
  Tag,
  Statistic,
  Drawer,
  Space,
  Typography,
  message,
  Tooltip,
} from 'antd';
import {
  ReloadOutlined,
  ClockCircleOutlined,
  ThunderboltOutlined,
  ApiOutlined,
  WarningOutlined,
  ApartmentOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
} from '@ant-design/icons';
import { apiGet } from '../api/client';
import { useAppState } from '../state/AppContext';

const { Text, Title, Paragraph } = Typography;

// --- Types ---

interface AgentMetrics {
  agentId: string;
  agentName: string;
  totalInvocations: number;
  inputTokens: number;
  outputTokens: number;
  avgLatencyMs: number;
  errorRate: number;
}

interface LogEntry {
  timestamp: string;
  agentId: string;
  sessionId: string;
  level: 'INFO' | 'WARN' | 'ERROR';
  message: string;
  fullContent?: string;
}

interface TraceSummary {
  traceId: string;
  duration: number;
  responseTime: number;
  hasError: boolean;
  hasFault: boolean;
  hasThrottle: boolean;
  httpStatus: number;
  httpMethod: string;
  httpUrl: string;
  serviceName: string;
  annotations: Record<string, string>;
}

interface TraceSpan {
  id: string;
  name: string;
  startTime: number;
  endTime: number;
  duration: number;
  error: boolean;
  fault: boolean;
  namespace: string;
  annotations: Record<string, string>;
  depth: number;
}

interface TraceSegment {
  id: string;
  name: string;
  startTime: number;
  endTime: number;
  duration: number;
  error: boolean;
  fault: boolean;
  http: Record<string, unknown>;
  annotations: Record<string, string>;
  metadata: Record<string, unknown>;
  subsegments: TraceSpan[];
}

const TIME_RANGE_OPTIONS = [
  { label: '15 分钟', value: '15min' },
  { label: '30 分钟', value: '30min' },
  { label: '1 小时', value: '1h' },
  { label: '6 小时', value: '6h' },
  { label: '24 小时', value: '24h' },
];

const LOG_LEVEL_OPTIONS = [
  { label: 'INFO', value: 'INFO' },
  { label: 'WARN', value: 'WARN' },
  { label: 'ERROR', value: 'ERROR' },
];

const LEVEL_COLORS: Record<string, string> = {
  INFO: 'blue',
  WARN: 'orange',
  ERROR: 'red',
};

export function MonitorView() {
  const { state } = useAppState();
  const agents = state.agents;

  // --- Metrics state ---
  const [metricsTimeRange, setMetricsTimeRange] = useState('1h');
  const [metrics, setMetrics] = useState<AgentMetrics[]>([]);
  const [loadingMetrics, setLoadingMetrics] = useState(false);

  // --- Logs state ---
  const [logsTimeRange, setLogsTimeRange] = useState('1h');
  const [logAgentId, setLogAgentId] = useState('');
  const [logSessionId, setLogSessionId] = useState('');
  const [logLevel, setLogLevel] = useState('');
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);

  // --- Log detail drawer ---
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedLog, setSelectedLog] = useState<LogEntry | null>(null);

  // --- Traces state ---
  const [tracesTimeRange, setTracesTimeRange] = useState('1h');
  const [traceSessionId, setTraceSessionId] = useState('');
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [loadingTraces, setLoadingTraces] = useState(false);
  const [traceDrawerOpen, setTraceDrawerOpen] = useState(false);
  const [selectedTraceDetail, setSelectedTraceDetail] = useState<{ traceId: string; segments: TraceSegment[] } | null>(null);
  const [loadingTraceDetail, setLoadingTraceDetail] = useState(false);

  // --- Fetch metrics ---
  const fetchMetrics = useCallback(async () => {
    setLoadingMetrics(true);
    try {
      const data = await apiGet<{ metrics: AgentMetrics[] }>(
        `/api/monitor/metrics?timeRange=${metricsTimeRange}`,
      );
      setMetrics(data.metrics);
    } catch {
      message.error('获取监控指标失败');
    } finally {
      setLoadingMetrics(false);
    }
  }, [metricsTimeRange]);

  // --- Fetch logs ---
  const fetchLogs = useCallback(async () => {
    setLoadingLogs(true);
    try {
      const params = new URLSearchParams({ timeRange: logsTimeRange });
      if (logAgentId) params.set('agentId', logAgentId);
      if (logSessionId) params.set('sessionId', logSessionId);
      if (logLevel) params.set('level', logLevel);
      const data = await apiGet<{ logs: LogEntry[] }>(
        `/api/monitor/logs?${params.toString()}`,
      );
      setLogs(data.logs);
    } catch {
      message.error('获取日志失败');
    } finally {
      setLoadingLogs(false);
    }
  }, [logsTimeRange, logAgentId, logSessionId, logLevel]);

  useEffect(() => { fetchMetrics(); }, [fetchMetrics]);
  useEffect(() => { fetchLogs(); }, [fetchLogs]);

  // --- Fetch traces ---
  const fetchTraces = useCallback(async () => {
    setLoadingTraces(true);
    try {
      const params = new URLSearchParams({ timeRange: tracesTimeRange });
      if (traceSessionId) params.set('sessionId', traceSessionId);
      const data = await apiGet<{ traces: TraceSummary[] }>(
        `/api/monitor/traces?${params.toString()}`,
      );
      setTraces(data.traces);
    } catch {
      message.error('获取 Trace 数据失败');
    } finally {
      setLoadingTraces(false);
    }
  }, [tracesTimeRange, traceSessionId]);

  useEffect(() => { fetchTraces(); }, [fetchTraces]);

  // --- Fetch trace detail ---
  const handleTraceRowClick = async (record: TraceSummary) => {
    setTraceDrawerOpen(true);
    setLoadingTraceDetail(true);
    setSelectedTraceDetail(null);
    try {
      const data = await apiGet<{ traceId: string; segments: TraceSegment[] }>(
        `/api/monitor/traces/detail?traceId=${encodeURIComponent(record.traceId)}`,
      );
      setSelectedTraceDetail(data);
    } catch {
      message.error('获取 Trace 详情失败');
    } finally {
      setLoadingTraceDetail(false);
    }
  };

  // --- Log detail ---
  const handleLogRowClick = (record: LogEntry) => {
    setSelectedLog(record);
    setDrawerOpen(true);
  };

  // --- Agent options for filter ---
  const agentOptions = agents
    .filter((a) => a.status === 'active')
    .map((a) => ({ label: a.name, value: a.agent_id }));

  // --- Log table columns ---
  const logColumns = [
    {
      title: '时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
      width: 180,
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-',
    },
    {
      title: 'Agent',
      dataIndex: 'agentId',
      key: 'agentId',
      width: 160,
      ellipsis: true,
      render: (v: string) => {
        const agent = agents.find((a) => a.agent_id === v);
        return agent?.name ?? v;
      },
    },
    {
      title: 'Session ID',
      dataIndex: 'sessionId',
      key: 'sessionId',
      width: 160,
      ellipsis: true,
      render: (v: string) => v || '-',
    },
    {
      title: '级别',
      dataIndex: 'level',
      key: 'level',
      width: 80,
      render: (v: string) => <Tag color={LEVEL_COLORS[v] ?? 'default'}>{v}</Tag>,
    },
    {
      title: '消息摘要',
      dataIndex: 'message',
      key: 'message',
      ellipsis: true,
    },
  ];

  return (
    <div style={{ padding: '16px 24px' }}>
      <Title level={4} style={{ marginBottom: 16 }}>监控 Dashboard</Title>

      {/* ===== Metrics Section (Req 8.1, 8.2) ===== */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
        <Title level={5} style={{ margin: 0 }}>Agent 指标</Title>
        <Space>
          <Select
            value={metricsTimeRange}
            onChange={setMetricsTimeRange}
            options={TIME_RANGE_OPTIONS}
            style={{ width: 120 }}
          />
          <Button
            icon={<ReloadOutlined />}
            onClick={fetchMetrics}
            loading={loadingMetrics}
            size="small"
          >
            刷新
          </Button>
        </Space>
      </div>

      {metrics.length === 0 && !loadingMetrics && (
        <Card size="small" style={{ marginBottom: 24 }}>
          <Text type="secondary">暂无指标数据</Text>
        </Card>
      )}

      {metrics.map((m) => (
        <Card
          key={m.agentId}
          title={m.agentName}
          size="small"
          style={{ marginBottom: 12 }}
        >
          <Row gutter={[16, 12]}>
            <Col xs={12} sm={8} md={4}>
              <Statistic
                title="总调用次数"
                value={m.totalInvocations}
                prefix={<ApiOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={5}>
              <Statistic
                title="Input Tokens"
                value={m.inputTokens}
                prefix={<ThunderboltOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={5}>
              <Statistic
                title="Output Tokens"
                value={m.outputTokens}
                prefix={<ThunderboltOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={5}>
              <Statistic
                title="平均延迟"
                value={m.avgLatencyMs}
                suffix="ms"
                prefix={<ClockCircleOutlined />}
                precision={1}
              />
            </Col>
            <Col xs={12} sm={8} md={5}>
              <Statistic
                title="错误率"
                value={m.errorRate}
                suffix="%"
                prefix={<WarningOutlined />}
                precision={2}
                valueStyle={{ color: m.errorRate > 5 ? '#ff4d4f' : undefined }}
              />
            </Col>
          </Row>
        </Card>
      ))}

      {/* ===== Traces Section ===== */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, marginTop: 24 }}>
        <Title level={5} style={{ margin: 0 }}>Traces</Title>
        <Space>
          <Input
            placeholder="Session ID"
            value={traceSessionId}
            onChange={(e) => setTraceSessionId(e.target.value)}
            allowClear
            style={{ width: 200 }}
            size="small"
          />
          <Select
            value={tracesTimeRange}
            onChange={setTracesTimeRange}
            options={TIME_RANGE_OPTIONS}
            style={{ width: 120 }}
            size="small"
          />
          <Button
            icon={<ReloadOutlined />}
            onClick={fetchTraces}
            loading={loadingTraces}
            size="small"
          >
            刷新
          </Button>
        </Space>
      </div>

      <Card size="small" style={{ marginBottom: 24 }}>
        <Table
          dataSource={traces}
          rowKey="traceId"
          size="small"
          loading={loadingTraces}
          pagination={{ pageSize: 15, showSizeChanger: true }}
          scroll={{ x: 'max-content' }}
          onRow={(record) => ({
            onClick: () => handleTraceRowClick(record),
            style: { cursor: 'pointer' },
          })}
          columns={[
            {
              title: 'Trace ID',
              dataIndex: 'traceId',
              key: 'traceId',
              width: 220,
              ellipsis: true,
              render: (v: string) => (
                <Tooltip title={v}>
                  <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{v}</span>
                </Tooltip>
              ),
            },
            {
              title: '服务',
              dataIndex: 'serviceName',
              key: 'serviceName',
              width: 180,
              ellipsis: true,
            },
            {
              title: '耗时',
              dataIndex: 'duration',
              key: 'duration',
              width: 100,
              sorter: (a: TraceSummary, b: TraceSummary) => a.duration - b.duration,
              render: (v: number) => `${(v * 1000).toFixed(0)}ms`,
            },
            {
              title: '状态',
              key: 'status',
              width: 80,
              render: (_: unknown, r: TraceSummary) => {
                if (r.hasFault) return <Tag color="red">Fault</Tag>;
                if (r.hasError) return <Tag color="orange">Error</Tag>;
                if (r.hasThrottle) return <Tag color="gold">Throttle</Tag>;
                return <Tag color="green">OK</Tag>;
              },
            },
            {
              title: 'HTTP',
              key: 'http',
              width: 100,
              render: (_: unknown, r: TraceSummary) =>
                r.httpStatus ? `${r.httpMethod || ''} ${r.httpStatus}` : '-',
            },
          ]}
        />
      </Card>

      {/* Trace detail drawer */}
      <Drawer
        title={
          <Space>
            <ApartmentOutlined />
            <span>Trace 详情</span>
            {selectedTraceDetail && (
              <Tag style={{ fontFamily: 'monospace', fontSize: 11 }}>
                {selectedTraceDetail.traceId}
              </Tag>
            )}
          </Space>
        }
        open={traceDrawerOpen}
        onClose={() => setTraceDrawerOpen(false)}
        width={680}
      >
        {loadingTraceDetail && <Text type="secondary">加载中...</Text>}
        {selectedTraceDetail && !loadingTraceDetail && (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            {selectedTraceDetail.segments.map((seg) => {
              const totalMs = seg.duration * 1000;
              return (
                <Card
                  key={seg.id}
                  size="small"
                  title={
                    <Space>
                      {seg.error || seg.fault ? (
                        <CloseCircleOutlined style={{ color: '#ff4d4f' }} />
                      ) : (
                        <CheckCircleOutlined style={{ color: '#52c41a' }} />
                      )}
                      <span>{seg.name}</span>
                      <Tag>{totalMs.toFixed(0)}ms</Tag>
                    </Space>
                  }
                >
                  {/* Span waterfall */}
                  {seg.subsegments.length > 0 ? (
                    <div style={{ fontSize: 12 }}>
                      {seg.subsegments.map((span, idx) => {
                        const spanMs = span.duration * 1000;
                        const offsetPct = totalMs > 0
                          ? ((span.startTime - seg.startTime) / seg.duration) * 100
                          : 0;
                        const widthPct = totalMs > 0
                          ? (span.duration / seg.duration) * 100
                          : 100;
                        return (
                          <div
                            key={span.id || idx}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              marginBottom: 4,
                              paddingLeft: span.depth * 16,
                            }}
                          >
                            <div style={{ width: 180, flexShrink: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              <Tooltip title={span.name}>
                                {span.error || span.fault ? (
                                  <CloseCircleOutlined style={{ color: '#ff4d4f', marginRight: 4 }} />
                                ) : null}
                                {span.name}
                              </Tooltip>
                            </div>
                            <div style={{ flex: 1, position: 'relative', height: 18, background: '#f5f5f5', borderRadius: 2 }}>
                              <div
                                style={{
                                  position: 'absolute',
                                  left: `${Math.min(offsetPct, 100)}%`,
                                  width: `${Math.max(Math.min(widthPct, 100 - offsetPct), 1)}%`,
                                  height: '100%',
                                  background: span.error || span.fault ? '#ff4d4f' : '#1677ff',
                                  borderRadius: 2,
                                  opacity: 0.7,
                                }}
                              />
                            </div>
                            <div style={{ width: 60, textAlign: 'right', flexShrink: 0, marginLeft: 8 }}>
                              {spanMs.toFixed(0)}ms
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <Text type="secondary">无子 span 数据</Text>
                  )}

                  {/* Annotations */}
                  {Object.keys(seg.annotations).length > 0 && (
                    <div style={{ marginTop: 8 }}>
                      <Text type="secondary" style={{ fontSize: 12 }}>Annotations:</Text>
                      <div style={{ marginTop: 4 }}>
                        {Object.entries(seg.annotations).map(([k, v]) => (
                          <Tag key={k} style={{ marginBottom: 4 }}>{k}: {String(v)}</Tag>
                        ))}
                      </div>
                    </div>
                  )}
                </Card>
              );
            })}
            {selectedTraceDetail.segments.length === 0 && (
              <Text type="secondary">暂无 Trace 段数据</Text>
            )}
          </Space>
        )}
      </Drawer>

      {/* ===== Logs Section (Req 8.3, 8.4, 8.5) ===== */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, marginTop: 24 }}>
        <Title level={5} style={{ margin: 0 }}>日志</Title>
        <Button
          icon={<ReloadOutlined />}
          onClick={fetchLogs}
          loading={loadingLogs}
          size="small"
        >
          刷新
        </Button>
      </div>

      {/* Log filters */}
      <Card size="small" style={{ marginBottom: 12 }}>
        <Space wrap size="middle">
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>Agent</Text>
            <Select
              allowClear
              placeholder="全部"
              value={logAgentId || undefined}
              onChange={(v) => setLogAgentId(v ?? '')}
              options={agentOptions}
              style={{ width: 180, display: 'block' }}
            />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>Session ID</Text>
            <Input
              placeholder="输入 Session ID"
              value={logSessionId}
              onChange={(e) => setLogSessionId(e.target.value)}
              allowClear
              style={{ width: 200, display: 'block' }}
            />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>时间范围</Text>
            <Select
              value={logsTimeRange}
              onChange={setLogsTimeRange}
              options={TIME_RANGE_OPTIONS}
              style={{ width: 120, display: 'block' }}
            />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>日志级别</Text>
            <Select
              allowClear
              placeholder="全部"
              value={logLevel || undefined}
              onChange={(v) => setLogLevel(v ?? '')}
              options={LOG_LEVEL_OPTIONS}
              style={{ width: 120, display: 'block' }}
            />
          </div>
        </Space>
      </Card>

      {/* Log table */}
      <Card size="small">
        <Table
          dataSource={logs}
          columns={logColumns}
          rowKey={(_, i) => String(i)}
          size="small"
          loading={loadingLogs}
          pagination={{ pageSize: 20, showSizeChanger: true }}
          scroll={{ x: 'max-content' }}
          onRow={(record) => ({
            onClick: () => handleLogRowClick(record),
            style: { cursor: 'pointer' },
          })}
        />
      </Card>

      {/* Log detail drawer (Req 8.5) */}
      <Drawer
        title="日志详情"
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        width={520}
      >
        {selectedLog && (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <div>
              <Text type="secondary">时间</Text>
              <div>{selectedLog.timestamp ? new Date(selectedLog.timestamp).toLocaleString('zh-CN') : '-'}</div>
            </div>
            <div>
              <Text type="secondary">Agent</Text>
              <div>{agents.find((a) => a.agent_id === selectedLog.agentId)?.name ?? selectedLog.agentId}</div>
            </div>
            <div>
              <Text type="secondary">Session ID</Text>
              <div>{selectedLog.sessionId || '-'}</div>
            </div>
            <div>
              <Text type="secondary">级别</Text>
              <div><Tag color={LEVEL_COLORS[selectedLog.level] ?? 'default'}>{selectedLog.level}</Tag></div>
            </div>
            <div>
              <Text type="secondary">完整内容</Text>
              <Paragraph
                style={{
                  background: '#fafafa',
                  padding: 12,
                  borderRadius: 6,
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-all',
                  maxHeight: 400,
                  overflow: 'auto',
                }}
              >
                {selectedLog.fullContent || selectedLog.message}
              </Paragraph>
            </div>
          </Space>
        )}
      </Drawer>
    </div>
  );
}
