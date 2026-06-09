import React, { useState, useRef } from 'react';
import { View, Image, StyleSheet, TouchableOpacity, PanResponder, Dimensions, Modal } from 'react-native';
import { captureRef } from 'react-native-view-shot';
import Svg, { Path } from 'react-native-svg';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../constants/theme';

const COLORS_PALETTE = ['#ffffff', '#000000', '#ef4444', '#f59e0b', '#22c55e', '#2563eb', '#a855f7'];
const { width: W, height: H } = Dimensions.get('window');

export default function DrawEditor({ visible, uri, onDone, onCancel }) {
  const [paths, setPaths] = useState([]);       // [{ d, color }]
  const [current, setCurrent] = useState('');
  const [color, setColor] = useState('#ef4444');
  const shotRef = useRef(null);
  const colorRef = useRef(color);
  colorRef.current = color;

  const pan = useRef(PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: () => true,
    onPanResponderGrant: (e) => { const { locationX, locationY } = e.nativeEvent; setCurrent(`M${locationX.toFixed(0)},${locationY.toFixed(0)}`); },
    onPanResponderMove: (e) => { const { locationX, locationY } = e.nativeEvent; setCurrent((c) => `${c} L${locationX.toFixed(0)},${locationY.toFixed(0)}`); },
    onPanResponderRelease: () => {
      setCurrent((c) => { if (c) setPaths((p) => [...p, { d: c, color: colorRef.current }]); return ''; });
    },
  })).current;

  const undo = () => setPaths((p) => p.slice(0, -1));

  const done = async () => {
    try {
      const out = await captureRef(shotRef, { format: 'jpg', quality: 0.7 });
      onDone(out);
    } catch (e) { onDone(uri); }
  };

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onCancel}>
      <View style={styles.container}>
        <View style={styles.top}>
          <TouchableOpacity onPress={onCancel}><Ionicons name="close" size={26} color="#fff" /></TouchableOpacity>
          <TouchableOpacity onPress={undo}><Ionicons name="arrow-undo" size={24} color="#fff" /></TouchableOpacity>
        </View>

        <View style={styles.canvasWrap} ref={shotRef} collapsable={false}>
          <Image source={{ uri }} style={styles.img} resizeMode="contain" />
          <View style={StyleSheet.absoluteFill} {...pan.panHandlers}>
            <Svg style={StyleSheet.absoluteFill}>
              {paths.map((p, i) => <Path key={i} d={p.d} stroke={p.color} strokeWidth={4} fill="none" strokeLinecap="round" strokeLinejoin="round" />)}
              {current ? <Path d={current} stroke={color} strokeWidth={4} fill="none" strokeLinecap="round" strokeLinejoin="round" /> : null}
            </Svg>
          </View>
        </View>

        <View style={styles.bottom}>
          <View style={styles.palette}>
            {COLORS_PALETTE.map((c) => (
              <TouchableOpacity key={c} style={[styles.swatch, { backgroundColor: c }, color === c && styles.swatchSel]} onPress={() => setColor(c)} />
            ))}
          </View>
          <TouchableOpacity style={styles.doneBtn} onPress={done}><Ionicons name="checkmark" size={24} color="#fff" /></TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#000' },
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 18, paddingTop: 44, paddingBottom: 8 },
  canvasWrap: { flex: 1, backgroundColor: '#000' },
  img: { width: '100%', height: '100%' },
  bottom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 16, paddingBottom: 28 },
  palette: { flexDirection: 'row', gap: 10, flex: 1, flexWrap: 'wrap' },
  swatch: { width: 28, height: 28, borderRadius: 14, borderWidth: 2, borderColor: 'rgba(255,255,255,0.4)' },
  swatchSel: { borderColor: '#fff', borderWidth: 3 },
  doneBtn: { width: 52, height: 52, borderRadius: 26, backgroundColor: COLORS.primary, alignItems: 'center', justifyContent: 'center' },
});
