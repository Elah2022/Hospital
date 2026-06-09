import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const STATUS = {
  CRITICAL: { label: 'Critico', color: '#dc2626', bg: '#fee2e2' },
  WARNING: { label: 'Alerta', color: '#d97706', bg: '#fef3c7' },
  NORMAL: { label: 'Normal', color: '#16a34a', bg: '#dcfce7' },
};

function Vital({ icon, label, value, unit }) {
  return (
    <View style={styles.vital}>
      <Ionicons name={icon} size={13} color={COLORS.textSecondary} />
      <Text style={styles.vitalValue}>{value != null && value !== '' ? value : '--'}<Text style={styles.vitalUnit}>{value != null && value !== '' && unit ? ` ${unit}` : ''}</Text></Text>
      <Text style={styles.vitalLabel}>{label}</Text>
    </View>
  );
}

export default function NurseVitalsListScreen({ navigation }) {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { const d = await api.getNursePatients(); setPatients(d.patients || []); }
    catch (e) {} finally { setLoading(false); setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => {
    const v = item.ultimo_vital;
    const st = v ? STATUS[v.status] : null;
    return (
      <TouchableOpacity style={styles.card} activeOpacity={0.85} onPress={() => navigation.navigate('NurseVitals', { id: item.id, nombre: `${item.nombre} ${item.apellido}` })}>
        <View style={styles.top}>
          {item.foto ? (
            <Image source={{ uri: item.foto }} style={styles.avatarImg} />
          ) : (
            <View style={styles.avatar}><Text style={styles.avatarText}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text></View>
          )}
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.name} numberOfLines={1}>{item.nombre} {item.apellido}</Text>
            <Text style={styles.sub}>{item.habitacion ? `Hab. ${item.habitacion}` : 'Sin habitacion'}</Text>
          </View>
          {st ? <View style={[styles.badge, { backgroundColor: st.bg }]}><Text style={[styles.badgeText, { color: st.color }]}>{st.label}</Text></View>
            : <View style={[styles.badge, { backgroundColor: '#f1f5f9' }]}><Text style={[styles.badgeText, { color: COLORS.muted }]}>Sin datos</Text></View>}
        </View>
        <View style={styles.vitalsRow}>
          <Vital icon="heart" label="Pulso" value={v?.heart_rate} unit="lpm" />
          <Vital icon="water" label="SpO2" value={v?.spo2} unit="%" />
          <Vital icon="pulse" label="P/A" value={v && v.systolic && v.diastolic ? `${v.systolic}/${v.diastolic}` : null} />
          <Vital icon="thermometer" label="Temp" value={v?.temperature} unit="C" />
        </View>
      </TouchableOpacity>
    );
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <Text style={styles.h1}>Signos Vitales</Text>
        <Text style={styles.subtitle}>Elige un paciente para registrar o ver</Text>
      </View>
      <FlatList
        data={patients}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ padding: 16, paddingTop: 12 }, patients.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="pulse-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes pacientes asignados</Text></View>}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 40 },
  header: { paddingHorizontal: 16, paddingTop: 10 },
  h1: { fontSize: 24, fontWeight: '800', color: COLORS.text },
  subtitle: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 14, marginBottom: 12, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#dbeafe', alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.border },
  avatarText: { color: COLORS.primary, fontWeight: '800', fontSize: 15 },
  name: { fontSize: 15.5, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  badge: { borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { fontSize: 11.5, fontWeight: '700' },
  vitalsRow: { flexDirection: 'row', gap: 8, marginTop: 14 },
  vital: { flex: 1, backgroundColor: '#f8fafc', borderRadius: 10, paddingVertical: 9, alignItems: 'center', gap: 2 },
  vitalValue: { fontSize: 14, fontWeight: '800', color: COLORS.text },
  vitalUnit: { fontSize: 10, fontWeight: '600', color: COLORS.textSecondary },
  vitalLabel: { fontSize: 10.5, color: COLORS.textSecondary },
  empty: { color: COLORS.textSecondary },
});
