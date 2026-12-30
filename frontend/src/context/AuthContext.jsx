import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  fetchAuthConfig,
  fetchCurrentUser,
  getStoredToken,
  notifySourcesChanged,
  onUnauthorized,
  setStoredToken,
  signInWithGoogleCredential,
} from '../api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authConfig, setAuthConfig] = useState({
    google_auth_enabled: false,
    google_client_id: null,
  });
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState('');

  useEffect(() => {
    let active = true;

    async function bootstrap() {
      try {
        const config = await fetchAuthConfig();
        if (active) {
          setAuthConfig({
            google_auth_enabled: Boolean(config.google_auth_enabled),
            google_client_id: config.google_client_id || import.meta.env.VITE_GOOGLE_CLIENT_ID || null,
          });
        }
      } catch (error) {
        if (active) {
          setAuthError(error.message || 'Could not reach HireLens AI backend.');
        }
      }

      if (getStoredToken()) {
        try {
          const data = await fetchCurrentUser();
          if (active) {
            setUser(data.user || null);
          }
        } catch {
          setStoredToken('');
          if (active) {
            setUser(null);
          }
        }
      }

      if (active) {
        setLoading(false);
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return onUnauthorized(() => {
      setUser(null);
      setAuthError('Your session expired. Please sign in again.');
    });
  }, []);

  const signInWithGoogle = useCallback(async (credential) => {
    setAuthError('');
    const data = await signInWithGoogleCredential(credential);
    setUser(data.user || null);
    notifySourcesChanged();
    return data;
  }, []);

  const signOut = useCallback(() => {
    setStoredToken('');
    setUser(null);
    setAuthError('');
    if (window.google?.accounts?.id?.disableAutoSelect) {
      window.google.accounts.id.disableAutoSelect();
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        authConfig,
        loading,
        authError,
        setAuthError,
        signInWithGoogle,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider.');
  }
  return context;
}
