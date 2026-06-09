import React from 'react';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../constants/theme';

import DoctorPatientsScreen from '../screens/doctor/DoctorPatientsScreen';
import DoctorPatientDetailScreen from '../screens/doctor/DoctorPatientDetailScreen';
import DoctorAgendaScreen from '../screens/doctor/DoctorAgendaScreen';
import AccountScreen from '../screens/shared/AccountScreen';
import ChatStack from './ChatStack';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();

function PatientsStack() {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      <Stack.Screen name="DoctorPatients" component={DoctorPatientsScreen} />
      <Stack.Screen name="DoctorPatientDetail" component={DoctorPatientDetailScreen} />
    </Stack.Navigator>
  );
}

export default function DoctorNavigator() {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarHideOnKeyboard: true,
        tabBarActiveTintColor: COLORS.primary,
        tabBarInactiveTintColor: COLORS.muted,
        tabBarIcon: ({ color, size }) => {
          const map = { Pacientes: 'people', Agenda: 'calendar', Mensajes: 'chatbubbles', Cuenta: 'person' };
          return <Ionicons name={map[route.name] || 'ellipse'} size={size} color={color} />;
        },
      })}
    >
      <Tab.Screen name="Pacientes" component={PatientsStack} />
      <Tab.Screen name="Agenda" component={DoctorAgendaScreen} />
      <Tab.Screen name="Mensajes" component={ChatStack} />
      <Tab.Screen name="Cuenta" component={AccountScreen} />
    </Tab.Navigator>
  );
}
