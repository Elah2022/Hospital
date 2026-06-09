import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Swipeable } from 'react-native-gesture-handler';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const TIPOS = [
  { key: 'evolucion', label: 'Evolucion', color: '#2563eb', bg: '#dbeafe' },
  { key: 'observacion', label: 'Observacion', color: '#0891b2', bg: '#cffafe' },
  { key: 'incidencia', label: 'Incidencia', color: '#d97706', bg: '#fef3c7' },
  { key: 'alerta', label: 'Alerta', color: '#dc2626', bg: '#fee2e2' },
];
const tipoStyle = (label) => TIPOS.find((t) => t.label.toLowerCase() === (label || '').toLowerCase()) || TIPOS[0];
const tipoKey = (label) => (TIPOS.find((t) => t.label.toLowerCase() === (label || '').toLowerCase()) || TIPOS[0]).key;

export default function NurseNotesScreen({ route, navigation }) {
  const { id, nombre } = route.params;
  const [notes, setNotes] = useState([]);
  const [cirugia, setCirugia] = useState([]);
  const [onShift, setOnShift] = useState(true);
  const [tab, setTab] = useState('notas');
  const [text, setText] = useState('');
  const [tipo, setTipo] = useState('evolucion');
  const [editId, setEditId] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const d = await api.getNurseNotes(id);
      setNotes(d.notes || []);
      setCirugia(d.cirugia_notas || []);
      setOnShift(d.on_shift !== false);
    } catch (e) {} finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const cancelEdit = () => { setEditId(null); setText(''); setTipo('evolucion'); };

  const save = async () => {
    if (!text.trim()) return;
    try {
      if (editId) {
        await api.editNurseNote(editId, { content: text.trim(), note_type: tipo });
      } else {
        await api.createNurseNote(id, { content: text.trim(), note_type: tipo });
      }
      cancelEdit(); load();
    } catch (e) { Alert.alert('No permitido', e?.message || 'No se pudo guardar.'); }
  };

  const startEdit = (n) => {
    setEditId(n.id); setText(n.content); setTipo(tipoKey(n.tipo)); setTab('notas');
  };

  const remove = (n) => {
    Alert.alert('Borrar nota', 'Se eliminara esta nota.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Borrar', style: 'destructive', onPress: async () => {
        setNotes((arr) => arr.filter((x) => x.id !== n.id));
        try { await api.deleteNurseNote(n.id); } catch (e) { Alert.alert('No permitido', e?.message || 'Error'); load(); }
      } },
    ]);
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <Text style={styles.patient}>{nombre}</Text>

      {/* Pestañas */}
      <View style={styles.tabs}>
        <TouchableOpacity style={[styles.tab, tab === 'notas' && styles.tabActive]} onPress={() => setTab('notas')}>
          <Text style={[styles.tabText, tab === 'notas' && styles.tabTextActive]}>Notas {notes.length > 0 ? `(${notes.length})` : ''}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[styles.tab, tab === 'cirugia' && styles.tabActive]} onPress={() => setTab('cirugia')}>
          <Text style={[styles.tabText, tab === 'cirugia' && styles.tabTextActive]}>Cirugia {cirugia.length > 0 ? `(${cirugia.length})` : ''}</Text>
        </TouchableOpacity>
      </View>

      {tab === 'notas' ? (
        <>
          {!onShift ? (
            <View style={styles.offShift}>
              <Ionicons name="lock-closed" size={15} color="#92400e" />
              <Text style={styles.offShiftText}>Fuera de tu turno: solo lectura.</Text>
            </View>
          ) : (
            <>
              <View style={styles.tipoRow}>
                {TIPOS.map((t) => (
                  <TouchableOpacity key={t.key} style={[styles.tipoChip, tipo === t.key && { backgroundColor: t.bg, borderColor: t.color }]} onPress={() => setTipo(t.key)}>
                    <Text style={[styles.tipoChipText, tipo === t.key && { color: t.color }]}>{t.label}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <View style={styles.addRow}>
                <TextInput style={styles.input} placeholder={editId ? 'Editar nota...' : 'Escribe una nota...'} placeholderTextColor={COLORS.muted}
                  value={text} onChangeText={setText} multiline />
                {editId ? (
                  <TouchableOpacity style={styles.cancelBtn} onPress={cancelEdit}><Ionicons name="close" size={18} color={COLORS.textSecondary} /></TouchableOpacity>
                ) : null}
                <TouchableOpacity style={styles.sendBtn} onPress={save}><Ionicons name={editId ? 'checkmark' : 'send'} size={18} color="#fff" /></TouchableOpacity>
              </View>
            </>
          )}

          <ScrollView contentContainerStyle={{ padding: 16, paddingTop: 8 }}>
            {notes.length === 0 ? (
              <Text style={styles.muted}>Sin notas.</Text>
            ) : notes.map((n) => {
              const ts = tipoStyle(n.tipo);
              const body = (
                <View style={styles.note}>
                  <View style={styles.noteTop}>
                    <View style={[styles.typeBadge, { backgroundColor: ts.bg }]}>
                      <Text style={[styles.typeText, { color: ts.color }]}>{n.tipo || 'Evolucion'}</Text>
                    </View>
                    {n.can_edit ? (
                      <TouchableOpacity onPress={() => startEdit(n)}><Ionicons name="create-outline" size={18} color={COLORS.primary} /></TouchableOpacity>
                    ) : null}
                  </View>
                  <Text style={styles.noteContent}>{n.content}</Text>
                  <Text style={styles.noteMeta}>{n.nurse} · {new Date(n.created_at).toLocaleString()}</Text>
                </View>
              );
              if (!n.can_edit) return <View key={n.id}>{body}</View>;
              return (
                <Swipeable key={n.id} overshootRight={false}
                  renderRightActions={() => (
                    <TouchableOpacity style={styles.swipeDelete} onPress={() => remove(n)}>
                      <Ionicons name="trash" size={20} color="#fff" />
                      <Text style={styles.swipeDeleteText}>Borrar</Text>
                    </TouchableOpacity>
                  )}>
                  {body}
                </Swipeable>
              );
            })}
          </ScrollView>
        </>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16, paddingTop: 12 }}>
          {cirugia.length === 0 ? (
            <View style={styles.emptyCx}><Ionicons name="cut-outline" size={42} color={COLORS.muted} /><Text style={styles.muted}>Sin notas de cirugia en este ingreso.</Text></View>
          ) : cirugia.map((s, i) => (
            <View key={i} style={styles.cxCard}>
              <Text style={styles.cxName}>{s.procedimiento}</Text>
              <Text style={styles.cxMeta}>{s.fecha ? new Date(s.fecha).toLocaleDateString() : ''}{s.cirujano ? ` · ${s.cirujano}` : ''}</Text>
              {s.secciones.map((sec, j) => (
                <View key={j} style={styles.cxSection}>
                  <Text style={styles.cxSecTitle}>{sec.titulo}</Text>
                  <Text style={styles.cxSecText}>{sec.texto}</Text>
                </View>
              ))}
            </View>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  patient: { fontSize: 17, fontWeight: '800', color: COLORS.text, paddingHorizontal: 16, paddingTop: 12 },
  tabs: { flexDirection: 'row', backgroundColor: '#e2e8f0', borderRadius: 12, padding: 4, marginHorizontal: 16, marginTop: 12 },
  tab: { flex: 1, paddingVertical: 9, borderRadius: 9, alignItems: 'center' },
  tabActive: { backgroundColor: '#fff', shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 4, shadowOffset: { width: 0, height: 1 }, elevation: 1 },
  tabText: { fontSize: 13.5, fontWeight: '700', color: COLORS.textSecondary },
  tabTextActive: { color: COLORS.primary },
  offShift: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fffbeb', borderWidth: 1, borderColor: '#fde68a', borderRadius: 10, padding: 12, marginHorizontal: 16, marginTop: 12 },
  offShiftText: { fontSize: 13, color: '#92400e', fontWeight: '600' },
  tipoRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, paddingHorizontal: 16, paddingTop: 12 },
  tipoChip: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  tipoChipText: { fontSize: 12.5, fontWeight: '600', color: COLORS.textSecondary },
  addRow: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, padding: 16, paddingBottom: 8, paddingTop: 12 },
  input: { flex: 1, maxHeight: 110, borderWidth: 1, borderColor: COLORS.border, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10, fontSize: 15, color: COLORS.text, backgroundColor: '#fff' },
  cancelBtn: { width: 44, height: 44, borderRadius: 12, backgroundColor: '#e2e8f0', alignItems: 'center', justifyContent: 'center' },
  sendBtn: { width: 44, height: 44, borderRadius: 12, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  muted: { color: COLORS.muted, fontStyle: 'italic' },
  note: { backgroundColor: '#fff', borderRadius: 12, padding: 14, marginBottom: 10 },
  noteTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 },
  typeBadge: { alignSelf: 'flex-start', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 },
  typeText: { fontSize: 11, fontWeight: '700' },
  noteContent: { fontSize: 14, color: COLORS.text },
  noteMeta: { fontSize: 11, color: COLORS.muted, marginTop: 6 },
  swipeDelete: { backgroundColor: '#dc2626', justifyContent: 'center', alignItems: 'center', width: 88, borderRadius: 12, marginBottom: 10, gap: 2 },
  swipeDeleteText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  emptyCx: { alignItems: 'center', justifyContent: 'center', paddingVertical: 50, gap: 10 },
  cxCard: { backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 12 },
  cxName: { fontSize: 15, fontWeight: '800', color: COLORS.text },
  cxMeta: { fontSize: 12, color: COLORS.textSecondary, marginTop: 3 },
  cxSection: { marginTop: 10, backgroundColor: '#f8fafc', borderRadius: 10, padding: 10 },
  cxSecTitle: { fontSize: 12, fontWeight: '700', color: COLORS.primary, marginBottom: 3 },
  cxSecText: { fontSize: 13, color: COLORS.text },
});
