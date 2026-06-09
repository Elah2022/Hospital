import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const FIELDS = [
  { key: 'heart_rate', label: 'Pulso (lpm)' },
  { key: 'spo2', label: 'SpO2 (%)' },
  { key: 'temperature', label: 'Temp (°C)' },
  { key: 'respiratory_rate', label: 'Resp (rpm)' },
  { key: 'systolic', label: 'Sistolica' },
  { key: 'diastolic', label: 'Diastolica' },
];

export default function NurseVitalsScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [p, setP] = useState(null);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try { setP(await api.getNursePatientDetail(id)); }
    catch (e) {} finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const save = async () => {
    if (!Object.values(form).some((v) => v !== undefined && v !== '')) {
      Alert.alert('Atencion', 'Ingresa al menos un signo vital.'); return;
    }
    setSaving(true);
    try {
      await api.recordVitals({ patient_id: id, ...form });
      setForm({});
      Alert.alert('Listo', 'Signos vitales registrados.');
      load();
    } catch (e) { Alert.alert('Error', e?.message || 'No se pudo registrar.'); }
    finally { setSaving(false); }
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;
  const v = p?.ultimo_vital;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 24 }}>
        <View style={styles.headerRow}>
          <TouchableOpacity style={{ marginLeft: -4 }} onPress={() => navigation.goBack()}>
            <Ionicons name="arrow-back" size={24} color={COLORS.text} />
          </TouchableOpacity>
          <Text style={styles.h1}>Signos Vitales</Text>
        </View>
        <Text style={styles.sub}>{nombre || `${p?.nombre} ${p?.apellido}`}{p?.habitacion ? ` · Hab. ${p.habitacion}` : ''}</Text>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Registrar signos vitales</Text>
          <View style={styles.grid}>
            {FIELDS.map((f) => (
              <View key={f.key} style={styles.field}>
                <Text style={styles.label}>{f.label}</Text>
                <TextInput style={styles.input} keyboardType="numeric" value={form[f.key] ?? ''}
                  onChangeText={(t) => setForm((s) => ({ ...s, [f.key]: t }))} placeholder="—" placeholderTextColor={COLORS.muted} />
              </View>
            ))}
          </View>
          <TouchableOpacity style={[styles.saveBtn, saving && { opacity: 0.6 }]} onPress={save} disabled={saving}>
            <Ionicons name="save-outline" size={18} color="#fff" />
            <Text style={styles.saveText}>{saving ? 'Guardando...' : 'Guardar'}</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Ultimos signos vitales</Text>
          {v ? (
            <View style={styles.grid}>
              <Box label="Pulso" value={v.heart_rate ? `${v.heart_rate} lpm` : '—'} />
              <Box label="SpO2" value={v.spo2 ? `${v.spo2}%` : '—'} />
              <Box label="Temp" value={v.temperature ? `${v.temperature}°C` : '—'} />
              <Box label="P/A" value={v.systolic && v.diastolic ? `${v.systolic}/${v.diastolic}` : '—'} />
            </View>
          ) : <Text style={styles.muted}>Aun no hay registros.</Text>}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function Box({ label, value }) {
  return <View style={styles.box}><Text style={styles.boxLabel}>{label}</Text><Text style={styles.boxValue}>{value}</Text></View>;
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 8 },
  h1: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textSecondary, marginTop: 4, marginLeft: 34, marginBottom: 8 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, marginTop: 12, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  cardTitle: { fontSize: 15, fontWeight: '700', color: COLORS.text, marginBottom: 12 },
  muted: { color: COLORS.muted, fontStyle: 'italic' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  box: { flex: 1, minWidth: '45%', backgroundColor: '#f1f5f9', borderRadius: 10, padding: 12 },
  boxLabel: { fontSize: 12, color: COLORS.textSecondary },
  boxValue: { fontSize: 18, fontWeight: '700', color: COLORS.text, marginTop: 4 },
  field: { width: '47%' },
  label: { fontSize: 12, color: COLORS.textSecondary, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 16, color: COLORS.text, backgroundColor: '#fff' },
  saveBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: COLORS.primary, paddingVertical: 14, borderRadius: 12, marginTop: 16 },
  saveText: { color: '#fff', fontWeight: '700', fontSize: 15 },
});
