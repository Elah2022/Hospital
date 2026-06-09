import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function NurseAlertsScreen({ navigation }) {
  const [alerts, setAlerts] = useState([]);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.getNurseAlerts();
      setAlerts(data.alerts || []);
    } catch (e) { /* noop */ }
    finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => {
    const crit = item.ultimo_vital?.status === 'CRITICAL';
    const color = crit ? COLORS.danger : COLORS.warning;
    const v = item.ultimo_vital || {};
    return (
      <TouchableOpacity
        style={[styles.card, { borderLeftColor: color }]}
        onPress={() => navigation.navigate('Pacientes', { screen: 'NursePatientDetail', params: { id: item.id, nombre: `${item.nombre} ${item.apellido}` } })}
      >
        <Ionicons name="warning" size={22} color={color} />
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={styles.name}>{item.nombre} {item.apellido}</Text>
          <Text style={styles.sub}>
            {item.habitacion ? `Hab. ${item.habitacion} · ` : ''}
            {v.heart_rate ? `${v.heart_rate} lpm · ` : ''}{v.spo2 ? `${v.spo2}% · ` : ''}{v.temperature ? `${v.temperature}°` : ''}
          </Text>
        </View>
        <View style={[styles.tag, { backgroundColor: color + '22' }]}>
          <Text style={[styles.tagText, { color }]}>{crit ? 'Critico' : 'Alerta'}</Text>
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <View style={styles.container}>
      <Text style={styles.h1}>Alertas</Text>
      <Text style={styles.subtitle}>Pacientes con signos vitales fuera de rango</Text>
      <FlatList
        data={alerts}
        keyExtractor={(a) => String(a.id)}
        renderItem={renderItem}
        contentContainerStyle={alerts.length === 0 && { flexGrow: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="checkmark-circle-outline" size={46} color={COLORS.success} /><Text style={styles.empty}>Sin alertas. Todo en orden.</Text></View>}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  h1: { fontSize: 22, fontWeight: '700', color: COLORS.text },
  subtitle: { fontSize: 13, color: COLORS.textSecondary, marginBottom: 14 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, borderLeftWidth: 4, padding: 14, marginBottom: 10 },
  name: { fontSize: 15, fontWeight: '600', color: COLORS.text },
  sub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  tag: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8 },
  tagText: { fontSize: 12, fontWeight: '700' },
  empty: { color: COLORS.textSecondary },
});
