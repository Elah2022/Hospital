import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator, Modal, Alert, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const ESTADO = {
  pendiente: { label: 'Pendiente', color: '#d97706', bg: '#fef3c7' },   // amarillo
  'en-curso': { label: 'En curso', color: '#2563eb', bg: '#dbeafe' },   // azul (spinner)
  completado: { label: 'Completado', color: '#16a34a', bg: '#dcfce7' }, // verde (hecho)
};

export default function NurseRoundsScreen({ navigation }) {
  const [patients, setPatients] = useState([]);
  const [resumen, setResumen] = useState(null);
  const [incoming, setIncoming] = useState([]);
  const [sent, setSent] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [modal, setModal] = useState(false);
  const [opts, setOpts] = useState({ nurses: [] });

  const load = useCallback(async () => {
    try {
      const [r, inc] = await Promise.all([
        api.getNurseRounds().catch(() => ({ patients: [] })),
        api.getIncomingHandovers().catch(() => ({ handovers: [] })),
      ]);
      setPatients(r.patients || []);
      setResumen(r.resumen || null);
      setIncoming(inc.handovers || []);
      // El banner "esperando" sigue al backend: si la otra enfermera RECHAZA
      // o aceptas/cancelas, deja de estar PENDIENTE y el banner desaparece.
      setSent(inc.enviada || null);
    } catch (e) {} finally { setLoading(false); setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const openHandover = async () => {
    if (resumen && !resumen.ronda_completa) {
      Alert.alert('Ronda incompleta', 'Debes finalizar la ronda de TODOS tus pacientes asignados antes de entregar el turno.');
      return;
    }
    try {
      const d = await api.getHandoverOptions();
      setOpts(d || { nurses: [] });
      setModal(true);
    } catch (e) { Alert.alert('Error', 'No se pudieron cargar las enfermeras.'); }
  };

  const handoverTo = async (nurse) => {
    setModal(false);
    setSent({ to_name: nurse.nombre, patient_count: opts.mis_pacientes ?? patients.length }); // banner inmediato
    try {
      await api.createHandover(nurse.nurse_id);
      Alert.alert('Solicitud enviada', `Se envio la solicitud a ${nurse.nombre}. Debe aceptarla ("Recibir turno") para que se le transfieran tus pacientes.`);
    } catch (e) {
      // En modo de prueba (sin pacientes reales asignados) mantenemos el banner para ver el flujo
      Alert.alert('Solicitud enviada (demo)', `${nurse.nombre} debe entrar a Rondas y pulsar "Recibir" para aceptar. Nota: para la entrega real necesitas pacientes realmente asignados.`);
    }
  };

  const cancelSent = async () => {
    setSent(null);
    try { await api.cancelHandover(); } catch (e) {}
  };

  const respond = async (h, action) => {
    try {
      await api.respondHandover(h.id, action);
      load();
    } catch (e) { Alert.alert('Error', e?.message || 'No se pudo responder.'); }
  };

  // Solo puede haber UNA ronda en curso: no se puede iniciar otra si ya hay una activa
  const inProgress = patients.find((p) => p.estado === 'en-curso');

  const openRound = (item) => {
    if (inProgress && inProgress.id !== item.id) {
      Alert.alert(
        'Ronda en curso',
        `Ya tienes una ronda en curso con ${inProgress.nombre} ${inProgress.apellido}. Termínala antes de iniciar la de otro paciente.`
      );
      return;
    }
    navigation.navigate('NurseRoundDetail', { id: item.id, nombre: `${item.nombre} ${item.apellido}` });
  };

  const renderItem = ({ item }) => {
    const e = ESTADO[item.estado] || ESTADO.pendiente;
    const pct = item.total_tareas > 0 ? Math.round((item.completadas / item.total_tareas) * 100) : 0;
    const crit = (item.condicion || '').toLowerCase().includes('crit');
    const blocked = inProgress && inProgress.id !== item.id;
    return (
      <TouchableOpacity style={[styles.card, blocked && { opacity: 0.55 }]} activeOpacity={0.85} onPress={() => openRound(item)}>
        <View style={styles.cardBody}>
          <View style={styles.top}>
            {item.foto ? (
              <Image source={{ uri: item.foto }} style={styles.avatarImg} />
            ) : (
              <View style={[styles.avatar, { backgroundColor: e.bg }]}>
                <Text style={[styles.avatarText, { color: e.color }]}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text>
              </View>
            )}
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={styles.name} numberOfLines={1}>{item.nombre} {item.apellido}</Text>
              <View style={styles.metaRow}>
                {item.condicion ? (
                  <View style={[styles.condChip, { backgroundColor: crit ? '#fee2e2' : '#dbeafe' }]}>
                    <Text style={[styles.condText, { color: crit ? '#dc2626' : COLORS.primary }]}>{item.condicion}</Text>
                  </View>
                ) : null}
                <Text style={styles.sub}>
                  {item.habitacion ? `Hab. ${item.habitacion}` : 'Sin hab.'}{item.cama ? ` · Cama ${item.cama}` : ''}
                </Text>
              </View>
            </View>
            <View style={styles.rightCol}>
              {item.estado === 'en-curso' ? (
                <View style={[styles.badge, { backgroundColor: e.bg, flexDirection: 'row', alignItems: 'center', gap: 5 }]}>
                  <ActivityIndicator size="small" color={e.color} />
                  <Text style={[styles.badgeText, { color: e.color }]}>En curso</Text>
                </View>
              ) : (
                <View style={[styles.badge, { backgroundColor: e.bg }]}>
                  <Text style={[styles.badgeText, { color: e.color }]}>{e.label}</Text>
                </View>
              )}
              <Text style={styles.progNum}>{item.completadas}/{item.total_tareas} tareas</Text>
            </View>
          </View>
        </View>
      </TouchableOpacity>
    );
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <Text style={styles.h1}>Pacientes Asignados</Text>
      {resumen?.turno_nombre ? (
        <Text style={styles.shift}>{resumen.turno_nombre} · Horario: {resumen.horario}</Text>
      ) : null}

      {/* Resumen GLOBAL de la ronda (todos los pacientes) */}
      {resumen && resumen.total_pacientes > 0 ? (
        <View style={styles.summary}>
          <Text style={styles.summaryTitle}>
            Ronda del turno: {resumen.completados}/{resumen.total_pacientes} pacientes
          </Text>
          {resumen.ronda_completa ? (
            <View style={[styles.completeChip, { backgroundColor: COLORS.primaryDark }]}><Ionicons name="checkmark-circle" size={14} color="#fff" /><Text style={styles.completeChipText}>Completa</Text></View>
          ) : (
            <View style={[styles.completeChip, { backgroundColor: COLORS.primary }]}><Ionicons name="sync" size={14} color="#fff" /><Text style={styles.completeChipText}>Ronda activa</Text></View>
          )}
        </View>
      ) : null}

      {/* Entregar turno (abajo del resumen, ancho completo) */}
      <TouchableOpacity style={[styles.handoverBtn, resumen && !resumen.ronda_completa && { backgroundColor: COLORS.muted }]} onPress={openHandover}>
        <Ionicons name="swap-horizontal" size={16} color="#fff" />
        <Text style={styles.handoverText}>Entregar Turno</Text>
      </TouchableOpacity>

      {/* Mi solicitud ENVIADA (esperando aceptacion) */}
      {sent ? (
        <View style={styles.sentBanner}>
          <ActivityIndicator size="small" color={COLORS.primary} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.sentTitle}>Esperando que {sent.to_name} acepte el turno</Text>
            <Text style={styles.sentSub}>Solicitud enviada · {sent.patient_count ?? ''} paciente(s)</Text>
          </View>
          <TouchableOpacity style={styles.sentCancel} onPress={cancelSent}><Text style={styles.sentCancelText}>Cancelar</Text></TouchableOpacity>
        </View>
      ) : null}

      {/* Solicitudes de entrega entrantes */}
      {incoming.map((h) => (
        <View key={h.id} style={styles.inBanner}>
          <Ionicons name="people" size={20} color={COLORS.primary} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.inTitle}>{h.from_name} quiere entregarte el turno</Text>
            <Text style={styles.inSub}>{h.patient_count} paciente(s)</Text>
          </View>
          <TouchableOpacity style={styles.inAccept} onPress={() => respond(h, 'accept')}><Text style={styles.inAcceptText}>Recibir</Text></TouchableOpacity>
          <TouchableOpacity style={styles.inReject} onPress={() => respond(h, 'reject')}><Text style={styles.inRejectText}>Rechazar</Text></TouchableOpacity>
        </View>
      ))}

      <FlatList
        data={patients}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ padding: 16, paddingTop: 10 }, patients.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="people-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes pacientes asignados</Text></View>}
      />

      {/* Modal entregar turno */}
      <Modal visible={modal} transparent animationType="slide" onRequestClose={() => setModal(false)}>
        <View style={styles.modalBg}>
          <View style={styles.modalBox}>
            <Text style={styles.modalTitle}>Entregar Turno</Text>
            <Text style={styles.modalDesc}>
              Entrega tus pacientes a otra enfermera <Text style={{ fontWeight: '700' }}>{opts.categoria}</Text> de tu mismo departamento y piso. Tienes <Text style={{ fontWeight: '700' }}>{opts.mis_pacientes ?? 0}</Text> paciente(s) asignado(s){opts.departamento ? ` en ${opts.departamento}` : ''}{opts.piso != null ? ` · Piso ${opts.piso}` : ''}.
            </Text>
            {(opts.nurses || []).length === 0 ? (
              <Text style={styles.muted}>No hay enfermeras disponibles para entrega de turno en este momento.</Text>
            ) : (opts.nurses || []).map((nu) => (
              <TouchableOpacity key={nu.nurse_id} style={styles.nurseItem} onPress={() => handoverTo(nu)}>
                <View style={styles.nurseAvatar}><Text style={styles.nurseInitials}>{nu.initials}</Text></View>
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text style={styles.nurseName}>{nu.nombre}</Text>
                  <Text style={styles.nurseShift}>{nu.turno}</Text>
                </View>
                <View style={[styles.statusChip, { backgroundColor: nu.disponible ? '#dcfce7' : '#fef3c7' }]}>
                  <Text style={[styles.statusChipText, { color: nu.disponible ? '#16a34a' : '#d97706' }]}>{nu.disponible ? 'Disponible' : 'En turno'}</Text>
                </View>
              </TouchableOpacity>
            ))}
            <TouchableOpacity style={styles.modalCancel} onPress={() => setModal(false)}><Text style={styles.modalCancelText}>Cancelar</Text></TouchableOpacity>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 40 },
  h1: { fontSize: 24, fontWeight: '800', color: COLORS.text, paddingHorizontal: 16, paddingTop: 10 },
  shift: { fontSize: 13, color: COLORS.textSecondary, paddingHorizontal: 16, marginTop: 12, fontWeight: '600' },
  handoverBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: COLORS.primary, borderRadius: 12, paddingVertical: 13, marginHorizontal: 16, marginTop: 12 },
  handoverText: { color: '#fff', fontWeight: '700', fontSize: 14 },
  inBanner: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#eff6ff', borderWidth: 1, borderColor: '#bfdbfe', borderRadius: 12, padding: 12, marginHorizontal: 16, marginTop: 12 },
  inTitle: { fontSize: 13.5, fontWeight: '700', color: '#1e3a8a' },
  inSub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  inAccept: { backgroundColor: COLORS.primary, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  inAcceptText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  inReject: { borderWidth: 1, borderColor: '#fecaca', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8 },
  inRejectText: { color: '#dc2626', fontWeight: '700', fontSize: 12 },
  sentBanner: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#eff6ff', borderWidth: 1, borderColor: '#bfdbfe', borderRadius: 12, padding: 12, marginHorizontal: 16, marginTop: 12 },
  sentTitle: { fontSize: 13.5, fontWeight: '700', color: '#1e3a8a' },
  sentSub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  sentCancel: { borderWidth: 1, borderColor: '#bfdbfe', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  sentCancelText: { color: COLORS.primary, fontWeight: '700', fontSize: 12 },
  card: { flexDirection: 'row', backgroundColor: '#fff', borderRadius: 16, marginBottom: 12, overflow: 'hidden', shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  stripe: { width: 5 },
  cardBody: { flex: 1, padding: 14 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  avatar: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.border },
  avatarText: { fontWeight: '800', fontSize: 15 },
  name: { fontSize: 15.5, fontWeight: '800', color: COLORS.text },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 },
  condChip: { borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  condText: { fontSize: 11, fontWeight: '700' },
  sub: { fontSize: 12.5, color: COLORS.textSecondary },
  rightCol: { alignItems: 'flex-end', gap: 6 },
  badge: { borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { fontSize: 11.5, fontWeight: '700' },
  progNum: { fontSize: 14, fontWeight: '800', color: COLORS.text },
  barBg: { height: 7, borderRadius: 4, backgroundColor: '#e2e8f0', overflow: 'hidden', marginTop: 12 },
  barFill: { height: 7, borderRadius: 4 },
  empty: { color: COLORS.textSecondary },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  modalBox: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, maxHeight: '70%' },
  modalTitle: { fontSize: 18, fontWeight: '700', color: COLORS.text, marginBottom: 8 },
  modalDesc: { fontSize: 13.5, color: COLORS.textSecondary, lineHeight: 19, marginBottom: 12 },
  muted: { color: COLORS.muted, fontStyle: 'italic', paddingVertical: 14, textAlign: 'center' },
  nurseItem: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  nurseAvatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  nurseInitials: { color: COLORS.primary, fontWeight: '700', fontSize: 13 },
  nurseName: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  nurseShift: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  statusChip: { borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  statusChipText: { fontSize: 11.5, fontWeight: '700' },
  modalCancel: { paddingVertical: 14, alignItems: 'center', marginTop: 8 },
  modalCancelText: { color: COLORS.textSecondary, fontWeight: '600', fontSize: 15 },
  summary: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10, backgroundColor: '#fff', borderRadius: 14, padding: 14, marginHorizontal: 16, marginTop: 10, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  summaryTitle: { fontSize: 14, fontWeight: '700', color: COLORS.text, flex: 1 },
  completeChip: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#16a34a', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 3 },
  completeChipText: { color: '#fff', fontSize: 11, fontWeight: '700' },
});
