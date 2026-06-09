import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Dimensions,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

const { width } = Dimensions.get('window');

const RequestAppointmentScreen = ({ navigation }) => {
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [loadingDoctors, setLoadingDoctors] = useState(false);

  // Form state
  const [selectedDepartment, setSelectedDepartment] = useState(null);
  const [selectedDoctor, setSelectedDoctor] = useState(null);
  const [selectedDate, setSelectedDate] = useState('');
  const [selectedTime, setSelectedTime] = useState('');
  const [reason, setReason] = useState('');
  const [step, setStep] = useState(1); // 1: department, 2: date, 3: doctor, 4: time/reason

  // Available time slots from backend
  const [availableSlots, setAvailableSlots] = useState([]);
  const [checkResult, setCheckResult] = useState(null);
  const [checking, setChecking] = useState(false);
  // Doctors filtered by department and date
  const [filteredDoctors, setFilteredDoctors] = useState([]);

  // Estado para el mes visible en el calendario
  const [calendarMonth, setCalendarMonth] = useState(new Date());

  // Nombres de los días de la semana
  const weekDays = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];

  // Obtener el primer día del mes
  const getFirstDayOfMonth = (date) => {
    return new Date(date.getFullYear(), date.getMonth(), 1);
  };

  // Obtener el último día del mes
  const getLastDayOfMonth = (date) => {
    return new Date(date.getFullYear(), date.getMonth() + 1, 0);
  };

  // Generar los días del calendario
  const getCalendarDays = () => {
    const firstDay = getFirstDayOfMonth(calendarMonth);
    const lastDay = getLastDayOfMonth(calendarMonth);
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    const days = [];

    // Días vacíos antes del primer día del mes
    for (let i = 0; i < firstDay.getDay(); i++) {
      days.push({ empty: true });
    }

    // Días del mes
    for (let d = 1; d <= lastDay.getDate(); d++) {
      const date = new Date(calendarMonth.getFullYear(), calendarMonth.getMonth(), d);
      const dateStr = date.toISOString().split('T')[0];
      const isSunday = date.getDay() === 0;
      const isPast = date <= today;
      const isToday = date.toDateString() === today.toDateString();

      days.push({
        day: d,
        value: dateStr,
        isSunday,
        isPast,
        isToday,
        disabled: isSunday || isPast,
      });
    }

    return days;
  };

  // Navegar al mes anterior
  const goToPrevMonth = () => {
    const prevMonth = new Date(calendarMonth);
    prevMonth.setMonth(prevMonth.getMonth() - 1);
    const today = new Date();
    // No permitir ir a meses anteriores al actual
    if (prevMonth.getMonth() >= today.getMonth() || prevMonth.getFullYear() > today.getFullYear()) {
      setCalendarMonth(prevMonth);
    }
  };

  // Navegar al mes siguiente
  const goToNextMonth = () => {
    const nextMonth = new Date(calendarMonth);
    nextMonth.setMonth(nextMonth.getMonth() + 1);
    // Permitir hasta 3 meses adelante
    const maxMonth = new Date();
    maxMonth.setMonth(maxMonth.getMonth() + 3);
    if (nextMonth <= maxMonth) {
      setCalendarMonth(nextMonth);
    }
  };

  // Verificar si se puede ir al mes anterior
  const canGoPrevMonth = () => {
    const today = new Date();
    return calendarMonth.getMonth() > today.getMonth() || calendarMonth.getFullYear() > today.getFullYear();
  };

  // Formatear el nombre del mes
  const formatMonthYear = (date) => {
    return date.toLocaleDateString('es', { month: 'long', year: 'numeric' });
  };

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const departmentsData = await api.getDepartmentsList();
      setDepartments(departmentsData.departments || []);
    } catch (error) {
      console.error('Error loading departments:', error);
    } finally {
      setLoading(false);
    }
  };

  // Load doctors by department when date is selected
  const loadDoctorsByDepartment = async (departmentId, date) => {
    if (!departmentId || !date) return;
    setLoadingDoctors(true);
    try {
      const result = await api.getDoctorsByDepartment(departmentId, date);
      setFilteredDoctors(result.doctors || []);
    } catch (error) {
      console.error('Error loading doctors:', error);
      setFilteredDoctors([]);
    } finally {
      setLoadingDoctors(false);
    }
  };


  // Load available slots when doctor and date are selected
  const loadAvailableSlots = async (doctorId, date) => {
    if (!doctorId || !date) return;
    setLoadingSlots(true);
    try {
      const result = await api.getAvailableSlots(doctorId, date);
      setAvailableSlots(result.slots || []);
    } catch (error) {
      console.error('Error loading slots:', error);
      setAvailableSlots([]);
    } finally {
      setLoadingSlots(false);
    }
  };

  // Verifica la hora escrita: en turno / ocupado / disponible
  const verifyTime = async () => {
    const t = (selectedTime || '').trim();
    if (!/^\d{1,2}:\d{2}$/.test(t)) {
      setCheckResult({ available: false, reason: 'Escribe la hora como HH:MM (ej. 14:30).' });
      return;
    }
    setChecking(true);
    try {
      const r = await api.checkAppointmentSlot(selectedDoctor.id, selectedDate, t);
      setCheckResult(r);
    } catch (e) {
      setCheckResult({ available: false, reason: e.message || 'No se pudo verificar la hora.' });
    } finally {
      setChecking(false);
    }
  };


  const getMinDate = () => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    return tomorrow.toISOString().split('T')[0];
  };

  const handleSubmit = async () => {
    if (!selectedDoctor || !selectedDate || !selectedTime) {
      Alert.alert('Error', 'Por favor completa todos los campos');
      return;
    }

    setSubmitting(true);
    try {
      await api.requestAppointment({
        doctor_id: selectedDoctor.id,
        date: selectedDate,
        time: selectedTime,
        reason: reason || 'Consulta general',
      });
      Alert.alert(
        'Solicitud Enviada',
        'Tu cita ha sido solicitada. Te notificaremos cuando sea confirmada.',
        [{ text: 'OK', onPress: () => navigation.goBack() }]
      );
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo enviar la solicitud');
    } finally {
      setSubmitting(false);
    }
  };

  const stepLabels = ['Departamento', 'Fecha', 'Doctor', 'Confirmar'];

  const renderStepIndicator = () => (
    <View style={styles.progressContainer}>
      <View style={styles.progressBar}>
        <View style={[styles.progressFill, { width: `${(step / 4) * 100}%` }]} />
      </View>
      <View style={styles.stepsRow}>
        {stepLabels.map((label, idx) => (
          <View key={idx} style={styles.stepItem}>
            <View style={[
              styles.stepDot,
              step > idx + 1 && styles.stepDotCompleted,
              step === idx + 1 && styles.stepDotActive
            ]}>
              {step > idx + 1 ? (
                <Ionicons name="checkmark" size={12} color={COLORS.white} />
              ) : (
                <Text style={[styles.stepNumber, step >= idx + 1 && styles.stepNumberActive]}>
                  {idx + 1}
                </Text>
              )}
            </View>
            <Text style={[styles.stepLabel, step >= idx + 1 && styles.stepLabelActive]}>
              {label}
            </Text>
          </View>
        ))}
      </View>
    </View>
  );

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      {/* Header mejorado */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => navigation.goBack()} style={styles.closeButton}>
          <Ionicons name="close" size={26} color={COLORS.text} />
        </TouchableOpacity>
        <View style={styles.headerCenter}>
          <Text style={styles.headerTitle}>Nueva Cita</Text>
          <Text style={styles.headerSubtitle}>Paso {step} de 4</Text>
        </View>
        <View style={styles.headerRight} />
      </View>

      {renderStepIndicator()}

      <ScrollView showsVerticalScrollIndicator={false}>

        <View style={styles.content}>
          {/* Step 1: Select Department */}
          {step === 1 && (
            <View>
              <Text style={styles.stepTitle}>Selecciona el departamento</Text>
              <Text style={styles.stepHint}>Elige el área de atención para tu cita</Text>
              {departments.length === 0 ? (
                <View style={styles.emptyState}>
                  <Ionicons name="business-outline" size={48} color={COLORS.muted} />
                  <Text style={styles.emptyText}>No hay departamentos disponibles</Text>
                </View>
              ) : (
                <View style={styles.optionsGrid}>
                  {departments.map((department, index) => (
                    <TouchableOpacity
                      key={department.id || index}
                      style={[
                        styles.optionCard,
                        selectedDepartment?.id === department.id && styles.optionCardSelected
                      ]}
                      onPress={() => {
                        setSelectedDepartment(department);
                        setSelectedDoctor(null);
                        setFilteredDoctors([]);
                        setStep(2);
                      }}
                    >
                      <Ionicons
                        name="business"
                        size={24}
                        color={selectedDepartment?.id === department.id ? COLORS.white : COLORS.primary}
                      />
                      <Text style={[
                        styles.optionText,
                        selectedDepartment?.id === department.id && styles.optionTextSelected
                      ]}>
                        {department.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              )}
            </View>
          )}

          {/* Step 2: Select Date */}
          {step === 2 && (
            <View>
              <Text style={styles.stepTitle}>¿Cuándo quieres tu cita?</Text>

              <View style={styles.selectedBadge}>
                <Ionicons name="business" size={14} color={COLORS.primary} />
                <Text style={styles.selectedBadgeText}>{selectedDepartment?.name}</Text>
              </View>

              {/* Calendario mensual */}
              <View style={styles.calendarContainer}>
                {/* Navegación del mes */}
                <View style={styles.calendarHeader}>
                  <TouchableOpacity
                    onPress={goToPrevMonth}
                    style={[styles.calendarNavButton, !canGoPrevMonth() && styles.calendarNavDisabled]}
                    disabled={!canGoPrevMonth()}
                  >
                    <Ionicons name="chevron-back" size={24} color={canGoPrevMonth() ? COLORS.primary : COLORS.muted} />
                  </TouchableOpacity>
                  <Text style={styles.calendarMonthText}>{formatMonthYear(calendarMonth)}</Text>
                  <TouchableOpacity onPress={goToNextMonth} style={styles.calendarNavButton}>
                    <Ionicons name="chevron-forward" size={24} color={COLORS.primary} />
                  </TouchableOpacity>
                </View>

                {/* Días de la semana */}
                <View style={styles.weekDaysRow}>
                  {weekDays.map((day, index) => (
                    <Text
                      key={day}
                      style={[styles.weekDayText, index === 0 && styles.weekDaySunday]}
                    >
                      {day}
                    </Text>
                  ))}
                </View>

                {/* Días del mes */}
                <View style={styles.calendarGrid}>
                  {getCalendarDays().map((day, index) => (
                    <View key={index} style={styles.calendarDayWrapper}>
                      {day.empty ? (
                        <View style={styles.calendarDayEmpty} />
                      ) : (
                        <TouchableOpacity
                          style={[
                            styles.calendarDay,
                            day.isToday && styles.calendarDayToday,
                            selectedDate === day.value && styles.calendarDaySelected,
                            day.disabled && styles.calendarDayDisabled,
                          ]}
                          onPress={() => !day.disabled && setSelectedDate(day.value)}
                          disabled={day.disabled}
                        >
                          <Text style={[
                            styles.calendarDayText,
                            day.isSunday && styles.calendarDaySunday,
                            day.isToday && styles.calendarDayTodayText,
                            selectedDate === day.value && styles.calendarDaySelectedText,
                            day.disabled && styles.calendarDayDisabledText,
                          ]}>
                            {day.day}
                          </Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  ))}
                </View>
              </View>

              {selectedDate && (
                <View style={styles.selectedDateBadge}>
                  <Ionicons name="calendar" size={16} color={COLORS.primary} />
                  <Text style={styles.selectedDateText}>
                    Fecha seleccionada: {new Date(selectedDate + 'T12:00:00').toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' })}
                  </Text>
                </View>
              )}

              <View style={styles.navButtons}>
                <TouchableOpacity style={styles.backStepButton} onPress={() => setStep(1)}>
                  <Ionicons name="arrow-back" size={18} color={COLORS.primary} />
                  <Text style={styles.backStepText}>Atrás</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.nextButton, !selectedDate && styles.nextButtonDisabled]}
                  onPress={() => {
                    if (selectedDate && selectedDepartment) {
                      loadDoctorsByDepartment(selectedDepartment.id, selectedDate);
                      setStep(3);
                    }
                  }}
                  disabled={!selectedDate}
                >
                  <Text style={styles.nextButtonText}>Continuar</Text>
                  <Ionicons name="arrow-forward" size={18} color={COLORS.white} />
                </TouchableOpacity>
              </View>
            </View>
          )}

          {/* Step 3: Select Doctor */}
          {step === 3 && (
            <View>
              <Text style={styles.stepTitle}>Selecciona el doctor</Text>
              <View style={styles.selectedInfoRow}>
                <View style={styles.selectedBadge}>
                  <Ionicons name="business" size={14} color={COLORS.primary} />
                  <Text style={styles.selectedBadgeText}>{selectedDepartment?.name}</Text>
                </View>
                <View style={styles.selectedBadge}>
                  <Ionicons name="calendar" size={14} color={COLORS.primary} />
                  <Text style={styles.selectedBadgeText}>
                    {new Date(selectedDate + 'T12:00:00').toLocaleDateString('es', { day: 'numeric', month: 'short' })}
                  </Text>
                </View>
              </View>

              {loadingDoctors ? (
                <View style={styles.loadingAvailability}>
                  <ActivityIndicator size="small" color={COLORS.primary} />
                  <Text style={styles.loadingText}>Buscando doctores disponibles...</Text>
                </View>
              ) : filteredDoctors.length === 0 ? (
                <View style={styles.noAvailability}>
                  <Ionicons name="person-outline" size={48} color={COLORS.muted} />
                  <Text style={styles.noAvailabilityText}>
                    No hay doctores disponibles en este departamento para la fecha seleccionada.
                  </Text>
                  <TouchableOpacity
                    style={styles.changeDateButton}
                    onPress={() => setStep(2)}
                  >
                    <Text style={styles.changeDateText}>Elegir otra fecha</Text>
                  </TouchableOpacity>
                </View>
              ) : (
                filteredDoctors.map((doctor, index) => {
                  const isAvailable = doctor.is_available !== false;
                  return (
                    <TouchableOpacity
                      key={doctor.id || index}
                      style={[
                        styles.doctorCard,
                        selectedDoctor?.id === doctor.id && styles.doctorCardSelected,
                        !isAvailable && styles.doctorCardUnavailable
                      ]}
                      onPress={() => {
                        if (isAvailable) {
                          setSelectedDoctor(doctor);
                          setSelectedTime('');
                          setCheckResult(null);
                          setStep(4);
                        }
                      }}
                      disabled={!isAvailable}
                    >
                      <View style={[styles.doctorAvatar, !isAvailable && styles.doctorAvatarUnavailable]}>
                        <Text style={styles.avatarText}>
                          {(doctor.nombre || doctor.first_name)?.[0]}{(doctor.apellido || doctor.last_name)?.[0]}
                        </Text>
                      </View>
                      <View style={styles.doctorInfo}>
                        <Text style={[styles.doctorName, !isAvailable && styles.doctorNameUnavailable]}>
                          Dr. {doctor.nombre || doctor.first_name} {doctor.apellido || doctor.last_name}
                        </Text>
                        <Text style={styles.doctorSpecialty}>
                          {doctor.especialidad || doctor.specialty || selectedDepartment?.name}
                        </Text>
                        {isAvailable ? (
                          <Text style={styles.slotsAvailable}>
                            {doctor.available_slots || 'Disponible'} {doctor.available_slots ? 'horarios' : ''}
                          </Text>
                        ) : (
                          <Text style={styles.slotsUnavailable}>
                            No disponible en esta fecha
                          </Text>
                        )}
                      </View>
                      {isAvailable && selectedDoctor?.id === doctor.id && (
                        <Ionicons name="checkmark-circle" size={24} color={COLORS.primary} />
                      )}
                      {!isAvailable && (
                        <Ionicons name="close-circle" size={24} color={COLORS.muted} />
                      )}
                    </TouchableOpacity>
                  );
                })
              )}
              <TouchableOpacity style={styles.backStepButton} onPress={() => setStep(2)}>
                <Ionicons name="arrow-back" size={18} color={COLORS.primary} />
                <Text style={styles.backStepText}>Volver</Text>
              </TouchableOpacity>
            </View>
          )}

          {/* Step 4: Select Time, Reason and Confirm */}
          {step === 4 && (
            <View>
              <Text style={styles.stepTitle}>Selecciona la hora</Text>
              <Text style={styles.dateSelected}>
                Fecha: {selectedDate} - Dr. {selectedDoctor?.nombre || selectedDoctor?.first_name}
              </Text>

              {selectedDoctor?.shift ? (
                <View style={styles.shiftHint}>
                  <Ionicons name="time-outline" size={16} color={COLORS.primary} />
                  <Text style={styles.shiftHintText}>Turno del doctor: {selectedDoctor.shift}</Text>
                </View>
              ) : null}

              <Text style={styles.label}>Escribe la hora (HH:MM)</Text>
              <View style={styles.timeCheckRow}>
                <TextInput
                  style={styles.timeInput}
                  placeholder="Ej. 14:30"
                  placeholderTextColor={COLORS.muted}
                  value={selectedTime}
                  onChangeText={(t) => {
                    let d = t.replace(/[^0-9]/g, '').slice(0, 4);
                    if (d.length >= 3) d = d.slice(0, 2) + ':' + d.slice(2);
                    setSelectedTime(d);
                    setCheckResult(null);
                  }}
                  keyboardType="number-pad"
                  maxLength={5}
                />
                <TouchableOpacity style={styles.verifyBtn} onPress={verifyTime} disabled={checking}>
                  {checking ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.verifyBtnText}>Verificar</Text>}
                </TouchableOpacity>
              </View>

              {checkResult ? (
                <View style={[styles.checkBox, checkResult.available ? styles.checkOk : styles.checkBad]}>
                  <Ionicons name={checkResult.available ? 'checkmark-circle' : 'close-circle'} size={18} color={checkResult.available ? '#16a34a' : '#dc2626'} />
                  <Text style={[styles.checkText, { color: checkResult.available ? '#16a34a' : '#dc2626' }]}>
                    {checkResult.available ? 'Disponible a esa hora' : checkResult.reason}
                  </Text>
                </View>
              ) : null}

              <Text style={styles.label}>Motivo de la consulta (opcional)</Text>
              <TextInput
                style={styles.reasonInput}
                placeholder="Describe brevemente el motivo..."
                placeholderTextColor={COLORS.muted}
                value={reason}
                onChangeText={setReason}
                multiline
                numberOfLines={3}
                textAlignVertical="top"
              />

              <View style={styles.summaryCard}>
                <Text style={styles.summaryTitle}>Resumen de tu cita</Text>
                <View style={styles.summaryRow}>
                  <Ionicons name="business" size={18} color={COLORS.primary} />
                  <Text style={styles.summaryText}>{selectedDepartment?.name}</Text>
                </View>
                <View style={styles.summaryRow}>
                  <Ionicons name="calendar" size={18} color={COLORS.primary} />
                  <Text style={styles.summaryText}>
                    {new Date(selectedDate + 'T12:00:00').toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' })}
                  </Text>
                </View>
                <View style={styles.summaryRow}>
                  <Ionicons name="person" size={18} color={COLORS.primary} />
                  <Text style={styles.summaryText}>
                    Dr. {selectedDoctor?.nombre || selectedDoctor?.first_name} {selectedDoctor?.apellido || selectedDoctor?.last_name}
                  </Text>
                </View>
                {selectedTime && (
                  <View style={styles.summaryRow}>
                    <Ionicons name="time" size={18} color={COLORS.primary} />
                    <Text style={styles.summaryText}>{selectedTime}</Text>
                  </View>
                )}
              </View>

              <View style={styles.navButtons}>
                <TouchableOpacity style={styles.backStepButton} onPress={() => setStep(3)}>
                  <Ionicons name="arrow-back" size={18} color={COLORS.primary} />
                  <Text style={styles.backStepText}>Volver</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.submitButton, (!checkResult?.available || submitting) && styles.submitButtonDisabled]}
                  onPress={handleSubmit}
                  disabled={!checkResult?.available || submitting}
                >
                  {submitting ? (
                    <ActivityIndicator color={COLORS.white} />
                  ) : (
                    <>
                      <Ionicons name="checkmark-circle" size={18} color={COLORS.white} />
                      <Text style={styles.submitButtonText}>Confirmar Cita</Text>
                    </>
                  )}
                </TouchableOpacity>
              </View>
            </View>
          )}

        </View>
        <View style={styles.bottomPadding} />
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f8fafc',
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#f8fafc',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: SIZES.md,
    paddingTop: SIZES.xxl + SIZES.sm,
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  closeButton: {
    width: 44,
    height: 44,
    justifyContent: 'center',
    alignItems: 'center',
  },
  headerCenter: {
    alignItems: 'center',
  },
  headerTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '700',
    color: COLORS.text,
  },
  headerSubtitle: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginTop: 2,
  },
  headerRight: {
    width: 44,
  },
  progressContainer: {
    backgroundColor: COLORS.white,
    paddingHorizontal: SIZES.md,
    paddingBottom: SIZES.md,
  },
  progressBar: {
    height: 4,
    backgroundColor: COLORS.border,
    borderRadius: 2,
    marginBottom: SIZES.sm,
  },
  progressFill: {
    height: '100%',
    backgroundColor: COLORS.primary,
    borderRadius: 2,
  },
  stepsRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  stepItem: {
    alignItems: 'center',
    flex: 1,
  },
  stepDot: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: COLORS.border,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 4,
  },
  stepDotActive: {
    backgroundColor: COLORS.primary,
  },
  stepDotCompleted: {
    backgroundColor: COLORS.primary,
  },
  stepNumber: {
    fontSize: 10,
    color: COLORS.muted,
    fontWeight: '600',
  },
  stepNumberActive: {
    color: COLORS.white,
  },
  stepLabel: {
    fontSize: 10,
    color: COLORS.muted,
  },
  stepLabelActive: {
    color: COLORS.primary,
    fontWeight: '600',
  },
  content: {
    padding: SIZES.md,
  },
  bottomPadding: {
    height: SIZES.xxl,
  },
  stepTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '600',
    color: COLORS.text,
    marginBottom: SIZES.xs,
  },
  stepHint: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginBottom: SIZES.md,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: SIZES.xxl,
  },
  emptyText: {
    fontSize: SIZES.fontSm,
    color: COLORS.muted,
    marginTop: SIZES.sm,
  },
  selectedInfoRow: {
    flexDirection: 'row',
    gap: SIZES.sm,
    marginBottom: SIZES.md,
  },
  optionsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SIZES.sm,
  },
  optionCard: {
    width: '48%',
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: COLORS.border,
    ...SHADOWS.small,
  },
  optionCardSelected: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  optionText: {
    fontSize: SIZES.fontSm,
    fontWeight: '500',
    color: COLORS.text,
    marginTop: SIZES.sm,
    textAlign: 'center',
  },
  optionTextSelected: {
    color: COLORS.white,
  },
  doctorCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: SIZES.sm,
    borderWidth: 2,
    borderColor: COLORS.border,
    ...SHADOWS.small,
  },
  doctorCardSelected: {
    borderColor: COLORS.primary,
  },
  doctorAvatar: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
  },
  avatarText: {
    color: COLORS.white,
    fontSize: SIZES.fontMd,
    fontWeight: '700',
  },
  doctorInfo: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  doctorName: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  doctorSpecialty: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  slotsAvailable: {
    fontSize: SIZES.fontXs,
    color: COLORS.primary,
    marginTop: 2,
  },
  slotsUnavailable: {
    fontSize: SIZES.fontXs,
    color: COLORS.danger,
    marginTop: 2,
  },
  doctorCardUnavailable: {
    opacity: 0.6,
    backgroundColor: '#f5f5f5',
  },
  doctorAvatarUnavailable: {
    backgroundColor: COLORS.muted,
  },
  doctorNameUnavailable: {
    color: COLORS.muted,
  },
  changeDateButton: {
    marginTop: SIZES.md,
    paddingHorizontal: SIZES.md,
    paddingVertical: SIZES.sm,
    backgroundColor: COLORS.primary,
    borderRadius: SIZES.radiusSm,
  },
  changeDateText: {
    color: COLORS.white,
    fontWeight: '600',
  },
  dateSelected: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    marginBottom: SIZES.md,
    fontWeight: '500',
  },
  loadingAvailability: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: SIZES.lg,
  },
  loadingText: {
    marginLeft: SIZES.sm,
    color: COLORS.textSecondary,
  },
  noAvailability: {
    alignItems: 'center',
    padding: SIZES.xl,
  },
  noAvailabilityText: {
    fontSize: SIZES.fontSm,
    color: COLORS.muted,
    textAlign: 'center',
    marginTop: SIZES.md,
  },
  noSlotsText: {
    fontSize: SIZES.fontSm,
    color: COLORS.muted,
    textAlign: 'center',
    padding: SIZES.md,
  },
  label: {
    fontSize: SIZES.fontSm,
    fontWeight: '500',
    color: COLORS.text,
    marginBottom: SIZES.sm,
    marginTop: SIZES.md,
  },
  dateInput: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  hint: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginTop: SIZES.xs,
  },
  selectedBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: SIZES.sm,
    paddingVertical: 6,
    borderRadius: SIZES.radiusSm,
    alignSelf: 'flex-start',
    marginBottom: SIZES.md,
    gap: 6,
  },
  selectedBadgeText: {
    fontSize: SIZES.fontXs,
    fontWeight: '600',
    color: COLORS.primary,
  },
  sectionLabel: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.text,
    marginBottom: SIZES.sm,
    marginTop: SIZES.md,
  },
  // Estilos del calendario
  calendarContainer: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    ...SHADOWS.small,
  },
  calendarHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SIZES.md,
  },
  calendarNavButton: {
    padding: SIZES.xs,
  },
  calendarNavDisabled: {
    opacity: 0.3,
  },
  calendarMonthText: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
    textTransform: 'capitalize',
  },
  weekDaysRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    marginBottom: SIZES.sm,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingBottom: SIZES.sm,
  },
  weekDayText: {
    width: (width - SIZES.md * 4) / 7,
    textAlign: 'center',
    fontSize: SIZES.fontXs,
    fontWeight: '600',
    color: COLORS.textSecondary,
  },
  weekDaySunday: {
    color: COLORS.danger,
  },
  calendarGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  calendarDayWrapper: {
    width: (width - SIZES.md * 4) / 7,
    aspectRatio: 1,
    padding: 2,
  },
  calendarDayEmpty: {
    flex: 1,
  },
  calendarDay: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    borderRadius: 100,
  },
  calendarDayToday: {
    borderWidth: 2,
    borderColor: COLORS.primary,
  },
  calendarDaySelected: {
    backgroundColor: COLORS.primary,
  },
  calendarDayDisabled: {
    opacity: 0.3,
  },
  calendarDayText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    fontWeight: '500',
  },
  calendarDaySunday: {
    color: COLORS.danger,
  },
  calendarDayTodayText: {
    color: COLORS.primary,
    fontWeight: '700',
  },
  calendarDaySelectedText: {
    color: COLORS.white,
    fontWeight: '700',
  },
  calendarDayDisabledText: {
    color: COLORS.muted,
  },
  selectedDateBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    padding: SIZES.sm,
    borderRadius: SIZES.radiusSm,
    marginTop: SIZES.md,
    gap: SIZES.xs,
  },
  selectedDateText: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '500',
    textTransform: 'capitalize',
  },
  timeGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SIZES.sm,
  },
  timeSlot: {
    paddingHorizontal: SIZES.md,
    paddingVertical: SIZES.sm,
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radiusSm,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  timeSlotSelected: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  timeText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
  },
  timeTextSelected: {
    color: COLORS.white,
  },
  navButtons: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: SIZES.lg,
  },
  backStepButton: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.sm,
  },
  backStepText: {
    color: COLORS.primary,
    marginLeft: SIZES.xs,
    fontWeight: '500',
  },
  nextButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primary,
    paddingHorizontal: SIZES.lg,
    paddingVertical: SIZES.sm,
    borderRadius: SIZES.radiusSm,
    gap: SIZES.xs,
  },
  nextButtonDisabled: {
    opacity: 0.5,
  },
  nextButtonText: {
    color: COLORS.white,
    fontWeight: '600',
  },
  reasonInput: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    borderWidth: 1,
    borderColor: COLORS.border,
    minHeight: 120,
  },
  shiftHint: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: COLORS.primaryLight, padding: 10, borderRadius: SIZES.radiusSm, marginBottom: SIZES.sm },
  shiftHintText: { color: COLORS.primary, fontWeight: '600', fontSize: SIZES.fontSm },
  timeCheckRow: { flexDirection: 'row', gap: SIZES.sm, alignItems: 'center' },
  timeInput: { flex: 1, backgroundColor: COLORS.white, borderRadius: SIZES.radiusSm, padding: SIZES.md, fontSize: SIZES.fontLg, borderWidth: 1, borderColor: COLORS.border, fontWeight: '700', letterSpacing: 1 },
  verifyBtn: { backgroundColor: COLORS.primary, borderRadius: SIZES.radiusSm, paddingHorizontal: 18, paddingVertical: 14, alignItems: 'center', justifyContent: 'center' },
  verifyBtnText: { color: '#fff', fontWeight: '700', fontSize: SIZES.fontMd },
  checkBox: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 12, borderRadius: SIZES.radiusSm, marginTop: SIZES.sm },
  checkOk: { backgroundColor: '#dcfce7' },
  checkBad: { backgroundColor: '#fee2e2' },
  checkText: { flex: 1, fontWeight: '600', fontSize: SIZES.fontSm },
  summaryCard: {
    backgroundColor: COLORS.primaryLight,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    marginTop: SIZES.lg,
  },
  summaryTitle: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.primary,
    marginBottom: SIZES.md,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: SIZES.sm,
  },
  summaryText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    marginLeft: SIZES.sm,
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primary,
    paddingHorizontal: SIZES.lg,
    paddingVertical: SIZES.sm,
    borderRadius: SIZES.radiusSm,
    gap: SIZES.xs,
  },
  submitButtonDisabled: {
    opacity: 0.7,
  },
  submitButtonText: {
    color: COLORS.white,
    fontWeight: '600',
  },
});

export default RequestAppointmentScreen;
