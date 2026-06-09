import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Swipeable } from 'react-native-gesture-handler';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

const ROUTE_ICONS = {
  ORAL: 'medical',
  TOPICAL: 'bandage',
  INJECTION: 'fitness',
  INHALATION: 'cloudy',
  SUBLINGUAL: 'ellipse',
  DEFAULT: 'medkit',
};

export default function MedicationsScreen({ navigation }) {
  const [prescriptions, setPrescriptions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState('claim'); // 'claim' (por reclamar), 'active', 'all'

  const loadPrescriptions = async () => {
    try {
      const data = await api.getPrescriptions();
      setPrescriptions(data.prescriptions || []);
    } catch (error) {
      console.error('Error loading prescriptions:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadPrescriptions();
  }, []);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadPrescriptions();
  }, []);

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleDateString('es', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  };

  // Filter medications based on active status
  const getFilteredMedications = () => {
    let allMeds = [];
    prescriptions.forEach(rx => {
      rx.medications.forEach(med => {
        allMeds.push({
          ...med,
          prescription_id: rx.id,
          prescription_number: rx.prescription_number,
          prescription_date: rx.date,
          doctor_name: rx.doctor_name,
          expiration_date: rx.expiration_date,
        });
      });
    });

    if (filter === 'claim') {
      return allMeds.filter(med => med.claimable);
    } else if (filter === 'active') {
      return allMeds.filter(med => med.is_active);
    }
    return allMeds;
  };

  const removeOne = (med) => {
    if (med.claimable) {
      Alert.alert('No disponible', 'No puedes quitar una receta que aún no has reclamado en farmacia.');
      return;
    }
    const rxId = med.prescription_id;
    Alert.alert('Quitar receta', '¿Quitar esta receta de tu lista? (No la elimina del hospital)', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Quitar', style: 'destructive', onPress: async () => {
        setPrescriptions((arr) => arr.filter((rx) => rx.id !== rxId));
        try { await api.hidePrescription(rxId); } catch (e) { loadPrescriptions(); }
      } },
    ]);
  };

  const clearAll = () => {
    const removable = prescriptions.filter((rx) => !rx.claimable);
    if (removable.length === 0) {
      Alert.alert('Nada que vaciar', 'Solo puedes quitar recetas ya reclamadas o vencidas. Las pendientes por reclamar se mantienen.');
      return;
    }
    Alert.alert('Vaciar medicamentos', 'Se quitarán las recetas ya reclamadas/vencidas de tu lista. (No se eliminan del hospital)', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Vaciar', style: 'destructive', onPress: async () => {
        setPrescriptions((arr) => arr.filter((rx) => rx.claimable));
        try { await api.clearPrescriptions(); } catch (e) { loadPrescriptions(); }
      } },
    ]);
  };

  const filteredMeds = getFilteredMedications();

  // Recetas por reclamar (no dispensadas)
  const unclaimedCount = prescriptions.filter((rx) => rx.claimable).length;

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
        <TouchableOpacity onPress={() => navigation.goBack()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <View style={styles.headerContent}>
          <Text style={styles.headerTitle}>Mis Medicamentos</Text>
          <Text style={styles.headerSubtitle}>Recetas y tratamientos</Text>
        </View>
        {prescriptions.length > 0 && (
          <TouchableOpacity onPress={clearAll} style={styles.backButton}>
            <Ionicons name="trash-outline" size={22} color="#dc2626" />
          </TouchableOpacity>
        )}
      </View>

      {/* Alert por reclamar */}
      {unclaimedCount > 0 && (
        <TouchableOpacity
          style={styles.alertBanner}
          onPress={() => setFilter('claim')}
        >
          <Ionicons name="alert-circle" size={24} color={COLORS.white} />
          <View style={styles.alertContent}>
            <Text style={styles.alertTitle}>Recetas por reclamar</Text>
            <Text style={styles.alertText}>
              Tienes {unclaimedCount} receta{unclaimedCount > 1 ? 's' : ''} pendiente{unclaimedCount > 1 ? 's' : ''} en farmacia
            </Text>
          </View>
          <Ionicons name="chevron-forward" size={20} color={COLORS.white} />
        </TouchableOpacity>
      )}

      {/* Filters */}
      <View style={styles.filterContainer}>
        <TouchableOpacity
          style={[styles.filterButton, filter === 'claim' && styles.filterButtonActive]}
          onPress={() => setFilter('claim')}
        >
          <Text style={[styles.filterText, filter === 'claim' && styles.filterTextActive]}>
            Por Reclamar
          </Text>
          {unclaimedCount > 0 && (
            <View style={styles.badge}>
              <Text style={styles.badgeText}>{unclaimedCount}</Text>
            </View>
          )}
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.filterButton, filter === 'active' && styles.filterButtonActive]}
          onPress={() => setFilter('active')}
        >
          <Text style={[styles.filterText, filter === 'active' && styles.filterTextActive]}>
            Activos
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.filterButton, filter === 'all' && styles.filterButtonActive]}
          onPress={() => setFilter('all')}
        >
          <Text style={[styles.filterText, filter === 'all' && styles.filterTextActive]}>
            Todos
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        {filteredMeds.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="medkit-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>Sin medicamentos</Text>
            <Text style={styles.emptyText}>
              {filter === 'active'
                ? 'No tienes medicamentos activos (reclamados en farmacia).'
                : filter === 'claim'
                ? 'No tienes recetas pendientes por reclamar.'
                : 'No tienes medicamentos registrados.'
              }
            </Text>
          </View>
        ) : (
          filteredMeds.map((med, index) => (
            <Swipeable
              key={`${med.id}-${index}`}
              overshootRight={false}
              renderRightActions={med.claimable ? undefined : () => (
                <TouchableOpacity style={styles.swipeDelete} onPress={() => removeOne(med)}>
                  <Ionicons name="trash" size={22} color="#fff" />
                  <Text style={styles.swipeDeleteText}>Borrar</Text>
                </TouchableOpacity>
              )}
            >
            <View style={styles.medicationCard}>
              <View style={styles.medHeader}>
                <View style={[styles.medIcon, { backgroundColor: med.is_active ? COLORS.primaryLight : '#f1f5f9' }]}>
                  <Ionicons
                    name={ROUTE_ICONS[med.route] || ROUTE_ICONS.DEFAULT}
                    size={24}
                    color={med.is_active ? COLORS.primary : COLORS.muted}
                  />
                </View>
                <View style={styles.medHeaderInfo}>
                  <Text style={styles.medName}>{med.name}</Text>
                  <Text style={styles.medDosage}>{med.dosage}</Text>
                </View>
                {med.expired && !med.claimed ? (
                  <View style={styles.inactiveBadge}>
                    <Text style={styles.inactiveBadgeText}>Vencida</Text>
                  </View>
                ) : med.claimable ? (
                  <View style={styles.claimBadge}>
                    <Text style={styles.claimBadgeText}>Por reclamar</Text>
                  </View>
                ) : med.is_active ? (
                  <View style={styles.activeBadge}>
                    <Text style={styles.activeBadgeText}>Activo</Text>
                  </View>
                ) : (
                  <View style={styles.inactiveBadge}>
                    <Text style={styles.inactiveBadgeText}>Finalizado</Text>
                  </View>
                )}
              </View>

              <View style={styles.medDetails}>
                <View style={styles.detailRow}>
                  <Ionicons name="time-outline" size={16} color={COLORS.textSecondary} />
                  <Text style={styles.detailText}>{med.frequency_display}</Text>
                </View>
                <View style={styles.detailRow}>
                  <Ionicons name="navigate-outline" size={16} color={COLORS.textSecondary} />
                  <Text style={styles.detailText}>Vía {med.route_display}</Text>
                </View>
                <View style={styles.detailRow}>
                  <Ionicons name="calendar-outline" size={16} color={COLORS.textSecondary} />
                  <Text style={styles.detailText}>
                    {med.duration_value} {med.duration_unit === 'DAYS' ? 'días' : med.duration_unit === 'WEEKS' ? 'semanas' : 'meses'}
                  </Text>
                </View>
              </View>

              {med.special_instructions && (
                <View style={styles.instructionsBox}>
                  <Ionicons name="information-circle" size={16} color={COLORS.warning} />
                  <Text style={styles.instructionsText}>{med.special_instructions}</Text>
                </View>
              )}

              {/* Refills info */}
              {med.allow_refills && (
                <View style={styles.refillsBox}>
                  <View style={styles.refillsHeader}>
                    <Ionicons name="repeat" size={18} color={COLORS.success} />
                    <Text style={styles.refillsTitle}>Refills disponibles</Text>
                  </View>
                  <View style={styles.refillsInfo}>
                    <Text style={styles.refillsCount}>
                      {med.refills_remaining} de {med.refills_allowed}
                    </Text>
                    {med.refills_remaining > 0 && (
                      <View style={styles.refillBadge}>
                        <Text style={styles.refillBadgeText}>Reclamar en farmacia</Text>
                      </View>
                    )}
                  </View>
                </View>
              )}

              {/* Status bar */}
              {med.is_active && (
                <View style={styles.statusBar}>
                  <Text style={styles.statusText}>
                    {med.days_remaining > 0
                      ? `${med.days_remaining} días restantes`
                      : 'Último día de tratamiento'
                    }
                  </Text>
                  <View style={styles.progressContainer}>
                    <View
                      style={[
                        styles.progressBar,
                        { width: `${Math.min(100, (1 - med.days_remaining / (med.duration_value || 1)) * 100)}%` }
                      ]}
                    />
                  </View>
                </View>
              )}

              <View style={styles.medFooter}>
                <Text style={styles.prescriptionInfo}>
                  Receta: {med.prescription_number}
                </Text>
                <Text style={styles.doctorInfo}>
                  Dr. {med.doctor_name}
                </Text>
              </View>
              {med.expired ? (
                <Text style={[styles.expiryText, { color: COLORS.danger }]}>Receta vencida</Text>
              ) : med.expiration_date ? (
                <Text style={styles.expiryText}>Vence: {formatDate(med.expiration_date)}</Text>
              ) : null}
            </View>
            </Swipeable>
          ))
        )}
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
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.md,
    paddingTop: SIZES.xxl + SIZES.sm,
    backgroundColor: COLORS.white,
    gap: SIZES.sm,
  },
  backButton: {
    width: 40,
    height: 40,
    justifyContent: 'center',
    alignItems: 'center',
  },
  headerContent: {
    flex: 1,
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
  alertBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.warning,
    padding: SIZES.md,
    gap: SIZES.sm,
  },
  alertContent: {
    flex: 1,
  },
  alertTitle: {
    color: COLORS.white,
    fontWeight: '600',
    fontSize: SIZES.fontSm,
  },
  alertText: {
    color: 'rgba(255,255,255,0.9)',
    fontSize: SIZES.fontXs,
  },
  filterContainer: {
    flexDirection: 'row',
    padding: SIZES.md,
    gap: SIZES.sm,
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  filterButton: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: SIZES.md,
    paddingVertical: SIZES.xs,
    borderRadius: SIZES.radiusSm,
    backgroundColor: COLORS.background,
    gap: SIZES.xs,
  },
  filterButtonActive: {
    backgroundColor: COLORS.primary,
  },
  filterText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  filterTextActive: {
    color: COLORS.white,
    fontWeight: '600',
  },
  badge: {
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    minWidth: 18,
    height: 18,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 5,
  },
  badgeText: {
    color: COLORS.white,
    fontSize: 10,
    fontWeight: '700',
  },
  content: {
    flex: 1,
    padding: SIZES.md,
  },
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
  medicationCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    marginBottom: SIZES.md,
    overflow: 'hidden',
    ...SHADOWS.small,
  },
  medHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  medIcon: {
    width: 48,
    height: 48,
    borderRadius: 24,
    justifyContent: 'center',
    alignItems: 'center',
  },
  medHeaderInfo: {
    flex: 1,
    marginLeft: SIZES.sm,
  },
  medName: {
    fontSize: SIZES.fontMd,
    fontWeight: '700',
    color: COLORS.text,
  },
  medDosage: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '500',
  },
  claimBadge: {
    backgroundColor: COLORS.warning + '20',
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  claimBadgeText: {
    color: COLORS.warning,
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  swipeDelete: { backgroundColor: '#dc2626', justifyContent: 'center', alignItems: 'center', width: 92, borderRadius: SIZES.radius, marginBottom: SIZES.md, gap: 2 },
  swipeDeleteText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  expiryText: { fontSize: SIZES.fontXs, color: COLORS.textSecondary, marginTop: 6 },
  activeBadge: {
    backgroundColor: COLORS.primary + '20',
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  activeBadgeText: {
    color: COLORS.primary,
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  inactiveBadge: {
    backgroundColor: COLORS.muted + '20',
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  inactiveBadgeText: {
    color: COLORS.muted,
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  medDetails: {
    padding: SIZES.md,
    gap: SIZES.xs,
  },
  detailRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.sm,
  },
  detailText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
  },
  instructionsBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: '#fef3c7',
    marginHorizontal: SIZES.md,
    padding: SIZES.sm,
    borderRadius: SIZES.radiusSm,
    gap: SIZES.xs,
  },
  instructionsText: {
    flex: 1,
    fontSize: SIZES.fontSm,
    color: '#92400e',
  },
  refillsBox: {
    backgroundColor: '#dcfce7',
    margin: SIZES.md,
    marginTop: SIZES.sm,
    padding: SIZES.sm,
    borderRadius: SIZES.radiusSm,
  },
  refillsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.xs,
    marginBottom: SIZES.xs,
  },
  refillsTitle: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.success,
  },
  refillsInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  refillsCount: {
    fontSize: SIZES.fontSm,
    color: '#166534',
  },
  refillBadge: {
    backgroundColor: COLORS.success,
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  refillBadgeText: {
    color: COLORS.white,
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  statusBar: {
    paddingHorizontal: SIZES.md,
    paddingBottom: SIZES.sm,
  },
  statusText: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
    marginBottom: 4,
  },
  progressContainer: {
    height: 4,
    backgroundColor: COLORS.border,
    borderRadius: 2,
    overflow: 'hidden',
  },
  progressBar: {
    height: '100%',
    backgroundColor: COLORS.primary,
    borderRadius: 2,
  },
  medFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    padding: SIZES.md,
    paddingTop: SIZES.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    backgroundColor: '#f8fafc',
  },
  prescriptionInfo: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
  },
  doctorInfo: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
  },
});
