import { useEffect } from 'react';
import { Menu, Typography, Avatar, Tooltip } from 'antd';
import {
  RobotOutlined,
  ExperimentOutlined,
  SafetyCertificateOutlined,
  DashboardOutlined,
  LogoutOutlined,
} from '@ant-design/icons';
import { useAuth } from '../auth/AuthProvider';
import { useAppState } from '../state/AppContext';
import { apiGet } from '../api/client';
import type { AgentMeta, ViewType } from '../types';

const { Text } = Typography;

export function Sidebar() {
  const { user, logout, isAdmin } = useAuth();
  const { state, dispatch } = useAppState();
  const { agents, selectedAgentId, currentView } = state;

  // Load agents from registry on mount
  useEffect(() => {
    let cancelled = false;
    apiGet<{ agents: AgentMeta[] }>('/api/agents')
      .then((data) => {
        if (!cancelled) dispatch({ type: 'SET_AGENTS', agents: data.agents ?? [] });
      })
      .catch(() => {
        // silently ignore — agents list stays empty
      });
    return () => { cancelled = true; };
  }, [dispatch]);

  const handleAgentClick = (agentId: string) => {
    dispatch({ type: 'SELECT_AGENT', agentId });
  };

  const handleToggleView = (view: ViewType) => {
    if (state.currentView === view) {
      // Toggle back to chat
      dispatch({ type: 'SET_VIEW', view: 'chat' });
    } else {
      dispatch({ type: 'SET_VIEW', view });
    }
  };

  // Build menu items
  const agentItems = agents
    .filter((a) => a.status === 'active')
    .map((a) => ({
      key: `agent-${a.agent_id}`,
      icon: <RobotOutlined />,
      label: a.name,
      onClick: () => handleAgentClick(a.agent_id),
    }));

  const adminItems = isAdmin
    ? [
        { type: 'divider' as const },
        {
          key: 'eval',
          icon: <ExperimentOutlined />,
          label: '评估',
          onClick: () => handleToggleView('eval'),
        },
        {
          key: 'policy',
          icon: <SafetyCertificateOutlined />,
          label: 'Policy',
          onClick: () => handleToggleView('policy'),
        },
      ]
    : [];

  // Determine selected key
  let selectedKeys: string[] = [];
  if (currentView === 'chat' && selectedAgentId) {
    selectedKeys = [`agent-${selectedAgentId}`];
  } else if (currentView !== 'chat') {
    selectedKeys = [currentView];
  }

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '100%',
        background: '#fff',
        borderRight: '1px solid #f0f0f0',
      }}
    >
      {/* Header */}
      <div style={{ padding: '16px 16px 8px', borderBottom: '1px solid #f0f0f0' }}>
        <Text strong style={{ fontSize: 16 }}>AgentCore Demo</Text>
      </div>

      {/* Agent list + admin buttons */}
      <div style={{ flex: 1, overflow: 'auto' }}>
        <Menu
          mode="inline"
          selectedKeys={selectedKeys}
          items={[
            { key: 'agents-group', label: 'Agents', type: 'group', children: agentItems },
            ...adminItems,
          ]}
          style={{ border: 'none' }}
        />
      </div>

      {/* Bottom bar: monitor icon + user info */}
      <div
        style={{
          padding: '8px 16px',
          borderTop: '1px solid #f0f0f0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Avatar size="small" style={{ backgroundColor: '#1677ff' }}>
            {user?.username?.[0]?.toUpperCase() ?? 'U'}
          </Avatar>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {user?.username}
          </Text>
        </div>
        <div style={{ display: 'flex', gap: 4 }}>
          {isAdmin && (
            <Tooltip title="监控">
              <DashboardOutlined
                style={{
                  fontSize: 18,
                  cursor: 'pointer',
                  color: currentView === 'monitor' ? '#1677ff' : '#8c8c8c',
                }}
                onClick={() => handleToggleView('monitor')}
              />
            </Tooltip>
          )}
          <Tooltip title="登出">
            <LogoutOutlined
              style={{ fontSize: 18, cursor: 'pointer', color: '#8c8c8c' }}
              onClick={logout}
            />
          </Tooltip>
        </div>
      </div>
    </div>
  );
}
