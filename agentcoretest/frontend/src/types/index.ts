// --- Core App State ---

export type ViewType = 'chat' | 'eval' | 'policy' | 'monitor';

export interface AppState {
  currentView: ViewType;
  selectedAgentId: string | null;
  sessions: Map<string, SessionState>;
  activeSessionId: string | null;
  agents: AgentMeta[];
  user: UserInfo | null;
}

export interface UserInfo {
  username: string;
  groups: string[];
}

export interface SessionState {
  sessionId: string;
  agentId: string;
  messages: Message[];
  guardrailId?: string;
  liveView?: { url: string; active: boolean };
}

// --- Agent ---

export interface AgentMeta {
  agent_id: string;
  name: string;
  description: string;
  agent_type: 'built-in' | 'custom';
  status: 'active' | 'inactive' | 'deploying';
}

// --- Chat ---

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  toolCalls?: ToolCallInfo[];
  liveView?: { presignedUrl: string; sessionId: string };
  codePreview?: { code: string; language: string; deployable: boolean };
}

export interface ToolCallInfo {
  toolName: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  policyResult?: 'allowed' | 'denied';
}

// --- Memory ---

export interface ShortTermMemoryEvent {
  eventId: string;
  sessionId: string;
  role: 'user' | 'assistant' | 'tool';
  content: string;
  timestamp: string;
  toolName?: string;
}

export interface LongTermMemoryRecord {
  recordId: string;
  content: string;
  type: 'summary' | 'semantic' | 'preference';
  namespace: string;
  relevanceScore?: number;
  createdAt: string;
}

// --- Eval ---

export interface EvalConfig {
  enabled: boolean;
  samplingRate: number;
  evaluators: string[];
}

export interface EvalResult {
  sessionId: string;
  traceId: string;
  timestamp: string;
  scores: Record<string, number>;
  totalScore: number;
  details?: { input: string; output: string; reasoning: string };
}

export interface EvalScoreOverview {
  [dimension: string]: { average: number; count: number };
}

// --- API Error ---

export interface ApiError {
  statusCode: number;
  errorCode: string;
  message: string;
}
