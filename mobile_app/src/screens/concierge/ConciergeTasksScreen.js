import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, Modal, TextInput, Alert } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../context/AuthContext';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const TYPE_ICON = { cleaning: 'sparkles', transport: 'walk', maintenance: 'construct', other: 'ellipsis-horizontal' };

export default function ConciergeTasksScreen() {
  const { user, logout } = useAuth();
  const [tasks, setTasks] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [modal, setModal] = useState(false);
  const [title, setTitle] = useState('');
  const [room, setRoom] = useState('');
  const [type, setType] = useState('maintenance');

  const load = useCallback(async () => {
    try {
      const data = await api.getConciergeTasks();
      setTasks(data.tasks || []);
    } catch (e) { console.log(e?.message); }
    finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const markDone = async (id) => {
    try { await api.doneConciergeTask(id); load(); } catch (e) {}
  };

  const report = async () => {
    if (!title.trim()) { Alert.alert('Atencion', 'Escribe que pasa.'); return; }
    try {
      await api.createConciergeTask({ title: title.trim(), task_type: type, room_number: room.trim() });
      setTitle(''); setRoom(''); setType('maintenance'); setModal(false); load();
    } catch (e) { Alert.alert('Error', e?.message || 'No se pudo reportar.'); }
  };

  const renderItem = ({ item }) => {
    const done = item.status === 'done';
    return (
      <View style={[styles.card, done && { opacity: 0.6 }]}>
        <View style={styles.iconWrap}>
          <Ionicons name={TYPE_ICON[item.task_type] || 'ellipse'} size={20} color={COLORS.primary} />
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={[styles.title, done && styles.done]}>{item.title}</Text>
          <Text style={styles.sub}>
            {item.task_type_label}{item.room_number ? ` · Hab. ${item.room_number}` : ''}
          </Text>
        </View>
        {done ? (
          <Ionicons name="checkmark-circle" size={26} color={COLORS.success} />
        ) : (
          <TouchableOpacity style={styles.doneBtn} onPress={() => markDone(item.id)}>
            <Text style={styles.doneText}>Hecho</Text>
          </TouchableOpacity>
        )}
      </View>
    );
  };

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <View>
          <Text style={styles.hello}>Hola, {user?.nombre || user?.username}</Text>
          <Text style={styles.role}>Conserje</Text>
        </View>
        <TouchableOpacity onPress={logout} style={styles.logout}>
          <Ionicons name="log-out-outline" size={22} color={COLORS.primary} />
        </TouchableOpacity>
      </View>

      <Text style={styles.sectionTitle}>Tareas ({tasks.filter(t => t.status === 'pending').length} pendientes)</Text>

      <FlatList
        data={tasks}
        keyExtractor={(t) => String(t.id)}
        renderItem={renderItem}
        contentContainerStyle={tasks.length === 0 && { flexGrow: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="sparkles-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No hay tareas</Text></View>}
      />

      <TouchableOpacity style={styles.fab} onPress={() => setModal(true)}>
        <Ionicons name="add" size={26} color="#fff" />
      </TouchableOpacity>

      <Modal visible={modal} transparent animationType="slide" onRequestClose={() => setModal(false)}>
        <View style={styles.modalBg}>
          <View style={styles.modalBox}>
            <Text style={styles.modalTitle}>Reportar incidencia</Text>
            <TextInput style={styles.input} placeholder="Que pasa?" placeholderTextColor={COLORS.muted} value={title} onChangeText={setTitle} />
            <TextInput style={styles.input} placeholder="Habitacion (opcional)" placeholderTextColor={COLORS.muted} value={room} onChangeText={setRoom} />
            <View style={styles.typeRow}>
              {[['maintenance', 'Mantenimiento'], ['cleaning', 'Limpieza'], ['other', 'Otro']].map(([k, label]) => (
                <TouchableOpacity key={k} style={[styles.typeChip, type === k && { backgroundColor: COLORS.primary }]} onPress={() => setType(k)}>
                  <Text style={[styles.typeChipText, type === k && { color: '#fff' }]}>{label}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => setModal(false)}><Text style={styles.cancelText}>Cancelar</Text></TouchableOpacity>
              <TouchableOpacity style={styles.saveBtn} onPress={report}><Text style={styles.saveText}>Reportar</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  hello: { fontSize: 20, fontWeight: '700', color: COLORS.text },
  role: { fontSize: 13, color: COLORS.primary, fontWeight: '600' },
  logout: { padding: 8, backgroundColor: COLORS.primaryLight, borderRadius: 10 },
  sectionTitle: { fontSize: 14, fontWeight: '600', color: COLORS.textSecondary, marginBottom: 10 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, padding: 14, marginBottom: 10 },
  iconWrap: { width: 40, height: 40, borderRadius: 20, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 15, fontWeight: '600', color: COLORS.text },
  done: { textDecorationLine: 'line-through', color: COLORS.muted },
  sub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  doneBtn: { backgroundColor: COLORS.primary, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 10 },
  doneText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  empty: { color: COLORS.textSecondary },
  fab: { position: 'absolute', right: 20, bottom: 24, width: 56, height: 56, borderRadius: 28, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center', elevation: 4, shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 6, shadowOffset: { width: 0, height: 3 } },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  modalBox: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20 },
  modalTitle: { fontSize: 18, fontWeight: '700', color: COLORS.text, marginBottom: 14 },
  input: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, color: COLORS.text, marginBottom: 10 },
  typeRow: { flexDirection: 'row', gap: 8, marginTop: 2 },
  typeChip: { flex: 1, paddingVertical: 10, borderRadius: 10, backgroundColor: COLORS.background, alignItems: 'center' },
  typeChipText: { fontWeight: '600', color: COLORS.text, fontSize: 12 },
  modalActions: { flexDirection: 'row', gap: 10, marginTop: 18 },
  cancelBtn: { flex: 1, paddingVertical: 13, borderRadius: 10, borderWidth: 1, borderColor: COLORS.border, alignItems: 'center' },
  cancelText: { color: COLORS.textSecondary, fontWeight: '600' },
  saveBtn: { flex: 1, paddingVertical: 13, borderRadius: 10, backgroundColor: COLORS.primary, alignItems: 'center' },
  saveText: { color: '#fff', fontWeight: '700' },
});
