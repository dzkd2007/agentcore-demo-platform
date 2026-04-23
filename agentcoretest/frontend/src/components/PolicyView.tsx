import { useState, useCallback } from 'react';
import { Tabs } from 'antd';
import { PolicyEditorTab } from './PolicyEditorTab';
import { PolicyListTab } from './PolicyListTab';
import { GuardrailManagerTab } from './GuardrailManagerTab';

interface EditingPolicy {
  policyId: string;
  name: string;
  cedarCode: string;
  gatewayId: string;
}

export function PolicyView() {
  const [activeTab, setActiveTab] = useState('editor');
  const [editingPolicy, setEditingPolicy] = useState<EditingPolicy | null>(null);

  const handleEditPolicy = useCallback((policy: EditingPolicy) => {
    setEditingPolicy(policy);
    setActiveTab('editor');
  }, []);

  const items = [
    {
      key: 'editor',
      label: 'Policy 编辑',
      children: (
        <PolicyEditorTab
          key={editingPolicy?.policyId ?? 'new'}
          policyId={editingPolicy?.policyId}
          name={editingPolicy?.name}
          cedarCode={editingPolicy?.cedarCode}
          gatewayId={editingPolicy?.gatewayId}
        />
      ),
    },
    {
      key: 'list',
      label: 'Policy 列表',
      children: <PolicyListTab onEditPolicy={handleEditPolicy} />,
    },
    {
      key: 'guardrail',
      label: 'Guardrail 管理',
      children: <GuardrailManagerTab />,
    },
  ];

  return (
    <div style={{ padding: '16px 24px' }}>
      <Tabs
        activeKey={activeTab}
        onChange={(key) => {
          setActiveTab(key);
          if (key !== 'editor') setEditingPolicy(null);
        }}
        items={items}
      />
    </div>
  );
}
