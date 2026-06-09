import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';

// Pantalla temporal para el personal (enfermera / doctor / conserje).
// El login por rol YA funciona; aqui se iran montando las apps de cada rol.
const ROLE_LABEL = {
  NURSE: 'Enfermera Clinica',
  HEAD_NURSE: 'Enfermera Jefe',
  DOCTOR: 'Doctor',
  CONCIERGE: 'Conserje',
};

const ROLE_ICON = {
  NURSE: 'medkit',
  HEAD_NURSE: 'medkit',
  DOCTOR: 'pulse',
  CONCIERGE: 'construct',
};

export default function StaffComingSoonScreen() {
  const { user, logout } = useAuth();
  const role = user?.role;
  const nombre = user?.nombre || user?.username || '';

  return (
    <View style={styles.container}>
      <View style={styles.iconWrap}>
        <Ionicons name={ROLE_ICON[role] || 'person'} size={48} color={COLORS.primary} />
      </View>
      <Text style={styles.hello}>Hola, {nombre}</Text>
      <Text style={styles.role}>{ROLE_LABEL[role] || role}</Text>

      <View style={styles.card}>
        <Ionicons name="rocket-outline" size={22} color={COLORS.primary} />
        <Text style={styles.cardTitle}>Tu app esta en construccion</Text>
        <Text style={styles.cardText}>
          El acceso por rol ya funciona. Aqui apareceran tus pacientes, tareas y
          alertas de emergencia muy pronto.
        </Text>
      </View>

      <TouchableOpacity style={styles.logoutBtn} onPress={logout}>
        <Ionicons name="log-out-outline" size={18} color="#fff" />
        <Text style={styles.logoutText}>Cerrar sesion</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background, alignItems: 'center', justifyContent: 'center', padding: 24 },
  iconWrap: { width: 96, height: 96, borderRadius: 48, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center', marginBottom: 16 },
  hello: { fontSize: 22, fontWeight: '700', color: COLORS.text },
  role: { fontSize: 15, color: COLORS.primary, fontWeight: '600', marginTop: 4, marginBottom: 24 },
  card: { backgroundColor: COLORS.card, borderRadius: 16, borderWidth: 1, borderColor: COLORS.border, padding: 20, alignItems: 'center', gap: 8, maxWidth: 360 },
  cardTitle: { fontSize: 16, fontWeight: '700', color: COLORS.text, marginTop: 4 },
  cardText: { fontSize: 14, color: COLORS.textSecondary, textAlign: 'center', lineHeight: 20 },
  logoutBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: COLORS.primary, paddingVertical: 12, paddingHorizontal: 24, borderRadius: 12, marginTop: 28 },
  logoutText: { color: '#fff', fontWeight: '600', fontSize: 15 },
});
