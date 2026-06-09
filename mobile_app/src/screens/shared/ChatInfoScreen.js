import React, { useState, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, Image, Alert, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import api from '../../services/api';

export default function ChatInfoScreen({ route, navigation }) {
  const { id } = route.params;
  const [info, setInfo] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try { setInfo(await api.getChatInfo(id)); } catch (e) {} finally { setLoading(false); }
  }, [id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const act = async (action, label) => {
    try { await api.chatAction(id, action); Alert.alert('Listo', label); load(); } catch (e) {}
  };

  const clearChat = () => {
    Alert.alert('Vaciar chat', 'Se borraran todos los mensajes.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Vaciar', style: 'destructive', onPress: async () => { try { await api.chatAction(id, 'clear'); navigation.goBack(); } catch (e) {} } },
    ]);
  };

  const remove = () => {
    Alert.alert('Eliminar conversacion', 'Saldras de esta conversacion.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Eliminar', style: 'destructive', onPress: async () => { try { await api.deleteConversation(id); navigation.popToTop(); } catch (e) {} } },
    ]);
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={COLORS.primary} /></View>;

  // Solo los OTROS participantes (no yo)
  const others = (info?.participants || []).filter((p) => !p.soy_yo);

  const Opt = ({ icon, label, color, onPress }) => (
    <TouchableOpacity style={styles.optRow} onPress={onPress}>
      <Ionicons name={icon} size={20} color={color || COLORS.text} />
      <Text style={[styles.optText, color && { color }]}>{label}</Text>
    </TouchableOpacity>
  );

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => navigation.goBack()}><Ionicons name="arrow-back" size={24} color={COLORS.text} /></TouchableOpacity>
        <Text style={styles.h1}>Info</Text>
      </View>

      <ScrollView contentContainerStyle={{ padding: 16 }}>
        {/* Perfil del otro (o grupo) */}
        <View style={styles.profile}>
          {info?.is_group ? (
            <View style={styles.bigPh}><Ionicons name="people" size={36} color="#fff" /></View>
          ) : others[0]?.foto ? (
            <Image source={{ uri: others[0].foto }} style={styles.bigImg} />
          ) : (
            <View style={styles.bigPh}><Text style={styles.bigTxt}>{(others[0]?.nombre || info?.name || '?').slice(0, 2).toUpperCase()}</Text></View>
          )}
          <Text style={styles.bigName}>{info?.name}</Text>
          {info?.is_group ? <Text style={styles.bigSub}>{others.length} participante(s)</Text> : null}
        </View>

        {/* Si es grupo, lista los otros */}
        {info?.is_group ? (
          <View style={styles.card}>
            <Text style={styles.section}>Participantes</Text>
            {others.map((p) => (
              <View key={p.id} style={styles.partRow}>
                {p.foto ? <Image source={{ uri: p.foto }} style={styles.partImg} />
                  : <View style={styles.partPh}><Text style={styles.partPhTxt}>{(p.nombre || '?').slice(0, 2).toUpperCase()}</Text></View>}
                <Text style={styles.partName}>{p.nombre}</Text>
              </View>
            ))}
          </View>
        ) : null}

        {/* Opciones */}
        <View style={styles.card}>
          <Opt icon="notifications-off-outline" label={info?.muted ? 'Reactivar notificaciones' : 'Silenciar notificaciones'} active={info?.muted} onPress={() => act('mute', 'Silencio actualizado')} />
          <Opt icon="star-outline" label={info?.favorite ? 'Quitar de favoritos' : 'Anadir a favoritos'} active={info?.favorite} onPress={() => act('favorite', 'Favoritos actualizado')} />
          <Opt icon="archive-outline" label={info?.archived ? 'Desarchivar' : 'Archivar'} active={info?.archived} onPress={() => act('archive', 'Archivo actualizado')} />
          <Opt icon="ban-outline" label={info?.blocked ? 'Desbloquear' : 'Bloquear'} color="#dc2626" active={info?.blocked} onPress={() => act('block', 'Bloqueo actualizado')} />
        </View>
        <View style={styles.card}>
          <Opt icon="trash-bin-outline" label="Vaciar chat" onPress={clearChat} />
          <Opt icon="exit-outline" label="Eliminar conversacion" onPress={remove} />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f1f5f9' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingTop: 10, paddingBottom: 6 },
  h1: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  profile: { alignItems: 'center', paddingVertical: 16 },
  bigImg: { width: 96, height: 96, borderRadius: 48, backgroundColor: COLORS.border },
  bigPh: { width: 96, height: 96, borderRadius: 48, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  bigTxt: { color: '#fff', fontSize: 32, fontWeight: '800' },
  bigName: { fontSize: 20, fontWeight: '800', color: COLORS.text, marginTop: 12 },
  bigSub: { fontSize: 13, color: COLORS.textSecondary, marginTop: 2 },
  card: { backgroundColor: '#fff', borderRadius: 14, paddingHorizontal: 16, paddingVertical: 4, marginTop: 14 },
  section: { fontSize: 13, fontWeight: '700', color: COLORS.textSecondary, paddingTop: 10 },
  partRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10 },
  partImg: { width: 40, height: 40, borderRadius: 20 },
  partPh: { width: 40, height: 40, borderRadius: 20, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  partPhTxt: { color: COLORS.primary, fontWeight: '700' },
  partName: { fontSize: 15, color: COLORS.text },
  optRow: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 14 },
  optText: { fontSize: 15, color: COLORS.text },
});
