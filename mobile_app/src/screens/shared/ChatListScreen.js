import React, { useState, useCallback, useMemo } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, Modal, TextInput, Image, ActivityIndicator, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Swipeable } from 'react-native-gesture-handler';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

const FILTERS = [{ key: 'todos', label: 'Todos' }, { key: 'sinleer', label: 'Sin leer' }, { key: 'grupos', label: 'Grupos' }];

function Opt({ icon, label, color, onPress }) {
  return (
    <TouchableOpacity style={styles.optRow} onPress={onPress}>
      <Ionicons name={icon} size={20} color={color || COLORS.text} />
      <Text style={[styles.optText, color && { color }]}>{label}</Text>
    </TouchableOpacity>
  );
}

export default function ChatListScreen({ navigation }) {
  const [convs, setConvs] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('todos');
  const [showArchived, setShowArchived] = useState(false);
  // Nueva conversacion
  const [modal, setModal] = useState(false);
  const [type, setType] = useState('persona'); // persona | departamento | grupo
  const [recipients, setRecipients] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loadingRec, setLoadingRec] = useState(false);
  const [query, setQuery] = useState('');
  const [groupSel, setGroupSel] = useState([]);
  const [groupName, setGroupName] = useState('');
  const [opts, setOpts] = useState(null); // conversacion seleccionada (long-press)

  const load = useCallback(async () => {
    try { const data = await api.getChatConversations(); setConvs(data.conversations || []); }
    catch (e) {} finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const openNew = async () => {
    setModal(true); setType('persona'); setQuery(''); setGroupSel([]); setGroupName(''); setLoadingRec(true);
    try {
      const [r, d] = await Promise.all([api.getChatRecipients(), api.getChatDepartments().catch(() => ({ departments: [] }))]);
      setRecipients(r.recipients || []);
      setDepartments(d.departments || []);
    } catch (e) {} finally { setLoadingRec(false); }
  };

  const startDept = async (dep) => {
    setModal(false);
    try {
      const res = await api.createGroup(dep.nombre, dep.user_ids || []);
      navigation.navigate('ChatThread', { id: res.id, name: dep.nombre });
    } catch (e) {}
  };

  const removeConv = (c) => {
    setOpts(null);
    Alert.alert('Eliminar conversacion', `Saldras de "${c.name}".`, [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Eliminar', style: 'destructive', onPress: async () => {
        setConvs((arr) => arr.filter((x) => x.id !== c.id));
        try { await api.deleteConversation(c.id); } catch (e) { load(); }
      } },
    ]);
  };

  const action = async (c, act) => {
    try { await api.chatAction(c.id, act); load(); } catch (e) {}
  };

  const clearChat = (c) => {
    setOpts(null);
    Alert.alert('Vaciar chat', `Se borraran los mensajes de "${c.name}".`, [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Vaciar', style: 'destructive', onPress: () => action(c, 'clear') },
    ]);
  };

  const startWith = async (r) => {
    setModal(false);
    try {
      const res = await api.startChat(r.user_id); // no crea si no existe
      navigation.navigate('ChatThread', { id: res.id, pendingUserId: res.id ? null : r.user_id, name: r.nombre });
    } catch (e) {}
  };

  const toggleGroup = (r) => {
    setGroupSel((arr) => arr.find((x) => x.user_id === r.user_id) ? arr.filter((x) => x.user_id !== r.user_id) : [...arr, r]);
  };

  const createGroup = async () => {
    if (groupSel.length < 1) return;
    setModal(false);
    try {
      const res = await api.createGroup(groupName.trim() || 'Grupo', groupSel.map((r) => r.user_id));
      navigation.navigate('ChatThread', { id: res.id, name: groupName.trim() || 'Grupo' });
    } catch (e) {}
  };

  const archivedCount = useMemo(() => convs.filter((c) => c.archived).length, [convs]);

  const filtered = useMemo(() => {
    let list = convs.filter((c) => showArchived ? c.archived : !c.archived);
    if (!showArchived) {
      if (filter === 'sinleer') list = list.filter((c) => c.unread > 0);
      else if (filter === 'grupos') list = list.filter((c) => c.is_group);
    }
    const q = search.trim().toLowerCase();
    if (q) list = list.filter((c) => (c.name || '').toLowerCase().includes(q));
    return list;
  }, [convs, filter, search, showArchived]);

  const recFiltered = recipients.filter((r) => r.nombre.toLowerCase().includes(query.trim().toLowerCase()));

  const renderItem = ({ item }) => (
    <Swipeable overshootRight={false}
      renderRightActions={() => (
        <TouchableOpacity style={styles.swipeDelete} onPress={() => removeConv(item)}>
          <Ionicons name="trash" size={20} color="#fff" /><Text style={styles.swipeDeleteText}>Borrar</Text>
        </TouchableOpacity>
      )}>
      <TouchableOpacity style={styles.card} onLongPress={() => setOpts(item)} onPress={() => navigation.navigate('ChatThread', { id: item.id, name: item.name })}>
        {item.foto ? (
          <Image source={{ uri: item.foto }} style={styles.avatarImg} />
        ) : (
          <View style={[styles.avatar, item.is_group && { backgroundColor: '#4f46e5' }]}>
            <Ionicons name={item.is_group ? 'people' : 'person'} size={20} color="#fff" />
          </View>
        )}
        <View style={{ flex: 1, minWidth: 0 }}>
          <View style={styles.nameRow}>
            <Text style={styles.name} numberOfLines={1}>{item.name}</Text>
            {item.favorite ? <Ionicons name="star" size={13} color="#f59e0b" /> : null}
            {item.muted ? <Ionicons name="notifications-off" size={13} color={COLORS.muted} /> : null}
          </View>
          <Text style={styles.last} numberOfLines={1}>{item.last_message || 'Sin mensajes'}</Text>
        </View>
        {item.unread > 0 ? <View style={styles.badge}><Text style={styles.badgeText}>{item.unread}</Text></View> : null}
      </TouchableOpacity>
    </Swipeable>
  );

  const renderRec = ({ item }) => {
    const sel = type === 'grupo' && groupSel.find((x) => x.user_id === item.user_id);
    return (
      <TouchableOpacity style={styles.recItem} onPress={() => (type === 'grupo' ? toggleGroup(item) : startWith(item))}>
        {item.foto ? <Image source={{ uri: item.foto }} style={styles.recAvatarImg} />
          : <View style={styles.recAvatar}><Text style={styles.recAvatarText}>{(item.nombre || '?').slice(0, 2).toUpperCase()}</Text></View>}
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={styles.recName}>{item.nombre}</Text>
          <Text style={styles.recSub}>{[item.cargo, item.departamento].filter(Boolean).join(' · ')}</Text>
        </View>
        {type === 'grupo'
          ? <Ionicons name={sel ? 'checkbox' : 'square-outline'} size={22} color={sel ? COLORS.primary : COLORS.muted} />
          : null}
      </TouchableOpacity>
    );
  };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      {showArchived ? (
        <View style={styles.header}>
          <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }} onPress={() => setShowArchived(false)}>
            <Ionicons name="arrow-back" size={24} color={COLORS.text} />
            <Text style={styles.h1}>Archivados</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <>
          <View style={styles.header}>
            <Text style={styles.h1}>Mensajes</Text>
            <TouchableOpacity style={styles.newBtn} onPress={openNew}><Ionicons name="add" size={20} color="#fff" /></TouchableOpacity>
          </View>

          <View style={styles.searchBox}>
            <Ionicons name="search" size={18} color={COLORS.muted} />
            <TextInput style={styles.searchInput} placeholder="Buscar conversaciones..." placeholderTextColor={COLORS.muted} value={search} onChangeText={setSearch} />
          </View>

          <View style={styles.filters}>
            {FILTERS.map((f) => (
              <TouchableOpacity key={f.key} style={[styles.filterChip, filter === f.key && styles.filterChipActive]} onPress={() => setFilter(f.key)}>
                <Text style={[styles.filterText, filter === f.key && styles.filterTextActive]}>{f.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </>
      )}

      <FlatList
        data={filtered}
        keyExtractor={(c) => String(c.id)}
        renderItem={renderItem}
        ListHeaderComponent={!showArchived && archivedCount > 0 ? (
          <TouchableOpacity style={styles.archivedRow} onPress={() => setShowArchived(true)}>
            <Ionicons name="archive" size={20} color={COLORS.textSecondary} />
            <Text style={styles.archivedTxt}>Archivados</Text>
            <Text style={styles.archivedCount}>{archivedCount}</Text>
          </TouchableOpacity>
        ) : null}
        contentContainerStyle={[{ paddingHorizontal: 16, paddingTop: 8, paddingBottom: 16 }, filtered.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="chatbubbles-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>{showArchived ? 'No hay archivados' : 'No hay conversaciones'}</Text></View>}
      />

      {/* Opciones de conversacion (long-press) */}
      <Modal visible={!!opts} transparent animationType="fade" onRequestClose={() => setOpts(null)}>
        <TouchableOpacity style={styles.optBg} activeOpacity={1} onPress={() => setOpts(null)}>
          <View style={styles.optSheet}>
            <Text style={styles.optTitle} numberOfLines={1}>{opts?.name}</Text>
            <Opt icon="notifications-off-outline" label={opts?.muted ? 'Reactivar notificaciones' : 'Silenciar'} active={opts?.muted} onPress={() => { action(opts, 'mute'); setOpts(null); }} />
            <Opt icon="star-outline" label={opts?.favorite ? 'Quitar de favoritos' : 'Anadir a favoritos'} active={opts?.favorite} onPress={() => { action(opts, 'favorite'); setOpts(null); }} />
            <Opt icon="archive-outline" label={opts?.archived ? 'Desarchivar' : 'Archivar'} active={opts?.archived} onPress={() => { action(opts, 'archive'); setOpts(null); }} />
            <Opt icon="ban-outline" label={opts?.blocked ? 'Desbloquear' : 'Bloquear'} color="#d97706" onPress={() => { action(opts, 'block'); setOpts(null); }} />
            <Opt icon="trash-bin-outline" label="Vaciar chat" color="#dc2626" onPress={() => clearChat(opts)} />
            <Opt icon="exit-outline" label="Eliminar conversacion" color="#dc2626" onPress={() => removeConv(opts)} />
          </View>
        </TouchableOpacity>
      </Modal>

      {/* Nueva conversacion */}
      <Modal visible={modal} transparent animationType="slide" onRequestClose={() => setModal(false)}>
        <View style={styles.modalBg}>
          <View style={styles.modalBox}>
            <View style={styles.modalHead}>
              <Text style={styles.modalTitle}>Nueva conversacion</Text>
              <TouchableOpacity onPress={() => setModal(false)}><Ionicons name="close" size={24} color={COLORS.textSecondary} /></TouchableOpacity>
            </View>

            <View style={styles.typeRow}>
              {[{ k: 'persona', l: 'Persona' }, { k: 'departamento', l: 'Departamento' }, { k: 'grupo', l: 'Grupo' }].map((t) => (
                <TouchableOpacity key={t.k} style={[styles.typeChip, type === t.k && styles.typeChipActive]} onPress={() => { setType(t.k); setGroupSel([]); setQuery(''); }}>
                  <Text style={[styles.typeText, type === t.k && styles.typeTextActive]}>{t.l}</Text>
                </TouchableOpacity>
              ))}
            </View>

            {type === 'grupo' ? (
              <TextInput style={styles.groupName} placeholder="Nombre del grupo" placeholderTextColor={COLORS.muted} value={groupName} onChangeText={setGroupName} />
            ) : null}

            {type !== 'departamento' ? (
              <View style={styles.searchBox2}>
                <Ionicons name="search" size={18} color={COLORS.muted} />
                <TextInput style={styles.searchInput} placeholder="Buscar por nombre..." placeholderTextColor={COLORS.muted} value={query} onChangeText={setQuery} />
              </View>
            ) : null}

            {loadingRec ? <ActivityIndicator size="large" color={COLORS.primary} style={{ marginTop: 30 }} /> : type === 'departamento' ? (
              <FlatList
                data={departments}
                keyExtractor={(d) => String(d.id)}
                renderItem={({ item }) => (
                  <TouchableOpacity style={styles.recItem} onPress={() => startDept(item)}>
                    <View style={[styles.recAvatar, { backgroundColor: '#e0e7ff' }]}><Ionicons name="business" size={18} color="#4f46e5" /></View>
                    <View style={{ flex: 1, minWidth: 0 }}>
                      <Text style={styles.recName}>{item.nombre}</Text>
                      <Text style={styles.recSub}>{item.miembros} empleado(s)</Text>
                    </View>
                    <Ionicons name="chevron-forward" size={18} color={COLORS.muted} />
                  </TouchableOpacity>
                )}
                ListEmptyComponent={<Text style={styles.recEmpty}>Sin departamentos</Text>}
              />
            ) : (
              <FlatList
                data={recFiltered}
                keyExtractor={(r) => String(r.user_id)}
                keyboardShouldPersistTaps="handled"
                renderItem={renderRec}
                ListEmptyComponent={<Text style={styles.recEmpty}>Sin resultados</Text>}
              />
            )}

            {type === 'grupo' ? (
              <TouchableOpacity style={[styles.createBtn, groupSel.length === 0 && { backgroundColor: COLORS.muted }]} onPress={createGroup} disabled={groupSel.length === 0}>
                <Text style={styles.createText}>Crear grupo ({groupSel.length})</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.background },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingTop: 8 },
  h1: { fontSize: 26, fontWeight: '800', color: COLORS.text, marginTop: 8 },
  newBtn: { backgroundColor: COLORS.primary, width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center' },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 14, paddingVertical: 10, marginHorizontal: 16, marginTop: 12 },
  searchInput: { flex: 1, fontSize: 15, color: COLORS.text, padding: 0 },
  filters: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, marginTop: 12 },
  filterChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: '#fff', borderWidth: 1, borderColor: COLORS.border },
  filterChipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  filterText: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  filterTextActive: { color: '#fff' },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: COLORS.card, borderRadius: 14, borderWidth: 1, borderColor: COLORS.border, padding: 14, marginBottom: 10 },
  avatar: { width: 46, height: 46, borderRadius: 23, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 46, height: 46, borderRadius: 23, backgroundColor: COLORS.border },
  nameRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  name: { fontSize: 16, fontWeight: '600', color: COLORS.text, flexShrink: 1 },
  last: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  badge: { backgroundColor: COLORS.primary, minWidth: 22, height: 22, borderRadius: 11, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 6 },
  badgeText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  empty: { color: COLORS.textSecondary },
  archivedRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: COLORS.border, marginBottom: 6 },
  archivedTxt: { flex: 1, fontSize: 15, fontWeight: '600', color: COLORS.text },
  archivedCount: { fontSize: 14, fontWeight: '700', color: COLORS.textSecondary },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  modalBox: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, height: '80%' },
  modalHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  modalTitle: { fontSize: 18, fontWeight: '700', color: COLORS.text },
  typeRow: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  typeChip: { flex: 1, paddingVertical: 10, borderRadius: 10, backgroundColor: '#f1f5f9', alignItems: 'center' },
  typeChipActive: { backgroundColor: COLORS.primary },
  typeText: { fontWeight: '700', color: COLORS.textSecondary, fontSize: 12.5 },
  typeTextActive: { color: '#fff' },
  swipeDelete: { backgroundColor: '#dc2626', justifyContent: 'center', alignItems: 'center', width: 88, borderRadius: 14, marginBottom: 10, gap: 2 },
  swipeDeleteText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  groupName: { borderWidth: 1, borderColor: COLORS.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 11, fontSize: 15, color: COLORS.text, marginBottom: 10 },
  searchBox2: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#f1f5f9', borderRadius: 12, paddingHorizontal: 14, paddingVertical: 11, marginBottom: 8 },
  recItem: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 11, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  recAvatar: { width: 42, height: 42, borderRadius: 21, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  recAvatarImg: { width: 42, height: 42, borderRadius: 21, backgroundColor: COLORS.border },
  recAvatarText: { color: COLORS.primary, fontWeight: '700', fontSize: 14 },
  recName: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  recSub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  recEmpty: { color: COLORS.muted, textAlign: 'center', marginTop: 24 },
  createBtn: { backgroundColor: COLORS.primary, borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 10 },
  createText: { color: '#fff', fontWeight: '700', fontSize: 15 },
  optBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.35)', justifyContent: 'center', alignItems: 'center', padding: 36 },
  optSheet: { backgroundColor: '#fff', borderRadius: 16, paddingVertical: 8, paddingHorizontal: 16, width: '100%', maxWidth: 320, shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 8 },
  optTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginTop: 6, marginBottom: 4 },
  optRow: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 13 },
  optText: { fontSize: 15, color: COLORS.text },
});
