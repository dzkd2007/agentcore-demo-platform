import { useEffect, useState, useCallback } from 'react';
import { Tabs, Tag, Tooltip, Button, Typography, Spin, Empty } from 'antd';
import { DeleteOutlined, ReloadOutlined } from '@ant-design/icons';
import { apiGet, apiDelete } from '../api/client';
import type { ShortTermMemoryEvent, LongTermMemoryRecord } from '../types';

const { Text } = Typography;

const TYPE_CONFIG: Record<
  LongTermMemoryRecord['type'],
  { label: string; color: string }
> = {
  summary: { label: '摘要', color: 'blue' },
  semantic: { label: '事实', color: 'green' },
  preference: { label: '偏好', color: 'orange' },
};

function LongTermTab({ sessionId }: { sessionId: string }) {
  const [records, setRecords] = useState<LongTermMemoryRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [typeFilter, setTypeFilter] = useState<string>('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ sessionId });
      if (typeFilter) params.set('type', typeFilter);
      const data = await apiGet<{ records: LongTermMemoryRecord[] }>(
        `/api/memory/long-term?${params.toString()}`,
      );
      setRecords(data.records ?? []);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [sessionId, typeFilter]);

  useEffect(() => { load(); }, [load]);

  const handleDelete = async (recordId: string) => {
    try {
      await apiDelete(`/api/memory/long-term/${encodeURIComponent(recordId)}`);
      setRecords((prev) => prev.filter((r) => r.recordId !== recordId));
    } catch {
      // ignore
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
        <div style={{ display: 'flex', gap: 4 }}>
          {['', 'summary', 'preference', 'semantic'].map((t) => (
            <Tag
              key={t || 'all'}
              color={typeFilter === t ? 'blue' : undefined}
              style={{ cursor: 'pointer', fontSize: 10 }}
              onClick={() => setTypeFilter(t)}
            >
              {t || '全部'}
            </Tag>
          ))}
        </div>
        <Button size="small" icon={<ReloadOutlined />} onClick={load} type="text" />
      </div>
      {loading ? (
        <Spin size="small" style={{ display: 'block', margin: '24px auto' }} />
      ) : records.length === 0 ? (
        <Empty description="暂无长期记忆" image={Empty.PRESENTED_IMAGE_SIMPLE} />
      ) : (
        records.map((r) => {
          const cfg = TYPE_CONFIG[r.type] ?? TYPE_CONFIG.summary;
          return (
            <div
              key={r.recordId}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '4px 0',
                borderBottom: '1px solid #f5f5f5',
              }}
            >
              <Button
                type="text"
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={() => handleDelete(r.recordId)}
                style={{ flexShrink: 0 }}
              />
              <Tag color={cfg.color} style={{ flexShrink: 0, fontSize: 10 }}>
                {cfg.label}
              </Tag>
              <Tooltip title={r.content} placement="left">
                <Text
                  ellipsis
                  style={{ flex: 1, fontSize: 12, cursor: 'default' }}
                >
                  {r.content}
                </Text>
              </Tooltip>
            </div>
          );
        })
      )}
    </div>
  );
}

const ROLE_COLORS: Record<string, string> = {
  user: '#1677ff',
  assistant: '#52c41a',
  tool: '#faad14',
};

function ShortTermTab({ sessionId }: { sessionId: string }) {
  const [events, setEvents] = useState<ShortTermMemoryEvent[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiGet<{ events: ShortTermMemoryEvent[] }>(
        `/api/memory/${sessionId}/short-term`,
      );
      setEvents(data.events ?? []);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => { load(); }, [load]);

  const handleDelete = async (eventId: string) => {
    try {
      await apiDelete(`/api/memory/${sessionId}/short-term/${encodeURIComponent(eventId)}`);
      setEvents((prev) => prev.filter((e) => e.eventId !== eventId));
    } catch {
      // ignore
    }
  };

  if (loading) return <Spin size="small" style={{ display: 'block', margin: '24px auto' }} />;
  if (events.length === 0) return <Empty description="暂无对话历史" image={Empty.PRESENTED_IMAGE_SIMPLE} />;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      <div style={{ textAlign: 'right', marginBottom: 4 }}>
        <Button size="small" icon={<ReloadOutlined />} onClick={load} type="text" />
      </div>
      {events.map((evt) => (
        <div
          key={evt.eventId}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            padding: '4px 0',
            borderBottom: '1px solid #f5f5f5',
          }}
        >
          <Button
            type="text"
            size="small"
            danger
            icon={<DeleteOutlined />}
            onClick={() => handleDelete(evt.eventId)}
            style={{ flexShrink: 0 }}
          />
          <Tag
            color={ROLE_COLORS[evt.role] ?? '#8c8c8c'}
            style={{ flexShrink: 0, fontSize: 10 }}
          >
            {evt.role}
          </Tag>
          {evt.toolName && (
            <Tag style={{ flexShrink: 0, fontSize: 10 }}>{evt.toolName}</Tag>
          )}
          <Tooltip title={evt.content} placement="left">
            <Text
              ellipsis
              style={{ flex: 1, fontSize: 12, cursor: 'default' }}
            >
              {evt.content}
            </Text>
          </Tooltip>
          <Text type="secondary" style={{ flexShrink: 0, fontSize: 10 }}>
            {new Date(evt.timestamp).toLocaleTimeString()}
          </Text>
        </div>
      ))}
    </div>
  );
}

export function MemoryPanel({ sessionId }: { sessionId: string }) {
  return (
    <div style={{
      padding: '0 8px',
      height: '100%',
      display: 'flex',
      flexDirection: 'column',
      overflow: 'hidden',
    }}>
      <Tabs
        defaultActiveKey="long-term"
        size="small"
        style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}
        items={[
          {
            key: 'long-term',
            label: 'Long-term',
            children: (
              <div style={{ overflow: 'auto', maxHeight: 'calc(100vh - 80px)' }}>
                <LongTermTab sessionId={sessionId} />
              </div>
            ),
          },
          {
            key: 'short-term',
            label: 'Short-term',
            children: (
              <div style={{ overflow: 'auto', maxHeight: 'calc(100vh - 80px)' }}>
                <ShortTermTab sessionId={sessionId} />
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
