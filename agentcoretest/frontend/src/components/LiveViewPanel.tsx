import { Typography, Button } from 'antd';
import { DesktopOutlined, CloseOutlined } from '@ant-design/icons';
import { useAppState } from '../state/AppContext';

const { Text } = Typography;

/**
 * LiveViewPanel — displays DCV Live View via iframe using presigned URL.
 * In production this would use the AWS DCV Web Client SDK;
 * here we use an iframe as a lightweight placeholder that works with the presigned URL.
 */
export function LiveViewPanel({
  sessionId,
  url,
}: {
  sessionId: string;
  url: string;
}) {
  const { dispatch } = useAppState();

  const handleClose = () => {
    dispatch({ type: 'CLEAR_LIVE_VIEW', sessionId });
  };

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '100%',
        background: '#000',
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '6px 12px',
          background: '#1a1a1a',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <DesktopOutlined style={{ color: '#52c41a' }} />
          <Text style={{ color: '#fff', fontSize: 12 }}>Live View</Text>
        </div>
        <Button
          type="text"
          size="small"
          icon={<CloseOutlined style={{ color: '#fff' }} />}
          onClick={handleClose}
        />
      </div>
      <iframe
        src={url}
        title="DCV Live View"
        style={{
          flex: 1,
          border: 'none',
          width: '100%',
        }}
        sandbox="allow-scripts allow-same-origin"
      />
    </div>
  );
}
