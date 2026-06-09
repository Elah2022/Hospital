import React from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';

const ROLE_LABEL = {
  NURSE: 'Enfermera Clinica',
  HEAD_NURSE: 'Enfermera Jefe',
  DOCTOR: 'Doctor',
  CONCIERGE: 'Conserje',
  PATIENT: 'Paciente',
};

export default function AccountScreen() {
  const { user, logout } = useAuth();
  const nombre = `${user?.nombre || ''} ${user?.apellido || ''}`.trim() || user?.username || '';
  const initials = (nombre || '?').split(' ').map((s) => s[0]).slice(0, 2).join('').toUpperCase();

  const Row = ({ icon, label, value }) => (
    <View style={styles.row}>
      <Ionicons name={icon} size={18} color={COLORS.muted} style={{ width: 26 }} />
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue} numberOfLines={1}>{value || '-'}</Text>
    </View>
  );

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <ScrollView contentContainerStyle={{ padding: 16 }}>
        <Text style={styles.h1}>Mi Cuenta</Text>

      <View style={styles.profileCard}>
        {user?.foto ? (
          <Image source={{ uri: user.foto }} style={styles.avatarImg} />
        ) : (
          <View style={styles.avatar}><Text style={styles.avatarText}>{initials}</Text></View>
        )}
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={styles.name} numberOfLines={1}>{nombre}</Text>
          <View style={styles.roleChip}><Text style={styles.roleChipText}>{ROLE_LABEL[user?.role] || user?.role}</Text></View>
        </View>
      </View>

      <Text style={styles.section}>Informacion del empleado</Text>
      <View style={styles.card}>
        <Row icon="person-outline" label="Usuario" value={user?.username} />
        <Row icon="mail-outline" label="Correo" value={user?.email} />
        {user?.telefono ? <Row icon="call-outline" label="Telefono" value={user.telefono} /> : null}
        {user?.departamento ? <Row icon="business-outline" label="Departamento" value={user.departamento} /> : null}
        {user?.cedula ? <Row icon="card-outline" label="Cedula" value={user.cedula} /> : null}
      </View>

      <TouchableOpacity style={styles.logoutBtn} onPress={logout}>
        <Ionicons name="log-out-outline" size={20} color="#fff" />
        <Text style={styles.logoutText}>Cerrar sesion</Text>
      </TouchableOpacity>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  h1: { fontSize: 26, fontWeight: '800', color: COLORS.text, marginTop: 8, marginBottom: 16 },
  profileCard: { flexDirection: 'row', alignItems: 'center', gap: 14, backgroundColor: COLORS.card, borderRadius: 16, borderWidth: 1, borderColor: COLORS.border, padding: 16, marginBottom: 18 },
  avatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 56, height: 56, borderRadius: 28, backgroundColor: COLORS.border },
  avatarText: { color: '#fff', fontSize: 20, fontWeight: '700' },
  name: { fontSize: 18, fontWeight: '800', color: COLORS.text },
  roleChip: { alignSelf: 'flex-start', backgroundColor: COLORS.primaryLight, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 4, marginTop: 6 },
  roleChipText: { color: COLORS.primary, fontWeight: '700', fontSize: 12.5 },
  section: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginBottom: 8, marginLeft: 4 },
  card: { backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 16, marginBottom: 24 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  rowLabel: { fontSize: 14, color: COLORS.textSecondary, width: 80 },
  rowValue: { flex: 1, fontSize: 15, color: COLORS.text, textAlign: 'right' },
  logoutBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: COLORS.danger, paddingVertical: 14, borderRadius: 12 },
  logoutText: { color: '#fff', fontWeight: '700', fontSize: 15 },
});
