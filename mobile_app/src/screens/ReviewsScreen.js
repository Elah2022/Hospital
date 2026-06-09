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

export default function ReviewsScreen({ navigation }) {
  const [activeTab, setActiveTab] = useState('doctors');
  const [doctors, setDoctors] = useState([]);
  const [nurses, setNurses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [ratingModal, setRatingModal] = useState(false);
  const [selectedStaff, setSelectedStaff] = useState(null);
  const [staffType, setStaffType] = useState('doctor');
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [reviewsModal, setReviewsModal] = useState(false);
  const [docReviews, setDocReviews] = useState([]);
  const [reviewsDoctor, setReviewsDoctor] = useState(null);
  const [loadingReviews, setLoadingReviews] = useState(false);

  const openDoctorReviews = async (doctor) => {
    setReviewsDoctor(doctor);
    setReviewsModal(true);
    setLoadingReviews(true);
    try {
      const data = await api.getDoctorReviews(doctor.id);
      setDocReviews(data.reviews || []);
    } catch (e) { setDocReviews([]); }
    finally { setLoadingReviews(false); }
  };

  const loadData = async () => {
    try {
      const [doctorsData, nursesData] = await Promise.all([
        api.getDoctorsToRate(),
        api.getNursesToRate(),
      ]);
      setDoctors(doctorsData.doctors || []);
      setNurses(nursesData.nurses || []);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadData();
  }, []);

  const openRatingModal = (staff, type) => {
    if (staff.my_rating) {
      Alert.alert('Ya calificaste', 'Ya enviaste tu calificación para este empleado. No se puede modificar.');
      return;
    }
    setSelectedStaff(staff);
    setStaffType(type);
    setRating(0);
    setComment('');
    setRatingModal(true);
  };

  const submitRating = async () => {
    if (rating === 0) {
      Alert.alert('Error', 'Por favor selecciona una calificación');
      return;
    }

    setSubmitting(true);
    try {
      if (staffType === 'doctor') {
        await api.rateDoctor(selectedStaff.id, rating, comment);
      } else {
        await api.rateNurse(selectedStaff.id, rating, comment);
      }
      Alert.alert('Gracias', 'Tu calificación ha sido enviada');
      setRatingModal(false);
      loadData();
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo enviar la calificación');
    } finally {
      setSubmitting(false);
    }
  };

  const renderStars = (currentRating, interactive = false, size = 20) => {
    const stars = [];
    for (let i = 1; i <= 5; i++) {
      stars.push(
        <TouchableOpacity
          key={i}
          disabled={!interactive}
          onPress={() => interactive && setRating(i)}
        >
          <Ionicons
            name={i <= currentRating ? 'star' : 'star-outline'}
            size={size}
            color={i <= currentRating ? COLORS.warning : COLORS.muted}
          />
        </TouchableOpacity>
      );
    }
    return <View style={styles.starsRow}>{stars}</View>;
  };

  const renderStaffCard = (staff, type) => (
    <TouchableOpacity
      key={staff.id}
      style={styles.staffCard}
      onPress={() => openRatingModal(staff, type)}
    >
      <View style={[styles.staffAvatar, type === 'nurse' && styles.nurseAvatar]}>
        <Text style={styles.avatarText}>
          {staff.first_name?.[0]}{staff.last_name?.[0]}
        </Text>
      </View>
      <View style={styles.staffInfo}>
        <Text style={styles.staffName}>
          {type === 'doctor' ? 'Dr. ' : ''}{staff.first_name} {staff.last_name}
        </Text>
        <Text style={styles.staffRole}>
          {type === 'doctor' ? (staff.specialty || 'Médico General') : (staff.role || 'Enfermera')}
        </Text>
        <Text style={styles.appointmentsCount}>
          {staff.appointments_count} {staff.appointments_count === 1 ? 'cita' : 'citas'} atendidas
        </Text>
        {staff.my_rating ? (
          <View style={styles.myRatingRow}>
            <Text style={styles.myRatingLabel}>Tu calificación:</Text>
            {renderStars(staff.my_rating, false, 16)}
          </View>
        ) : (
          <View style={styles.pendingRating}>
            <Ionicons name="star-outline" size={14} color={COLORS.warning} />
            <Text style={styles.pendingRatingText}>Toca para calificar</Text>
          </View>
        )}
      </View>
      <View style={styles.avgRating}>
        <Ionicons name="star" size={20} color={COLORS.warning} />
        <Text style={styles.avgRatingText}>
          {staff.avg_rating?.toFixed(1) || '-'}
        </Text>
        {type === 'doctor' && (
          <TouchableOpacity onPress={() => openDoctorReviews(staff)} style={styles.seeReviewsBtn}>
            <Text style={styles.seeReviewsText}>Ver reseñas</Text>
          </TouchableOpacity>
        )}
      </View>
    </TouchableOpacity>
  );

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  const currentList = activeTab === 'doctors' ? doctors : nurses;

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => navigation.goBack()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={COLORS.text} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Calificaciones</Text>
        <View style={styles.headerRight} />
      </View>

      {/* Tabs */}
      <View style={styles.tabContainer}>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'doctors' && styles.tabActive]}
          onPress={() => setActiveTab('doctors')}
        >
          <Ionicons
            name="medkit-outline"
            size={18}
            color={activeTab === 'doctors' ? COLORS.primary : COLORS.muted}
          />
          <Text style={[styles.tabText, activeTab === 'doctors' && styles.tabTextActive]}>
            Doctores ({doctors.length})
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'nurses' && styles.tabActive]}
          onPress={() => setActiveTab('nurses')}
        >
          <Ionicons
            name="heart-outline"
            size={18}
            color={activeTab === 'nurses' ? COLORS.primary : COLORS.muted}
          />
          <Text style={[styles.tabText, activeTab === 'nurses' && styles.tabTextActive]}>
            Enfermeras ({nurses.length})
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        <Text style={styles.infoText}>
          Solo puedes calificar al personal que te ha atendido.
        </Text>

        {currentList.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="star-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>
              Sin {activeTab === 'doctors' ? 'doctores' : 'enfermeras'} para calificar
            </Text>
            <Text style={styles.emptyText}>
              Cuando {activeTab === 'doctors' ? 'un doctor' : 'una enfermera'} te atienda, podrás calificar aquí.
            </Text>
          </View>
        ) : (
          currentList.map((staff) => renderStaffCard(staff, activeTab === 'doctors' ? 'doctor' : 'nurse'))
        )}
        <View style={{ height: SIZES.xxl }} />
      </ScrollView>

      {/* Modal de calificación */}
      <Modal
        visible={ratingModal}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setRatingModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>
                Calificar {staffType === 'doctor' ? 'Doctor' : 'Enfermera'}
              </Text>
              <TouchableOpacity onPress={() => setRatingModal(false)}>
                <Ionicons name="close" size={24} color={COLORS.text} />
              </TouchableOpacity>
            </View>

            {selectedStaff && (
              <>
                <View style={styles.modalStaffInfo}>
                  <View style={[styles.staffAvatarLarge, staffType === 'nurse' && styles.nurseAvatar]}>
                    <Text style={styles.avatarTextLarge}>
                      {selectedStaff.first_name?.[0]}{selectedStaff.last_name?.[0]}
                    </Text>
                  </View>
                  <Text style={styles.modalStaffName}>
                    {staffType === 'doctor' ? 'Dr. ' : ''}{selectedStaff.first_name} {selectedStaff.last_name}
                  </Text>
                  <Text style={styles.modalRole}>
                    {staffType === 'doctor'
                      ? (selectedStaff.specialty || 'Médico General')
                      : (selectedStaff.role || 'Enfermera')}
                  </Text>
                </View>

                <Text style={styles.ratingLabel}>¿Cómo calificarías tu experiencia?</Text>
                <View style={styles.ratingContainer}>
                  {renderStars(rating, true, 36)}
                </View>

                <Text style={styles.commentLabel}>Comentario (opcional)</Text>
                <TextInput
                  style={styles.commentInput}
                  placeholder="Escribe un comentario..."
                  placeholderTextColor={COLORS.muted}
                  value={comment}
                  onChangeText={setComment}
                  multiline
                  numberOfLines={3}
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
                    <Text style={styles.submitButtonText}>Enviar Calificación</Text>
                  )}
                </TouchableOpacity>
              </>
            )}
          </View>
        </View>
      </Modal>

      {/* Modal: todas las resenas del doctor */}
      <Modal visible={reviewsModal} transparent animationType="slide" onRequestClose={() => setReviewsModal(false)}>
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '80%' }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Reseñas {reviewsDoctor ? `de Dr. ${reviewsDoctor.first_name} ${reviewsDoctor.last_name}` : ''}</Text>
              <TouchableOpacity onPress={() => setReviewsModal(false)}>
                <Ionicons name="close" size={24} color={COLORS.textSecondary} />
              </TouchableOpacity>
            </View>
            {loadingReviews ? (
              <ActivityIndicator size="large" color={COLORS.primary} style={{ marginVertical: 30 }} />
            ) : docReviews.length === 0 ? (
              <Text style={styles.noReviewsText}>Aún no hay reseñas para este doctor.</Text>
            ) : (
              <ScrollView style={{ maxHeight: 460 }}>
                {docReviews.map((r) => (
                  <View key={r.id} style={styles.reviewItem}>
                    <View style={styles.reviewItemHeader}>
                      <Text style={styles.reviewItemName}>{r.is_mine ? 'Tú' : r.reviewer_name}</Text>
                      <View style={{ flexDirection: 'row' }}>{renderStars(r.rating, false, 14)}</View>
                    </View>
                    {r.comment ? <Text style={styles.reviewItemComment}>{r.comment}</Text> : null}
                    {r.response ? (
                      <View style={styles.reviewResponse}>
                        <Text style={styles.reviewResponseLabel}>Respuesta del doctor:</Text>
                        <Text style={styles.reviewResponseText}>{r.response}</Text>
                      </View>
                    ) : null}
                    {r.helpful_count > 0 ? <Text style={styles.reviewHelpful}>👍 {r.helpful_count} útil(es)</Text> : null}
                  </View>
                ))}
              </ScrollView>
            )}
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: COLORS.background,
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
  backButton: {
    width: 44,
    height: 44,
    justifyContent: 'center',
    alignItems: 'center',
  },
  headerTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '700',
    color: COLORS.text,
  },
  headerRight: {
    width: 44,
  },
  tabContainer: {
    flexDirection: 'row',
    backgroundColor: COLORS.white,
    paddingHorizontal: SIZES.md,
    paddingBottom: SIZES.sm,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  tab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: SIZES.sm,
    gap: 6,
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
  },
  tabActive: {
    borderBottomColor: COLORS.primary,
  },
  tabText: {
    fontSize: SIZES.fontSm,
    color: COLORS.muted,
    fontWeight: '500',
  },
  tabTextActive: {
    color: COLORS.primary,
    fontWeight: '600',
  },
  content: {
    flex: 1,
    padding: SIZES.md,
  },
  infoText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginBottom: SIZES.md,
    textAlign: 'center',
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
  staffCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    marginBottom: SIZES.sm,
    ...SHADOWS.small,
  },
  staffAvatar: {
    width: 50,
    height: 50,
    borderRadius: 25,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
  },
  nurseAvatar: {
    backgroundColor: '#10b981',
  },
  avatarText: {
    color: COLORS.white,
    fontSize: SIZES.fontMd,
    fontWeight: '700',
  },
  staffInfo: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  staffName: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  staffRole: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  appointmentsCount: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginTop: 2,
  },
  myRatingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: SIZES.xs,
    gap: SIZES.xs,
  },
  myRatingLabel: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
  },
  editHint: {
    fontSize: SIZES.fontXs,
    color: COLORS.primary,
    fontWeight: '600',
  },
  starsRow: {
    flexDirection: 'row',
    gap: 2,
  },
  pendingRating: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: SIZES.xs,
    gap: 4,
  },
  pendingRatingText: {
    fontSize: SIZES.fontXs,
    color: COLORS.warning,
  },
  avgRating: {
    alignItems: 'center',
  },
  avgRatingText: {
    fontSize: SIZES.fontMd,
    fontWeight: '700',
    color: COLORS.text,
  },
  seeReviewsBtn: { marginTop: 6, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, backgroundColor: COLORS.primaryLight },
  seeReviewsText: { fontSize: SIZES.fontXs, color: COLORS.primary, fontWeight: '600' },
  noReviewsText: { textAlign: 'center', color: COLORS.textSecondary, marginVertical: 24 },
  reviewItem: { borderBottomWidth: 1, borderBottomColor: COLORS.border, paddingVertical: 12 },
  reviewItemHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  reviewItemName: { fontWeight: '700', color: COLORS.text, fontSize: SIZES.fontSm },
  reviewItemComment: { color: COLORS.text, fontSize: SIZES.fontSm },
  reviewResponse: { marginTop: 6, padding: 10, backgroundColor: COLORS.primaryLight, borderRadius: 8, borderLeftWidth: 3, borderLeftColor: COLORS.primary },
  reviewResponseLabel: { fontSize: SIZES.fontXs, fontWeight: '700', color: COLORS.primary },
  reviewResponseText: { fontSize: SIZES.fontSm, color: COLORS.text, marginTop: 2 },
  reviewHelpful: { fontSize: SIZES.fontXs, color: COLORS.textSecondary, marginTop: 6 },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: COLORS.white,
    borderTopLeftRadius: SIZES.radiusXl,
    borderTopRightRadius: SIZES.radiusXl,
    padding: SIZES.lg,
    paddingBottom: SIZES.xxl,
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
  modalStaffInfo: {
    alignItems: 'center',
    marginBottom: SIZES.lg,
  },
  staffAvatarLarge: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: COLORS.primary,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: SIZES.sm,
  },
  avatarTextLarge: {
    color: COLORS.white,
    fontSize: SIZES.fontXl,
    fontWeight: '700',
  },
  modalStaffName: {
    fontSize: SIZES.fontLg,
    fontWeight: '600',
    color: COLORS.text,
  },
  modalRole: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  ratingLabel: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    textAlign: 'center',
    marginBottom: SIZES.sm,
  },
  ratingContainer: {
    alignItems: 'center',
    marginBottom: SIZES.lg,
  },
  commentLabel: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    marginBottom: SIZES.sm,
  },
  commentInput: {
    backgroundColor: COLORS.background,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    minHeight: 100,
    marginBottom: SIZES.lg,
  },
  submitButton: {
    backgroundColor: COLORS.primary,
    borderRadius: SIZES.radius,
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
