import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, ActivityIndicator, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const SURG_COLOR = (estado) => {
  const e = (estado || '').toLowerCase();
  if (e.includes('cancel')) return '#dc2626';
  if (e.includes('complet') || e.includes('alta')) return '#16a34a';
  return '#2563eb';
};

export default function NursePatientDetailScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [p, setP] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try { setP(await api.getNursePatientDetail(id)); }
    catch (e) { console.log(e?.message); }
    finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  const fullName = `${p?.nombre || ''} ${p?.apellido || ''}`.trim() || nombre;
  const initials = (fullName || '?').split(' ').map((s) => s[0]).slice(0, 2).join('').toUpperCase();

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 24 }}>
        <View style={styles.headerRow}>
          <TouchableOpacity style={{ marginLeft: -4 }} onPress={() => navigation.goBack()}>
            <Ionicons name="arrow-back" size={24} color={COLORS.text} />
          </TouchableOpacity>
          <Text style={styles.h1}>Perfil del Paciente</Text>
        </View>
        {p?.codigo ? <Text style={styles.code}>ID Paciente: #{p.codigo}</Text> : null}

        {/* Cabecera compacta del paciente */}
        <View style={styles.nameRow}>
          {p?.foto ? (
            <Image source={{ uri: p.foto }} style={styles.avatarImg} />
          ) : (
            <View style={styles.avatar}><Text style={styles.avatarText}>{initials}</Text></View>
          )}
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.name} numberOfLines={1}>{fullName}</Text>
            <Text style={styles.meta}>
              {p?.edad != null ? `${p.edad} anos` : ''}{p?.genero ? ` • ${p.genero === 'Female' ? 'Femenino' : p.genero === 'Male' ? 'Masculino' : p.genero}` : ''}
            </Text>
          </View>
          <View style={[styles.statusChip, { backgroundColor: p?.activo ? COLORS.primaryLight : '#fee2e2' }]}>
            <Text style={[styles.statusText, { color: p?.activo ? COLORS.primary : '#dc2626' }]}>{p?.activo ? 'Activo' : 'Inactivo'}</Text>
          </View>
        </View>

        {/* Informacion Personal */}
        <Section title="Informacion Personal">
          <Row label="Fecha de Nacimiento" value={p?.fecha_nacimiento} />
          <Row label="Telefono" value={p?.telefono} />
          <Row label="Email" value={p?.email} />
          <Row label="Direccion" value={p?.direccion} />
        </Section>

        {/* Informacion Medica */}
        <Section title="Informacion Medica">
          <Row label="Tipo de Sangre" value={p?.tipo_sangre} />
          <Row label="Alergias" value={p?.alergias || 'Ninguna registrada'} danger={!!p?.alergias} />
          <Row label="Condiciones" value={p?.condiciones} />
          <Row label="Doctor Principal" value={p?.doctor_principal} />
        </Section>

        {/* Contacto de Emergencia */}
        <Section title="Contacto de Emergencia">
          <Row label="Nombre" value={p?.emergencia_nombre} />
          <Row label="Relacion" value={p?.emergencia_relacion} />
          <Row label="Telefono" value={p?.emergencia_telefono} />
        </Section>

        {/* Fechas */}
        <Section title="Registro">
          <Row label="Registrado" value={p?.registrado} />
          <Row label="Ultima Actualizacion" value={p?.actualizado} />
        </Section>
      </ScrollView>
    </SafeAreaView>
  );
}

function Section({ title, children }) {
  return (
    <View style={styles.sectionCard}>
      <Text style={styles.sectionCardTitle}>{title}</Text>
      {children}
    </View>
  );
}

function Row({ label, value, danger }) {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={[styles.rowValue, danger && { color: '#dc2626', fontWeight: '600' }]}>{value || '-'}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 8 },
  h1: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  code: { fontSize: 12, color: COLORS.textSecondary, marginTop: 6, marginLeft: 34 },

  nameRow: { flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 14, marginBottom: 16, backgroundColor: '#fff', borderRadius: 16, padding: 14, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  avatar: { width: 42, height: 42, borderRadius: 21, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 42, height: 42, borderRadius: 21, backgroundColor: COLORS.border },
  avatarText: { color: '#fff', fontSize: 15, fontWeight: '700' },
  name: { fontSize: 16, fontWeight: '800', color: COLORS.text },
  meta: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  statusChip: { borderRadius: 20, paddingHorizontal: 11, paddingVertical: 4 },
  statusText: { fontWeight: '700', fontSize: 11.5 },

  sectionCard: { backgroundColor: '#fff', borderRadius: 16, paddingHorizontal: 16, paddingTop: 6, paddingBottom: 2, marginBottom: 14, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  sectionCardTitle: { fontSize: 15, fontWeight: '700', color: COLORS.text, marginTop: 10, marginBottom: 6 },
  row: { paddingVertical: 10, borderTopWidth: 1, borderTopColor: COLORS.border },
  rowLabel: { fontSize: 12, color: COLORS.textSecondary },
  rowValue: { fontSize: 15, color: COLORS.text, marginTop: 2 },

  sectionTitle: { fontSize: 16, fontWeight: '700', color: COLORS.text, marginBottom: 10, marginTop: 4 },
  surgCard: { backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 10, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  surgTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  surgName: { fontSize: 15, fontWeight: '700', color: COLORS.text, flex: 1 },
  surgBadge: { borderRadius: 8, paddingHorizontal: 9, paddingVertical: 3 },
  surgBadgeText: { fontSize: 11, fontWeight: '700' },
  surgMeta: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 4 },
  surgPost: { fontSize: 13, color: COLORS.text, marginTop: 6 },
  surgSub: { fontSize: 12, color: COLORS.muted, marginTop: 6 },
});
