import React, { useState, useCallback, useRef, useEffect, useMemo } from 'react';
import { View, Text, FlatList, TextInput, TouchableOpacity, StyleSheet, KeyboardAvoidingView, Platform, Image, Alert, Modal, Animated, Dimensions, Easing, Share } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import * as Clipboard from 'expo-clipboard';
import * as WebBrowser from 'expo-web-browser';
import * as Sharing from 'expo-sharing';
import * as FileSystem from 'expo-file-system/legacy';
import { Audio, Video, ResizeMode } from 'expo-av';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../../constants/theme';
import DrawEditor from '../../components/DrawEditor';
import api from '../../services/api';

const { width: SCREEN_W } = Dimensions.get('window');
const EMOJIS = ['🙂', '😄', '😁', '😆', '😉', '😊', '😍', '😘', '😎', '🤩', '🥳', '😅', '😂', '🤣', '😇', '🙃', '😴', '🤒', '🤕', '🤧', '😷', '🤔', '😬', '😮', '😯', '😢', '😭', '😤', '😡', '👍', '👎', '👏', '🙌', '🙏', '👌', '✌️', '🤝', '💪', '❤️', '🧡', '💛', '💚', '💙', '💜', '🔥', '✨', '🎉', '✅', '❌', '⚠️', '💊', '🩺', '🚑', '🏥', '🌡️', '💉', '🕒', '📌', '📎', '⭐'];

export default function ChatThreadScreen({ route, navigation }) {
  const { name, pendingUserId } = route.params;
  const [id, setId] = useState(route.params.id || null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState('');
  const [showEmoji, setShowEmoji] = useState(false);
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(null);
  const [recPaused, setRecPaused] = useState(false);
  const [recElapsed, setRecElapsed] = useState(0);
  // Audio playback
  const [playingId, setPlayingId] = useState(null);
  const [rates, setRates] = useState({}); // velocidad por audio
  const [pb, setPb] = useState({ id: null, pos: 0, dur: 0 }); // posicion/duracion del audio activo
  const [waveW, setWaveW] = useState(132);
  const soundRef = useRef(null);
  const getRate = (id) => rates[id] || 1;
  // Image viewer
  const [viewer, setViewer] = useState(null); // { images:[], index }
  const [videoUri, setVideoUri] = useState(null);
  // Message menu / forward
  const [msgMenu, setMsgMenu] = useState(null);
  const [forwardMsg, setForwardMsg] = useState(null);
  const [selectMode, setSelectMode] = useState(false);
  const [selectedMsgs, setSelectedMsgs] = useState([]);
  const [attachOpen, setAttachOpen] = useState(false);
  const [preview, setPreview] = useState(null); // { kind:'images'|'doc', images?, doc?, caption }
  const [pvIndex, setPvIndex] = useState(0);     // item mostrado en la vista previa
  const [drawIdx, setDrawIdx] = useState(null);  // indice de imagen a dibujar
  const [meta, setMeta] = useState({ muted: false, blocked: false });
  const [convList, setConvList] = useState([]);
  const listRef = useRef(null);
  const wave = useRef(new Animated.Value(0)).current;

  const load = useCallback(async () => {
    if (!id) return;
    try { const data = await api.getChatMessages(id); setMessages(data.messages || []); }
    catch (e) {}
  }, [id]);

  useFocusEffect(useCallback(() => {
    load();
    if (id) api.getChatInfo(id).then((i) => setMeta({ muted: !!i.muted, blocked: !!i.blocked })).catch(() => {});
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load, id]));

  useEffect(() => {
    if (recording && !recPaused) {
      wave.setValue(0);
      const anim = Animated.loop(Animated.timing(wave, { toValue: 1, duration: 1100, easing: Easing.linear, useNativeDriver: true }));
      anim.start();
      return () => anim.stop();
    }
  }, [recording, recPaused]);

  const ensureConv = async () => {
    if (id) return id;
    if (!pendingUserId) return null;
    const res = await api.startChat(pendingUserId, true);
    setId(res.id);
    return res.id;
  };

  const openInfo = async () => {
    let cid = id;
    if (!cid) { cid = await ensureConv(); if (!cid) return; }
    navigation.navigate('ChatInfo', { id: cid });
  };

  const send = async () => {
    const content = text.trim();
    if (!content) return;
    setText(''); setShowEmoji(false);
    try { const cid = await ensureConv(); if (!cid) return; await api.sendChatMessage(cid, content); load(); } catch (e) {}
  };

  const sendFile = async (file, type) => {
    setSending(true);
    try { const cid = await ensureConv(); if (!cid) return; await api.sendChatAttachment(cid, file, type); load(); }
    catch (e) { Alert.alert('Error', 'No se pudo enviar.'); }
    finally { setSending(false); }
  };

  const attachImages = async () => {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) { Alert.alert('Permiso', 'Habilita el acceso a tus fotos en Ajustes del telefono.'); return; }
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images', 'videos'], allowsMultipleSelection: true, selectionLimit: 10, quality: 0.6 });
    if (res.canceled || !res.assets?.length) return;
    setPvIndex(0);
    setPreview({ kind: 'images', images: res.assets.map((a) => {
      const isVideo = a.type === 'video';
      return { uri: a.uri, name: a.fileName || `${isVideo ? 'video' : 'foto'}_${Date.now()}.${isVideo ? 'mp4' : 'jpg'}`, type: a.mimeType || (isVideo ? 'video/mp4' : 'image/jpeg'), isVideo };
    }), caption: '' });
  };

  // Agregar mas fotos/videos a la vista previa actual
  const addMorePreview = async () => {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images', 'videos'], allowsMultipleSelection: true, selectionLimit: 10, quality: 0.6 });
    if (res.canceled || !res.assets?.length) return;
    const more = res.assets.map((a) => {
      const isVideo = a.type === 'video';
      return { uri: a.uri, name: a.fileName || `${isVideo ? 'video' : 'foto'}_${Date.now()}.${isVideo ? 'mp4' : 'jpg'}`, type: a.mimeType || (isVideo ? 'video/mp4' : 'image/jpeg'), isVideo };
    });
    setPreview((p) => ({ ...p, images: [...(p.images || []), ...more] }));
  };

  const removePreviewImage = (idx) => setPreview((p) => {
    const imgs = p.images.filter((_, i) => i !== idx);
    setPvIndex((ix) => Math.max(0, Math.min(ix, imgs.length - 1)));
    return imgs.length ? { ...p, images: imgs } : null;
  });

  // Recortar video: re-abre el editor del sistema (trim) y reemplaza
  const trimVideo = async (idx) => {
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['videos'], allowsEditing: true, quality: 0.6 });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    setPreview((p) => ({ ...p, images: p.images.map((im, i) => i === idx ? { ...im, uri: a.uri } : im) }));
  };

  const onDraw = (newUri) => {
    setPreview((p) => ({ ...p, images: p.images.map((im, i) => i === drawIdx ? { ...im, uri: newUri } : im) }));
    setDrawIdx(null);
  };

  const sendPreview = async () => {
    const p = preview; setPreview(null);
    setSending(true);
    try {
      const cid = await ensureConv(); if (!cid) return;
      if (p.kind === 'doc') {
        await api.sendChatAttachment(cid, p.doc, 'file', { content: p.caption || '' });
      } else {
        const gid = `g${Date.now()}`;
        for (let i = 0; i < p.images.length; i++) {
          // eslint-disable-next-line no-await-in-loop
          await api.sendChatAttachment(cid, p.images[i], p.images[i].isVideo ? 'video' : 'image', { group_id: p.images.length > 1 ? gid : '', content: i === 0 ? (p.caption || '') : '' });
        }
      }
      load();
    } catch (e) { Alert.alert('Error', 'No se pudieron enviar.'); }
    finally { setSending(false); }
  };

  const takePhoto = async () => {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) { Alert.alert('Permiso', 'Necesito acceso a la camara.'); return; }
    const res = await ImagePicker.launchCameraAsync({ allowsEditing: true, quality: 0.6 });
    if (res.canceled || !res.assets?.[0]) return;
    const a = res.assets[0];
    sendFile({ uri: a.uri, name: `foto_${Date.now()}.jpg`, type: a.mimeType || 'image/jpeg' }, 'image');
  };

  const attachFile = async () => {
    const res = await DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true });
    if (res.canceled || !res.assets?.[0]) return;
    const a = res.assets[0];
    setPreview({ kind: 'doc', doc: { uri: a.uri, name: a.name || `archivo_${Date.now()}`, type: a.mimeType || 'application/octet-stream', size: a.size }, caption: '' });
  };

  const onAttach = () => { setShowEmoji(false); setAttachOpen(true); };
  const pick = (fn) => { setAttachOpen(false); setTimeout(fn, 250); };

  // ---- Audio recording ----
  const startRec = async () => {
    try {
      const perm = await Audio.requestPermissionsAsync();
      if (!perm.granted) { Alert.alert('Permiso', 'Necesito acceso al microfono.'); return; }
      await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });
      setRecElapsed(0);
      const { recording: rec } = await Audio.Recording.createAsync(
        Audio.RecordingOptionsPresets.HIGH_QUALITY,
        (st) => { if (st && st.durationMillis != null) setRecElapsed(st.durationMillis); },
        200,
      );
      setRecording(rec);
    } catch (e) { Alert.alert('Error', 'No se pudo grabar.'); }
  };

  const togglePauseRec = async () => {
    if (!recording) return;
    try {
      if (recPaused) { await recording.startAsync(); setRecPaused(false); }
      else { await recording.pauseAsync(); setRecPaused(true); }
    } catch (e) {}
  };

  const stopRec = async (cancel) => {
    if (!recording) return;
    try {
      await recording.stopAndUnloadAsync();
      const uri = recording.getURI();
      setRecording(null); setRecPaused(false);
      if (!cancel && uri) sendFile({ uri, name: `audio_${Date.now()}.m4a`, type: 'audio/m4a' }, 'audio');
    } catch (e) { setRecording(null); setRecPaused(false); }
  };

  // ---- Audio playback ----
  const fmt = (ms) => { const s = Math.floor((ms || 0) / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };

  const togglePlay = async (msg) => {
    try {
      if (playingId === msg.id && soundRef.current) {
        const st = await soundRef.current.getStatusAsync();
        if (st.isPlaying) { await soundRef.current.pauseAsync(); setPlayingId(`paused-${msg.id}`); }
        else { await soundRef.current.playAsync(); setPlayingId(msg.id); }
        return;
      }
      if (soundRef.current) { await soundRef.current.unloadAsync(); soundRef.current = null; }
      const { sound, status } = await Audio.Sound.createAsync({ uri: msg.attachment }, { rate: getRate(msg.id), shouldCorrectPitch: true, progressUpdateIntervalMillis: 50 });
      soundRef.current = sound;
      setPlayingId(msg.id);
      setPb({ id: msg.id, pos: 0, dur: status.durationMillis || 0 });
      sound.setOnPlaybackStatusUpdate((s) => {
        if (!s.isLoaded) return;
        setPb({ id: msg.id, pos: s.positionMillis || 0, dur: s.durationMillis || 0 });
        if (s.didJustFinish) { setPlayingId(null); setPb((p) => ({ ...p, pos: 0 })); }
      });
      await sound.playAsync();
    } catch (e) {}
  };

  // Arrastrar la bolita (seek): activo solo para el audio cargado
  const isActive = (id) => playingId === id || playingId === `paused-${id}`;
  const seekStart = (msg, x) => { if (!isActive(msg.id)) togglePlay(msg); else seekMove(msg, x); };
  const seekMove = (msg, x) => {
    if (!soundRef.current || pb.id !== msg.id || !pb.dur) return;
    const frac = Math.max(0, Math.min(1, x / waveW));
    setPb((p) => ({ ...p, pos: frac * p.dur }));
    soundRef.current.setPositionAsync(frac * pb.dur);
  };

  const cycleRate = async (id) => {
    const cur = getRate(id);
    const next = cur === 1 ? 1.5 : cur === 1.5 ? 2 : 1;
    setRates((r) => ({ ...r, [id]: next }));
    try { if (soundRef.current && pb.id === id) await soundRef.current.setRateAsync(next, true); } catch (e) {}
  };

  // Agrupa imagenes enviadas juntas (mismo group_id) en una sola burbuja
  const displayItems = useMemo(() => {
    const out = []; const map = {};
    for (const m of messages) {
      if (m.group_id && m.message_type === 'image' && m.attachment) {
        if (map[m.group_id]) { map[m.group_id].images.push(m.attachment); if (m.content) map[m.group_id].content = m.content; continue; }
        const it = { ...m, album: true, images: [m.attachment] };
        map[m.group_id] = it; out.push(it);
      } else out.push(m);
    }
    return out;
  }, [messages]);

  const allImages = useMemo(() => {
    const arr = [];
    for (const it of displayItems) {
      if (it.album) arr.push(...it.images);
      else if (it.message_type === 'image' && it.attachment) arr.push(it.attachment);
    }
    return arr;
  }, [displayItems]);

  // ---- Image viewer ----
  const openViewer = (url) => {
    const index = Math.max(0, allImages.indexOf(url));
    setViewer({ images: allImages, index });
  };
  const openViewerList = (list, index) => setViewer({ images: list, index });

  // Ver un documento local (en la vista previa) con el visor del sistema
  const openLocalDoc = async (uri) => {
    try { if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri); else await WebBrowser.openBrowserAsync(uri); } catch (e) {}
  };

  // Abrir documento con el selector de apps ("abrir con") en vez de descargar
  const openFile = async (url, name) => {
    try {
      const safe = (name || 'archivo').replace(/[^\w.\-]/g, '_');
      const local = FileSystem.cacheDirectory + safe;
      const { uri } = await FileSystem.downloadAsync(url, local);
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri);
      else await WebBrowser.openBrowserAsync(url);
    } catch (e) { try { await WebBrowser.openBrowserAsync(url); } catch (e2) {} }
  };

  // ---- Message menu ----
  const copyMsg = async (m) => { setMsgMenu(null); await Clipboard.setStringAsync(m.content || ''); Alert.alert('Copiado', 'Mensaje copiado.'); };
  // Compartir el mensaje a otra app
  const shareMsg = async (m) => {
    setMsgMenu(null);
    const url = m.attachment || (m.images && m.images[0]);
    try {
      if (url) {
        const safe = (m.attachment_name || `archivo_${m.id}`).replace(/[^\w.\-]/g, '_');
        const { uri } = await FileSystem.downloadAsync(url, FileSystem.cacheDirectory + safe);
        if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri);
      } else if (m.content) {
        await Share.share({ message: m.content });
      }
    } catch (e) {}
  };
  // Quita el mensaje (o todo el album si tiene group_id) localmente
  const dropLocal = (m) => setMessages((arr) => arr.filter((x) => m.group_id ? x.group_id !== m.group_id : x.id !== m.id));
  const delMine = async (m) => { setMsgMenu(null); dropLocal(m); try { await api.deleteChatMessage(m.id, 'me'); } catch (e) { load(); } };
  const delAll = async (m) => { setMsgMenu(null); try { await api.deleteChatMessage(m.id, 'all'); load(); } catch (e) { load(); } };

  // ---- Seleccion multiple ----
  const enterSelect = (m) => { setMsgMenu(null); setSelectMode(true); setSelectedMsgs([m.id]); };
  const toggleSelect = (m) => setSelectedMsgs((arr) => arr.includes(m.id) ? arr.filter((x) => x !== m.id) : [...arr, m.id]);
  const exitSelect = () => { setSelectMode(false); setSelectedMsgs([]); };
  const rowPress = (item, normal) => { if (selectMode) toggleSelect(item); else normal && normal(); };

  const deleteSelected = () => {
    const ids = [...selectedMsgs];
    if (!ids.length) return;
    const sel = messages.filter((m) => ids.includes(m.id));
    const allMine = sel.every((m) => m.can_delete_all);
    const opts = [{ text: 'Cancelar', style: 'cancel' }];
    if (allMine) opts.push({ text: 'Eliminar para todos', style: 'destructive', onPress: () => runDelete(ids, 'all') });
    opts.push({ text: 'Eliminar para mi', style: 'destructive', onPress: () => runDelete(ids, 'me') });
    Alert.alert('Eliminar mensajes', `${ids.length} mensaje(s) seleccionado(s)`, opts);
  };
  const runDelete = async (ids, scope) => {
    exitSelect();
    if (scope === 'me') setMessages((arr) => arr.filter((m) => !ids.includes(m.id)));
    try { for (const id of ids) { await api.deleteChatMessage(id, scope); } load(); } catch (e) { load(); }
  };

  const openForward = async (m) => {
    setMsgMenu(null); setForwardMsg(m);
    try { const d = await api.getChatConversations(); setConvList(d.conversations || []); } catch (e) {}
  };
  const forwardSelected = async () => {
    if (!selectedMsgs.length) return;
    setForwardMsg({ many: [...selectedMsgs] });
    try { const d = await api.getChatConversations(); setConvList(d.conversations || []); } catch (e) {}
  };
  const doForward = async (c) => {
    const m = forwardMsg; setForwardMsg(null);
    try {
      const ids = m.many || [m.id];
      for (const mid of ids) { await api.forwardChatMessage(mid, c.id); }
      exitSelect();
      Alert.alert('Reenviado', `${ids.length} mensaje(s) enviado(s) a ${c.name}.`);
    } catch (e) {}
  };

  const renderItem = ({ item }) => {
    const isPlaying = playingId === item.id;
    const isAudio = item.message_type === 'audio' && item.attachment;
    const isImg = item.album || (item.message_type === 'image' && item.attachment);
    const audioAvatar = (
      item.sender_foto ? <Image source={{ uri: item.sender_foto }} style={styles.audioAvImg} />
        : <View style={styles.audioAvPh}><Text style={styles.senderAvTxt}>{(item.sender || '?').slice(0, 1).toUpperCase()}</Text></View>
    );
    if (item.deleted) {
      return (
        <View style={[styles.bubbleRow, item.is_mine ? styles.mineRow : styles.theirRow]}>
          <View style={[styles.bubble, item.is_mine ? styles.mine : styles.their, styles.delBubble]}>
            <Ionicons name="ban-outline" size={15} color={item.is_mine ? 'rgba(255,255,255,0.8)' : COLORS.muted} />
            <Text style={[styles.delText, item.is_mine && { color: 'rgba(255,255,255,0.85)' }]}>Se elimino este mensaje</Text>
          </View>
        </View>
      );
    }
    const checked = selectedMsgs.includes(item.id);
    return (
      <TouchableOpacity activeOpacity={0.9}
        onPress={() => selectMode && toggleSelect(item)}
        onLongPress={() => (selectMode ? toggleSelect(item) : setMsgMenu(item))} delayLongPress={250}
        style={[styles.bubbleRow, item.is_mine ? styles.mineRow : styles.theirRow, selectMode && checked && styles.rowChecked]}>
        {selectMode ? (
          <Ionicons name={checked ? 'checkmark-circle' : 'ellipse-outline'} size={22} color={checked ? COLORS.primary : COLORS.muted} style={{ marginRight: 4 }} />
        ) : null}
        {!item.is_mine && !isAudio ? (
          item.sender_foto ? <Image source={{ uri: item.sender_foto }} style={styles.senderAv} />
            : <View style={styles.senderAvPh}><Text style={styles.senderAvTxt}>{(item.sender || '?').slice(0, 1).toUpperCase()}</Text></View>
        ) : null}
        <View style={[styles.bubble, item.is_mine ? styles.mine : styles.their, isAudio && styles.audioBubble, isImg && styles.imgBubble]}>
          {item.album ? (
            <View style={styles.album}>
              {item.images.slice(0, 4).map((u, i) => (
                <TouchableOpacity key={i} style={styles.albumCell} onPress={() => rowPress(item, () => openViewer(u))} onLongPress={() => setMsgMenu(item)} delayLongPress={250}>
                  <Image source={{ uri: u }} style={styles.albumImg} resizeMode="cover" />
                  {i === 3 && item.images.length > 4 ? (
                    <View style={styles.albumMore}><Text style={styles.albumMoreTxt}>+{item.images.length - 4}</Text></View>
                  ) : null}
                </TouchableOpacity>
              ))}
            </View>
          ) : item.message_type === 'image' && item.attachment ? (
            <TouchableOpacity onPress={() => rowPress(item, () => openViewer(item.attachment))} onLongPress={() => setMsgMenu(item)} delayLongPress={250}><Image source={{ uri: item.attachment }} style={styles.img} resizeMode="cover" /></TouchableOpacity>
          ) : item.message_type === 'video' && item.attachment ? (
            <TouchableOpacity style={styles.videoBox} onPress={() => rowPress(item, () => setVideoUri(item.attachment))} onLongPress={() => setMsgMenu(item)} delayLongPress={250}>
              <Ionicons name="videocam" size={28} color="rgba(255,255,255,0.5)" style={{ position: 'absolute', top: 8, left: 8 }} />
              <View style={styles.playCircle}><Ionicons name="play" size={26} color="#fff" /></View>
            </TouchableOpacity>
          ) : null}
          {isAudio ? (() => {
            const active = pb.id === item.id;
            const frac = active && pb.dur ? pb.pos / pb.dur : 0;
            const tint = item.is_mine ? '#fff' : COLORS.primary;
            return (
              <View style={styles.audioWrap}>
                {item.is_mine ? audioAvatar : null}
                <View style={styles.audioMid}>
                  <View style={styles.audioTop}>
                    <TouchableOpacity onPress={() => rowPress(item, () => togglePlay(item))}><Ionicons name={isPlaying ? 'pause' : 'play'} size={30} color={tint} /></TouchableOpacity>
                    <View style={styles.waveStatic} onLayout={(e) => setWaveW(e.nativeEvent.layout.width)}
                      onStartShouldSetResponder={() => true}
                      onMoveShouldSetResponder={() => true}
                      onResponderGrant={(e) => seekStart(item, e.nativeEvent.locationX)}
                      onResponderMove={(e) => seekMove(item, e.nativeEvent.locationX)}>
                      {[10, 16, 8, 20, 14, 22, 12, 18, 9, 24, 13, 19, 11, 21, 15, 9, 13, 20, 11, 17, 8, 14, 19, 10, 16, 12, 21, 9].map((h, i) => (
                        <View key={i} style={[styles.waveStaticBar, { height: h, backgroundColor: item.is_mine ? 'rgba(255,255,255,0.85)' : COLORS.primary }]} />
                      ))}
                      <View style={[styles.seekDot, { left: Math.max(0, Math.min(waveW - 12, frac * waveW - 6)), backgroundColor: tint }]} />
                    </View>
                    <TouchableOpacity onPress={() => cycleRate(item.id)} style={[styles.rateBtn, item.is_mine && { backgroundColor: 'rgba(255,255,255,0.25)' }]}><Text style={[styles.rateText, item.is_mine && { color: '#fff' }]}>{getRate(item.id)}x</Text></TouchableOpacity>
                  </View>
                  <View style={styles.audioBottom}>
                    <Text style={[styles.audioDur, item.is_mine && { color: 'rgba(255,255,255,0.85)' }]}>{fmt(active ? pb.pos : 0)}</Text>
                    <Text style={[styles.audioTime, item.is_mine && { color: 'rgba(255,255,255,0.7)' }]}>{new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</Text>
                  </View>
                </View>
                {!item.is_mine ? audioAvatar : null}
              </View>
            );
          })() : null}
          {item.message_type === 'file' && item.attachment ? (
            <TouchableOpacity style={styles.fileCard} onPress={() => rowPress(item, () => openFile(item.attachment, item.attachment_name))}>
              <View style={[styles.fileIcon, item.is_mine && { backgroundColor: 'rgba(255,255,255,0.2)' }]}>
                <Ionicons name="document-text" size={22} color={item.is_mine ? '#fff' : COLORS.primary} />
              </View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={[styles.fileName, item.is_mine && { color: '#fff' }]} numberOfLines={2}>{item.attachment_name || 'Archivo'}</Text>
                <Text style={[styles.fileType, item.is_mine && { color: 'rgba(255,255,255,0.7)' }]}>{(item.attachment_name || '').split('.').pop().toUpperCase().slice(0, 5) || 'ARCHIVO'}</Text>
              </View>
            </TouchableOpacity>
          ) : null}
          {item.content ? <Text style={[styles.msgText, item.is_mine && { color: '#fff' }]}>{item.content}</Text> : null}
          {!isAudio ? (
            <Text style={[styles.time, item.is_mine && { color: 'rgba(255,255,255,0.7)' }]}>
              {new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </Text>
          ) : null}
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
    <KeyboardAvoidingView style={styles.container} behavior="padding" keyboardVerticalOffset={0}>
      {selectMode ? (
        <View style={styles.header}>
          <TouchableOpacity onPress={exitSelect}><Ionicons name="close" size={24} color={COLORS.text} /></TouchableOpacity>
          <Text style={[styles.headerName, { flex: 1, marginLeft: 8 }]}>{selectedMsgs.length} seleccionado(s)</Text>
          <TouchableOpacity style={{ marginRight: 18 }} onPress={forwardSelected}><Ionicons name="arrow-redo" size={22} color={COLORS.primary} /></TouchableOpacity>
          <TouchableOpacity onPress={deleteSelected}><Ionicons name="trash" size={22} color="#dc2626" /></TouchableOpacity>
        </View>
      ) : (
      <View style={styles.header}>
        <TouchableOpacity onPress={() => navigation.goBack()}><Ionicons name="arrow-back" size={24} color={COLORS.text} /></TouchableOpacity>
        <TouchableOpacity style={styles.headerCenter} onPress={openInfo}>
          <View style={styles.headerNameRow}>
            <Text style={styles.headerName} numberOfLines={1}>{name}</Text>
            {meta.muted ? <Ionicons name="notifications-off" size={15} color={COLORS.muted} /> : null}
            {meta.blocked ? <Ionicons name="ban" size={15} color="#dc2626" /> : null}
          </View>
          <Text style={styles.headerHint}>Toca para ver info</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={openInfo}><Ionicons name="information-circle-outline" size={24} color={COLORS.text} /></TouchableOpacity>
      </View>
      )}

      {meta.blocked ? (
        <View style={styles.blockedBar}><Ionicons name="ban" size={15} color="#dc2626" /><Text style={styles.blockedTxt}>Has bloqueado a esta persona</Text></View>
      ) : null}

      <FlatList ref={listRef} data={displayItems} keyExtractor={(m) => String(m.id)} renderItem={renderItem}
        contentContainerStyle={{ padding: 12 }} onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: true })} />

      {showEmoji ? (
        <View style={styles.emojiPanel}>
          {EMOJIS.map((e, i) => (
            <TouchableOpacity key={i} style={styles.emojiBtn} onPress={() => setText((t) => t + e)}><Text style={styles.emoji}>{e}</Text></TouchableOpacity>
          ))}
        </View>
      ) : null}

      {recording ? (
        <View style={styles.recBox}>
          <View style={styles.recTop}>
            <Text style={styles.recTimer}>{fmt(recElapsed)}</Text>
            <View style={styles.recWaveWrap}>
              <Animated.View style={[styles.recWaveRow, { transform: [{ translateX: wave.interpolate({ inputRange: [0, 1], outputRange: [0, -126] }) }] }]}>
                {[...Array(80)].map((_, i) => {
                  const pat = [8, 16, 10, 22, 12, 18, 9, 24, 14, 19, 11, 20, 8, 15, 21, 10, 17, 13, 23, 9, 16];
                  return <View key={i} style={[styles.recBar, { height: pat[i % pat.length] }]} />;
                })}
              </Animated.View>
            </View>
          </View>
          <View style={styles.recBottom}>
            <TouchableOpacity style={styles.recBtn} onPress={() => stopRec(true)}><Ionicons name="trash-outline" size={24} color={COLORS.textSecondary} /></TouchableOpacity>
            <TouchableOpacity style={styles.recBtn} onPress={togglePauseRec}>
              {recPaused ? <Ionicons name="mic" size={30} color="#dc2626" /> : <Ionicons name="pause" size={30} color="#dc2626" />}
            </TouchableOpacity>
            <TouchableOpacity style={styles.recBigSend} onPress={() => stopRec(false)}><Ionicons name="send" size={24} color="#fff" /></TouchableOpacity>
          </View>
        </View>
      ) : (
        <View style={styles.inputBar}>
          <TouchableOpacity style={styles.iconBtn} onPress={() => setShowEmoji((s) => !s)}><Ionicons name="happy-outline" size={24} color={COLORS.textSecondary} /></TouchableOpacity>
          <TouchableOpacity style={styles.iconBtn} onPress={onAttach}><Ionicons name="attach" size={24} color={COLORS.textSecondary} /></TouchableOpacity>
          <TextInput style={styles.input} placeholder={sending ? 'Enviando...' : 'Escribe un mensaje...'} placeholderTextColor={COLORS.muted}
            value={text} onChangeText={setText} onFocus={() => setShowEmoji(false)} multiline />
          {text.trim() ? (
            <TouchableOpacity style={styles.sendBtn} onPress={send}><Ionicons name="send" size={20} color="#fff" /></TouchableOpacity>
          ) : (
            <TouchableOpacity style={styles.sendBtn} onPress={startRec}><Ionicons name="mic" size={22} color="#fff" /></TouchableOpacity>
          )}
        </View>
      )}

      {/* Previsualizacion a pantalla completa (estilo WhatsApp) */}
      <Modal visible={!!preview} animationType="slide" onRequestClose={() => setPreview(null)}>
        {preview?.kind === 'doc' ? (
          <View style={styles.pvFull}>
            <View style={styles.pvTopBar}><TouchableOpacity onPress={() => setPreview(null)}><Ionicons name="close" size={28} color="#fff" /></TouchableOpacity></View>
            <View style={styles.pvDocFull}>
              <View style={styles.pvDocIcon}><Ionicons name="document-text" size={56} color="#fff" /></View>
              <Text style={styles.pvDocNameW} numberOfLines={2}>{preview.doc?.name}</Text>
              <Text style={styles.pvDocTypeW}>{(preview.doc?.name || '').split('.').pop().toUpperCase()}{preview.doc?.size ? ` · ${Math.round(preview.doc.size / 1024)} kB` : ''}</Text>
              <TouchableOpacity style={styles.pvDocView} onPress={() => openLocalDoc(preview.doc?.uri)}>
                <Ionicons name="eye-outline" size={20} color="#fff" />
                <Text style={styles.pvDocViewTxt}>Ver documento</Text>
              </TouchableOpacity>
            </View>
            <View style={styles.pvCommentBar}>
              <TextInput style={styles.pvCommentInput} placeholder="Anade un comentario..." placeholderTextColor="rgba(255,255,255,0.6)" value={preview?.caption || ''} onChangeText={(t) => setPreview((p) => ({ ...p, caption: t }))} multiline />
              <TouchableOpacity style={styles.pvSendBtn} onPress={sendPreview}><Ionicons name="send" size={22} color="#fff" /></TouchableOpacity>
            </View>
          </View>
        ) : preview ? (() => {
          const imgs = preview.images || [];
          const cur = imgs[Math.min(pvIndex, imgs.length - 1)] || imgs[0];
          const ci = Math.min(pvIndex, imgs.length - 1);
          return (
            <View style={styles.pvFull}>
              <View style={styles.pvTopBar}>
                <TouchableOpacity onPress={() => setPreview(null)}><Ionicons name="close" size={28} color="#fff" /></TouchableOpacity>
                <View style={{ flexDirection: 'row', gap: 22 }}>
                  {cur?.isVideo
                    ? <TouchableOpacity onPress={() => trimVideo(ci)}><Ionicons name="cut" size={24} color="#fff" /></TouchableOpacity>
                    : <TouchableOpacity onPress={() => setDrawIdx(ci)}><Ionicons name="pencil" size={24} color="#fff" /></TouchableOpacity>}
                </View>
              </View>

              <View style={styles.pvMain}>
                {cur?.isVideo ? (
                  <Video key={cur.uri} source={{ uri: cur.uri }} style={styles.pvMainImg} resizeMode={ResizeMode.CONTAIN} useNativeControls isLooping />
                ) : (
                  <Image source={{ uri: cur?.uri }} style={styles.pvMainImg} resizeMode="cover" />
                )}
              </View>

              {/* Tira de miniaturas + agregar */}
              <FlatList horizontal showsHorizontalScrollIndicator={false} data={imgs} keyExtractor={(_, i) => String(i)}
                style={styles.pvStrip} contentContainerStyle={{ paddingHorizontal: 12, gap: 8, alignItems: 'center' }}
                ListFooterComponent={<TouchableOpacity style={styles.pvAddTile} onPress={addMorePreview}><Ionicons name="add" size={26} color="#fff" /></TouchableOpacity>}
                renderItem={({ item, index }) => (
                  <TouchableOpacity onPress={() => setPvIndex(index)} style={[styles.pvThumb, index === ci && styles.pvThumbSel]}>
                    <Image source={{ uri: item.uri }} style={styles.pvThumbImg} />
                    {item.isVideo ? <Ionicons name="play" size={16} color="#fff" style={styles.pvThumbPlay} /> : null}
                    <TouchableOpacity style={styles.pvThumbDel} onPress={() => removePreviewImage(index)}><Ionicons name="close" size={11} color="#fff" /></TouchableOpacity>
                  </TouchableOpacity>
                )} />

              <View style={styles.pvCommentBar}>
                <TextInput style={styles.pvCommentInput} placeholder="Anade un comentario..." placeholderTextColor="rgba(255,255,255,0.6)" value={preview?.caption || ''} onChangeText={(t) => setPreview((p) => ({ ...p, caption: t }))} multiline />
                <TouchableOpacity style={styles.pvSendBtn} onPress={sendPreview}>
                  {imgs.length > 1 ? <View style={styles.pvSendCount}><Text style={styles.pvSendCountTxt}>{imgs.length}</Text></View> : null}
                  <Ionicons name="send" size={22} color="#fff" />
                </TouchableOpacity>
              </View>
            </View>
          );
        })() : null}
      </Modal>

      {/* Editor de dibujo (lapiz) */}
      {drawIdx != null && preview?.images?.[drawIdx] ? (
        <DrawEditor visible uri={preview.images[drawIdx].uri} onDone={onDraw} onCancel={() => setDrawIdx(null)} />
      ) : null}

      {/* Rejilla de adjuntar (estilo WhatsApp) */}
      <Modal visible={attachOpen} transparent animationType="slide" onRequestClose={() => setAttachOpen(false)}>
        <TouchableOpacity style={styles.attBg} activeOpacity={1} onPress={() => setAttachOpen(false)}>
          <View style={styles.attSheet}>
            <View style={styles.attHandle} />
            <View style={styles.attGrid}>
              <AttItem icon="images" bg="#7c3aed" label="Galeria" onPress={() => pick(attachImages)} />
              <AttItem icon="camera" bg="#dc2626" label="Camara" onPress={() => pick(takePhoto)} />
              <AttItem icon="document-text" bg="#2563eb" label="Documento" onPress={() => pick(attachFile)} />
              <AttItem icon="mic" bg="#16a34a" label="Audio" onPress={() => pick(startRec)} />
            </View>
          </View>
        </TouchableOpacity>
      </Modal>

      {/* Reproductor de video */}
      <Modal visible={!!videoUri} transparent onRequestClose={() => setVideoUri(null)}>
        <View style={styles.viewerBg}>
          <TouchableOpacity style={styles.viewerClose} onPress={() => setVideoUri(null)}><Ionicons name="close" size={30} color="#fff" /></TouchableOpacity>
          {videoUri ? (
            <Video source={{ uri: videoUri }} style={styles.videoPlayer} useNativeControls resizeMode={ResizeMode.CONTAIN} shouldPlay isLooping={false} />
          ) : null}
        </View>
      </Modal>

      {/* Visor de imagenes con swipe */}
      <Modal visible={!!viewer} transparent onRequestClose={() => setViewer(null)}>
        <View style={styles.viewerBg}>
          <TouchableOpacity style={styles.viewerClose} onPress={() => setViewer(null)}><Ionicons name="close" size={30} color="#fff" /></TouchableOpacity>
          <FlatList horizontal pagingEnabled showsHorizontalScrollIndicator={false}
            data={viewer?.images || []} keyExtractor={(u, i) => String(i)} initialScrollIndex={viewer?.index || 0}
            getItemLayout={(d, i) => ({ length: SCREEN_W, offset: SCREEN_W * i, index: i })}
            renderItem={({ item }) => (
              <View style={styles.viewerPage}><Image source={{ uri: item }} style={styles.viewerImg} resizeMode="contain" /></View>
            )} />
        </View>
      </Modal>

      {/* Menu de mensaje (long-press) */}
      <Modal visible={!!msgMenu} transparent animationType="fade" onRequestClose={() => setMsgMenu(null)}>
        <TouchableOpacity style={styles.menuBg} activeOpacity={1} onPress={() => setMsgMenu(null)}>
          <View style={styles.menu}>
            {msgMenu?.content ? <MenuOpt icon="copy-outline" label="Copiar" onPress={() => copyMsg(msgMenu)} /> : null}
            <MenuOpt icon="share-social-outline" label="Compartir" onPress={() => shareMsg(msgMenu)} />
            <MenuOpt icon="checkmark-circle-outline" label="Seleccionar" onPress={() => enterSelect(msgMenu)} />
            <MenuOpt icon="arrow-redo-outline" label="Reenviar" onPress={() => openForward(msgMenu)} />
            <MenuOpt icon="trash-outline" label="Eliminar para mi" color="#dc2626" onPress={() => delMine(msgMenu)} />
            {msgMenu?.can_delete_all ? <MenuOpt icon="trash-bin-outline" label="Eliminar para todos" color="#dc2626" onPress={() => delAll(msgMenu)} /> : null}
          </View>
        </TouchableOpacity>
      </Modal>

      {/* Reenviar: elegir conversacion */}
      <Modal visible={!!forwardMsg} transparent animationType="slide" onRequestClose={() => setForwardMsg(null)}>
        <View style={styles.fwBg}>
          <View style={styles.fwBox}>
            <View style={styles.fwHead}><Text style={styles.fwTitle}>Reenviar a</Text><TouchableOpacity onPress={() => setForwardMsg(null)}><Ionicons name="close" size={24} color={COLORS.textSecondary} /></TouchableOpacity></View>
            <FlatList data={convList} keyExtractor={(c) => String(c.id)} renderItem={({ item }) => (
              <TouchableOpacity style={styles.fwItem} onPress={() => doForward(item)}>
                <View style={[styles.fwAv, item.is_group && { backgroundColor: '#4f46e5' }]}><Ionicons name={item.is_group ? 'people' : 'person'} size={18} color="#fff" /></View>
                <Text style={styles.fwName}>{item.name}</Text>
              </TouchableOpacity>
            )} ListEmptyComponent={<Text style={styles.fwEmpty}>Sin conversaciones</Text>} />
          </View>
        </View>
      </Modal>
    </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function AttItem({ icon, bg, label, onPress }) {
  return (
    <TouchableOpacity style={styles.attItem} onPress={onPress}>
      <View style={[styles.attIcon, { backgroundColor: bg }]}><Ionicons name={icon} size={26} color="#fff" /></View>
      <Text style={styles.attLabel}>{label}</Text>
    </TouchableOpacity>
  );
}

function MenuOpt({ icon, label, color, onPress }) {
  return (
    <TouchableOpacity style={styles.menuItem} onPress={onPress}>
      <Ionicons name={icon} size={19} color={color || COLORS.text} />
      <Text style={[styles.menuText, color && { color }]}>{label}</Text>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.card },
  container: { flex: 1, backgroundColor: COLORS.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, backgroundColor: COLORS.card, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  headerCenter: { flex: 1 },
  headerNameRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  headerName: { fontSize: 17, fontWeight: '700', color: COLORS.text, flexShrink: 1 },
  headerHint: { fontSize: 11, color: COLORS.muted, marginTop: 1 },
  rowChecked: { backgroundColor: 'rgba(37,99,235,0.08)', borderRadius: 8 },
  blockedBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#fef2f2', paddingVertical: 8 },
  blockedTxt: { color: '#dc2626', fontSize: 13, fontWeight: '600' },
  bubbleRow: { marginBottom: 8, flexDirection: 'row', alignItems: 'flex-end', gap: 6 },
  mineRow: { justifyContent: 'flex-end' },
  theirRow: { justifyContent: 'flex-start' },
  senderAv: { width: 26, height: 26, borderRadius: 13 },
  senderAvPh: { width: 26, height: 26, borderRadius: 13, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  senderAvTxt: { fontSize: 11, fontWeight: '700', color: COLORS.primary },
  bubble: { maxWidth: '76%', borderRadius: 14, paddingHorizontal: 12, paddingVertical: 8 },
  audioBubble: { maxWidth: '94%', paddingHorizontal: 10 },
  imgBubble: { padding: 3 },
  videoBox: { width: 200, height: 200, borderRadius: 10, backgroundColor: '#0f172a', alignItems: 'center', justifyContent: 'center' },
  playCircle: { width: 52, height: 52, borderRadius: 26, backgroundColor: 'rgba(0,0,0,0.55)', alignItems: 'center', justifyContent: 'center' },
  pvVideo: { backgroundColor: '#0f172a', alignItems: 'center', justifyContent: 'center' },
  pvAddMore: { width: 92, height: 280, borderRadius: 12, borderWidth: 2, borderColor: COLORS.border, borderStyle: 'dashed', alignItems: 'center', justifyContent: 'center', gap: 4 },
  pvAddTxt: { fontSize: 12, color: COLORS.primary, fontWeight: '600' },
  // Vista previa pantalla completa
  pvFull: { flex: 1, backgroundColor: '#000' },
  pvTopBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 18, paddingTop: 44, paddingBottom: 10, position: 'absolute', top: 0, left: 0, right: 0, zIndex: 2, backgroundColor: 'rgba(0,0,0,0.28)' },
  pvMain: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: '#000' },
  pvMainImg: { width: SCREEN_W, height: '100%' },
  pvMainVideo: { width: SCREEN_W, height: '70%', backgroundColor: '#000', alignItems: 'center', justifyContent: 'center' },
  pvStrip: { flexGrow: 0, paddingVertical: 8 },
  pvThumb: { width: 52, height: 52, borderRadius: 8, overflow: 'hidden', borderWidth: 2, borderColor: 'transparent' },
  pvThumbSel: { borderColor: '#fff' },
  pvThumbImg: { width: '100%', height: '100%', backgroundColor: '#333' },
  pvThumbPlay: { position: 'absolute', alignSelf: 'center', top: 18 },
  pvThumbDel: { position: 'absolute', top: 1, right: 1, backgroundColor: 'rgba(0,0,0,0.6)', borderRadius: 9, padding: 2 },
  pvAddTile: { width: 52, height: 52, borderRadius: 8, borderWidth: 2, borderColor: 'rgba(255,255,255,0.4)', borderStyle: 'dashed', alignItems: 'center', justifyContent: 'center' },
  pvCommentBar: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, padding: 10, paddingBottom: 22, backgroundColor: '#111827' },
  pvCommentInput: { flex: 1, maxHeight: 100, backgroundColor: '#1f2937', borderRadius: 22, paddingHorizontal: 16, paddingVertical: 11, fontSize: 15, color: '#fff' },
  pvSendBtn: { minWidth: 48, height: 48, borderRadius: 24, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 4, paddingHorizontal: 12 },
  pvSendCount: { backgroundColor: 'rgba(255,255,255,0.3)', borderRadius: 9, minWidth: 18, height: 18, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4 },
  pvSendCountTxt: { color: '#fff', fontWeight: '800', fontSize: 11 },
  pvDocFull: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 30 },
  pvDocNameW: { fontSize: 18, fontWeight: '700', color: '#fff', textAlign: 'center', marginTop: 10 },
  pvDocTypeW: { fontSize: 14, color: 'rgba(255,255,255,0.7)' },
  pvDocView: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 22, backgroundColor: COLORS.primary, paddingHorizontal: 20, paddingVertical: 12, borderRadius: 24 },
  pvDocViewTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
  mine: { backgroundColor: COLORS.primary, borderBottomRightRadius: 4 },
  their: { backgroundColor: COLORS.card, borderWidth: 1, borderColor: COLORS.border, borderBottomLeftRadius: 4 },
  msgText: { fontSize: 15, color: COLORS.text },
  img: { width: 200, height: 200, borderRadius: 10, marginBottom: 4 },
  album: { width: 204, flexDirection: 'row', flexWrap: 'wrap', gap: 2, marginBottom: 4 },
  albumCell: { width: 100, height: 100, borderRadius: 6, overflow: 'hidden' },
  albumImg: { width: '100%', height: '100%' },
  albumMore: { ...StyleSheet.absoluteFillObject, backgroundColor: 'rgba(0,0,0,0.5)', alignItems: 'center', justifyContent: 'center' },
  albumMoreTxt: { color: '#fff', fontSize: 22, fontWeight: '800' },
  audioRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 2, width: 210 },
  delBubble: { flexDirection: 'row', alignItems: 'center', gap: 6, opacity: 0.85 },
  delText: { fontSize: 14, fontStyle: 'italic', color: COLORS.muted },
  fileCard: { flexDirection: 'row', alignItems: 'center', gap: 10, width: 220, paddingVertical: 2 },
  fileIcon: { width: 42, height: 42, borderRadius: 8, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  fileName: { fontSize: 14, fontWeight: '600', color: COLORS.text },
  fileType: { fontSize: 11, color: COLORS.textSecondary, marginTop: 2 },
  rateBtn: { width: 38, alignItems: 'center', backgroundColor: '#e2e8f0', borderRadius: 12, paddingVertical: 3 },
  rateText: { fontSize: 12, fontWeight: '800', color: COLORS.text },
  waveStatic: { flexDirection: 'row', alignItems: 'center', gap: 2, height: 30, position: 'relative' },
  waveStaticBar: { width: 2.5, borderRadius: 2 },
  seekDot: { position: 'absolute', top: 9, width: 12, height: 12, borderRadius: 6, borderWidth: 2, borderColor: '#fff' },
  audioWrap: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  audioMid: { justifyContent: 'center' },
  audioTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  audioBottom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 2, paddingLeft: 38 },
  audioDur: { fontSize: 11, color: COLORS.textSecondary },
  audioTime: { fontSize: 10, color: COLORS.muted },
  audioAvImg: { width: 48, height: 48, borderRadius: 24 },
  audioAvPh: { width: 48, height: 48, borderRadius: 24, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center' },
  time: { fontSize: 10, color: COLORS.muted, marginTop: 4, alignSelf: 'flex-end' },
  emojiPanel: { flexDirection: 'row', flexWrap: 'wrap', padding: 6, backgroundColor: COLORS.card, borderTopWidth: 1, borderTopColor: COLORS.border, maxHeight: 200 },
  emojiBtn: { width: `${100 / 8}%`, alignItems: 'center', paddingVertical: 6 },
  emoji: { fontSize: 26 },
  inputBar: { flexDirection: 'row', alignItems: 'flex-end', gap: 4, padding: 8, paddingBottom: 10, backgroundColor: COLORS.card, borderTopWidth: 1, borderTopColor: COLORS.border },
  iconBtn: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  input: { flex: 1, maxHeight: 110, borderWidth: 1, borderColor: COLORS.border, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, fontSize: 16, color: COLORS.text, backgroundColor: COLORS.background },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  recBox: { backgroundColor: COLORS.card, borderTopWidth: 1, borderTopColor: COLORS.border, paddingTop: 10, paddingBottom: 14, paddingHorizontal: 16 },
  recTop: { flexDirection: 'row', alignItems: 'center', gap: 14, height: 34, marginBottom: 12 },
  recTimer: { fontSize: 18, fontWeight: '700', color: COLORS.text, minWidth: 52 },
  recWaveWrap: { flex: 1, height: 30, overflow: 'hidden', justifyContent: 'center' },
  recWaveRow: { flexDirection: 'row', alignItems: 'center', gap: 3 },
  recBar: { width: 3, borderRadius: 2, backgroundColor: COLORS.muted },
  recBottom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  recBtn: { width: 52, height: 52, alignItems: 'center', justifyContent: 'center' },
  recBigSend: { width: 58, height: 58, borderRadius: 29, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  viewerBg: { flex: 1, backgroundColor: '#000' },
  viewerClose: { position: 'absolute', top: 44, right: 18, zIndex: 2, padding: 6 },
  viewerPage: { width: SCREEN_W, flex: 1, alignItems: 'center', justifyContent: 'center' },
  viewerImg: { width: SCREEN_W, height: '80%' },
  videoPlayer: { width: SCREEN_W, height: '70%', alignSelf: 'center', marginTop: '20%' },
  menuBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.3)', justifyContent: 'center', alignItems: 'center', padding: 40 },
  menu: { backgroundColor: '#fff', borderRadius: 14, paddingVertical: 6, minWidth: 240, shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 8 },
  menuItem: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingHorizontal: 18, paddingVertical: 14 },
  menuText: { fontSize: 15, color: COLORS.text },
  fwBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  fwBox: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, height: '60%' },
  fwHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  fwTitle: { fontSize: 18, fontWeight: '700', color: COLORS.text },
  fwItem: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: COLORS.border },
  fwAv: { width: 40, height: 40, borderRadius: 20, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
  fwName: { fontSize: 15, fontWeight: '600', color: COLORS.text },
  fwEmpty: { color: COLORS.muted, textAlign: 'center', marginTop: 24 },
  attBg: { flex: 1, backgroundColor: 'transparent', justifyContent: 'flex-end' },
  attSheet: { backgroundColor: '#fff', borderTopLeftRadius: 22, borderTopRightRadius: 22, paddingTop: 10, paddingBottom: 28, paddingHorizontal: 16 },
  attHandle: { width: 40, height: 4, borderRadius: 2, backgroundColor: COLORS.border, alignSelf: 'center', marginBottom: 18 },
  attGrid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-around', rowGap: 18 },
  attItem: { alignItems: 'center', width: '22%', gap: 8 },
  attIcon: { width: 58, height: 58, borderRadius: 29, alignItems: 'center', justifyContent: 'center' },
  attLabel: { fontSize: 12.5, color: COLORS.text, fontWeight: '500' },
  pvBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.15)', justifyContent: 'flex-end' },
  pvSheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, paddingTop: 12, paddingBottom: 16 },
  pvTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, marginBottom: 10 },
  pvCount: { fontSize: 14, fontWeight: '700', color: COLORS.text },
  pvCell: { width: 92, height: 92 },
  pvImg: { width: 92, height: 92, borderRadius: 10, backgroundColor: COLORS.border },
  pvEdit: { position: 'absolute', left: 5, bottom: 5, backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 11, padding: 4 },
  pvDel: { position: 'absolute', left: 8, top: 8, backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 13, padding: 4 },
  pvBar: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, paddingHorizontal: 12, paddingTop: 12 },
  pvInput: { flex: 1, maxHeight: 100, borderWidth: 1, borderColor: COLORS.border, backgroundColor: COLORS.background, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 10, fontSize: 15, color: COLORS.text },
  pvBg2: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  pvSheet2: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, paddingTop: 12, paddingBottom: 16 },
  pvCellBig: { width: 220, height: 280 },
  pvImgBig: { width: 220, height: 280, borderRadius: 12, backgroundColor: COLORS.border },
  pvPencil: { position: 'absolute', right: 8, top: 8, backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 16, padding: 7 },
  pvDoc: { alignItems: 'center', paddingVertical: 26, paddingHorizontal: 20 },
  pvDocIcon: { width: 80, height: 80, borderRadius: 16, backgroundColor: COLORS.primaryLight, alignItems: 'center', justifyContent: 'center', marginBottom: 14 },
  pvDocName: { fontSize: 16, fontWeight: '700', color: COLORS.text, textAlign: 'center' },
  pvDocType: { fontSize: 13, color: COLORS.textSecondary, marginTop: 4 },
});
