import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, ScrollView, TouchableOpacity, StyleSheet, RefreshControl, TextInput, Modal, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Swipeable } from 'react-native-gesture-handler';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import DatePickerModal from '../../components/DatePickerModal';
import api from '../../services/api';

const PRIORITY = { high: { label: 'Alta', color: '#dc2626' }, medium: { label: 'Media', color: '#d97706' }, low: { label: 'Baja', color: '#64748b' } };
const STATUS = {
  todo: { label: 'Por Hacer', color: '#64748b', bg: '#f1f5f9', icon: 'ellipse-outline' },
  in_progress: { label: 'En Curso', color: '#2563eb', bg: '#dbeafe', icon: 'time' },
  completed: { label: 'Completado', color: '#16a34a', bg: '#dcfce7', icon: 'checkmark-circle' },
};

export default function NurseTasksScreen() {
  const [tasks, setTasks] = useState([]);
  const [pend, setPend] = useState(0);
  const [comp, setComp] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [modal, setModal] = useState(false);
  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [taskStatus, setTaskStatus] = useState('todo');
  const [priority, setPriority] = useState('medium');
  const [dueDate, setDueDate] = useState('');
  const [patientId, setPatientId] = useState(null);
  const [patientsList, setPatientsList] = useState([]);
  const [editId, setEditId] = useState(null);
  const [showDate, setShowDate] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.getNurseTasks();
      setTasks(data.tasks || []);
      setPend(data.pendientes || 0);
      setComp(data.completadas || 0);
    } catch (e) {} finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const cycle = async (id) => {
    try { await api.toggleNurseTask(id); load(); } catch (e) {}
  };

  const loadPatients = async () => {
    try { const d = await api.getNursePatients(); setPatientsList(d.patients || []); } catch (e) {}
  };

  const openModal = async () => { setEditId(null); resetForm(); setModal(true); loadPatients(); };

  const openEdit = async (t) => {
    setEditId(t.id);
    setTitle(t.title); setDesc(t.description || ''); setTaskStatus(t.status || 'todo');
    setPriority(t.priority || 'medium'); setDueDate(t.due_date ? t.due_date.slice(0, 10) : '');
    setPatientId(t.patient_id || null);
    setModal(true); loadPatients();
  };

  const resetForm = () => { setTitle(''); setDesc(''); setTaskStatus('todo'); setPriority('medium'); setDueDate(''); setPatientId(null); };

  const save = async () => {
    if (!title.trim()) { Alert.alert('Atencion', 'Escribe un titulo.'); return; }
    const payload = {
      title: title.trim(), description: desc.trim(), status: taskStatus,
      priority, due_date: dueDate.trim() || '', patient_id: patientId || '',
    };
    try {
      if (editId) await api.editNurseTask(editId, payload);
      else await api.createNurseTask(payload);
      resetForm(); setEditId(null); setModal(false); load();
    } catch (e) { Alert.alert('Error', e?.message || 'No se pudo guardar.'); }
  };

  const remove = (t) => {
    Alert.alert('Borrar tarea', `Se eliminara "${t.title}".`, [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Borrar', style: 'destructive', onPress: async () => {
        setTasks((arr) => arr.filter((x) => x.id !== t.id));
        try { await api.deleteNurseTask(t.id); load(); } catch (e) { load(); }
      } },
    ]);
  };

  const renderItem = ({ item }) => {
    const st = STATUS[item.status] || STATUS.todo;
    const pr = PRIORITY[item.priority] || PRIORITY.medium;
    const done = item.status === 'completed';
    return (
      <Swipeable overshootRight={false}
        renderRightActions={() => (
          <TouchableOpacity style={styles.swipeDelete} onPress={() => remove(item)}>
            <Ionicons name="trash" size={20} color="#fff" />
            <Text style={styles.swipeDeleteText}>Borrar</Text>
          </TouchableOpacity>
        )}>
        <View style={styles.card}>
          <TouchableOpacity onPress={() => cycle(item.id)}>
            <Ionicons name={st.icon} size={26} color={st.color} />
          </TouchableOpacity>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={[styles.title, done && styles.done]}>{item.title}</Text>
            {item.description ? <Text style={styles.desc}>{item.description}</Text> : null}
            <View style={styles.metaRow}>
              <View style={[styles.stBadge, { backgroundColor: st.bg }]}><Text style={[styles.stText, { color: st.color }]}>{st.label}</Text></View>
              <View style={styles.dot} />
              <Text style={[styles.pri, { color: pr.color }]}>{pr.label}</Text>
              {item.patient ? <><View style={styles.dot} /><Ionicons name="person" size={11} color={COLORS.muted} /><Text style={styles.metaText}>{item.patient}</Text></> : null}
              {item.due_date ? <><View style={styles.dot} /><Ionicons name="calendar-outline" size={11} color={COLORS.muted} /><Text style={styles.metaText}>{new Date(item.due_date).toLocaleDateString()}</Text></> : null}
            </View>
          </View>
          <TouchableOpacity style={styles.editBtn} onPress={() => openEdit(item)}>
            <Ionicons name="create-outline" size={20} color={COLORS.primary} />
          </TouchableOpacity>
        </View>
      </Swipeable>
    );
  };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <View>
          <Text style={styles.h1}>Tareas</Text>
          <Text style={styles.subtitle}>{tasks.length} tareas · {pend} pendientes · {comp} completadas</Text>
        </View>
        <TouchableOpacity style={styles.addBtn} onPress={openModal}>
          <Ionicons name="add" size={22} color="#fff" />
        </TouchableOpacity>
      </View>

      <FlatList
        data={tasks}
        keyExtractor={(t) => String(t.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ padding: 16, paddingTop: 8 }, tasks.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="checkbox-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes tareas</Text></View>}
      />

      <Modal visible={modal} transparent animationType="slide" onRequestClose={() => setModal(false)}>
        <View style={styles.modalBg}>
          <View style={styles.modalBox}>
            <Text style={styles.modalTitle}>{editId ? 'Editar Tarea' : 'Nueva Tarea'}</Text>
            <ScrollView showsVerticalScrollIndicator={false}>
              <Text style={styles.label}>Titulo *</Text>
              <TextInput style={styles.input} placeholder="Titulo de la tarea" placeholderTextColor={COLORS.muted} value={title} onChangeText={setTitle} />

              <Text style={styles.label}>Descripcion</Text>
              <TextInput style={[styles.input, { height: 76, textAlignVertical: 'top' }]} placeholder="Descripcion de la tarea..." placeholderTextColor={COLORS.muted} value={desc} onChangeText={setDesc} multiline />

              <Text style={styles.label}>Estado</Text>
              <View style={styles.chipRow}>
                {['todo', 'in_progress', 'completed'].map((s) => (
                  <TouchableOpacity key={s} style={[styles.chip, taskStatus === s && { backgroundColor: COLORS.primary }]} onPress={() => setTaskStatus(s)}>
                    <Text style={[styles.chipText, taskStatus === s && { color: '#fff' }]}>{STATUS[s].label}</Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.label}>Prioridad</Text>
              <View style={styles.chipRow}>
                {['high', 'medium', 'low'].map((p) => (
                  <TouchableOpacity key={p} style={[styles.chip, priority === p && { backgroundColor: COLORS.primary }]} onPress={() => setPriority(p)}>
                    <Text style={[styles.chipText, priority === p && { color: '#fff' }]}>{PRIORITY[p].label}</Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.label}>Fecha Limite</Text>
              <TouchableOpacity style={styles.dateField} onPress={() => setShowDate(true)}>
                <Ionicons name="calendar-outline" size={18} color={COLORS.textSecondary} />
                <Text style={[styles.dateText, !dueDate && { color: COLORS.muted }]}>{dueDate || 'Seleccionar fecha'}</Text>
                {dueDate ? (
                  <TouchableOpacity onPress={() => setDueDate('')}><Ionicons name="close-circle" size={18} color={COLORS.muted} /></TouchableOpacity>
                ) : null}
              </TouchableOpacity>

              <Text style={styles.label}>Paciente (opcional)</Text>
              <View style={styles.chipRow}>
                <TouchableOpacity style={[styles.chip, patientId === null && { backgroundColor: COLORS.primary }]} onPress={() => setPatientId(null)}>
                  <Text style={[styles.chipText, patientId === null && { color: '#fff' }]}>Sin paciente</Text>
                </TouchableOpacity>
                {patientsList.map((p) => (
                  <TouchableOpacity key={p.id} style={[styles.chip, patientId === p.id && { backgroundColor: COLORS.primary }]} onPress={() => setPatientId(p.id)}>
                    <Text style={[styles.chipText, patientId === p.id && { color: '#fff' }]}>{p.nombre} {p.apellido}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </ScrollView>

            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => { setModal(false); setEditId(null); resetForm(); }}><Text style={styles.cancelText}>Cancelar</Text></TouchableOpacity>
              <TouchableOpacity style={styles.saveBtn} onPress={save}><Text style={styles.saveText}>Guardar</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      <DatePickerModal
        visible={showDate}
        value={dueDate}
        onSelect={setDueDate}
        onClose={() => setShowDate(false)}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 16, paddingTop: 16 },
  h1: { fontSize: 26, fontWeight: '800', color: COLORS.text, marginTop: 8 },
  subtitle: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  addBtn: { backgroundColor: COLORS.primary, width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center' },
  card: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 10, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  title: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  done: { textDecorationLine: 'line-through', color: COLORS.muted },
  desc: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  metaRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  stBadge: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2 },
  stText: { fontSize: 11, fontWeight: '700' },
  dot: { width: 3, height: 3, borderRadius: 2, backgroundColor: COLORS.muted },
  pri: { fontSize: 12, fontWeight: '700' },
  metaText: { fontSize: 11.5, color: COLORS.textSecondary },
  editBtn: { padding: 4 },
  swipeDelete: { backgroundColor: '#dc2626', justifyContent: 'center', alignItems: 'center', width: 88, borderRadius: 14, marginBottom: 10, gap: 2 },
  swipeDeleteText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  dateField: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 12 },
  dateText: { flex: 1, fontSize: 15, color: COLORS.text },
  empty: { color: COLORS.textSecondary },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  modalBox: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, maxHeight: '85%' },
  modalTitle: { fontSize: 18, fontWeight: '700', color: COLORS.text, marginBottom: 8 },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, marginTop: 14, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 11, fontSize: 15, color: COLORS.text },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingVertical: 9, paddingHorizontal: 14, borderRadius: 10, backgroundColor: '#f1f5f9' },
  chipText: { fontWeight: '600', color: COLORS.text, fontSize: 13 },
  modalActions: { flexDirection: 'row', gap: 10, marginTop: 18 },
  cancelBtn: { flex: 1, paddingVertical: 13, borderRadius: 10, borderWidth: 1, borderColor: COLORS.border, alignItems: 'center' },
  cancelText: { color: COLORS.textSecondary, fontWeight: '600' },
  saveBtn: { flex: 1, paddingVertical: 13, borderRadius: 10, backgroundColor: COLORS.primary, alignItems: 'center' },
  saveText: { color: '#fff', fontWeight: '700' },
});
