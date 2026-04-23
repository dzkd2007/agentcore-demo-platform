import { Spin } from 'antd';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import { AppProvider } from './state/AppContext';
import { LoginPage } from './components/LoginPage';
import { AppLayout } from './components/AppLayout';

function AuthGate() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          minHeight: '100vh',
        }}
      >
        <Spin size="large" />
      </div>
    );
  }

  if (!user) return <LoginPage />;

  return (
    <AppProvider>
      <AppLayout />
    </AppProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AuthGate />
    </AuthProvider>
  );
}
