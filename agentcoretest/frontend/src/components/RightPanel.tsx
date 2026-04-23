import { Typography } from 'antd';
import { useAppState } from '../state/AppContext';
import { MemoryPanel } from './MemoryPanel';
import { LiveViewPanel } from './LiveViewPanel';

const { Text } = Typography;

/**
 * RightPanel — shows LiveView when a web_browser session is active,
 * otherwise shows the MemoryPanel for the current session.
 */
export function RightPanel() {
  const { state } = useAppState();
  const { activeSessionId, sessions } = state;

  if (!activeSessionId) {
    return (
      <div style={{ padding: 24, textAlign: 'center' }}>
        <Text type="secondary">选择会话查看 Memory</Text>
      </div>
    );
  }

  const session = sessions.get(activeSessionId);
  if (!session) {
    return (
      <div style={{ padding: 24, textAlign: 'center' }}>
        <Text type="secondary">会话不存在</Text>
      </div>
    );
  }

  // If live view is active, show LiveViewPanel
  if (session.liveView?.active && session.liveView.url) {
    return (
      <LiveViewPanel
        sessionId={session.sessionId}
        url={session.liveView.url}
      />
    );
  }

  // Otherwise show MemoryPanel
  return <MemoryPanel sessionId={session.sessionId} />;
}
