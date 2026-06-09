import React, { useState, useCallback, useMemo } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator, TextInput, Modal, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const STATUS = {
  CRITICAL: { label: 'Critico', color: '#dc2626', bg: '#fee2e2' },
  WARNING: { label: 'Alerta', color: '#d97706', bg: '#fef3c7' },
  NORMAL: { label: 'Normal', color: '#16a34a', bg: '#dcfce7' },
};

const SORTS = [
  { key: 'az', label: 'Nombre A-Z' },
  { key: 'za', label: 'Nombre Z-A' },
  { key: 'recent', label: 'Mas reciente' },
  { key: 'old', label: 'Mas antiguo' },
];

function vitalTime(p) {
  const t = p.ultimo_vital?.recorded_at;
  return t ? new Date(t).getTime() : 0;
}

export default function NursePatientsScreen({ navigation }) {
  const { user } = useAuth();
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [query, setQuery] = useState('');
  const [sortBy, setSortBy] = useState('az');
  const [sortOpen, setSortOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.getNursePatients();
      setPatients(data.patients || []);
    } catch (e) {
      console.log('Error cargando pacientes:', e?.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let list = !q ? [...patients] : patients.filter((p) =>
      `${p.nombre} ${p.apellido}`.toLowerCase().includes(q) ||
      (p.habitacion || '').toLowerCase().includes(q)
    );
    const name = (p) => `${p.nombre} ${p.apellido}`.toLowerCase();
    if (sortBy === 'az') list.sort((a, b) => name(a).localeCompare(name(b)));
    else if (sortBy === 'za') list.sort((a, b) => name(b).localeCompare(name(a)));
    else if (sortBy === 'recent') list.sort((a, b) => vitalTime(b) - vitalTime(a));
    else if (sortBy === 'old') list.sort((a, b) => vitalTime(a) - vitalTime(b));
    return list;
  }, [patients, query, sortBy]);

  const sortLabel = SORTS.find((s) => s.key === sortBy)?.label || '';

  const renderItem = ({ item }) => {
    const v = item.ultimo_vital;
    const st = v ? STATUS[v.status] : null;
    return (
      <TouchableOpacity
        style={styles.card}
        onPress={() => navigation.navigate('NursePatientDetail', { id: item.id, nombre: `${item.nombre} ${item.apellido}` })}
      >
        {item.foto ? (
          <Image source={{ uri: item.foto }} style={styles.avatarImg} />
        ) : (
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text>
          </View>
        )}
        <View style={{ flex: 1, minWidth: 0 }}>
          <View style={styles.topRow}>
            <Text style={styles.name} numberOfLines={1}>{item.nombre} {item.apellido}</Text>
            {st ? (
              <View style={[styles.badge, { backgroundColor: st.bg }]}>
                <View style={[styles.dot, { backgroundColor: st.color }]} />
                <Text style={[styles.badgeText, { color: st.color }]}>{st.label}</Text>
              </View>
            ) : null}
          </View>
          <Text style={styles.sub}>
            {item.habitacion ? `Hab. ${item.habitacion} · ` : ''}Cedula {item.cedula}
          </Text>
          {v ? (
            <View style={styles.vitalRow}>
              <Ionicons name="heart" size={14} color={COLORS.primary} />
              <Text style={styles.vitalText}>
                {v.heart_rate ? `${v.heart_rate} bpm` : '—'} · SpO2 {v.spo2 ? `${v.spo2}%` : '—'} · {v.temperature ? `${v.temperature}°C` : '—'}
              </Text>
            </View>
          ) : (
            <Text style={styles.noVital}>Sin signos vitales</Text>
          )}
        </View>
      </TouchableOpacity>
    );
  };

  if (loading) {
    return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;
  }

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <Text style={styles.h1}>Mis Pacientes</Text>
      {patients.length > 0 ? (
        <Text style={styles.count}>
          {patients.length} {patients.length === 1 ? 'paciente asignado' : 'pacientes asignados'}
        </Text>
      ) : null}

      <View style={[styles.searchBox, { marginTop: 14 }]}>
        <Ionicons name="search" size={18} color={COLORS.muted} />
        <TextInput
          style={styles.searchInput}
          placeholder="Buscar por nombre o habitacion"
          placeholderTextColor={COLORS.muted}
          value={query}
          onChangeText={setQuery}
        />
      </View>

      {/* Ordenar */}
      <TouchableOpacity style={styles.sortBtn} onPress={() => setSortOpen(true)}>
        <Ionicons name="swap-vertical" size={16} color={COLORS.textSecondary} />
        <Text style={styles.sortText}>Ordenar: {sortLabel}</Text>
        <Ionicons name="chevron-down" size={15} color={COLORS.muted} />
      </TouchableOpacity>

      <Modal visible={sortOpen} transparent animationType="fade" onRequestClose={() => setSortOpen(false)}>
        <TouchableOpacity style={styles.modalBg} activeOpacity={1} onPress={() => setSortOpen(false)}>
          <View style={styles.sortMenu}>
            <Text style={styles.sortMenuTitle}>Ordenar por</Text>
            {SORTS.map((s) => (
              <TouchableOpacity key={s.key} style={styles.sortItem} onPress={() => { setSortBy(s.key); setSortOpen(false); }}>
                <Text style={[styles.sortItemText, sortBy === s.key && { color: COLORS.primary, fontWeight: '700' }]}>{s.label}</Text>
                {sortBy === s.key ? <Ionicons name="checkmark" size={18} color={COLORS.primary} /> : null}
              </TouchableOpacity>
            ))}
          </View>
        </TouchableOpacity>
      </Modal>

      <FlatList
        data={filtered}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={filtered.length === 0 && styles.emptyWrap}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={
          <View style={styles.center}>
            <Ionicons name="people-outline" size={42} color={COLORS.muted} />
            <Text style={styles.emptyText}>{query ? 'Sin resultados' : 'No tienes pacientes asignados'}</Text>
          </View>
        }
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9', padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 40, gap: 10 },
  h1: { fontSize: 26, fontWeight: '800', color: COLORS.text, marginTop: 8 },
  count: { fontSize: 14, color: COLORS.textSecondary, marginTop: 2, marginBottom: 14 },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, marginBottom: 12, borderWidth: 1, borderColor: COLORS.border },
  searchInput: { flex: 1, fontSize: 15, color: COLORS.text, padding: 0 },
  sortBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 12, paddingVertical: 8, marginBottom: 14 },
  sortText: { fontSize: 13, color: COLORS.textSecondary, fontWeight: '600' },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.3)', justifyContent: 'center', padding: 40 },
  sortMenu: { backgroundColor: '#fff', borderRadius: 16, paddingVertical: 8, paddingHorizontal: 6 },
  sortMenuTitle: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, paddingHorizontal: 14, paddingVertical: 8 },
  sortItem: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 14, paddingVertical: 13, borderRadius: 10 },
  sortItemText: { fontSize: 15, color: COLORS.text },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 16, padding: 14, marginBottom: 12, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  avatar: { width: 46, height: 46, borderRadius: 23, backgroundColor: '#dbeafe', alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 46, height: 46, borderRadius: 23, backgroundColor: COLORS.border },
  avatarText: { color: COLORS.primary, fontWeight: '700', fontSize: 15 },
  topRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  name: { fontSize: 16, fontWeight: '700', color: COLORS.text, flexShrink: 1 },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 5, borderRadius: 20, paddingHorizontal: 9, paddingVertical: 3 },
  dot: { width: 7, height: 7, borderRadius: 4 },
  badgeText: { fontSize: 12, fontWeight: '700' },
  sub: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 3 },
  vitalRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 6 },
  vitalText: { fontSize: 13, color: COLORS.text },
  noVital: { fontSize: 12, color: COLORS.muted, marginTop: 6, fontStyle: 'italic' },
  emptyWrap: { flexGrow: 1 },
  emptyText: { color: COLORS.textSecondary, fontSize: 14 },
});
