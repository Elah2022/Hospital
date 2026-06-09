import { useEffect, useRef } from 'react';
import { Alert, Vibration, AppState } from 'react-native';
import { Audio } from 'expo-av';
import api from '../services/api';

const ALARM = require('../../assets/alarm.wav');
const POLL_MS = 8000;
const VIBRATION = [0, 700, 300, 700, 300, 700, 300, 700];

// Vigila crisis de pacientes asignados y avisa de forma notable (sonido + vibracion + alerta).
export default function CrisisWatcher() {
  const seen = useRef(new Set());      // ids ya alertados
  const soundRef = useRef(null);
  const alerting = useRef(false);
  const started = useRef(false);

  const stopAlarm = async () => {
    Vibration.cancel();
    alerting.current = false;
    try { if (soundRef.current) { await soundRef.current.stopAsync(); await soundRef.current.unloadAsync(); soundRef.current = null; } } catch (e) {}
  };

  const fireAlarm = async (crisis) => {
    if (alerting.current) return;
    alerting.current = true;
    Vibration.vibrate(VIBRATION, true); // repetir hasta cancelar
    try {
      await Audio.setAudioModeAsync({ playsInSilentModeIOS: true });
      const { sound } = await Audio.Sound.createAsync(ALARM, { shouldPlay: true, isLooping: true, volume: 1.0 });
      soundRef.current = sound;
    } catch (e) {}
    const nombre = `${crisis.nombre || ''} ${crisis.apellido || ''}`.trim();
    const ubic = [
      crisis.departamento,
      crisis.piso != null ? `Piso ${crisis.piso}` : null,
      crisis.habitacion ? `Hab. ${crisis.habitacion}` : null,
      crisis.cama != null ? `Cama ${crisis.cama}` : null,
    ].filter(Boolean).join('  ·  ');
    Alert.alert(
      '🚨 PACIENTE EN CRISIS',
      `${nombre}${ubic ? `\n${ubic}` : ''}\n\n${crisis.mensaje || 'Atiende de inmediato.'}`,
      [{ text: 'Entendido', onPress: stopAlarm }],
      { cancelable: false, onDismiss: stopAlarm },
    );
  };

  const poll = async () => {
    try {
      const data = await api.getNurseCrisis();
      const crises = data?.crises || [];
      // Primera carga: marca las existentes como vistas (no alarmar por crisis viejas)
      if (!started.current) {
        crises.forEach((c) => seen.current.add(c.id));
        started.current = true;
        return;
      }
      const nueva = crises.find((c) => !seen.current.has(c.id));
      if (nueva) { seen.current.add(nueva.id); fireAlarm(nueva); }
    } catch (e) {}
  };

  useEffect(() => {
    poll();
    const t = setInterval(poll, POLL_MS);
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') poll(); });
    return () => { clearInterval(t); sub.remove(); stopAlarm(); };
  }, []);

  return null;
}
