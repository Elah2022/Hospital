import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function NurseMedsScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [p, setP] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try { setP(await api.getNursePatientDetail(id)); }
    catch (e) {} finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;
  const meds = p?.medicamentos || [];

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.headerRow}>
        <TouchableOpacity style={{ marginLeft: -4 }} onPress={() => navigation.goBack()}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <View>
          <Text style={styles.h1}>Medicacion</Text>
          <Text style={styles.sub}>{nombre || `${p?.nombre} ${p?.apellido}`}</Text>
        </View>
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, paddingTop: 8 }}>
        {meds.length === 0 ? (
          <View style={styles.empty}>
            <Ionicons name="medkit-outline" size={42} color={COLORS.muted} />
            <Text style={styles.muted}>Sin medicamentos registrados.</Text>
          </View>
        ) : meds.map((m, i) => (
          <View key={i} style={styles.card}>
            <View style={styles.icon}><Ionicons name="medical" size={18} color={COLORS.primary} /></View>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={styles.name}>{m.nombre}</Text>
              {m.dosis ? <Text style={styles.dose}>{m.dosis}</Text> : null}
              <View style={styles.chips}>
                {m.via ? <View style={styles.chip}><Ionicons name="git-branch-outline" size={11} color={COLORS.textSecondary} /><Text style={styles.chipText}>{m.via}</Text></View> : null}
                {m.frecuencia ? <View style={styles.chip}><Ionicons name="time-outline" size={11} color={COLORS.textSecondary} /><Text style={styles.chipText}>{m.frecuencia}</Text></View> : null}
              </View>
              {m.doctor ? <Text style={styles.doctor}>{m.doctor}</Text> : null}
            </View>
            <View style={styles.pendBadge}><Text style={styles.pendText}>Pendiente</Text></View>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingTop: 8 },
  h1: { fontSize: 20, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  empty: { alignItems: 'center', justifyContent: 'center', paddingVertical: 50, gap: 10 },
  muted: { color: COLORS.textSecondary },
  card: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 10, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  icon: { width: 38, height: 38, borderRadius: 19, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  name: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  dose: { fontSize: 13, color: COLORS.primary, fontWeight: '600', marginTop: 2 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#f1f5f9', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 3 },
  chipText: { fontSize: 11.5, color: COLORS.textSecondary, fontWeight: '600' },
  doctor: { fontSize: 11.5, color: COLORS.muted, marginTop: 6 },
  pendBadge: { backgroundColor: '#fef3c7', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 3 },
  pendText: { fontSize: 11, fontWeight: '700', color: '#92400e' },
});
