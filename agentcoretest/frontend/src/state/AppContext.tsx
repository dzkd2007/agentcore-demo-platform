import {
  createContext,
  useContext,
  useReducer,
  type ReactNode,
  type Dispatch,
} from 'react';
import type {
  AppState,
  ViewType,
  AgentMeta,
  SessionState,
  Message,
  UserInfo,
} from '../types';

// ---- Actions ----

export type AppAction =
  | { type: 'SET_VIEW'; view: ViewType }
  | { type: 'SELECT_AGENT'; agentId: string }
  | { type: 'SET_AGENTS'; agents: AgentMeta[] }
  | { type: 'SET_USER'; user: UserInfo | null }
  | { type: 'CREATE_SESSION'; session: SessionState }
  | { type: 'SET_ACTIVE_SESSION'; sessionId: string }
  | { type: 'ADD_MESSAGE'; sessionId: string; message: Message }
  | { type: 'SET_LIVE_VIEW'; sessionId: string; url: string; active: boolean }
  | { type: 'CLEAR_LIVE_VIEW'; sessionId: string }
  | { type: 'SET_SESSION_GUARDRAIL'; sessionId: string; guardrailId: string }
  | { type: 'DELETE_SESSION'; sessionId: string };

// ---- Initial state ----

export const initialState: AppState = {
  currentView: 'chat',
  selectedAgentId: null,
  sessions: new Map(),
  activeSessionId: null,
  agents: [],
  user: null,
};

// ---- Reducer ----

export function appReducer(state: AppState, action: AppAction): AppState {
  switch (action.type) {
    case 'SET_VIEW':
      return { ...state, currentView: action.view };

    case 'SELECT_AGENT':
      return {
        ...state,
        selectedAgentId: action.agentId,
        currentView: 'chat',
      };

    case 'SET_AGENTS':
      return { ...state, agents: action.agents };

    case 'SET_USER':
      return { ...state, user: action.user };

    case 'CREATE_SESSION': {
      const next = new Map(state.sessions);
      next.set(action.session.sessionId, action.session);
      return {
        ...state,
        sessions: next,
        activeSessionId: action.session.sessionId,
      };
    }

    case 'SET_ACTIVE_SESSION':
      return { ...state, activeSessionId: action.sessionId };

    case 'ADD_MESSAGE': {
      const session = state.sessions.get(action.sessionId);
      if (!session) return state;
      const next = new Map(state.sessions);
      next.set(action.sessionId, {
        ...session,
        messages: [...session.messages, action.message],
      });
      return { ...state, sessions: next };
    }

    case 'SET_LIVE_VIEW': {
      const session = state.sessions.get(action.sessionId);
      if (!session) return state;
      const next = new Map(state.sessions);
      next.set(action.sessionId, {
        ...session,
        liveView: { url: action.url, active: action.active },
      });
      return { ...state, sessions: next };
    }

    case 'CLEAR_LIVE_VIEW': {
      const session = state.sessions.get(action.sessionId);
      if (!session) return state;
      const next = new Map(state.sessions);
      next.set(action.sessionId, { ...session, liveView: undefined });
      return { ...state, sessions: next };
    }

    case 'SET_SESSION_GUARDRAIL': {
      const session = state.sessions.get(action.sessionId);
      if (!session) return state;
      const next = new Map(state.sessions);
      next.set(action.sessionId, {
        ...session,
        guardrailId: action.guardrailId,
      });
      return { ...state, sessions: next };
    }

    case 'DELETE_SESSION': {
      const next = new Map(state.sessions);
      next.delete(action.sessionId);
      const remaining = Array.from(next.keys());
      return {
        ...state,
        sessions: next,
        activeSessionId: state.activeSessionId === action.sessionId
          ? (remaining[remaining.length - 1] ?? null)
          : state.activeSessionId,
      };
    }

    default:
      return state;
  }
}

// ---- localStorage persistence ----

const STORAGE_KEY = 'agentcore-demo-sessions';

function saveToStorage(state: AppState) {
  try {
    const data = {
      sessions: Array.from(state.sessions.entries()),
      activeSessionId: state.activeSessionId,
      selectedAgentId: state.selectedAgentId,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch {
    // ignore quota errors
  }
}

function loadFromStorage(): Partial<AppState> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const data = JSON.parse(raw);
    return {
      sessions: new Map(data.sessions ?? []),
      activeSessionId: data.activeSessionId ?? null,
      selectedAgentId: data.selectedAgentId ?? null,
    };
  } catch {
    return {};
  }
}

// ---- Context ----

interface AppContextValue {
  state: AppState;
  dispatch: Dispatch<AppAction>;
}

const AppContext = createContext<AppContextValue | null>(null);

export function useAppState() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useAppState must be used within AppProvider');
  return ctx;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(appReducer, initialState, (init) => {
    const saved = loadFromStorage();
    return { ...init, ...saved };
  });

  // Persist on every state change
  saveToStorage(state);

  return (
    <AppContext.Provider value={{ state, dispatch }}>
      {children}
    </AppContext.Provider>
  );
}
