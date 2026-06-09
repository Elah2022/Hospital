import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const PRIO = { Alta: COLORS.primary, Media: COLORS.primary, Baja: COLORS.primary };

export default function NurseRoundDetailScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [items, setItems] = useState([]);
  const [notes, setNotes] = useState([]);
  const [tab, setTab] = useState('checklist');
  const [noteText, setNoteText] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [cp, nt] = await Promise.all([
        api.getCarePlan(id).catch(() => ({ items: [] })),
        api.getNurseNotes(id).catch(() => ({ notes: [] })),
      ]);
      setItems(cp.items || []);
      setNotes(nt.notes || []);
    } catch (e) {} finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const addNote = async () => {
    if (!noteText.trim()) return;
    const txt = noteText.trim();
    setNoteText('');
    try { await api.createNurseNote(id, { content: txt, note_type: 'evolucion' }); load(); }
    catch (e) { Alert.alert('Error', e?.message || 'No se pudo guardar.'); }
  };

  const toggle = async (it) => {
    // No se puede desmarcar lo completado por otra enfermera (igual que la web)
    if (it.is_completed && !it.can_uncheck) {
      Alert.alert('No permitido', 'No puedes desmarcar un cuidado completado por otra enfermera.');
      return;
    }
    setItems((arr) => arr.map((x) => x.id === it.id ? { ...x, is_completed: !x.is_completed, can_uncheck: !x.is_completed } : x));
    try { await api.toggleCarePlan(it.id); load(); } catch (e) { load(); }
  };

  const finish = () => {
    const pend = items.filter((i) => !i.is_completed).length;
    const doIt = async () => {
      setItems((arr) => arr.map((it) => it.is_completed ? it : { ...it, is_completed: true, can_uncheck: true }));
      try { await api.finishRound(id); } catch (e) {}
      Alert.alert('Ronda finalizada', 'Se marcaron todos los cuidados como completados.');
    };
    if (pend > 0) {
      Alert.alert('Tareas pendientes', `Aun hay ${pend} tarea(s) pendiente(s). ¿Finalizar la ronda de todos modos?`, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Finalizar ronda', onPress: doIt },
      ]);
    } else { doIt(); }
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  const done = items.filter((i) => i.is_completed).length;
  const allDone = items.length > 0 && done === items.length;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.headerRow}>
        <TouchableOpacity style={{ marginLeft: -4 }} onPress={() => navigation.goBack()}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <View>
          <Text style={styles.h1}>Ronda</Text>
          <Text style={styles.sub}>{nombre}</Text>
        </View>
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, paddingTop: 8 }}>
        {/* Acciones arriba (como la web) */}
        <View style={styles.actionsRow}>
          <TouchableOpacity style={styles.histBtn} onPress={() => navigation.navigate('Pacientes', { screen: 'NursePatientDetail', params: { id, nombre } })}>
            <Ionicons name="document-text-outline" size={16} color={COLORS.primary} />
            <Text style={styles.histText}>Ver Historia Clinica</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[styles.finishBtn, allDone && { backgroundColor: COLORS.primaryDark }]} onPress={finish} disabled={allDone}>
            <Ionicons name={allDone ? 'checkmark-done' : 'flag'} size={16} color="#fff" />
            <Text style={styles.finishText}>{allDone ? 'Ronda Completada' : 'Finalizar Ronda'}</Text>
          </TouchableOpacity>
        </View>

        {/* Pestañas Checklist / Notas (como la web) */}
        <View style={styles.tabs}>
          <TouchableOpacity style={[styles.tab, tab === 'checklist' && styles.tabActive]} onPress={() => setTab('checklist')}>
            <Text style={[styles.tabText, tab === 'checklist' && styles.tabTextActive]}>Checklist {items.length > 0 ? `(${done}/${items.length})` : ''}</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[styles.tab, tab === 'notas' && styles.tabActive]} onPress={() => setTab('notas')}>
            <Text style={[styles.tabText, tab === 'notas' && styles.tabTextActive]}>Notas {notes.length > 0 ? `(${notes.length})` : ''}</Text>
          </TouchableOpacity>
        </View>

        {tab === 'checklist' ? (
          <View style={styles.card}>
            {items.length === 0 ? (
              <Text style={styles.muted}>Sin items de plan de cuidado.</Text>
            ) : items.map((it, i) => {
              const locked = it.is_completed && !it.can_uncheck;
              return (
                <TouchableOpacity key={it.id} style={[styles.row, i > 0 && styles.rowBorder]} onPress={() => toggle(it)}>
                  <Ionicons name={it.is_completed ? 'checkmark-circle' : 'ellipse-outline'} size={24} color={it.is_completed ? COLORS.primary : COLORS.muted} />
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <Text style={[styles.itemTitle, it.is_completed && styles.itemDone]}>{it.title}</Text>
                    <Text style={styles.itemSub}>
                      {it.scheduled_time ? `${it.scheduled_time}` : ''}
                      {it.priority ? <Text>{it.scheduled_time ? ' · ' : ''}<Text style={{ color: PRIO[it.priority] || COLORS.muted, fontWeight: '700' }}>{it.priority}</Text></Text> : null}
                    </Text>
                    {it.is_completed && it.completed_by ? (
                      <Text style={styles.itemDoneBy}>Completado por {it.completed_by}{it.completed_at ? ` · ${it.completed_at}` : ''}</Text>
                    ) : null}
                  </View>
                  {locked ? <Ionicons name="lock-closed" size={14} color={COLORS.muted} /> : null}
                </TouchableOpacity>
              );
            })}
          </View>
        ) : (
          <View>
            <View style={styles.noteAdd}>
              <TextInput style={styles.noteInput} placeholder="Escribe una observacion..." placeholderTextColor={COLORS.muted} value={noteText} onChangeText={setNoteText} multiline />
              <TouchableOpacity style={styles.noteSend} onPress={addNote}><Ionicons name="send" size={18} color="#fff" /></TouchableOpacity>
            </View>
            {notes.length === 0 ? (
              <Text style={styles.muted}>Sin notas en esta hospitalizacion.</Text>
            ) : notes.map((n) => (
              <View key={n.id} style={styles.noteCard}>
                {n.tipo ? <Text style={styles.noteType}>{n.tipo}</Text> : null}
                <Text style={styles.noteContent}>{n.content}</Text>
                <Text style={styles.noteMeta}>{n.nurse} · {new Date(n.created_at).toLocaleString()}</Text>
              </View>
            ))}
          </View>
        )}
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
  vitalCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 16, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  vitalIcon: { width: 38, height: 38, borderRadius: 19, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  vitalTitle: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  vitalSub: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  actionsRow: { flexDirection: 'row', gap: 10, marginBottom: 18 },
  histBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: COLORS.primaryLight, borderRadius: 12, paddingVertical: 13 },
  histText: { color: COLORS.primary, fontWeight: '700', fontSize: 13.5 },
  cardHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  cardTitle: { fontSize: 16, fontWeight: '700', color: COLORS.text },
  count: { fontSize: 14, color: COLORS.text, fontWeight: '800' },
  tabs: { flexDirection: 'row', backgroundColor: '#e2e8f0', borderRadius: 12, padding: 4, marginBottom: 14 },
  tab: { flex: 1, paddingVertical: 9, borderRadius: 9, alignItems: 'center' },
  tabActive: { backgroundColor: '#fff', shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 4, shadowOffset: { width: 0, height: 1 }, elevation: 1 },
  tabText: { fontSize: 13.5, fontWeight: '700', color: COLORS.textSecondary },
  tabTextActive: { color: COLORS.primary },
  noteAdd: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, marginBottom: 12 },
  noteInput: { flex: 1, maxHeight: 110, borderWidth: 1, borderColor: COLORS.border, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10, fontSize: 15, color: COLORS.text, backgroundColor: '#fff' },
  noteSend: { width: 44, height: 44, borderRadius: 12, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  noteCard: { backgroundColor: '#fff', borderRadius: 12, padding: 14, marginBottom: 10 },
  noteType: { fontSize: 11, fontWeight: '700', color: COLORS.primary, marginBottom: 4 },
  noteContent: { fontSize: 14, color: COLORS.text },
  noteMeta: { fontSize: 11, color: COLORS.muted, marginTop: 6 },
  card: { backgroundColor: '#fff', borderRadius: 16, paddingHorizontal: 14, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  muted: { color: COLORS.muted, fontStyle: 'italic', paddingVertical: 14 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13 },
  rowBorder: { borderTopWidth: 1, borderTopColor: COLORS.border },
  itemTitle: { fontSize: 15, color: COLORS.text, fontWeight: '600' },
  itemDone: { textDecorationLine: 'line-through', color: COLORS.muted },
  itemSub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  itemDoneBy: { fontSize: 11, color: COLORS.muted, marginTop: 3, fontStyle: 'italic' },
  finishBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: COLORS.primary, paddingVertical: 13, borderRadius: 12 },
  finishText: { color: '#fff', fontWeight: '700', fontSize: 13.5 },
});
