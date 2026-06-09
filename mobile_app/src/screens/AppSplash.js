import React, { useEffect, useState } from 'react';
import { View, Text, Image, StyleSheet, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as SecureStore from 'expo-secure-store';
import { COLORS } from '../constants/theme';
import api from '../services/api';

export default function AppSplash() {
  const [name, setName] = useState('');
  const [logo, setLogo] = useState(null);

  useEffect(() => {
    // 1) Mostrar de inmediato lo cacheado de la ultima vez
    SecureStore.getItemAsync('hospitalName').then((n) => { if (n) setName(n); }).catch(() => {});
    SecureStore.getItemAsync('hospitalLogo').then((l) => { if (l) setLogo(l); }).catch(() => {});
    // 2) Refrescar desde la web y guardar en cache
    api.getSettings().then((s) => {
      if (s?.hospital_name) { setName(s.hospital_name); SecureStore.setItemAsync('hospitalName', s.hospital_name).catch(() => {}); }
      if (s?.hospital_logo) { setLogo(s.hospital_logo); SecureStore.setItemAsync('hospitalLogo', s.hospital_logo).catch(() => {}); }
    }).catch(() => {});
  }, []);

  return (
    <View style={styles.container}>
      <View style={styles.logoWrap}>
        {logo ? (
          <Image source={{ uri: logo }} style={styles.logo} resizeMode="contain" />
        ) : (
          <Ionicons name="medkit" size={64} color={COLORS.primary} />
        )}
      </View>
      <Text style={styles.name}>{name}</Text>
      <ActivityIndicator size="small" color={COLORS.primary} style={{ marginTop: 24 }} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center', padding: 32 },
  logoWrap: { width: 120, height: 120, borderRadius: 28, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center', marginBottom: 20 },
  logo: { width: 96, height: 96, borderRadius: 16 },
  name: { fontSize: 24, fontWeight: '800', color: COLORS.text, textAlign: 'center', minHeight: 30 },
});
