import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, StyleSheet, RefreshControl } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function DoctorAgendaScreen() {
  const [citas, setCitas] = useState([]);
  const [fecha, setFecha] = useState('');
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.getDoctorAgenda();
      setCitas(data.citas || []);
      setFecha(data.fecha || '');
    } catch (e) { console.log(e?.message); }
    finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => (
    <View style={styles.card}>
      <View style={styles.timeBox}>
        <Text style={styles.time}>{item.hora}</Text>
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={styles.pac}>{item.paciente}</Text>
        {item.motivo ? <Text style={styles.motivo}>{item.motivo}</Text> : null}
      </View>
      <View style={styles.badge}><Text style={styles.badgeText}>{item.estado}</Text></View>
    </View>
  );

  return (
    <View style={styles.container}>
      <Text style={styles.h1}>Agenda de hoy</Text>
      <Text style={styles.date}>{fecha}</Text>
      <FlatList
        data={citas}
        keyExtractor={(c) => String(c.id)}
        renderItem={renderItem}
        contentContainerStyle={citas.length === 0 && { flexGrow: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="calendar-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes citas hoy</Text></View>}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  h1: { fontSize: 22, fontWeight: '700', color: COLORS.text },
  date: { fontSize: 13, color: COLORS.textSecondary, marginBottom: 14 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, padding: 14, marginBottom: 10 },
  timeBox: { backgroundColor: COLORS.primaryLight, borderRadius: 10, paddingVertical: 8, paddingHorizontal: 10 },
  time: { color: COLORS.primary, fontWeight: '700', fontSize: 14 },
  pac: { fontSize: 15, fontWeight: '600', color: COLORS.text },
  motivo: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  badge: { backgroundColor: COLORS.background, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 4 },
  badgeText: { fontSize: 11, fontWeight: '700', color: COLORS.textSecondary },
  empty: { color: COLORS.textSecondary },
});
