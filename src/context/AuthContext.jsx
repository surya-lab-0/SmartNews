import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  getCurrentUser,
  loginUser,
  logoutUser,
} from '../services/subscriptionService';

const AuthContext = createContext({
  user: null,
  loading: false,
  isAuthenticated: false,
  isAdmin: false,
  login: async () => null,
  logout: async () => {},
  refreshUser: async () => null,
});

export function AuthProvider({ children, initialUser = undefined }) {
  const [user, setUser] = useState(initialUser === undefined ? null : initialUser);
  const [loading, setLoading] = useState(initialUser === undefined);

  const refreshUser = useCallback(async () => {
    try {
      const current = await getCurrentUser();
      setUser(current);
      return current;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialUser !== undefined) return;
    refreshUser();
  }, [initialUser, refreshUser]);

  const login = useCallback(async (credentials) => {
    const loggedInUser = await loginUser(credentials);
    setUser(loggedInUser);
    return loggedInUser;
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        isAdmin: Boolean(user?.is_admin),
        login,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
