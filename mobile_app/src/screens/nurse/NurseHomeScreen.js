import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const MENU = [
  { key: 'pacientes', label: 'Mis Pacientes', icon: 'people', tint: '#2563eb', bg: '#dbeafe', tab: 'Pacientes' },
  { key: 'rondas', label: 'Rondas', icon: 'sync', tint: '#0891b2', bg: '#cffafe', screen: 'NurseRounds' },
  { key: 'medicacion', label: 'Medicacion', icon: 'medkit', tint: '#16a34a', bg: '#dcfce7', screen: 'NurseMedsList' },
  { key: 'notas', label: 'Notas', icon: 'document-text', tint: '#4f46e5', bg: '#e0e7ff', screen: 'NurseNotesList' },
  { key: 'tareas', label: 'Tareas', icon: 'checkbox', tint: '#d97706', bg: '#fef3c7', screen: 'NurseTasks' },
  { key: 'vitales', label: 'Signos vitales', icon: 'pulse', tint: '#dc2626', bg: '#fee2e2', screen: 'NurseVitalsList' },
];

function shiftLabel() {
  const h = new Date().getHours();
  if (h >= 6 && h < 13) return 'Turno manana';
  if (h >= 13 && h < 20) return 'Turno tarde';
  return 'Turno noche';
}

export default function NurseHomeScreen({ navigation }) {
  const { user } = useAuth();
  const [patients, setPatients] = useState(0);
  const [tasksCount, setTasksCount] = useState(0);
  const [alerts, setAlerts] = useState([]);
  const [notifUnread, setNotifUnread] = useState(0);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [p, t, a, n] = await Promise.all([
        api.getNursePatients().catch(() => ({ count: 0 })),
        api.getNurseTasks().catch(() => ({ tasks: [] })),
        api.getNurseAlerts().catch(() => ({ alerts: [] })),
        api.getStaffNotifications().catch(() => ({ unread: 0 })),
      ]);
      setNotifUnread(n.unread || 0);
      setPatients(p.count || 0);
      setTasksCount((t.tasks || []).filter((x) => x.status !== 'completed').length);
      setAlerts(a.alerts || []);
    } catch (e) { /* noop */ }
    finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const go = (item) => {
    if (item.screen) navigation.navigate(item.screen, item.params);
    else if (item.tab) navigation.navigate(item.tab);
  };

  const openPatient = (a) => {
    if (a.id < 0) return; // datos hardcodeados de muestra
    navigation.navigate('Pacientes', { screen: 'NursePatientDetail', params: { id: a.id, nombre: `${a.nombre} ${a.apellido}` } });
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
      >
        {/* Encabezado */}
        <View style={styles.headerRow}>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.shift}>{shiftLabel()}</Text>
            <Text style={styles.hello}>Hola, {user?.nombre || user?.username}</Text>
            <Text style={styles.role}>{user?.role === 'HEAD_NURSE' ? 'Enfermera Jefe' : 'Enfermera Clinica'}</Text>
          </View>
          <TouchableOpacity style={styles.bell} onPress={() => navigation.navigate('StaffNotifications')}>
            <Ionicons name="notifications-outline" size={22} color={COLORS.text} />
            {notifUnread > 0 ? (
              <View style={styles.bellBadge}>
                <Text style={styles.bellBadgeText}>{notifUnread > 9 ? '9+' : notifUnread}</Text>
              </View>
            ) : null}
          </TouchableOpacity>
        </View>

        {/* Stats */}
        <View style={styles.statsRow}>
          <StatCard icon="people" value={patients} label="Pacientes" tint="#2563eb" bg="#dbeafe" />
          <StatCard icon="list" value={tasksCount} label="Tareas" tint="#d97706" bg="#fef3c7" />
          <StatCard icon="warning" value={alerts.length} label="Alertas" tint="#dc2626" bg="#fee2e2" />
        </View>

        {/* Espacio para centrar el bloque de alertas (menos arriba = sube el titulo) */}
        <View style={{ flex: 0.45, minHeight: 4 }} />

        {/* Pacientes en alerta */}
        <View style={styles.cardHead}>
          <Text style={styles.cardTitle}>Pacientes en alerta</Text>
        </View>

        {alerts.length === 0 ? (
          <View style={styles.emptyCard}>
            <View style={styles.emptyIcon}>
              <Ionicons name="checkmark-circle" size={30} color={COLORS.primary} />
            </View>
            <Text style={styles.emptyTitle}>Todo en orden</Text>
            <Text style={styles.emptyText}>Ningun paciente con signos vitales fuera de rango.</Text>
          </View>
        ) : (
          <View style={styles.card}>
            {alerts.slice(0, 2).map((a, i) => {
              const crit = a.ultimo_vital?.status === 'CRITICAL';
              const color = crit ? '#dc2626' : '#d97706';
              const v = a.ultimo_vital || {};
              return (
                <View key={a.id} style={[styles.row, i > 0 && styles.rowBorder]}>
                  <View style={[styles.rowIcon, { backgroundColor: (crit ? '#fee2e2' : '#fef3c7') }]}>
                    <Ionicons name="pulse" size={16} color={color} />
                  </View>
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <Text style={styles.rowName}>{a.nombre} {a.apellido}</Text>
                    <Text style={styles.rowSub}>
                      {a.habitacion ? `Hab. ${a.habitacion} · ` : ''}{v.heart_rate ? `${v.heart_rate} bpm · ` : ''}{v.spo2 ? `SpO2 ${v.spo2}%` : ''}
                    </Text>
                  </View>
                  <View style={[styles.rowBadge, { backgroundColor: (crit ? '#fee2e2' : '#fef3c7') }]}>
                    <Text style={[styles.rowBadgeText, { color }]}>{crit ? 'Critico' : 'Alerta'}</Text>
                  </View>
                </View>
              );
            })}
          </View>
        )}

        {/* Empuja los accesos hacia abajo */}
        <View style={{ flex: 1, minHeight: 16 }} />

        {/* Accesos rapidos (abajo del todo) */}
        <View style={styles.grid}>
          {MENU.map((item) => (
            <TouchableOpacity key={item.key} style={styles.tile} onPress={() => go(item)}>
              <View style={[styles.tileIcon, { backgroundColor: item.bg }]}>
                <Ionicons name={item.icon} size={20} color={item.tint} />
              </View>
              <Text style={styles.tileLabel}>{item.label}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function StatCard({ icon, value, label, tint, bg }) {
  return (
    <View style={styles.statCard}>
      <View style={[styles.statIcon, { backgroundColor: bg }]}>
        <Ionicons name={icon} size={15} color={tint} />
      </View>
      <Text style={styles.statValue}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#f1f5f9' },
  container: { flex: 1 },
  content: { flexGrow: 1, padding: 16, paddingTop: 8, paddingBottom: 24 },

  headerRow: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: 16 },
  shift: { fontSize: 13, color: COLORS.textSecondary, fontWeight: '500' },
  hello: { fontSize: 25, fontWeight: '800', color: COLORS.text, marginTop: 2 },
  role: { fontSize: 14, color: COLORS.textSecondary, marginTop: 2 },
  bell: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center', marginTop: 4, shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  bellBadge: { position: 'absolute', top: 6, right: 6, minWidth: 16, height: 16, borderRadius: 8, backgroundColor: COLORS.danger, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4 },
  bellBadgeText: { color: '#fff', fontSize: 10, fontWeight: '700' },

  statsRow: { flexDirection: 'row', gap: 12, marginBottom: 24 },
  statCard: { flex: 1, backgroundColor: '#fff', borderRadius: 16, padding: 14, alignItems: 'center', shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  statIcon: { width: 30, height: 30, borderRadius: 10, alignItems: 'center', justifyContent: 'center', marginBottom: 10 },
  statValue: { fontSize: 23, fontWeight: '800', color: COLORS.text },
  statLabel: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },

  cardHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 },
  cardTitle: { fontSize: 16, fontWeight: '700', color: COLORS.text },
  link: { fontSize: 13, color: COLORS.primary, fontWeight: '600' },

  card: { backgroundColor: '#fff', borderRadius: 16, paddingHorizontal: 14, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13 },
  rowBorder: { borderTopWidth: 1, borderTopColor: COLORS.border },
  rowIcon: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  rowName: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  rowSub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  rowBadge: { borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  rowBadgeText: { fontSize: 12, fontWeight: '700' },

  emptyCard: { backgroundColor: '#fff', borderRadius: 16, paddingVertical: 28, paddingHorizontal: 20, alignItems: 'center', shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  emptyIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: COLORS.text },
  emptyText: { fontSize: 13, color: COLORS.textSecondary, textAlign: 'center', marginTop: 4 },

  section: { fontSize: 16, fontWeight: '700', color: COLORS.text, marginBottom: 12 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  tile: { width: '31%', backgroundColor: '#fff', borderRadius: 16, paddingVertical: 16, alignItems: 'center', gap: 8, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  tileIcon: { width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center' },
  tileLabel: { fontSize: 12.5, fontWeight: '600', color: COLORS.text, textAlign: 'center' },
});
