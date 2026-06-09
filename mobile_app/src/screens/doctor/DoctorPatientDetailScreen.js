import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

function vColor(s) {
  if (s === 'CRITICAL') return COLORS.danger;
  if (s === 'WARNING') return COLORS.warning;
  return COLORS.success;
}

export default function DoctorPatientDetailScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [p, setP] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setP(await api.getDoctorPatientDetail(id));
    } catch (e) { console.log(e?.message); }
    finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ padding: 16 }}>
      <TouchableOpacity style={styles.back} onPress={() => navigation.goBack()}>
        <Ionicons name="arrow-back" size={20} color={COLORS.primary} />
        <Text style={styles.backText}>Pacientes</Text>
      </TouchableOpacity>

      <Text style={styles.name}>{nombre || `${p?.nombre} ${p?.apellido}`}</Text>
      <Text style={styles.sub}>
        {p?.habitacion ? `Hab. ${p.habitacion} · ` : ''}CC {p?.cedula}{p?.tipo_sangre ? ` · ${p.tipo_sangre}` : ''}
      </Text>
      {p?.alergias ? <Text style={styles.allergy}>Alergias: {p.alergias}</Text> : null}

      {/* Tendencia de vitales */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Tendencia de signos vitales</Text>
        {(!p?.vitales || p.vitales.length === 0) ? (
          <Text style={styles.muted}>Sin registros.</Text>
        ) : (
          <View>
            <View style={[styles.row, styles.rowHead]}>
              <Text style={[styles.cell, styles.cellH, { flex: 1.4 }]}>Fecha</Text>
              <Text style={[styles.cell, styles.cellH]}>Pulso</Text>
              <Text style={[styles.cell, styles.cellH]}>SpO2</Text>
              <Text style={[styles.cell, styles.cellH]}>Temp</Text>
              <Text style={[styles.cell, styles.cellH]}>P/A</Text>
            </View>
            {p.vitales.map((v, i) => (
              <View key={i} style={styles.row}>
                <Text style={[styles.cell, { flex: 1.4, fontSize: 11 }]}>
                  {new Date(v.recorded_at).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}
                </Text>
                <Text style={[styles.cell, { color: vColor(v.status), fontWeight: '700' }]}>{v.heart_rate ?? '—'}</Text>
                <Text style={styles.cell}>{v.spo2 ?? '—'}</Text>
                <Text style={styles.cell}>{v.temperature ?? '—'}</Text>
                <Text style={styles.cell}>{v.systolic && v.diastolic ? `${v.systolic}/${v.diastolic}` : '—'}</Text>
              </View>
            ))}
          </View>
        )}
      </View>

      {/* Notas de enfermeria */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Notas de Enfermeria</Text>
        {(!p?.notas || p.notas.length === 0) ? (
          <Text style={styles.muted}>Sin notas.</Text>
        ) : p.notas.map((n, i) => (
          <View key={i} style={styles.noteItem}>
            <Text style={styles.noteContent}>{n.content}</Text>
            <Text style={styles.noteMeta}>{n.nurse} · {new Date(n.created_at).toLocaleString()}</Text>
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  back: { flexDirection: 'row', alignItems: 'center', gap: 4, marginBottom: 8 },
  backText: { color: COLORS.primary, fontWeight: '600', fontSize: 15 },
  name: { fontSize: 22, fontWeight: '700', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  allergy: { fontSize: 13, color: COLORS.danger, marginTop: 6 },
  card: { backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, padding: 16, marginTop: 16 },
  cardTitle: { fontSize: 15, fontWeight: '700', color: COLORS.text, marginBottom: 12 },
  muted: { color: COLORS.muted, fontStyle: 'italic' },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  rowHead: { borderBottomWidth: 2 },
  cell: { flex: 1, fontSize: 13, color: COLORS.text, textAlign: 'center' },
  cellH: { fontWeight: '700', color: COLORS.textSecondary, fontSize: 12 },
  noteItem: { backgroundColor: COLORS.background, borderRadius: 10, padding: 12, marginBottom: 8 },
  noteContent: { fontSize: 14, color: COLORS.text },
  noteMeta: { fontSize: 11, color: COLORS.muted, marginTop: 4 },
});
