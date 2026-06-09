import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, Modal } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../constants/theme';

const DOW = ['L', 'M', 'X', 'J', 'V', 'S', 'D'];
const MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];

function pad(n) { return String(n).padStart(2, '0'); }

export default function DatePickerModal({ visible, value, onSelect, onClose }) {
  const init = value ? new Date(value + 'T00:00:00') : new Date();
  const [view, setView] = useState({ y: init.getFullYear(), m: init.getMonth() });

  const first = new Date(view.y, view.m, 1);
  let startDow = first.getDay(); // 0=Dom
  startDow = startDow === 0 ? 6 : startDow - 1; // Lunes primero
  const daysInMonth = new Date(view.y, view.m + 1, 0).getDate();

  const cells = [];
  for (let i = 0; i < startDow; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  const prev = () => setView((v) => (v.m === 0 ? { y: v.y - 1, m: 11 } : { y: v.y, m: v.m - 1 }));
  const next = () => setView((v) => (v.m === 11 ? { y: v.y + 1, m: 0 } : { y: v.y, m: v.m + 1 }));

  const today = new Date();
  const isToday = (d) => view.y === today.getFullYear() && view.m === today.getMonth() && d === today.getDate();
  const selected = value ? new Date(value + 'T00:00:00') : null;
  const isSel = (d) => selected && view.y === selected.getFullYear() && view.m === selected.getMonth() && d === selected.getDate();

  const pick = (d) => { onSelect(`${view.y}-${pad(view.m + 1)}-${pad(d)}`); onClose(); };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <TouchableOpacity style={styles.bg} activeOpacity={1} onPress={onClose}>
        <View style={styles.box}>
          <View style={styles.header}>
            <TouchableOpacity onPress={prev} style={styles.nav}><Ionicons name="chevron-back" size={20} color={COLORS.text} /></TouchableOpacity>
            <Text style={styles.title}>{MESES[view.m]} {view.y}</Text>
            <TouchableOpacity onPress={next} style={styles.nav}><Ionicons name="chevron-forward" size={20} color={COLORS.text} /></TouchableOpacity>
          </View>
          <View style={styles.dowRow}>
            {DOW.map((d, i) => <Text key={i} style={styles.dow}>{d}</Text>)}
          </View>
          <View style={styles.grid}>
            {cells.map((d, i) => (
              <View key={i} style={styles.cell}>
                {d ? (
                  <TouchableOpacity style={[styles.day, isSel(d) && styles.daySel, !isSel(d) && isToday(d) && styles.dayToday]} onPress={() => pick(d)}>
                    <Text style={[styles.dayText, isSel(d) && styles.dayTextSel]}>{d}</Text>
                  </TouchableOpacity>
                ) : <View style={styles.day} />}
              </View>
            ))}
          </View>
        </View>
      </TouchableOpacity>
    </Modal>
  );
}

const styles = StyleSheet.create({
  bg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', alignItems: 'center', justifyContent: 'center', padding: 24 },
  box: { backgroundColor: '#fff', borderRadius: 16, padding: 16, width: '100%', maxWidth: 360 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 },
  nav: { padding: 6 },
  title: { fontSize: 16, fontWeight: '800', color: COLORS.text },
  dowRow: { flexDirection: 'row', marginBottom: 4 },
  dow: { flex: 1, textAlign: 'center', fontSize: 12, fontWeight: '700', color: COLORS.textSecondary },
  grid: { flexDirection: 'row', flexWrap: 'wrap' },
  cell: { width: `${100 / 7}%`, alignItems: 'center', justifyContent: 'center', paddingVertical: 2 },
  day: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center' },
  daySel: { backgroundColor: COLORS.primary },
  dayToday: { borderWidth: 1, borderColor: COLORS.primary },
  dayText: { fontSize: 14, color: COLORS.text },
  dayTextSel: { color: '#fff', fontWeight: '700' },
});
