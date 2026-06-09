import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
  Modal,
  TextInput,
  Alert,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

const DoctorsScreen = () => {
  const [doctors, setDoctors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [ratingModal, setRatingModal] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState(null);
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadDoctors = async () => {
    try {
      const data = await api.getDoctors();
      setDoctors(data.doctors || data.results || []);
    } catch (error) {
      console.error('Error loading doctors:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadDoctors();
  }, []);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadDoctors();
  }, []);

  const openRatingModal = (doctor) => {
    setSelectedDoctor(doctor);
    setRating(0);
    setComment('');
    setRatingModal(true);
  };

  const submitRating = async () => {
    if (rating === 0) {
      Alert.alert('Error', 'Por favor selecciona una calificacion');
      return;
    }

    setSubmitting(true);
    try {
      await api.rateDoctor(selectedDoctor.id, rating, comment);
      Alert.alert('Exito', 'Gracias por tu calificacion');
      setRatingModal(false);
      loadDoctors(); // Refresh to show updated rating
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo enviar la calificacion');
    } finally {
      setSubmitting(false);
    }
  };

  const getInitials = (doctor) => {
    const first = doctor.nombre || doctor.first_name || '';
    const last = doctor.apellido || doctor.last_name || '';
    return `${first?.[0] || ''}${last?.[0] || ''}`.toUpperCase();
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
      <ScrollView
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        <View style={styles.header}>
          <Text style={styles.title}>Nuestros Doctores</Text>
          <Text style={styles.subtitle}>Califica a los doctores que te han atendido</Text>
        </View>

        <View style={styles.content}>
          {doctors.length === 0 ? (
            <View style={styles.emptyState}>
              <Ionicons name="people-outline" size={48} color={COLORS.muted} />
              <Text style={styles.emptyText}>No hay doctores disponibles</Text>
            </View>
          ) : (
            doctors.map((doctor, index) => (
              <View key={doctor.id || index} style={styles.doctorCard}>
                <View style={styles.doctorAvatar}>
                  <Text style={styles.avatarText}>
                    {getInitials(doctor)}
                  </Text>
                </View>
                <View style={styles.doctorInfo}>
                  <Text style={styles.doctorName}>
                    Dr. {doctor.nombre || doctor.first_name} {doctor.apellido || doctor.last_name}
                  </Text>
                  <Text style={styles.doctorSpecialty}>
                    {doctor.especialidad || doctor.specialty || 'Medicina General'}
                  </Text>
                  <View style={styles.ratingContainer}>
                    {[1, 2, 3, 4, 5].map((star) => (
                      <Ionicons
                        key={star}
                        name={star <= (doctor.rating || doctor.average_rating || 0) ? 'star' : 'star-outline'}
                        size={14}
                        color={COLORS.warning}
                      />
                    ))}
                    <Text style={styles.ratingText}>
                      {(doctor.rating || doctor.average_rating || 0).toFixed(1)} ({doctor.review_count || doctor.total_reviews || 0})
                    </Text>
                  </View>
                </View>
                <TouchableOpacity
                  style={styles.rateButton}
                  onPress={() => openRatingModal(doctor)}
                >
                  <Ionicons name="star" size={16} color={COLORS.white} />
                  <Text style={styles.rateButtonText}>Calificar</Text>
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>
      </ScrollView>

      {/* Rating Modal */}
      <Modal
        visible={ratingModal}
        transparent
        animationType="fade"
        onRequestClose={() => setRatingModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Calificar Doctor</Text>
              <TouchableOpacity onPress={() => setRatingModal(false)}>
                <Ionicons name="close" size={24} color={COLORS.muted} />
              </TouchableOpacity>
            </View>

            {selectedDoctor && (
              <View style={styles.modalDoctor}>
                <View style={styles.modalDoctorAvatar}>
                  <Text style={styles.avatarText}>
                    {getInitials(selectedDoctor)}
                  </Text>
                </View>
                <Text style={styles.modalDoctorName}>
                  Dr. {selectedDoctor.nombre || selectedDoctor.first_name} {selectedDoctor.apellido || selectedDoctor.last_name}
                </Text>
              </View>
            )}

            <Text style={styles.ratingLabel}>Tu calificacion</Text>
            <View style={styles.starsContainer}>
              {[1, 2, 3, 4, 5].map((star) => (
                <TouchableOpacity key={star} onPress={() => setRating(star)}>
                  <Ionicons
                    name={star <= rating ? 'star' : 'star-outline'}
                    size={40}
                    color={COLORS.warning}
                    style={styles.starIcon}
                  />
                </TouchableOpacity>
              ))}
            </View>

            <Text style={styles.ratingLabel}>Comentario (opcional)</Text>
            <TextInput
              style={styles.commentInput}
              placeholder="Escribe tu experiencia..."
              placeholderTextColor={COLORS.muted}
              value={comment}
              onChangeText={setComment}
              multiline
              numberOfLines={4}
              textAlignVertical="top"
            />

            <TouchableOpacity
              style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
              onPress={submitRating}
              disabled={submitting}
            >
              {submitting ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.submitButtonText}>Enviar Calificacion</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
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
    padding: SIZES.lg,
    paddingTop: SIZES.xxl,
  },
  title: {
    fontSize: SIZES.fontXl,
    fontWeight: '700',
    color: COLORS.text,
  },
  subtitle: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginTop: SIZES.xs,
  },
  content: {
    padding: SIZES.md,
    paddingTop: 0,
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
  doctorCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: SIZES.sm,
    ...SHADOWS.small,
  },
  doctorAvatar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
  },
  avatarText: {
    color: COLORS.white,
    fontSize: SIZES.fontLg,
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
    marginTop: 2,
  },
  ratingContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: SIZES.xs,
  },
  ratingText: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginLeft: SIZES.xs,
  },
  rateButton: {
    backgroundColor: COLORS.warning,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: SIZES.sm,
    paddingVertical: SIZES.xs,
    borderRadius: SIZES.radiusSm,
    gap: 4,
  },
  rateButtonText: {
    color: COLORS.white,
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  // Modal styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: SIZES.lg,
  },
  modalContent: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radiusLg,
    padding: SIZES.lg,
    width: '100%',
    maxWidth: 400,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SIZES.lg,
  },
  modalTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '700',
    color: COLORS.text,
  },
  modalDoctor: {
    alignItems: 'center',
    marginBottom: SIZES.lg,
  },
  modalDoctorAvatar: {
    width: 64,
    height: 64,
    borderRadius: 32,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: SIZES.sm,
  },
  modalDoctorName: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  ratingLabel: {
    fontSize: SIZES.fontSm,
    fontWeight: '500',
    color: COLORS.text,
    marginBottom: SIZES.sm,
  },
  starsContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginBottom: SIZES.lg,
  },
  starIcon: {
    marginHorizontal: SIZES.xs,
  },
  commentInput: {
    backgroundColor: COLORS.background,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    color: COLORS.text,
    minHeight: 100,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: SIZES.lg,
  },
  submitButton: {
    backgroundColor: COLORS.primary,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    alignItems: 'center',
  },
  submitButtonDisabled: {
    opacity: 0.7,
  },
  submitButtonText: {
    color: COLORS.white,
    fontSize: SIZES.fontMd,
    fontWeight: '600',
  },
});

export default DoctorsScreen;
