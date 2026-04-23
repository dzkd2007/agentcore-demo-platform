import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  type ReactNode,
} from 'react';
import {
  signIn,
  signOut,
  getCurrentUser,
  fetchAuthSession,
} from 'aws-amplify/auth';
import type { UserInfo } from '../types';

interface AuthContextValue {
  user: UserInfo | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  getAccessToken: () => Promise<string | null>;
  isAdmin: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

/** Extract Cognito groups from the ID token payload. */
function extractGroups(payload: Record<string, unknown> | undefined): string[] {
  if (!payload) return [];
  const groups = payload['cognito:groups'];
  if (Array.isArray(groups)) return groups as string[];
  return [];
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [loading, setLoading] = useState(true);

  /** Attempt to load the current authenticated user on mount. */
  const loadUser = useCallback(async () => {
    try {
      const currentUser = await getCurrentUser();
      const session = await fetchAuthSession();
      const groups = extractGroups(
        session.tokens?.idToken?.payload as Record<string, unknown> | undefined,
      );
      setUser({ username: currentUser.username, groups });
    } catch {
      // Not authenticated
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser();
  }, [loadUser]);

  const login = useCallback(
    async (username: string, password: string) => {
      const result = await signIn({ username, password });
      if (
        result.nextStep?.signInStep ===
        'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED'
      ) {
        // For demo: auto-confirm with the same password
        const { confirmSignIn } = await import('aws-amplify/auth');
        await confirmSignIn({ challengeResponse: password });
      }
      await loadUser();
    },
    [loadUser],
  );

  const logout = useCallback(async () => {
    await signOut();
    setUser(null);
  }, []);

  const getAccessToken = useCallback(async (): Promise<string | null> => {
    try {
      const session = await fetchAuthSession();
      return session.tokens?.accessToken?.toString() ?? null;
    } catch {
      return null;
    }
  }, []);

  const isAdmin = user?.groups.includes('admin') ?? false;

  return (
    <AuthContext.Provider
      value={{ user, loading, login, logout, getAccessToken, isAdmin }}
    >
      {children}
    </AuthContext.Provider>
  );
}
