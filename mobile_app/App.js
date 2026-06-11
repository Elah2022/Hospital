import 'react-native-gesture-handler';
import React from 'react';
import { LogBox } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider, useSafeAreaInsets } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import Toast from 'react-native-toast-message';

// En Expo Go, expo-notifications avisa que el push remoto no esta disponible.
// Es inofensivo (el push real se prueba con un development build); lo ocultamos.
LogBox.ignoreLogs([
  'expo-notifications',
  'Android Push notifications',
  'functionality is not fully supported in Expo Go',
  'No "projectId" found',
]);

import { AuthProvider, useAuth } from './src/context/AuthContext';
import { NotificationProvider } from './src/context/NotificationContext';
import { COLORS } from './src/constants/theme';

// Screens
import LoginScreen from './src/screens/LoginScreen';
import HomeScreen from './src/screens/HomeScreen';
import AppointmentsScreen from './src/screens/AppointmentsScreen';
import DoctorsScreen from './src/screens/DoctorsScreen';
import RequestAppointmentScreen from './src/screens/RequestAppointmentScreen';
import ProfileScreen from './src/screens/ProfileScreen';
import SurveysScreen from './src/screens/SurveysScreen';
import MedicalHistoryScreen from './src/screens/MedicalHistoryScreen';
import NotificationsScreen from './src/screens/NotificationsScreen';
import ReviewsScreen from './src/screens/ReviewsScreen';
import OrdersScreen from './src/screens/OrdersScreen';
import MedicationsScreen from './src/screens/MedicationsScreen';
import StaffComingSoonScreen from './src/screens/shared/StaffComingSoonScreen';
import NurseNavigator from './src/navigation/NurseNavigator';
import DoctorNavigator from './src/navigation/DoctorNavigator';
import ConciergeTasksScreen from './src/screens/concierge/ConciergeTasksScreen';
import AppSplash from './src/screens/AppSplash';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();

function MainTabs() {
  const insets = useSafeAreaInsets();
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        tabBarIcon: ({ focused, color, size }) => {
          let iconName;

          if (route.name === 'Inicio') {
            iconName = focused ? 'home' : 'home-outline';
          } else if (route.name === 'HistoriaTab') {
            iconName = focused ? 'document-text' : 'document-text-outline';
          } else if (route.name === 'OrdenesTab') {
            iconName = focused ? 'clipboard' : 'clipboard-outline';
          } else if (route.name === 'Encuestas') {
            iconName = focused ? 'chatbubbles' : 'chatbubbles-outline';
          } else if (route.name === 'Perfil') {
            iconName = focused ? 'person' : 'person-outline';
          }

          return <Ionicons name={iconName} size={size} color={color} />;
        },
        tabBarActiveTintColor: COLORS.primary,
        tabBarInactiveTintColor: COLORS.textSecondary,
        tabBarStyle: {
          backgroundColor: COLORS.card,
          borderTopColor: COLORS.border,
          paddingBottom: 5 + insets.bottom,
          paddingTop: 5,
          height: 60 + insets.bottom,
        },
        headerStyle: {
          backgroundColor: COLORS.primary,
        },
        headerTintColor: '#fff',
        headerTitleStyle: {
          fontWeight: 'bold',
        },
      })}
    >
      <Tab.Screen
        name="Inicio"
        component={HomeScreen}
        options={{ headerShown: false }}
      />
      <Tab.Screen
        name="HistoriaTab"
        component={MedicalHistoryScreen}
        options={{ title: 'Historia', headerShown: false }}
      />
      <Tab.Screen
        name="OrdenesTab"
        component={OrdersScreen}
        options={{ title: 'Órdenes', headerShown: false }}
      />
      <Tab.Screen
        name="Encuestas"
        component={SurveysScreen}
        options={{ title: 'Encuestas', headerShown: false }}
      />
      <Tab.Screen
        name="Perfil"
        component={ProfileScreen}
        options={{ title: 'Mi Perfil' }}
      />
    </Tab.Navigator>
  );
}

function AppNavigator() {
  const { user, loading } = useAuth();

  if (loading) {
    return <AppSplash />;
  }

  return (
    <Stack.Navigator
      screenOptions={{
        headerStyle: {
          backgroundColor: COLORS.primary,
        },
        headerTintColor: '#fff',
        headerTitleStyle: {
          fontWeight: 'bold',
        },
      }}
    >
      {user && user.bucket === 'nurse' ? (
        // App Enfermera (clinica + jefe): pestañas Pacientes + Tareas
        <Stack.Screen
          name="NurseApp"
          component={NurseNavigator}
          options={{ headerShown: false }}
        />
      ) : user && user.bucket === 'doctor' ? (
        // App Doctor: pestañas Pacientes + Agenda
        <Stack.Screen
          name="DoctorApp"
          component={DoctorNavigator}
          options={{ headerShown: false }}
        />
      ) : user && user.bucket === 'concierge' ? (
        // App Conserje: tareas de limpieza / mantenimiento
        <Stack.Screen
          name="ConciergeApp"
          component={ConciergeTasksScreen}
          options={{ headerShown: false }}
        />
      ) : user && user.bucket && user.bucket !== 'patient' ? (
        // Fallback para cualquier otro rol de personal
        <Stack.Screen
          name="Staff"
          component={StaffComingSoonScreen}
          options={{ headerShown: false }}
        />
      ) : user ? (
        <>
          <Stack.Screen
            name="Main"
            component={MainTabs}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="RequestAppointment"
            component={RequestAppointmentScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="HistoriaClinica"
            component={MedicalHistoryScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="Notificaciones"
            component={NotificationsScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="Calificaciones"
            component={ReviewsScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="Ordenes"
            component={OrdersScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="MisCitas"
            component={AppointmentsScreen}
            options={{ headerShown: false }}
          />
          <Stack.Screen
            name="Medicamentos"
            component={MedicationsScreen}
            options={{ headerShown: false }}
          />
        </>
      ) : (
        <Stack.Screen
          name="Login"
          component={LoginScreen}
          options={{ headerShown: false, contentStyle: { backgroundColor: COLORS.primary } }}
        />
      )}
    </Stack.Navigator>
  );
}

export default function App() {
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <AuthProvider>
          <NotificationProvider>
            <NavigationContainer>
              <StatusBar style="light" />
              <AppNavigator />
              <Toast />
            </NavigationContainer>
          </NotificationProvider>
        </AuthProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
