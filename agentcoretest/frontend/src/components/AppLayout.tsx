import { useCallback, useRef, useState } from 'react';
import { Sidebar } from './Sidebar';
import { ChatView } from './ChatView';
import { RightPanel } from './RightPanel';
import { PolicyView } from './PolicyView';
import { EvalView } from './EvalView';
import { MonitorView } from './MonitorView';
import { useAppState } from '../state/AppContext';

const SIDEBAR_WIDTH = 220;
const MIN_RIGHT = 200;
const MAX_RIGHT = 800;
const DEFAULT_RIGHT = 360;

export function AppLayout() {
  const { state } = useAppState();
  const { currentView } = state;
  const isChat = currentView === 'chat';

  const [rightWidth, setRightWidth] = useState(DEFAULT_RIGHT);
  const dragging = useRef(false);

  const onMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    dragging.current = true;
    const startX = e.clientX;
    const startW = rightWidth;

    const onMove = (ev: MouseEvent) => {
      if (!dragging.current) return;
      const delta = startX - ev.clientX; // dragging left = wider
      setRightWidth(Math.min(MAX_RIGHT, Math.max(MIN_RIGHT, startW + delta)));
    };
    const onUp = () => {
      dragging.current = false;
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  }, [rightWidth]);

  return (
    <div style={{ display: 'flex', height: '100vh', overflow: 'hidden' }}>
      <div style={{ width: SIDEBAR_WIDTH, flexShrink: 0 }}>
        <Sidebar />
      </div>

      {isChat ? (
        <>
          <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
            <ChatView />
          </div>
          {/* Drag handle */}
          <div
            onMouseDown={onMouseDown}
            style={{
              width: 5,
              cursor: 'col-resize',
              background: dragging.current ? '#1677ff' : '#f0f0f0',
              flexShrink: 0,
              transition: 'background 0.15s',
            }}
            onMouseEnter={(e) => { (e.target as HTMLElement).style.background = '#d9d9d9'; }}
            onMouseLeave={(e) => { if (!dragging.current) (e.target as HTMLElement).style.background = '#f0f0f0'; }}
          />
          <div style={{ width: rightWidth, flexShrink: 0, overflow: 'hidden', height: '100%' }}>
            <RightPanel />
          </div>
        </>
      ) : (
        <div style={{ flex: 1, minWidth: 0, overflow: 'auto' }}>
          {currentView === 'eval' && <EvalView />}
          {currentView === 'policy' && <PolicyView />}
          {currentView === 'monitor' && <MonitorView />}
        </div>
      )}
    </div>
  );
}
