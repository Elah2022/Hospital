import React, { useState, useCallback, useRef } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Swipeable } from 'react-native-gesture-handler';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

function timeAgo(iso) {
  try {
    const d = new Date(iso);
    const min = Math.floor((Date.now() - d.getTime()) / 60000);
    if (min < 1) return 'Ahora';
    if (min < 60) return `Hace ${min} min`;
    const h = Math.floor(min / 60);
    if (h < 24) return `Hace ${h} h`;
    return d.toLocaleDateString();
  } catch (e) { return ''; }
}

export default function StaffNotificationsScreen({ navigation }) {
  const [items, setItems] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [expanded, setExpanded] = useState(null);
  const rowRefs = useRef({});

  const load = useCallback(async () => {
    try {
      const data = await api.getStaffNotifications();
      setItems(data.notifications || []);
    } catch (e) { /* noop */ }
    finally { setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const markAll = async () => {
    setItems((arr) => arr.map((n) => ({ ...n, is_read: true })));
    try { await api.markStaffNotificationsRead(); } catch (e) {}
  };

  const clearAll = () => {
    if (items.length === 0) return;
    Alert.alert('Vaciar notificaciones', 'Se eliminaran TODAS. Esta accion no se puede deshacer.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Vaciar', style: 'destructive', onPress: async () => { setItems([]); try { await api.clearStaffNotifications(); } catch (e) {} } },
    ]);
  };

  // Tocar: SOLO despliega/contrae (no marca leida)
  const onTap = (item) => {
    setExpanded((id) => (id === item.id ? null : item.id));
  };

  // Marcar leida es accion aparte (boton ✓)
  const markOne = async (item) => {
    setItems((arr) => arr.map((n) => n.id === item.id ? { ...n, is_read: true } : n));
    if (item.id > 0) { try { await api.markStaffNotificationRead(item.id); } catch (e) {} }
  };

  const removeOne = async (id) => {
    setItems((arr) => arr.filter((n) => n.id !== id));
    if (id > 0) { try { await api.deleteStaffNotification(id); } catch (e) { load(); } }
  };

  const renderRight = (id) => (
    <TouchableOpacity style={styles.swipeDelete} onPress={() => removeOne(id)}>
      <Ionicons name="trash" size={22} color="#fff" />
      <Text style={styles.swipeDeleteText}>Borrar</Text>
    </TouchableOpacity>
  );

  const renderItem = ({ item }) => {
    const isOpen = expanded === item.id;
    return (
      <Swipeable
        ref={(r) => { rowRefs.current[item.id] = r; }}
        renderRightActions={() => renderRight(item.id)}
        overshootRight={false}
      >
        <TouchableOpacity style={[styles.card, !item.is_read && styles.unread]} activeOpacity={0.7} onPress={() => onTap(item)}>
          <View style={[styles.icon, !item.is_read && { backgroundColor: COLORS.primaryLight }]}>
            <Ionicons name="notifications" size={18} color={item.is_read ? COLORS.muted : COLORS.primary} />
          </View>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={styles.title}>{item.title}</Text>
            {item.message ? (
              <Text style={styles.message} numberOfLines={isOpen ? undefined : 1}>{item.message}</Text>
            ) : null}
            <Text style={styles.time}>{timeAgo(item.created_at)}</Text>
          </View>
          {!item.is_read ? (
            <TouchableOpacity style={styles.markBtn} onPress={() => markOne(item)}>
              <Ionicons name="checkmark-circle-outline" size={22} color={COLORS.primary} />
            </TouchableOpacity>
          ) : (
            <Ionicons name={isOpen ? 'chevron-up' : 'chevron-down'} size={16} color={COLORS.muted} style={{ marginTop: 4 }} />
          )}
        </TouchableOpacity>
      </Swipeable>
    );
  };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity style={{ marginLeft: -4 }} onPress={() => navigation.goBack()}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <Text style={styles.h1}>Notificaciones</Text>
      </View>

      {items.length > 0 ? (
        <View style={styles.actionsRow}>
          <TouchableOpacity style={styles.actionBtn} onPress={markAll}>
            <Ionicons name="checkmark-done" size={16} color={COLORS.primary} />
            <Text style={styles.actionText}>Leer todas</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.actionBtn} onPress={clearAll}>
            <Ionicons name="trash-outline" size={16} color="#dc2626" />
            <Text style={[styles.actionText, { color: '#dc2626' }]}>Vaciar</Text>
          </TouchableOpacity>
        </View>
      ) : null}

      <FlatList
        data={items}
        keyExtractor={(n) => String(n.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ padding: 16, paddingTop: 6 }, items.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="notifications-off-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes notificaciones</Text></View>}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingTop: 8 },
  h1: { fontSize: 24, fontWeight: '800', color: COLORS.text },
  actionsRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingTop: 10, paddingBottom: 4 },
  actionBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: COLORS.border, paddingHorizontal: 12, paddingVertical: 7 },
  actionText: { fontSize: 13, color: COLORS.primary, fontWeight: '600' },
  markBtn: { padding: 4, marginTop: -2 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  card: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 10 },
  unread: { backgroundColor: '#f8fbff' },
  icon: { width: 38, height: 38, borderRadius: 19, backgroundColor: '#f1f5f9', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  message: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  time: { fontSize: 11, color: COLORS.muted, marginTop: 4 },
  dot: { width: 9, height: 9, borderRadius: 5, backgroundColor: COLORS.primary, marginTop: 6 },
  swipeDelete: { backgroundColor: '#dc2626', justifyContent: 'center', alignItems: 'center', width: 92, borderRadius: 14, marginBottom: 10, gap: 2 },
  swipeDeleteText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  empty: { color: COLORS.textSecondary },
});
