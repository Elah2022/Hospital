import React, { createContext, useState, useContext, useEffect } from 'react';
import * as SecureStore from 'expo-secure-store';
import api from '../services/api';

const AuthContext = createContext({});

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    checkAuth();
  }, []);

  const checkAuth = async () => {
    try {
      const token = await SecureStore.getItemAsync('authToken');
      if (token) {
        // /me/ funciona para los 4 roles (paciente y personal)
        const me = await api.getMe();
        setUser(me);
      }
    } catch (error) {
      console.log('No hay sesion activa');
      await SecureStore.deleteItemAsync('authToken');
    } finally {
      setLoading(false);
    }
  };

  // identifier = cedula (paciente) o usuario (personal)
  const login = async (identifier, password) => {
    try {
      const data = await api.login(identifier, password);
      // El backend devuelve { token, role, bucket, user }
      setUser(data.user || data.patient || null);
      return { success: true, role: data.role, bucket: data.bucket };
    } catch (error) {
      return { success: false, error: error.message };
    }
  };

  const logout = async () => {
    await api.logout();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{
      user,
      loading,
      login,
      logout,
      isAuthenticated: !!user
    }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);

export default AuthContext;
