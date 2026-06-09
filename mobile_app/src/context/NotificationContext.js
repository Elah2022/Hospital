import React, { createContext, useContext, useState, useEffect, useRef, useCallback } from 'react';
import { AppState, Platform, Vibration } from 'react-native';
import * as Notifications from 'expo-notifications';
import * as SecureStore from 'expo-secure-store';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import Toast from 'react-native-toast-message';
import api from '../services/api';
import { useAuth } from './AuthContext';

// En Expo Go las push remotas no estan disponibles (desde SDK 53).
// Solo registramos el token push en un development/standalone build.
const IS_EXPO_GO = Constants.executionEnvironment === ExecutionEnvironment.StoreClient;

const SETTINGS_KEY = 'notification_settings';

// Configurar como se muestran las notificaciones cuando la app esta en primer plano
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
  }),
});

const NotificationContext = createContext();

const POLLING_INTERVAL = 10000; // 10 segundos

export function NotificationProvider({ children }) {
  const { user } = useAuth();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [lastNotificationId, setLastNotificationId] = useState(null);
  const [notificationPermission, setNotificationPermission] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [vibrationEnabled, setVibrationEnabled] = useState(true);
  const pollingRef = useRef(null);
  const appStateRef = useRef(AppState.currentState);

  // Cargar configuracion guardada
  useEffect(() => {
    async function loadSettings() {
      try {
        const savedSettings = await SecureStore.getItemAsync(SETTINGS_KEY);
        if (savedSettings) {
          const settings = JSON.parse(savedSettings);
          setSoundEnabled(settings.soundEnabled ?? true);
          setVibrationEnabled(settings.vibrationEnabled ?? true);
        }
      } catch (error) {
        console.log('Error loading notification settings:', error);
      }
    }
    loadSettings();
  }, []);

  // Guardar configuracion
  const saveSettings = useCallback(async (sound, vibration) => {
    try {
      await SecureStore.setItemAsync(SETTINGS_KEY, JSON.stringify({
        soundEnabled: sound,
        vibrationEnabled: vibration,
      }));
    } catch (error) {
      console.log('Error saving notification settings:', error);
    }
  }, []);

  // Toggle sonido
  const toggleSound = useCallback(async () => {
    const newValue = !soundEnabled;
    setSoundEnabled(newValue);
    await saveSettings(newValue, vibrationEnabled);
  }, [soundEnabled, vibrationEnabled, saveSettings]);

  // Toggle vibracion
  const toggleVibration = useCallback(async () => {
    const newValue = !vibrationEnabled;
    setVibrationEnabled(newValue);
    await saveSettings(soundEnabled, newValue);
  }, [soundEnabled, vibrationEnabled, saveSettings]);

  // Solicitar permisos de notificacion al iniciar
  useEffect(() => {
    async function requestPermissions() {
      const { status: existingStatus } = await Notifications.getPermissionsAsync();
      let finalStatus = existingStatus;

      if (existingStatus !== 'granted') {
        const { status } = await Notifications.requestPermissionsAsync();
        finalStatus = status;
      }

      setNotificationPermission(finalStatus === 'granted');

      // Configurar canal de notificacion para Android
      if (Platform.OS === 'android') {
        await Notifications.setNotificationChannelAsync('default', {
          name: 'Notificaciones',
          importance: Notifications.AndroidImportance.HIGH,
          vibrationPattern: [0, 400, 200, 400],
          sound: 'default',
        });
      }
    }

    requestPermissions();
  }, []);

  // Registrar el token push (Expo) en el backend cuando hay usuario y permiso
  useEffect(() => {
    async function registerPushToken() {
      if (!user || !notificationPermission) return;
      // En Expo Go no hay push remoto: lo saltamos (evita el error rojo).
      if (IS_EXPO_GO) return;
      try {
        const tokenData = await Notifications.getExpoPushTokenAsync();
        const expoToken = tokenData?.data;
        if (expoToken) {
          await api.registerDevice(expoToken, Platform.OS);
        }
      } catch (error) {
        console.log('No se pudo registrar el token push:', error?.message || error);
      }
    }
    registerPushToken();
  }, [user, notificationPermission]);

  // Escuchar push remoto (llega con la app abierta o en segundo plano)
  useEffect(() => {
    const sub = Notifications.addNotificationReceivedListener((notification) => {
      const data = notification?.request?.content?.data || {};
      // Emergencia: vibracion fuerte y repetida
      if (data.type === 'EMERGENCY') {
        Vibration.vibrate([0, 600, 300, 600, 300, 600]);
      } else if (vibrationEnabled) {
        Vibration.vibrate([0, 400, 200, 400]);
      }
    });
    return () => sub.remove();
  }, [vibrationEnabled]);

  // Mostrar notificacion local con sonido del sistema
  const showLocalNotification = useCallback(async (title, body) => {
    // Vibrar si esta habilitado
    if (vibrationEnabled) {
      Vibration.vibrate([0, 400, 200, 400]);
    }

    // Mostrar notificacion del sistema con sonido si esta habilitado
    if (notificationPermission && soundEnabled) {
      await Notifications.scheduleNotificationAsync({
        content: {
          title: title,
          body: body,
          sound: 'default',
        },
        trigger: null,
      });
    }
  }, [notificationPermission, soundEnabled, vibrationEnabled]);

  // Cargar notificaciones
  const loadNotifications = useCallback(async () => {
    if (!user) return;

    try {
      const data = await api.getNotifications();
      const newNotifications = data.notifications || [];
      const newUnreadCount = data.unread_count || 0;

      // Verificar si hay nuevas notificaciones
      if (newNotifications.length > 0) {
        const latestId = newNotifications[0].id;

        // Si hay una nueva notificacion que no hemos visto
        if (lastNotificationId !== null && latestId !== lastNotificationId) {
          const newestNotification = newNotifications[0];

          // Mostrar notificacion local con sonido del sistema
          showLocalNotification(
            newestNotification.title || 'Nueva notificacion',
            newestNotification.message || ''
          );

          // Mostrar toast con la nueva notificacion (visual en la app)
          Toast.show({
            type: 'success',
            text1: newestNotification.title || 'Nueva notificacion',
            text2: newestNotification.message || '',
            visibilityTime: 4000,
            position: 'top',
          });
        }

        setLastNotificationId(latestId);
      }

      setNotifications(newNotifications);
      setUnreadCount(newUnreadCount);
    } catch (error) {
      console.log('Error loading notifications:', error);
    }
  }, [user, lastNotificationId, showLocalNotification]);

  // Marcar notificacion como leida
  const markAsRead = useCallback(async (id) => {
    try {
      await api.markNotificationRead(id);
      setNotifications(prev =>
        prev.map(n => n.id === id ? { ...n, is_read: true } : n)
      );
      setUnreadCount(prev => Math.max(0, prev - 1));
    } catch (error) {
      console.error('Error marking notification as read:', error);
    }
  }, []);

  // Marcar todas como leidas
  const markAllAsRead = useCallback(async () => {
    try {
      await api.markAllNotificationsRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch (error) {
      console.error('Error marking all as read:', error);
    }
  }, []);

  // Eliminar notificacion
  const deleteNotification = useCallback(async (id) => {
    try {
      await api.deleteNotification(id);
      setNotifications(prev => prev.filter(n => n.id !== id));
      // Actualizar contador si la notificacion no estaba leida
      const notification = notifications.find(n => n.id === id);
      if (notification && !notification.is_read) {
        setUnreadCount(prev => Math.max(0, prev - 1));
      }
      return true;
    } catch (error) {
      console.error('Error deleting notification:', error);
      return false;
    }
  }, [notifications]);

  // Iniciar polling
  const startPolling = useCallback(() => {
    if (pollingRef.current) return;

    loadNotifications(); // Cargar inmediatamente
    pollingRef.current = setInterval(loadNotifications, POLLING_INTERVAL);
  }, [loadNotifications]);

  // Detener polling
  const stopPolling = useCallback(() => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  }, []);

  // Manejar cambios de estado de la app
  useEffect(() => {
    const subscription = AppState.addEventListener('change', nextAppState => {
      if (
        appStateRef.current.match(/inactive|background/) &&
        nextAppState === 'active'
      ) {
        // App vuelve al primer plano
        if (user) {
          loadNotifications();
        }
      }
      appStateRef.current = nextAppState;
    });

    return () => {
      subscription?.remove();
    };
  }, [user, loadNotifications]);

  // Iniciar/detener polling cuando cambia el usuario
  useEffect(() => {
    if (user) {
      startPolling();
    } else {
      stopPolling();
      setNotifications([]);
      setUnreadCount(0);
      setLastNotificationId(null);
    }

    return () => {
      stopPolling();
    };
  }, [user, startPolling, stopPolling]);

  const value = {
    notifications,
    unreadCount,
    loadNotifications,
    markAsRead,
    markAllAsRead,
    deleteNotification,
    soundEnabled,
    vibrationEnabled,
    toggleSound,
    toggleVibration,
  };

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  const context = useContext(NotificationContext);
  if (!context) {
    throw new Error('useNotifications must be used within a NotificationProvider');
  }
  return context;
}
