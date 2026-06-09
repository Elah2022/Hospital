import React, { useState, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, RefreshControl, ActivityIndicator, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function NurseNotesListScreen({ navigation }) {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await api.getNotesOverview();
      setPatients(d.patients || []);
    } catch (e) {} finally { setLoading(false); setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const renderItem = ({ item }) => (
    <TouchableOpacity style={styles.card} activeOpacity={0.85} onPress={() => navigation.navigate('NurseNotes', { id: item.id, nombre: `${item.nombre} ${item.apellido}` })}>
      {item.foto ? (
        <Image source={{ uri: item.foto }} style={styles.avatarImg} />
      ) : (
        <View style={styles.avatar}><Text style={styles.avatarText}>{(item.nombre?.[0] || '') + (item.apellido?.[0] || '')}</Text></View>
      )}
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={styles.name} numberOfLines={1}>{item.nombre} {item.apellido}</Text>
        <Text style={styles.sub}>
          {item.edad != null ? `${item.edad} anos` : ''}{item.genero ? ` · ${item.genero}` : ''}{item.habitacion ? ` · Hab. ${item.habitacion}` : ''}
        </Text>
        <Text style={styles.lastNote}>{item.ultima_nota ? `Ultima nota: ${item.ultima_nota}` : 'Sin notas'}</Text>
      </View>
      <View style={styles.notesChip}>
        <Ionicons name="document-text" size={13} color={COLORS.primary} />
        <Text style={styles.notesChipText}>{item.notas_count}</Text>
      </View>
    </TouchableOpacity>
  );

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <Text style={styles.h1}>Notas de Enfermeria</Text>
        <Text style={styles.subtitle}>Elige un paciente para ver o agregar notas</Text>
      </View>

      <FlatList
        data={patients}
        keyExtractor={(p) => String(p.id)}
        renderItem={renderItem}
        contentContainerStyle={[{ paddingHorizontal: 16, paddingTop: 14, paddingBottom: 24 }, patients.length === 0 && { flexGrow: 1 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} colors={[COLORS.primary]} />}
        ListEmptyComponent={<View style={styles.center}><Ionicons name="document-text-outline" size={42} color={COLORS.muted} /><Text style={styles.empty}>No tienes pacientes asignados</Text></View>}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 40 },
  header: { paddingHorizontal: 16, paddingTop: 10 },
  h1: { fontSize: 24, fontWeight: '800', color: COLORS.text },
  subtitle: { fontSize: 12.5, color: COLORS.textSecondary, marginTop: 2 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 16, padding: 14, marginBottom: 12, shadowColor: '#000', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  avatar: { width: 46, height: 46, borderRadius: 23, backgroundColor: '#dbeafe', alignItems: 'center', justifyContent: 'center' },
  avatarImg: { width: 46, height: 46, borderRadius: 23, backgroundColor: COLORS.border },
  avatarText: { color: COLORS.primary, fontWeight: '800', fontSize: 15 },
  name: { fontSize: 15.5, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 12, color: COLORS.textSecondary, marginTop: 2 },
  lastNote: { fontSize: 11.5, color: COLORS.muted, marginTop: 3 },
  notesChip: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: COLORS.primaryLight, borderRadius: 20, paddingHorizontal: 10, paddingVertical: 5 },
  notesChipText: { fontSize: 13, fontWeight: '800', color: COLORS.primary },
  empty: { color: COLORS.textSecondary },
});
