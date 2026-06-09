import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, FlatList, TouchableOpacity, StyleSheet, Image, Modal, TextInput, Dimensions, ActivityIndicator } from 'react-native';
import * as MediaLibrary from 'expo-media-library';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../constants/theme';

const COLS = 3;
const GAP = 2;
const SIZE = (Dimensions.get('window').width - GAP * (COLS - 1)) / COLS;

export default function GalleryPicker({ visible, onClose, onSend, onSystemPicker }) {
  const [perm, setPerm] = useState(null);
  const [assets, setAssets] = useState([]);
  const [endCursor, setEndCursor] = useState(null);
  const [hasMore, setHasMore] = useState(true);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState([]); // [{id, uri}]
  const [caption, setCaption] = useState('');

  const loadPage = useCallback(async (after) => {
    setLoading(true);
    try {
      const res = await MediaLibrary.getAssetsAsync({
        mediaType: [MediaLibrary.MediaType.photo],
        sortBy: [MediaLibrary.SortBy.creationTime],
        first: 60, after,
      });
      setAssets((prev) => after ? [...prev, ...res.assets] : res.assets);
      setEndCursor(res.endCursor);
      setHasMore(res.hasNextPage);
    } catch (e) { setPerm(false); } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    if (!visible) return;
    setSelected([]); setCaption(''); setAssets([]); setEndCursor(null); setHasMore(true);
    (async () => {
      let p = await MediaLibrary.getPermissionsAsync();
      if (!p.granted && p.canAskAgain) p = await MediaLibrary.requestPermissionsAsync();
      setPerm(p.granted);
      if (p.granted) loadPage(null);
    })();
  }, [visible]);

  const toggle = (a) => {
    setSelected((arr) => arr.find((x) => x.id === a.id) ? arr.filter((x) => x.id !== a.id) : [...arr, { id: a.id, uri: a.uri, filename: a.filename }]);
  };

  const send = async () => {
    // Resuelve localUri (necesario para subir en iOS) y arma los archivos
    const files = [];
    for (const s of selected) {
      let uri = s.uri;
      try { const info = await MediaLibrary.getAssetInfoAsync(s.id); uri = info.localUri || info.uri || s.uri; } catch (e) {}
      files.push({ uri, name: s.filename || `foto_${Date.now()}.jpg`, type: 'image/jpeg' });
    }
    onSend(files, caption);
  };

  const renderItem = ({ item }) => {
    const idx = selected.findIndex((x) => x.id === item.id);
    const sel = idx >= 0;
    return (
      <TouchableOpacity style={styles.cell} activeOpacity={0.8} onPress={() => toggle(item)}>
        <Image source={{ uri: item.uri }} style={styles.img} />
        {sel ? <View style={styles.selOverlay} /> : null}
        <View style={[styles.check, sel && styles.checkOn]}>
          {sel ? <Text style={styles.checkNum}>{idx + 1}</Text> : null}
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.bg}>
        <View style={styles.sheet}>
          <View style={styles.handle} />
          <View style={styles.head}>
            <Text style={styles.title}>Recientes</Text>
            <TouchableOpacity onPress={onClose}><Ionicons name="close" size={24} color={COLORS.textSecondary} /></TouchableOpacity>
          </View>

          {perm === false ? (
            <View style={styles.center}>
              <Ionicons name="images-outline" size={40} color={COLORS.muted} />
              <Text style={styles.permTxt}>No pude acceder a tus fotos.</Text>
              <TouchableOpacity style={styles.sysBtn} onPress={() => { onClose(); onSystemPicker && onSystemPicker(); }}>
                <Text style={styles.sysBtnTxt}>Usar galeria del telefono</Text>
              </TouchableOpacity>
            </View>
          ) : assets.length === 0 && !loading ? (
            <View style={styles.center}>
              <Ionicons name="images-outline" size={40} color={COLORS.muted} />
              <Text style={styles.permTxt}>No se encontraron fotos.</Text>
              <TouchableOpacity style={styles.sysBtn} onPress={() => { onClose(); onSystemPicker && onSystemPicker(); }}>
                <Text style={styles.sysBtnTxt}>Usar galeria del telefono</Text>
              </TouchableOpacity>
            </View>
          ) : (
            <FlatList
              data={assets}
              keyExtractor={(a) => a.id}
              numColumns={COLS}
              renderItem={renderItem}
              columnWrapperStyle={{ gap: GAP }}
              contentContainerStyle={{ gap: GAP, paddingBottom: 8 }}
              onEndReached={() => hasMore && loadPage(endCursor)}
              onEndReachedThreshold={0.5}
              ListEmptyComponent={loading ? <ActivityIndicator size="large" color={COLORS.primary} style={{ marginTop: 40 }} /> : null}
            />
          )}

          {/* Barra de comentario + enviar */}
          <View style={styles.bar}>
            <TextInput style={styles.input} placeholder="Anade un comentario..." placeholderTextColor={COLORS.muted}
              value={caption} onChangeText={setCaption} multiline />
            <TouchableOpacity style={[styles.send, selected.length === 0 && { backgroundColor: COLORS.muted }]} onPress={send} disabled={selected.length === 0}>
              {selected.length > 0 ? <View style={styles.count}><Text style={styles.countTxt}>{selected.length}</Text></View> : null}
              <Ionicons name="send" size={20} color="#fff" />
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  bg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.2)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, height: '85%', paddingTop: 10 },
  handle: { width: 40, height: 4, borderRadius: 2, backgroundColor: COLORS.border, alignSelf: 'center', marginBottom: 8 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingBottom: 10 },
  title: { fontSize: 18, fontWeight: '800', color: COLORS.text },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 40 },
  permTxt: { color: COLORS.textSecondary, textAlign: 'center' },
  sysBtn: { backgroundColor: COLORS.primary, borderRadius: 12, paddingHorizontal: 18, paddingVertical: 11, marginTop: 8 },
  sysBtnTxt: { color: '#fff', fontWeight: '700' },
  cell: { width: SIZE, height: SIZE },
  img: { width: '100%', height: '100%' },
  selOverlay: { ...StyleSheet.absoluteFillObject, borderWidth: 3, borderColor: COLORS.primary },
  check: { position: 'absolute', top: 6, right: 6, width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: '#fff', backgroundColor: 'rgba(0,0,0,0.25)', alignItems: 'center', justifyContent: 'center' },
  checkOn: { backgroundColor: COLORS.primary, borderColor: '#fff' },
  checkNum: { color: '#fff', fontSize: 12, fontWeight: '800' },
  bar: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, padding: 10, borderTopWidth: 1, borderTopColor: COLORS.border, backgroundColor: '#fff' },
  input: { flex: 1, maxHeight: 100, borderWidth: 1, borderColor: COLORS.border, backgroundColor: COLORS.background, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, fontSize: 15, color: COLORS.text },
  send: { minWidth: 48, height: 44, borderRadius: 22, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 4, paddingHorizontal: 12 },
  count: { backgroundColor: 'rgba(255,255,255,0.3)', borderRadius: 10, minWidth: 20, height: 20, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 5 },
  countTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
});
