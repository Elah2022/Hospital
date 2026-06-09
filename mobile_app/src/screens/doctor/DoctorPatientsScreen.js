import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

function vitalColor(status) {
  if (status === 'CRITICAL') return COLORS.danger;
  if (status === 'WARNING') return COLORS.warning;
  return COLORS.success;
}

export default function DoctorPatientsScreen({ navigation }) {
  const { user, logout } = useAuth();
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.getDoctorPatients();
      setPatients(data.patients || []);
    } catch (e) {
      console.log(e?.message);
    } finally {
      setLoading(false); setRefreshing(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => {
    const v = item.ultimo_vital;
    return (
      <TouchableOpacity
        style={styles.card}
        onPress={() => navigation.navigate('DoctorPatientDetail', { id: item.id, nombre: `${item.nombre} ${item.apellido}` })}
      >
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text>
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={styles.name}>{item.nombre} {item.apellido}</Text>
          <View style={styles.tagRow}>
            <View style={[styles.tag, item.tipo === 'hospitalizado' ? styles.tagHosp : styles.tagCita]}>
              <Text style={styles.tagText}>
                {item.tipo === 'hospitalizado' ? (item.habitacion ? `Hab. ${item.habitacion}` : 'Hospitalizado') : `Cita ${item.hora || ''}`}
              </Text>
            </View>
            {v ? (
              <>
                <View style={[styles.dot, { backgroundColor: vitalColor(v.status) }]} />
                <Text style={styles.vital}>{v.heart_rate ? `${v.heart_rate} lpm` : '—'} · {v.spo2 ? `${v.spo2}%` : '—'}</Text>
              </>
            ) : null}
          </View>
        </View>
        <Ionicons name="chevron-forward" size={20} color={COLORS.muted} />
      </TouchableOpacity>
    );
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <View>
          <Text style={styles.hello}>Dr(a). {user?.nombre || user?.username}</Text>
          <Text style={styles.role}>Mis pacientes</Text>
        </View>
        <TouchableOpacity onPress={logout} style={styles.logout}>
          <Ionicons name="log-out-outline" size={22} color={COLORS.primary} />
        </TouchableOpacity>
      </View>
      <FlatList
        data={patients}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={patients.length === 0 && { flexGrow: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="people-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>Sin pacientes hoy</Text></View>}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 },
  hello: { fontSize: 20, fontWeight: '700', color: COLORS.text },
  role: { fontSize: 13, color: COLORS.primary, fontWeight: '600' },
  logout: { padding: 8, backgroundColor: COLORS.primaryLight, borderRadius: 10 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, padding: 14, marginBottom: 10 },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#fff', fontWeight: '700', fontSize: 15 },
  name: { fontSize: 16, fontWeight: '600', color: COLORS.text },
  tagRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6, flexWrap: 'wrap' },
  tag: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  tagHosp: { backgroundColor: COLORS.primaryLight },
  tagCita: { backgroundColor: '#fef3c7' },
  tagText: { fontSize: 11, fontWeight: '700', color: COLORS.text },
  dot: { width: 8, height: 8, borderRadius: 4 },
  vital: { fontSize: 12, color: COLORS.text },
  empty: { color: COLORS.textSecondary },
});
