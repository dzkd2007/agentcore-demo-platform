import { useCallback, useEffect, useState } from 'react';
import { Button, message, Popconfirm, Space, Table, Tag } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { apiDelete, apiGet } from '../api/client';

// --- Types ---

interface PolicyItem {
  policyId: string;
  name: string;
  gatewayId: string;
  cedarCode: string;
  status: string;
  createdAt: string;
}

export interface PolicyListTabProps {
  onEditPolicy: (policy: {
    policyId: string;
    name: string;
    cedarCode: string;
    gatewayId: string;
  }) => void;
}

// --- Component ---

export function PolicyListTab({ onEditPolicy }: PolicyListTabProps) {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchPolicies = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await apiGet<{ policies: PolicyItem[] }>('/api/policy');
      setPolicies(resp.policies);
    } catch {
      message.error('获取 Policy 列表失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPolicies();
  }, [fetchPolicies]);

  const handleDelete = useCallback(
    async (policyId: string) => {
      try {
        await apiDelete<{ message: string; policyId: string }>(
          `/api/policy/${policyId}`,
        );
        message.success('Policy 已删除');
        fetchPolicies();
      } catch {
        message.error('删除 Policy 失败');
      }
    },
    [fetchPolicies],
  );

  const handleToggleStatus = useCallback((policyId: string) => {
    setPolicies((prev) =>
      prev.map((p) =>
        p.policyId === policyId
          ? { ...p, status: p.status === 'active' ? 'inactive' : 'active' }
          : p,
      ),
    );
  }, []);

  const columns = [
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
    },
    {
      title: '关联 Gateway',
      dataIndex: 'gatewayId',
      key: 'gatewayId',
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => (
        <Tag color={status === 'active' ? 'green' : 'default'}>
          {status === 'active' ? '已启用' : '已禁用'}
        </Tag>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'createdAt',
      key: 'createdAt',
    },
    {
      title: '操作',
      key: 'actions',
      render: (_: unknown, record: PolicyItem) => (
        <Space>
          <Button
            type="link"
            size="small"
            onClick={() =>
              onEditPolicy({
                policyId: record.policyId,
                name: record.name,
                cedarCode: record.cedarCode,
                gatewayId: record.gatewayId,
              })
            }
          >
            编辑
          </Button>
          <Popconfirm
            title="确认删除该 Policy？"
            onConfirm={() => handleDelete(record.policyId)}
            okText="删除"
            cancelText="取消"
          >
            <Button type="link" size="small" danger>
              删除
            </Button>
          </Popconfirm>
          <Button
            type="link"
            size="small"
            onClick={() => handleToggleStatus(record.policyId)}
          >
            {record.status === 'active' ? '禁用' : '启用'}
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ padding: 16 }}>
      <div style={{ marginBottom: 16 }}>
        <Button icon={<ReloadOutlined />} onClick={fetchPolicies}>
          刷新
        </Button>
      </div>
      <Table
        rowKey="policyId"
        columns={columns}
        dataSource={policies}
        loading={loading}
        pagination={{ pageSize: 10 }}
      />
    </div>
  );
}
