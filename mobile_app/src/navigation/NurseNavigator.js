import React from 'react';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../constants/theme';

import NurseHomeScreen from '../screens/nurse/NurseHomeScreen';
import NursePatientsScreen from '../screens/nurse/NursePatientsScreen';
import NursePatientDetailScreen from '../screens/nurse/NursePatientDetailScreen';
import NurseTasksScreen from '../screens/nurse/NurseTasksScreen';
import NurseAlertsScreen from '../screens/nurse/NurseAlertsScreen';
import NurseSelectPatientScreen from '../screens/nurse/NurseSelectPatientScreen';
import NurseVitalsScreen from '../screens/nurse/NurseVitalsScreen';
import NurseVitalsListScreen from '../screens/nurse/NurseVitalsListScreen';
import NurseNotesScreen from '../screens/nurse/NurseNotesScreen';
import NurseNotesListScreen from '../screens/nurse/NurseNotesListScreen';
import NurseMedsScreen from '../screens/nurse/NurseMedsScreen';
import NurseMedsListScreen from '../screens/nurse/NurseMedsListScreen';
import NurseRoundsScreen from '../screens/nurse/NurseRoundsScreen';
import NurseRoundDetailScreen from '../screens/nurse/NurseRoundDetailScreen';
import AccountScreen from '../screens/shared/AccountScreen';
import StaffNotificationsScreen from '../screens/shared/StaffNotificationsScreen';
import ChatStack from './ChatStack';
import CrisisWatcher from '../components/CrisisWatcher';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();

// Inicio: menu + accesos a Tareas y Alertas
function HomeStack() {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      <Stack.Screen name="NurseHome" component={NurseHomeScreen} />
      <Stack.Screen name="NurseTasks" component={NurseTasksScreen} />
      <Stack.Screen name="NurseAlerts" component={NurseAlertsScreen} />
      <Stack.Screen name="NurseSelectPatient" component={NurseSelectPatientScreen} />
      <Stack.Screen name="NurseVitals" component={NurseVitalsScreen} />
      <Stack.Screen name="NurseVitalsList" component={NurseVitalsListScreen} />
      <Stack.Screen name="NurseNotes" component={NurseNotesScreen} />
      <Stack.Screen name="NurseNotesList" component={NurseNotesListScreen} />
      <Stack.Screen name="NurseMeds" component={NurseMedsScreen} />
      <Stack.Screen name="NurseMedsList" component={NurseMedsListScreen} />
      <Stack.Screen name="NurseRounds" component={NurseRoundsScreen} />
      <Stack.Screen name="NurseRoundDetail" component={NurseRoundDetailScreen} />
      <Stack.Screen name="StaffNotifications" component={StaffNotificationsScreen} />
    </Stack.Navigator>
  );
}

function PatientsStack() {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      <Stack.Screen name="NursePatients" component={NursePatientsScreen} />
      <Stack.Screen name="NursePatientDetail" component={NursePatientDetailScreen} />
    </Stack.Navigator>
  );
}

export default function NurseNavigator() {
  return (
    <>
    <CrisisWatcher />
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarHideOnKeyboard: true,
        tabBarActiveTintColor: COLORS.primary,
        tabBarInactiveTintColor: COLORS.muted,
        tabBarIcon: ({ color, size }) => {
          const map = { Inicio: 'home', Pacientes: 'people', Mensajes: 'chatbubbles', Cuenta: 'person' };
          return <Ionicons name={map[route.name] || 'ellipse'} size={size} color={color} />;
        },
      })}
    >
      <Tab.Screen name="Inicio" component={HomeStack} />
      <Tab.Screen name="Pacientes" component={PatientsStack} options={{ unmountOnBlur: true }} />
      <Tab.Screen name="Mensajes" component={ChatStack} />
      <Tab.Screen name="Cuenta" component={AccountScreen} />
    </Tab.Navigator>
    </>
  );
}
