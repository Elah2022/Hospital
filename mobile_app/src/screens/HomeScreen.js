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
import { useFocusEffect } from '@react-navigation/native';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

const HomeScreen = ({ navigation }) => {
  const { user, logout } = useAuth();
  const [appointments, setAppointments] = useState([]);
  const [hospitalSettings, setHospitalSettings] = useState({
    phone_number: '',
    emergency_phone: '',
    schedule: 'Lun - Vie: 8:00 AM - 6:00 PM',
  });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [queueTicket, setQueueTicket] = useState(null);
  const [queueMissed, setQueueMissed] = useState(null);
  const [requestingTicket, setRequestingTicket] = useState(false);

  const loadData = async () => {
    try {
      const [appointmentsData, settingsData, queueData] = await Promise.all([
        api.getMyAppointments().catch(() => ({ appointments: [] })),
        api.getSettings().catch(() => ({})),
        api.getQueueStatus().catch(() => ({ has_ticket: false })),
      ]);
      if (queueData.has_ticket) {
        setQueueTicket(queueData.ticket);
        setQueueMissed(null);
      } else {
        setQueueTicket(null);
        setQueueMissed(queueData.missed ? (queueData.message || 'No contestaste el llamado, tu turno fue retirado.') : null);
      }
      setAppointments(appointmentsData.appointments || appointmentsData.results || []);
      if (settingsData) {
        setHospitalSettings({
          phone_number: settingsData.phone_number || settingsData.emergency_phone || '',
          emergency_phone: settingsData.emergency_phone || settingsData.phone_number || '',
          schedule: settingsData.schedule || `${settingsData.appointment_open_hour || 8}:00 - ${settingsData.appointment_close_hour || 18}:00`,
        });
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  // Refresca al enfocar y cada 15s (para ver el turno tomado en el kiosco)
  useFocusEffect(
    useCallback(() => {
      loadData();
      const t = setInterval(() => {
        api.getQueueStatus()
          .then((q) => {
            setQueueTicket(q.has_ticket ? q.ticket : null);
            setQueueMissed(!q.has_ticket && q.missed ? (q.message || 'No contestaste el llamado, tu turno fue retirado.') : null);
          })
          .catch(() => {});
      }, 15000);
      return () => clearInterval(t);
    }, [])
  );

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadData();
  }, []);

  const requestQueueTicket = async () => {
    if (requestingTicket) return;
    setRequestingTicket(true);
    try {
      const result = await api.requestQueueTicket({ admission_type: 'OUTPATIENT' });
      if (result.ticket) {
        setQueueTicket(result.ticket);
        Alert.alert(
          'Turno Asignado',
          `Tu turno es: ${result.ticket.label}\nPosición en cola: ${result.ticket.position}`,
          [{ text: 'OK' }]
        );
      }
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo obtener el turno');
    } finally {
      setRequestingTicket(false);
    }
  };

  const getStatusColor = (status) => {
    switch (status?.toUpperCase()) {
      case 'CONFIRMED': return COLORS.primary;
      case 'PENDING': return COLORS.warning;
      case 'WAITING_APPROVAL': return '#8b5cf6';
      case 'ATTENDED': return COLORS.success;
      case 'CANCELLED': return COLORS.danger;
      default: return COLORS.muted;
    }
  };

  const getStatusText = (status) => {
    switch (status?.toUpperCase()) {
      case 'CONFIRMED': return 'Confirmada';
      case 'PENDING': return 'Pendiente';
      case 'WAITING_APPROVAL': return 'Esperando aprobación';
      case 'ATTENDED': return 'Atendida';
      case 'CANCELLED': return 'Cancelada';
      default: return status;
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleDateString('es', {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
    });
  };

  const formatTime = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleTimeString('es', {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  // Solo la proxima cita (la mas cercana en el futuro)
  const upcomingAppointments = appointments
    .filter(apt => {
      const aptDate = new Date(apt.date || apt.start_at);
      return aptDate >= new Date() && !['CANCELLED', 'ATTENDED', 'NO_SHOW'].includes(apt.status);
    })
    .sort((a, b) => new Date(a.date || a.start_at) - new Date(b.date || b.start_at))
    .slice(0, 1);

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  return (
    <ScrollView
      style={styles.container}
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
      }
    >
      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.greeting}>Hola,</Text>
          <Text style={styles.userName}>{user?.nombre || user?.first_name || ''}</Text>
        </View>
        <TouchableOpacity style={styles.notificationButton} onPress={() => navigation.navigate('Notificaciones')}>
          <Ionicons name="notifications-outline" size={24} color={COLORS.white} />
        </TouchableOpacity>
      </View>

      {/* Quick Actions */}
      <View style={styles.quickActions}>
        <TouchableOpacity
          style={styles.actionCard}
          onPress={() => navigation.navigate('RequestAppointment')}
        >
          <View style={[styles.actionIcon, { backgroundColor: COLORS.primaryLight }]}>
            <Ionicons name="calendar-outline" size={24} color={COLORS.primary} />
          </View>
          <Text style={styles.actionText}>Pedir Cita</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.actionCard}
          onPress={() => navigation.navigate('Medicamentos')}
        >
          <View style={[styles.actionIcon, { backgroundColor: COLORS.primaryLight }]}>
            <Ionicons name="medkit" size={24} color={COLORS.primary} />
          </View>
          <Text style={styles.actionText}>Medicamento</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.actionCard}
          onPress={() => navigation.navigate('Calificaciones')}
        >
          <View style={[styles.actionIcon, { backgroundColor: COLORS.primaryLight }]}>
            <Ionicons name="star" size={24} color={COLORS.primary} />
          </View>
          <Text style={styles.actionText}>Calificar</Text>
        </TouchableOpacity>
      </View>

      {/* Próximas Citas */}
      <View style={styles.section}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Próximas Citas</Text>
          <TouchableOpacity onPress={() => navigation.navigate('MisCitas')}>
            <Text style={styles.seeAll}>Ver todas</Text>
          </TouchableOpacity>
        </View>

        {upcomingAppointments.length > 0 ? (
          upcomingAppointments.map((appointment, index) => (
            <View key={appointment.id || index} style={styles.appointmentCard}>
              <View style={styles.appointmentDate}>
                <Text style={styles.appointmentDay}>
                  {formatDate(appointment.date || appointment.start_at)}
                </Text>
                <Text style={styles.appointmentTime}>
                  {formatTime(appointment.date || appointment.start_at)}
                </Text>
              </View>
              <View style={styles.appointmentInfo}>
                <Text style={styles.appointmentDoctor}>
                  Dr. {appointment.doctor_name || appointment.doctor?.name || 'Por asignar'}
                </Text>
                <Text style={styles.appointmentReason} numberOfLines={1}>
                  {appointment.reason || appointment.appointment_type_display || 'Consulta'}
                </Text>
                <View style={[styles.statusBadge, { backgroundColor: getStatusColor(appointment.status) + '20' }]}>
                  <Text style={[styles.statusText, { color: getStatusColor(appointment.status) }]}>
                    {getStatusText(appointment.status)}
                  </Text>
                </View>
              </View>
            </View>
          ))
        ) : (
          <View style={styles.emptyState}>
            <Ionicons name="calendar-outline" size={48} color={COLORS.muted} />
            <Text style={styles.emptyText}>No tienes citas próximas</Text>
            <TouchableOpacity
              style={styles.emptyButton}
              onPress={() => navigation.navigate('RequestAppointment')}
            >
              <Text style={styles.emptyButtonText}>Pedir Cita</Text>
            </TouchableOpacity>
          </View>
        )}
      </View>

      {/* Turno Recepción */}
      <View style={styles.section}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Turno de Recepción</Text>
        </View>
        {queueTicket ? (
          <View style={styles.ticketCard}>
            <View style={styles.ticketHeader}>
              <Ionicons name="ticket-outline" size={28} color={COLORS.primary} />
              <Text style={styles.ticketLabel}>{queueTicket.label}</Text>
            </View>
            <View style={styles.ticketInfo}>
              <View style={styles.ticketRow}>
                <Text style={styles.ticketKey}>Estado:</Text>
                <Text style={[styles.ticketValue, { color: (queueTicket.status === 'WAITING' || queueTicket.with_doctor) ? COLORS.primary : COLORS.success }]}>
                  {queueTicket.status_display || queueTicket.status}
                </Text>
              </View>
              {queueTicket.department && (
                <View style={styles.ticketRow}>
                  <Text style={styles.ticketKey}>Departamento:</Text>
                  <Text style={styles.ticketValue}>{queueTicket.department}</Text>
                </View>
              )}
              {queueTicket.position && !queueTicket.with_doctor && (
                <View style={styles.ticketRow}>
                  <Text style={styles.ticketKey}>Posición:</Text>
                  <Text style={styles.ticketValue}>{queueTicket.position} en cola</Text>
                </View>
              )}
              {queueTicket.desk && !queueTicket.with_doctor && (
                <View style={styles.ticketRow}>
                  <Text style={styles.ticketKey}>Ventanilla:</Text>
                  <Text style={styles.ticketValue}>{queueTicket.desk}</Text>
                </View>
              )}
              {queueTicket.room && (
                <View style={styles.ticketRow}>
                  <Text style={styles.ticketKey}>Consultorio:</Text>
                  <Text style={styles.ticketValue}>{queueTicket.room}</Text>
                </View>
              )}
              {queueTicket.doctor && (
                <View style={styles.ticketRow}>
                  <Text style={styles.ticketKey}>Doctor:</Text>
                  <Text style={styles.ticketValue}>Dr. {queueTicket.doctor}</Text>
                </View>
              )}
            </View>
          </View>
        ) : queueMissed ? (
          <View style={[styles.noTicketCard, { borderColor: '#fecaca', backgroundColor: '#fef2f2' }]}>
            <Ionicons name="alert-circle-outline" size={28} color={COLORS.danger || '#dc2626'} />
            <Text style={[styles.noTicketTitle, { color: COLORS.danger || '#dc2626' }]}>Turno retirado</Text>
            <Text style={styles.noTicketText}>{queueMissed}</Text>
          </View>
        ) : (
          <View style={styles.noTicketCard}>
            <Ionicons name="ticket-outline" size={28} color={COLORS.muted} />
            <Text style={styles.noTicketTitle}>No tienes turno activo</Text>
            <Text style={styles.noTicketText}>
              Acércate a la pantalla de turnos del hospital y toma tu turno con tu cédula. Aparecerá aquí automáticamente.
            </Text>
          </View>
        )}
      </View>
    </ScrollView>
  );
};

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
    backgroundColor: COLORS.primary,
    padding: SIZES.lg,
    paddingTop: SIZES.xxl + SIZES.lg,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    borderBottomLeftRadius: SIZES.radiusXl,
    borderBottomRightRadius: SIZES.radiusXl,
  },
  greeting: {
    fontSize: SIZES.fontMd,
    color: 'rgba(255,255,255,0.8)',
  },
  userName: {
    fontSize: SIZES.fontXl,
    fontWeight: '700',
    color: COLORS.white,
  },
  notificationButton: {
    padding: SIZES.sm,
  },
  quickActions: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    padding: SIZES.md,
    marginTop: -SIZES.lg,
  },
  actionCard: {
    flex: 1,
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    alignItems: 'center',
    marginHorizontal: SIZES.xs,
    ...SHADOWS.small,
  },
  actionIcon: {
    width: 48,
    height: 48,
    borderRadius: SIZES.radiusSm,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: SIZES.sm,
  },
  actionText: {
    fontSize: SIZES.fontXs,
    fontWeight: '600',
    color: COLORS.text,
    textAlign: 'center',
  },
  section: {
    padding: SIZES.md,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SIZES.md,
  },
  sectionTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '700',
    color: COLORS.text,
  },
  sectionSubtitle: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginBottom: SIZES.md,
  },
  seeAll: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '500',
  },
  emptyState: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.xl,
    alignItems: 'center',
    ...SHADOWS.small,
  },
  emptyText: {
    fontSize: SIZES.fontMd,
    color: COLORS.muted,
    marginTop: SIZES.md,
  },
  emptyButton: {
    marginTop: SIZES.md,
    backgroundColor: COLORS.primary,
    paddingHorizontal: SIZES.lg,
    paddingVertical: SIZES.sm,
    borderRadius: SIZES.radiusSm,
  },
  emptyButtonText: {
    color: COLORS.white,
    fontWeight: '600',
  },
  appointmentCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: SIZES.sm,
    ...SHADOWS.small,
  },
  appointmentDate: {
    backgroundColor: COLORS.primaryLight,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.sm,
    alignItems: 'center',
    minWidth: 70,
  },
  appointmentDay: {
    fontSize: SIZES.fontXs,
    color: COLORS.primary,
    fontWeight: '600',
  },
  appointmentTime: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '700',
  },
  appointmentInfo: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  appointmentDoctor: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  appointmentReason: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginTop: 2,
  },
  statusBadge: {
    alignSelf: 'flex-start',
    paddingHorizontal: SIZES.sm,
    paddingVertical: 2,
    borderRadius: SIZES.radiusSm,
    marginTop: SIZES.xs,
  },
  statusText: {
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  ticketCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    paddingHorizontal: SIZES.md,
    paddingVertical: SIZES.lg,
    borderWidth: 1.5,
    borderColor: COLORS.primary,
    ...SHADOWS.small,
  },
  ticketHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: SIZES.md,
  },
  ticketLabel: {
    fontSize: 30,
    fontWeight: '700',
    color: COLORS.primary,
    marginLeft: SIZES.sm,
  },
  ticketInfo: {
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingTop: SIZES.sm,
  },
  ticketActions: {
    flexDirection: 'row',
    gap: SIZES.sm,
    marginTop: SIZES.sm,
  },
  ticketCancelBtn: {
    flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6,
    paddingVertical: 10, borderRadius: 10, borderWidth: 1, borderColor: COLORS.danger || '#dc2626',
  },
  ticketCancelTxt: { color: COLORS.danger || '#dc2626', fontWeight: '700', fontSize: SIZES.fontSm },
  noTicketCard: {
    backgroundColor: COLORS.white, borderRadius: SIZES.radius, padding: SIZES.lg,
    alignItems: 'center', gap: 6, borderWidth: 1, borderColor: COLORS.border, borderStyle: 'dashed',
  },
  noTicketTitle: { fontSize: SIZES.fontMd, fontWeight: '700', color: COLORS.text, marginTop: 4 },
  noTicketText: { fontSize: SIZES.fontSm, color: COLORS.textSecondary, textAlign: 'center' },
  ticketRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: SIZES.xs,
  },
  ticketKey: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  ticketValue: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.text,
  },
  takeTicketButton: {
    backgroundColor: COLORS.primary,
    borderRadius: SIZES.radius,
    padding: SIZES.lg,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SIZES.sm,
    ...SHADOWS.small,
  },
  takeTicketText: {
    color: COLORS.white,
    fontSize: SIZES.fontMd,
    fontWeight: '600',
  },
});

export default HomeScreen;
