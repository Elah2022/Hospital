import React, { useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  RefreshControl,
  Alert,
  Modal,
  TextInput,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { COLORS, SIZES, FONTS } from '../constants/theme';
import api from '../services/api';

const STATUS_COLORS = {
  pending: COLORS.warning,
  confirmed: COLORS.success,
  completed: COLORS.primary,
  attended: COLORS.success,
  cancelled: COLORS.danger,
  waiting_approval: '#8b5cf6',
  no_show: '#6b7280',
};

const STATUS_LABELS = {
  pending: 'Pendiente',
  confirmed: 'Confirmada',
  completed: 'Completada',
  attended: 'Atendida',
  cancelled: 'Cancelada',
  waiting_approval: 'Esperando aprobación',
  no_show: 'No asistió',
};

// Si la cita ya paso y sigue pendiente/confirmada -> "No asistió"
function getEffectiveStatus(item) {
  const s = (item.status || '').toLowerCase();
  if (['pending', 'confirmed', 'waiting_approval'].includes(s)) {
    const dt = new Date(item.start_at || `${item.date}T${item.time || '23:59'}`);
    if (!isNaN(dt) && dt < new Date()) return 'no_show';
  }
  return s;
}

export default function AppointmentsScreen({ navigation }) {
  const [appointments, setAppointments] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('all');
  const [cancelModal, setCancelModal] = useState(false);
  const [selectedAppointment, setSelectedAppointment] = useState(null);
  const [cancelReason, setCancelReason] = useState('');

  const loadAppointments = async () => {
    try {
      const data = await api.getMyAppointments();
      setAppointments(data.appointments || data || []);
    } catch (error) {
      console.error('Error loading appointments:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useFocusEffect(
    useCallback(() => {
      loadAppointments();
    }, [])
  );

  const onRefresh = () => {
    setRefreshing(true);
    loadAppointments();
  };

  const handleCancelAppointment = async () => {
    if (!selectedAppointment) return;

    try {
      await api.cancelAppointment(selectedAppointment.id, cancelReason);
      Alert.alert('Exito', 'Cita cancelada correctamente');
      setCancelModal(false);
      setCancelReason('');
      setSelectedAppointment(null);
      loadAppointments();
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo cancelar la cita');
    }
  };

  const openCancelModal = (appointment) => {
    setSelectedAppointment(appointment);
    setCancelModal(true);
  };

  const filteredAppointments = appointments.filter((apt) => {
    if (filter === 'all') return true;
    return apt.status?.toLowerCase() === filter;
  });

  const renderAppointment = ({ item }) => {
    const est = getEffectiveStatus(item);
    return (
    <View style={styles.appointmentCard}>
      <View style={styles.cardHeader}>
        <View style={styles.dateContainer}>
          <Text style={styles.dateDay}>
            {new Date(item.date).getDate()}
          </Text>
          <Text style={styles.dateMonth}>
            {new Date(item.date).toLocaleDateString('es-ES', { month: 'short' })}
          </Text>
        </View>
        <View style={styles.appointmentInfo}>
          <Text style={styles.doctorName}>
            Dr. {item.doctor_name || item.doctor?.name}
          </Text>
          <Text style={styles.specialty}>
            {item.specialty_name || item.specialty?.name}
          </Text>
          <View style={styles.timeRow}>
            <Ionicons name="time-outline" size={14} color={COLORS.textSecondary} />
            <Text style={styles.time}>{item.time || item.hora}</Text>
          </View>
        </View>
        <View
          style={[
            styles.statusBadge,
            { backgroundColor: (STATUS_COLORS[est] || COLORS.muted) + '20' },
          ]}
        >
          <Text
            style={[styles.statusText, { color: STATUS_COLORS[est] || COLORS.muted }]}
          >
            {STATUS_LABELS[est] || item.status}
          </Text>
        </View>
      </View>

      {item.reason && (
        <View style={styles.reasonContainer}>
          <Text style={styles.reasonLabel}>Motivo:</Text>
          <Text style={styles.reasonText}>{item.reason}</Text>
        </View>
      )}

      {(est === 'pending' || est === 'confirmed' || est === 'waiting_approval') && (
        <TouchableOpacity
          style={styles.cancelButton}
          onPress={() => openCancelModal(item)}
        >
          <Ionicons name="close-circle-outline" size={18} color={COLORS.danger} />
          <Text style={styles.cancelButtonText}>
            {est === 'waiting_approval' ? 'Cancelar Petición' : 'Cancelar Cita'}
          </Text>
        </TouchableOpacity>
      )}
    </View>
    );
  };

  const FilterButton = ({ value, label }) => (
    <TouchableOpacity
      style={[styles.filterButton, filter === value && styles.filterButtonActive]}
      onPress={() => setFilter(value)}
    >
      <Text
        style={[
          styles.filterButtonText,
          filter === value && styles.filterButtonTextActive,
        ]}
      >
        {label}
      </Text>
    </TouchableOpacity>
  );

  return (
    <View style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => navigation.goBack()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Mis Citas</Text>
        <View style={styles.headerRight} />
      </View>

      <View style={styles.filterContainer}>
        <FilterButton value="all" label="Todas" />
        <FilterButton value="pending" label="Pendientes" />
        <FilterButton value="confirmed" label="Confirmadas" />
        <FilterButton value="completed" label="Completadas" />
      </View>

      <FlatList
        data={filteredAppointments}
        renderItem={renderAppointment}
        keyExtractor={(item) => item.id?.toString()}
        contentContainerStyle={styles.listContent}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
        ListEmptyComponent={
          <View style={styles.emptyContainer}>
            <Ionicons name="calendar-outline" size={64} color={COLORS.textSecondary} />
            <Text style={styles.emptyText}>No tienes citas {filter !== 'all' ? STATUS_LABELS[filter]?.toLowerCase() + 's' : ''}</Text>
            <TouchableOpacity
              style={styles.requestButton}
              onPress={() => navigation.navigate('RequestAppointment')}
            >
              <Text style={styles.requestButtonText}>Solicitar Cita</Text>
            </TouchableOpacity>
          </View>
        }
      />

      {/* Cancel Modal */}
      <Modal
        visible={cancelModal}
        transparent
        animationType="fade"
        onRequestClose={() => setCancelModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Cancelar Cita</Text>
            <Text style={styles.modalSubtitle}>
              Esta accion no se puede deshacer. Por favor indica el motivo de cancelacion:
            </Text>
            <TextInput
              style={styles.cancelInput}
              placeholder="Motivo de cancelacion (opcional)"
              value={cancelReason}
              onChangeText={setCancelReason}
              multiline
              numberOfLines={3}
            />
            <View style={styles.modalButtons}>
              <TouchableOpacity
                style={styles.modalButtonCancel}
                onPress={() => {
                  setCancelModal(false);
                  setCancelReason('');
                  setSelectedAppointment(null);
                }}
              >
                <Text style={styles.modalButtonCancelText}>Volver</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.modalButtonConfirm}
                onPress={handleCancelAppointment}
              >
                <Text style={styles.modalButtonConfirmText}>Confirmar</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: SIZES.md,
    paddingTop: SIZES.xxl + SIZES.sm,
    backgroundColor: COLORS.card,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  backButton: {
    width: 44,
    height: 44,
    justifyContent: 'center',
    alignItems: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: COLORS.text,
  },
  headerRight: {
    width: 44,
  },
  filterContainer: {
    flexDirection: 'row',
    padding: SIZES.sm,
    backgroundColor: COLORS.card,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  filterButton: {
    paddingVertical: SIZES.xs,
    paddingHorizontal: SIZES.sm,
    borderRadius: SIZES.radius,
    marginRight: SIZES.xs,
  },
  filterButtonActive: {
    backgroundColor: COLORS.primary,
  },
  filterButtonText: {
    fontSize: 12,
    color: COLORS.textSecondary,
  },
  filterButtonTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  listContent: {
    padding: SIZES.md,
    paddingBottom: 100,
  },
  appointmentCard: {
    backgroundColor: COLORS.card,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    marginBottom: SIZES.md,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  dateContainer: {
    backgroundColor: COLORS.primaryLight,
    borderRadius: SIZES.radius,
    padding: SIZES.sm,
    alignItems: 'center',
    minWidth: 50,
  },
  dateDay: {
    fontSize: 20,
    fontWeight: 'bold',
    color: COLORS.primary,
  },
  dateMonth: {
    fontSize: 12,
    color: COLORS.primary,
    textTransform: 'uppercase',
  },
  appointmentInfo: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  doctorName: {
    fontSize: 16,
    fontWeight: '600',
    color: COLORS.text,
  },
  specialty: {
    fontSize: 14,
    color: COLORS.textSecondary,
    marginTop: 2,
  },
  timeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 4,
  },
  time: {
    fontSize: 13,
    color: COLORS.textSecondary,
    marginLeft: 4,
  },
  statusBadge: {
    paddingVertical: 4,
    paddingHorizontal: 8,
    borderRadius: SIZES.radius,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  reasonContainer: {
    marginTop: SIZES.sm,
    paddingTop: SIZES.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  reasonLabel: {
    fontSize: 12,
    color: COLORS.textSecondary,
    marginBottom: 2,
  },
  reasonText: {
    fontSize: 14,
    color: COLORS.text,
  },
  cancelButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: SIZES.sm,
    paddingTop: SIZES.sm,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  cancelButtonText: {
    color: COLORS.danger,
    marginLeft: 4,
    fontSize: 14,
  },
  emptyContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: SIZES.xl * 2,
  },
  emptyText: {
    fontSize: 16,
    color: COLORS.textSecondary,
    marginTop: SIZES.md,
    marginBottom: SIZES.lg,
  },
  requestButton: {
    backgroundColor: COLORS.primary,
    paddingVertical: SIZES.sm,
    paddingHorizontal: SIZES.lg,
    borderRadius: SIZES.radius,
  },
  requestButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  fab: {
    position: 'absolute',
    right: SIZES.lg,
    bottom: SIZES.lg,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 4,
    elevation: 6,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.5)',
    justifyContent: 'center',
    alignItems: 'center',
  },
  modalContent: {
    backgroundColor: COLORS.card,
    borderRadius: SIZES.radius,
    padding: SIZES.lg,
    width: '85%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: COLORS.text,
    marginBottom: SIZES.xs,
  },
  modalSubtitle: {
    fontSize: 14,
    color: COLORS.textSecondary,
    marginBottom: SIZES.md,
  },
  cancelInput: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: SIZES.radius,
    padding: SIZES.sm,
    fontSize: 14,
    minHeight: 80,
    textAlignVertical: 'top',
    marginBottom: SIZES.md,
  },
  modalButtons: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
  },
  modalButtonCancel: {
    paddingVertical: SIZES.sm,
    paddingHorizontal: SIZES.md,
    marginRight: SIZES.sm,
  },
  modalButtonCancelText: {
    color: COLORS.textSecondary,
    fontSize: 14,
  },
  modalButtonConfirm: {
    backgroundColor: COLORS.danger,
    paddingVertical: SIZES.sm,
    paddingHorizontal: SIZES.md,
    borderRadius: SIZES.radius,
  },
  modalButtonConfirmText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '600',
  },
});
