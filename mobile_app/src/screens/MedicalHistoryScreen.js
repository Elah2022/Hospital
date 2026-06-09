import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

export default function MedicalHistoryScreen({ navigation }) {
  const [history, setHistory] = useState([]);
  const [surgeries, setSurgeries] = useState([]);
  const [clinicalNotes, setClinicalNotes] = useState([]);
  const [tab, setTab] = useState('consultas'); // consultas | cirugias | notas
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadHistory = async () => {
    try {
      const data = await api.getMedicalHistory();
      setHistory(data.history || []);
      setSurgeries(data.surgeries || []);
      setClinicalNotes(data.clinical_notes || []);
    } catch (error) {
      console.error('Error loading history:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadHistory();
  }, []);

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleDateString('es', {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  };

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Historia Clínica</Text>
        <Text style={styles.headerSubtitle}>Registro de tus consultas médicas</Text>
      </View>

      <View style={styles.tabsContainer}>
        {[
          { key: 'consultas', label: 'Consultas', icon: 'document-text-outline', n: history.length },
          { key: 'cirugias', label: 'Cirugías', icon: 'medkit-outline', n: surgeries.length },
          { key: 'notas', label: 'Notas', icon: 'create-outline', n: clinicalNotes.length },
        ].map((t) => (
          <TouchableOpacity key={t.key} style={[styles.mainTab, tab === t.key && styles.mainTabActive]} onPress={() => setTab(t.key)}>
            <Ionicons name={t.icon} size={18} color={tab === t.key ? COLORS.primary : COLORS.textSecondary} />
            <Text style={[styles.mainTabText, tab === t.key && styles.mainTabTextActive]}>{t.label} ({t.n})</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        {tab === 'consultas' && (history.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="document-text-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>Sin consultas</Text>
            <Text style={styles.emptyText}>Aquí aparecerán tus consultas médicas.</Text>
          </View>
        ) : (
          history.map((item, index) => (
            <View key={item.id || index} style={styles.historyCard}>
              <View style={styles.cardHeader}>
                <View style={styles.dateContainer}>
                  <Ionicons name="calendar" size={16} color={COLORS.primary} />
                  <Text style={styles.dateText}>{formatDate(item.date)}</Text>
                </View>
                <View style={styles.statusBadge}>
                  <Text style={styles.statusText}>{item.status || 'Atendida'}</Text>
                </View>
              </View>

              <View style={styles.cardBody}>
                <View style={styles.infoRow}>
                  <Ionicons name="person" size={18} color={COLORS.textSecondary} />
                  <Text style={styles.doctorName}>Dr. {item.doctor_name}</Text>
                </View>
                <View style={styles.infoRow}>
                  <Ionicons name="medical" size={18} color={COLORS.textSecondary} />
                  <Text style={styles.specialtyText}>{item.specialty || 'Consulta General'}</Text>
                </View>

                {item.reason && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Motivo de consulta</Text>
                    <Text style={styles.sectionText}>{item.reason}</Text>
                  </View>
                )}

                {item.symptoms && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Síntomas</Text>
                    <Text style={styles.sectionText}>{item.symptoms}</Text>
                  </View>
                )}

                {item.physical_exam && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Examen físico</Text>
                    <Text style={styles.sectionText}>{item.physical_exam}</Text>
                  </View>
                )}

                {item.diagnosis && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Diagnóstico</Text>
                    <Text style={styles.sectionText}>{item.diagnosis}</Text>
                  </View>
                )}

                {item.treatment && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Tratamiento</Text>
                    <Text style={styles.sectionText}>{item.treatment}</Text>
                  </View>
                )}

                {item.notes && (
                  <View style={styles.section}>
                    <Text style={styles.sectionTitle}>Notas</Text>
                    <Text style={styles.sectionText}>{item.notes}</Text>
                  </View>
                )}

                {item.vitals && (
                  <View style={styles.vitalsContainer}>
                    <Text style={styles.sectionTitle}>Signos Vitales</Text>
                    <View style={styles.vitalsGrid}>
                      {item.vitals.blood_pressure && (
                        <View style={styles.vitalItem}>
                          <Ionicons name="heart" size={16} color={COLORS.danger} />
                          <Text style={styles.vitalLabel}>Presión</Text>
                          <Text style={styles.vitalValue}>{item.vitals.blood_pressure}</Text>
                        </View>
                      )}
                      {item.vitals.temperature && (
                        <View style={styles.vitalItem}>
                          <Ionicons name="thermometer" size={16} color={COLORS.warning} />
                          <Text style={styles.vitalLabel}>Temp.</Text>
                          <Text style={styles.vitalValue}>{item.vitals.temperature}°C</Text>
                        </View>
                      )}
                      {item.vitals.weight && (
                        <View style={styles.vitalItem}>
                          <Ionicons name="fitness" size={16} color={COLORS.success} />
                          <Text style={styles.vitalLabel}>Peso</Text>
                          <Text style={styles.vitalValue}>{item.vitals.weight} kg</Text>
                        </View>
                      )}
                    </View>
                  </View>
                )}
              </View>
            </View>
          ))
        ))}

        {tab === 'cirugias' && (surgeries.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="medkit-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>Sin cirugías</Text>
            <Text style={styles.emptyText}>Aquí aparecerán tus cirugías.</Text>
          </View>
        ) : (
          <>
            {surgeries.map((s, i) => (
              <View key={s.id || i} style={styles.historyCard}>
                <View style={styles.cardHeader}>
                  <View style={styles.dateContainer}>
                    <Ionicons name="calendar" size={16} color={COLORS.primary} />
                    <Text style={styles.dateText}>{formatDate(s.date)}</Text>
                  </View>
                  <View style={styles.statusBadge}><Text style={styles.statusText}>{s.status}</Text></View>
                </View>
                <View style={styles.cardBody}>
                  <View style={styles.infoRow}>
                    <Ionicons name="medkit" size={18} color={COLORS.textSecondary} />
                    <Text style={styles.doctorName}>{s.procedure}</Text>
                  </View>
                  {s.surgeon ? (
                    <View style={styles.infoRow}>
                      <Ionicons name="person" size={18} color={COLORS.textSecondary} />
                      <Text style={styles.specialtyText}>Dr. {s.surgeon}</Text>
                    </View>
                  ) : null}
                  {s.diagnosis ? (
                    <View style={styles.section}>
                      <Text style={styles.sectionTitle}>Diagnóstico</Text>
                      <Text style={styles.sectionText}>{s.diagnosis}</Text>
                    </View>
                  ) : null}
                  {s.preop_notes ? (
                    <View style={styles.section}><Text style={styles.sectionTitle}>Notas preoperatorias</Text><Text style={styles.sectionText}>{s.preop_notes}</Text></View>
                  ) : null}
                  {s.intraop_notes ? (
                    <View style={styles.section}><Text style={styles.sectionTitle}>Notas intraoperatorias</Text><Text style={styles.sectionText}>{s.intraop_notes}</Text></View>
                  ) : null}
                  {s.anesthesia_notes ? (
                    <View style={styles.section}><Text style={styles.sectionTitle}>Notas de anestesia</Text><Text style={styles.sectionText}>{s.anesthesia_notes}</Text></View>
                  ) : null}
                  {s.postop_notes ? (
                    <View style={styles.section}><Text style={styles.sectionTitle}>Notas postoperatorias</Text><Text style={styles.sectionText}>{s.postop_notes}</Text></View>
                  ) : null}
                  {s.complications ? (
                    <View style={styles.section}><Text style={[styles.sectionTitle, { color: '#dc2626' }]}>Complicaciones</Text><Text style={styles.sectionText}>{s.complications}</Text></View>
                  ) : null}
                </View>
              </View>
            ))}
          </>
        ))}

        {tab === 'notas' && (clinicalNotes.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="create-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>Sin notas</Text>
            <Text style={styles.emptyText}>Aquí aparecerán las notas clínicas de tus médicos.</Text>
          </View>
        ) : (
          <>
            {clinicalNotes.map((n, i) => (
              <View key={n.id || i} style={styles.historyCard}>
                <View style={styles.cardHeader}>
                  <View style={styles.dateContainer}>
                    <Ionicons name="calendar" size={16} color={COLORS.primary} />
                    <Text style={styles.dateText}>{formatDate(n.date)}</Text>
                  </View>
                  <View style={styles.statusBadge}><Text style={styles.statusText}>{n.type}</Text></View>
                </View>
                <View style={styles.cardBody}>
                  {n.doctor ? (
                    <View style={styles.infoRow}>
                      <Ionicons name="person" size={18} color={COLORS.textSecondary} />
                      <Text style={styles.specialtyText}>Dr. {n.doctor}</Text>
                    </View>
                  ) : null}
                  <Text style={styles.sectionText}>{n.content}</Text>
                </View>
              </View>
            ))}
          </>
        ))}

        <View style={{ height: SIZES.xxl }} />
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: COLORS.background,
  },
  header: {
    padding: SIZES.md,
    paddingTop: SIZES.xxl + SIZES.sm,
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  headerTitle: {
    fontSize: SIZES.fontXl,
    fontWeight: '700',
    color: COLORS.text,
  },
  headerSubtitle: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginTop: 4,
  },
  content: {
    flex: 1,
    padding: SIZES.md,
  },
  groupTitle: { fontSize: SIZES.fontLg, fontWeight: '800', color: COLORS.text, marginTop: SIZES.md, marginBottom: SIZES.sm },
  tabsContainer: { flexDirection: 'row', backgroundColor: COLORS.white, paddingHorizontal: SIZES.sm, paddingBottom: SIZES.sm, borderBottomWidth: 1, borderBottomColor: COLORS.border, gap: 6 },
  mainTab: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 4, paddingVertical: SIZES.sm, borderRadius: SIZES.radius, backgroundColor: COLORS.background },
  mainTabActive: { backgroundColor: COLORS.primaryLight },
  mainTabText: { fontSize: 12, color: COLORS.textSecondary, fontWeight: '600' },
  mainTabTextActive: { color: COLORS.primary },
  emptyState: {
    alignItems: 'center',
    paddingVertical: SIZES.xxl * 2,
  },
  emptyTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '600',
    color: COLORS.text,
    marginTop: SIZES.md,
  },
  emptyText: {
    fontSize: SIZES.fontSm,
    color: COLORS.muted,
    textAlign: 'center',
    marginTop: SIZES.sm,
    paddingHorizontal: SIZES.xl,
  },
  historyCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    marginBottom: SIZES.md,
    overflow: 'hidden',
    ...SHADOWS.small,
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: SIZES.md,
    backgroundColor: COLORS.primaryLight,
  },
  dateContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.xs,
  },
  dateText: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.primary,
  },
  statusBadge: {
    backgroundColor: COLORS.primary + '20',
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  statusText: {
    fontSize: SIZES.fontXs,
    fontWeight: '600',
    color: COLORS.primary,
  },
  cardBody: {
    padding: SIZES.md,
  },
  infoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.sm,
    marginBottom: SIZES.xs,
  },
  doctorName: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  specialtyText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  section: {
    marginTop: SIZES.md,
    paddingTop: SIZES.md,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  sectionTitle: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.primary,
    marginBottom: SIZES.xs,
  },
  sectionText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    lineHeight: 20,
  },
  vitalsContainer: {
    marginTop: SIZES.md,
    paddingTop: SIZES.md,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  vitalsGrid: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    marginTop: SIZES.sm,
  },
  vitalItem: {
    alignItems: 'center',
  },
  vitalLabel: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
    marginTop: 4,
  },
  vitalValue: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.text,
  },
});
