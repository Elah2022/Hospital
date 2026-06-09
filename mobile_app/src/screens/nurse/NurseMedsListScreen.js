import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function NurseMedsListScreen({ navigation }) {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { const d = await api.getMedsPatients(); setPatients(d.patients || []); }
    catch (e) {} finally { setLoading(false); setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => {
    const count = item.med_count || 0;
    return (
      <TouchableOpacity style={styles.card} activeOpacity={0.85} onPress={() => navigation.navigate('NurseMeds', { id: item.id, nombre: `${item.nombre} ${item.apellido}` })}>
        {item.foto ? (
          <Image source={{ uri: item.foto }} style={styles.avatarImg} />
        ) : (
          <View style={styles.avatar}><Text style={styles.avatarText}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text></View>
        )}
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={styles.name} numberOfLines={1}>{item.nombre} {item.apellido}</Text>
          <Text style={styles.sub}>{item.habitacion ? `Hab. ${item.habitacion}` : 'Sin habitacion'}</Text>
        </View>
        <View style={[styles.pill, count > 0 ? styles.pillDone : styles.pillNone]}>
          <Ionicons name="medical" size={13} color={count > 0 ? '#166534' : '#6b7280'} />
          <Text style={[styles.pillText, { color: count > 0 ? '#166534' : '#6b7280' }]}>{count}</Text>
        </View>
      </TouchableOpacity>
    );
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.headerRow}>
        <Text style={styles.h1}>Medicamentos</Text>
        <Text style={styles.subtitle}>Administracion de medicamentos a pacientes</Text>
      </View>
      <FlatList
        data={patients}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ padding: 16, paddingTop: 8 }, patients.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="medical-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes pacientes con medicamentos</Text></View>}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 40 },
  headerRow: { paddingHorizontal: 16, paddingTop: 10 },
  h1: { fontSize: 24, fontWeight: '800', color: COLORS.text },
  subtitle: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 16, padding: 14, marginBottom: 12, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#dbeafe', alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.border },
  avatarText: { color: COLORS.primary, fontWeight: '800', fontSize: 15 },
  name: { fontSize: 15.5, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 20, paddingHorizontal: 10, paddingVertical: 5 },
  pillDone: { backgroundColor: '#dcfce7' },
  pillNone: { backgroundColor: '#f3f4f6' },
  pillText: { fontSize: 13, fontWeight: '800' },
  empty: { color: COLORS.textSecondary },
});
