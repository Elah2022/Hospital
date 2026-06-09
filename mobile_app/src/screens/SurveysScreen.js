import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
  TextInput,
  Alert,
  Modal,
  AppState,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

const SURVEY_POLLING_INTERVAL = 30000; // 30 seconds

const SurveysScreen = ({ navigation }) => {
  const [surveys, setSurveys] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Modal state
  const [modalVisible, setModalVisible] = useState(false);
  const [selectedSurvey, setSelectedSurvey] = useState(null);
  const [answers, setAnswers] = useState({});
  const [comment, setComment] = useState('');
  const [isAnonymous, setIsAnonymous] = useState(false);

  // Polling refs
  const pollingRef = useRef(null);
  const appStateRef = useRef(AppState.currentState);

  const loadSurveys = useCallback(async (silent = false) => {
    try {
      const data = await api.getSurveys();
      setSurveys(data.surveys || []);
    } catch (error) {
      if (!silent) {
        console.error('Error loading surveys:', error);
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  // Start polling for new surveys
  const startPolling = useCallback(() => {
    if (pollingRef.current) return;
    pollingRef.current = setInterval(() => {
      loadSurveys(true); // Silent refresh
    }, SURVEY_POLLING_INTERVAL);
  }, [loadSurveys]);

  // Stop polling
  const stopPolling = useCallback(() => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  }, []);

  // Handle app state changes (pause polling when app is in background)
  useEffect(() => {
    const subscription = AppState.addEventListener('change', nextAppState => {
      if (appStateRef.current.match(/inactive|background/) && nextAppState === 'active') {
        loadSurveys(true);
        startPolling();
      } else if (nextAppState.match(/inactive|background/)) {
        stopPolling();
      }
      appStateRef.current = nextAppState;
    });

    return () => {
      subscription?.remove();
      stopPolling();
    };
  }, [loadSurveys, startPolling, stopPolling]);

  // Start/stop polling when screen is focused/blurred
  useFocusEffect(
    useCallback(() => {
      loadSurveys();
      startPolling();
      return () => {
        stopPolling();
      };
    }, [loadSurveys, startPolling, stopPolling])
  );

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadSurveys(false);
  }, [loadSurveys]);

  const openSurvey = (survey) => {
    setSelectedSurvey(survey);
    // If survey is answered, load the previous answers
    if (survey.is_answered && survey.your_answers) {
      // Convert string keys to numbers if needed for answers
      const loadedAnswers = {};
      Object.entries(survey.your_answers).forEach(([key, value]) => {
        // Try to convert numeric strings to numbers for rating questions
        const numValue = parseInt(value);
        loadedAnswers[key] = !isNaN(numValue) && value === String(numValue) ? numValue : value;
      });
      setAnswers(loadedAnswers);
      setComment(survey.your_comment || '');
    } else {
      setAnswers({});
      setComment('');
    }
    setIsAnonymous(false);
    setModalVisible(true);
  };

  const setAnswer = (questionId, value) => {
    setAnswers(prev => ({
      ...prev,
      [questionId]: value,
    }));
  };

  const validateAnswers = () => {
    if (!selectedSurvey?.questions?.length) {
      return true; // No questions, allow submit
    }

    for (const question of selectedSurvey.questions) {
      if (question.is_required) {
        const answer = answers[question.id];
        if (!answer && answer !== 0) {
          Alert.alert('Error', `Por favor responde: "${question.question_text}"`);
          return false;
        }
      }
    }
    return true;
  };

  const submitSurvey = async () => {
    if (!validateAnswers()) {
      return;
    }

    setSubmitting(true);
    try {
      // Calculate rating from rating-type questions or default to 3
      let rating = 3;
      const ratingAnswers = [];
      if (selectedSurvey?.questions) {
        for (const q of selectedSurvey.questions) {
          if (q.question_type === 'rating' && answers[q.id]) {
            ratingAnswers.push(parseInt(answers[q.id]));
          }
        }
      }
      if (ratingAnswers.length > 0) {
        rating = Math.round(ratingAnswers.reduce((a, b) => a + b, 0) / ratingAnswers.length);
      }

      await api.submitSurvey(selectedSurvey.id, {
        rating,
        comment,
        is_anonymous: isAnonymous,
        answers,
      });
      // Close modal first, then show alert and reload
      setModalVisible(false);
      setSelectedSurvey(null);
      loadSurveys(); // Reload to remove answered survey
      Alert.alert('Gracias', 'Tu respuesta ha sido enviada correctamente');
    } catch (error) {
      Alert.alert('Error', error.message || 'No se pudo enviar la encuesta');
    } finally {
      setSubmitting(false);
    }
  };

  // Render stars for rating question
  const renderStars = (questionId, currentValue) => {
    const isReadOnly = selectedSurvey?.is_answered;
    return (
      <View style={styles.starsContainer}>
        {[1, 2, 3, 4, 5].map((star) => (
          <TouchableOpacity
            key={star}
            onPress={() => !isReadOnly && setAnswer(questionId, star)}
            disabled={isReadOnly}
            style={isReadOnly && { opacity: 0.7 }}
          >
            <Ionicons
              name={star <= (currentValue || 0) ? 'star' : 'star-outline'}
              size={32}
              color={star <= (currentValue || 0) ? COLORS.warning : COLORS.muted}
              style={styles.star}
            />
          </TouchableOpacity>
        ))}
      </View>
    );
  };

  // Render multiple choice options
  const renderMultipleChoice = (question) => {
    const currentValue = answers[question.id];
    const isReadOnly = selectedSurvey?.is_answered;
    return (
      <View style={[styles.optionsContainer, isReadOnly && { opacity: 0.7 }]}>
        {(question.options || []).map((option, index) => (
          <TouchableOpacity
            key={index}
            style={[
              styles.optionButton,
              currentValue === option && styles.optionButtonSelected,
            ]}
            onPress={() => !isReadOnly && setAnswer(question.id, option)}
            disabled={isReadOnly}
          >
            <View style={[
              styles.radioCircle,
              currentValue === option && styles.radioCircleSelected,
            ]}>
              {currentValue === option && <View style={styles.radioInner} />}
            </View>
            <Text style={[
              styles.optionText,
              currentValue === option && styles.optionTextSelected,
            ]}>
              {option}
            </Text>
          </TouchableOpacity>
        ))}
      </View>
    );
  };

  // Render yes/no buttons
  const renderYesNo = (questionId) => {
    const currentValue = answers[questionId];
    const isReadOnly = selectedSurvey?.is_answered;
    return (
      <View style={[styles.yesNoContainer, isReadOnly && { opacity: 0.7 }]}>
        <TouchableOpacity
          style={[
            styles.yesNoButton,
            currentValue === 'Si' && styles.yesNoButtonSelected,
          ]}
          onPress={() => !isReadOnly && setAnswer(questionId, 'Si')}
          disabled={isReadOnly}
        >
          <Ionicons
            name="checkmark-circle"
            size={24}
            color={currentValue === 'Si' ? COLORS.white : COLORS.success}
          />
          <Text style={[
            styles.yesNoText,
            currentValue === 'Si' && styles.yesNoTextSelected,
          ]}>Si</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[
            styles.yesNoButton,
            styles.noButton,
            currentValue === 'No' && styles.noButtonSelected,
          ]}
          onPress={() => !isReadOnly && setAnswer(questionId, 'No')}
          disabled={isReadOnly}
        >
          <Ionicons
            name="close-circle"
            size={24}
            color={currentValue === 'No' ? COLORS.white : COLORS.danger}
          />
          <Text style={[
            styles.yesNoText,
            currentValue === 'No' && styles.yesNoTextSelected,
          ]}>No</Text>
        </TouchableOpacity>
      </View>
    );
  };

  // Render text input
  const renderTextInput = (questionId) => {
    const isReadOnly = selectedSurvey?.is_answered;
    return (
      <TextInput
        style={[styles.textInputQuestion, isReadOnly && { opacity: 0.7, backgroundColor: '#f1f5f9' }]}
        placeholder="Escribe tu respuesta..."
        placeholderTextColor={COLORS.muted}
        value={answers[questionId] || ''}
        onChangeText={(text) => !isReadOnly && setAnswer(questionId, text)}
        multiline
        numberOfLines={3}
        textAlignVertical="top"
        editable={!isReadOnly}
      />
    );
  };

  // Render question based on type
  const renderQuestion = (question, index) => {
    return (
      <View key={question.id} style={styles.questionContainer}>
        <Text style={styles.questionNumber}>Pregunta {index + 1}</Text>
        <Text style={styles.questionText}>
          {question.question_text}
          {question.is_required && <Text style={styles.requiredMark}> *</Text>}
        </Text>

        {question.question_type === 'rating' && (
          <View style={styles.ratingWrapper}>
            {renderStars(question.id, answers[question.id])}
            <Text style={styles.ratingLabel}>
              {!answers[question.id] ? 'Selecciona una calificacion' :
               answers[question.id] === 1 ? 'Muy malo' :
               answers[question.id] === 2 ? 'Malo' :
               answers[question.id] === 3 ? 'Regular' :
               answers[question.id] === 4 ? 'Bueno' : 'Excelente'}
            </Text>
          </View>
        )}

        {question.question_type === 'multiple' && renderMultipleChoice(question)}
        {question.question_type === 'yesno' && renderYesNo(question.id)}
        {question.question_type === 'text' && renderTextInput(question.id)}
      </View>
    );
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
        <Text style={styles.title}>Encuestas</Text>
        <Text style={styles.subtitle}>Tu opinion nos ayuda a mejorar</Text>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        {surveys.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="clipboard-outline" size={64} color={COLORS.muted} />
            <Text style={styles.emptyTitle}>No hay encuestas disponibles</Text>
            <Text style={styles.emptyText}>
              Cuando haya encuestas disponibles, apareceran aqui
            </Text>
          </View>
        ) : (
          surveys.map((survey) => (
            <TouchableOpacity
              key={survey.id}
              style={[styles.surveyCard, survey.is_answered && styles.surveyCardAnswered]}
              onPress={() => openSurvey(survey)}
            >
              <View style={[styles.surveyIcon, survey.is_answered && styles.surveyIconAnswered]}>
                <Ionicons
                  name={survey.is_answered ? "checkmark-circle" : "clipboard"}
                  size={24}
                  color={COLORS.primary}
                />
              </View>
              <View style={styles.surveyInfo}>
                <View style={styles.surveyTitleRow}>
                  <Text style={[styles.surveyTitle, survey.is_answered && styles.surveyTitleAnswered]}>
                    {survey.title}
                  </Text>
                  {survey.is_answered && (
                    <View style={styles.answeredBadge}>
                      <Text style={styles.answeredBadgeText}>Contestada</Text>
                    </View>
                  )}
                </View>
                <Text style={[styles.surveyDepartment, survey.is_answered && styles.textMuted]}>
                  {survey.department}
                </Text>
                {survey.description && (
                  <Text style={[styles.surveyDescription, survey.is_answered && styles.textMuted]} numberOfLines={2}>
                    {survey.description}
                  </Text>
                )}
                {survey.is_answered && survey.your_rating ? (
                  <View style={styles.yourRatingContainer}>
                    <Text style={styles.yourRatingLabel}>Tu calificacion: </Text>
                    {[1, 2, 3, 4, 5].map((star) => (
                      <Ionicons
                        key={star}
                        name={star <= survey.your_rating ? 'star' : 'star-outline'}
                        size={14}
                        color={star <= survey.your_rating ? COLORS.warning : COLORS.muted}
                      />
                    ))}
                  </View>
                ) : (
                  survey.questions && survey.questions.length > 0 && (
                    <Text style={styles.questionCount}>
                      {survey.questions.length} pregunta{survey.questions.length !== 1 ? 's' : ''}
                    </Text>
                  )
                )}
              </View>
              <Ionicons
                name="chevron-forward"
                size={20}
                color={COLORS.muted}
              />
            </TouchableOpacity>
          ))
        )}
      </ScrollView>

      {/* Survey Modal */}
      <Modal
        animationType="slide"
        transparent={true}
        visible={modalVisible}
        onRequestClose={() => setModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{selectedSurvey?.title}</Text>
              <TouchableOpacity onPress={() => setModalVisible(false)}>
                <Ionicons name="close" size={24} color={COLORS.text} />
              </TouchableOpacity>
            </View>

            <ScrollView style={styles.modalScroll} showsVerticalScrollIndicator={false}>
              {selectedSurvey?.is_answered && (
                <View style={styles.answeredBanner}>
                  <Ionicons name="checkmark-circle" size={20} color={COLORS.primary} />
                  <Text style={styles.answeredBannerText}>
                    Ya contestaste esta encuesta{selectedSurvey.your_rating ? ` con ${selectedSurvey.your_rating} estrella${selectedSurvey.your_rating !== 1 ? 's' : ''}` : ''}
                  </Text>
                </View>
              )}

              {selectedSurvey?.description && (
                <Text style={styles.modalDescription}>{selectedSurvey.description}</Text>
              )}

              {/* Render questions dynamically */}
              {selectedSurvey?.questions && selectedSurvey.questions.length > 0 ? (
                selectedSurvey.questions.map((question, index) => renderQuestion(question, index))
              ) : (
                // Fallback to simple rating if no questions defined
                <View style={styles.questionContainer}>
                  <Text style={styles.questionText}>Tu calificacion general</Text>
                  <View style={styles.ratingWrapper}>
                    {renderStars('general_rating', answers['general_rating'])}
                    <Text style={styles.ratingLabel}>
                      {!answers['general_rating'] ? 'Selecciona una calificacion' :
                       answers['general_rating'] === 1 ? 'Muy malo' :
                       answers['general_rating'] === 2 ? 'Malo' :
                       answers['general_rating'] === 3 ? 'Regular' :
                       answers['general_rating'] === 4 ? 'Bueno' : 'Excelente'}
                    </Text>
                  </View>
                </View>
              )}

              {/* Show previous comment for answered surveys */}
              {selectedSurvey?.is_answered && selectedSurvey?.your_comment && !selectedSurvey.your_comment.startsWith('•') && (
                <View style={styles.previousCommentSection}>
                  <Text style={styles.previousCommentLabel}>Tu comentario:</Text>
                  <Text style={styles.previousCommentText}>{selectedSurvey.your_comment}</Text>
                </View>
              )}

              {/* Additional comments - only show if not answered */}
              {!selectedSurvey?.is_answered && (
                <>
                  <View style={styles.commentSection}>
                    <Text style={styles.commentLabel}>Comentarios adicionales (opcional)</Text>
                    <TextInput
                      style={styles.commentInput}
                      placeholder="Comparte tu experiencia..."
                      placeholderTextColor={COLORS.muted}
                      value={comment}
                      onChangeText={setComment}
                      multiline
                      numberOfLines={4}
                      textAlignVertical="top"
                    />
                  </View>

                  {selectedSurvey?.anonymous_responses && (
                    <TouchableOpacity
                      style={styles.anonymousOption}
                      onPress={() => setIsAnonymous(!isAnonymous)}
                    >
                      <Ionicons
                        name={isAnonymous ? 'checkbox' : 'square-outline'}
                        size={24}
                        color={COLORS.primary}
                      />
                      <Text style={styles.anonymousText}>Enviar de forma anonima</Text>
                    </TouchableOpacity>
                  )}

                  <TouchableOpacity
                    style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
                    onPress={submitSurvey}
                    disabled={submitting}
                  >
                    {submitting ? (
                      <ActivityIndicator color={COLORS.white} />
                    ) : (
                      <>
                        <Ionicons name="send" size={18} color={COLORS.white} />
                        <Text style={styles.submitButtonText}>Enviar Respuesta</Text>
                      </>
                    )}
                  </TouchableOpacity>
                </>
              )}

              <View style={{ height: 30 }} />
            </ScrollView>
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
    backgroundColor: COLORS.primary,
    padding: SIZES.lg,
    paddingTop: SIZES.xxl + SIZES.lg,
    borderBottomLeftRadius: SIZES.radiusXl,
    borderBottomRightRadius: SIZES.radiusXl,
  },
  title: {
    fontSize: SIZES.fontXl,
    fontWeight: '700',
    color: COLORS.white,
  },
  subtitle: {
    fontSize: SIZES.fontSm,
    color: 'rgba(255,255,255,0.8)',
    marginTop: SIZES.xs,
  },
  content: {
    flex: 1,
    padding: SIZES.md,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: SIZES.xxl,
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
  },
  surveyCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    padding: SIZES.md,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: SIZES.sm,
    ...SHADOWS.small,
  },
  surveyCardAnswered: {
    backgroundColor: '#f8fafc',
    borderWidth: 1,
    borderColor: '#e2e8f0',
  },
  surveyIcon: {
    width: 48,
    height: 48,
    borderRadius: SIZES.radiusSm,
    backgroundColor: COLORS.primaryLight,
    justifyContent: 'center',
    alignItems: 'center',
  },
  surveyIconAnswered: {
    backgroundColor: COLORS.primaryLight,
  },
  surveyInfo: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  surveyTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
  },
  surveyTitle: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  surveyTitleAnswered: {
    color: COLORS.textSecondary,
  },
  answeredBadge: {
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 12,
  },
  answeredBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: COLORS.primary,
  },
  surveyDepartment: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    marginTop: 2,
  },
  surveyDescription: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
    marginTop: SIZES.xs,
  },
  textMuted: {
    color: COLORS.muted,
  },
  questionCount: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginTop: SIZES.xs,
    fontStyle: 'italic',
  },
  yourRatingContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: SIZES.xs,
  },
  yourRatingLabel: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
    marginRight: 4,
  },
  answeredBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    padding: SIZES.md,
    borderRadius: SIZES.radiusSm,
    marginBottom: SIZES.md,
    gap: 8,
  },
  answeredBannerText: {
    flex: 1,
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '500',
  },
  previousCommentSection: {
    backgroundColor: '#f8fafc',
    padding: SIZES.md,
    borderRadius: SIZES.radiusSm,
    marginBottom: SIZES.md,
    borderLeftWidth: 3,
    borderLeftColor: COLORS.primary,
  },
  previousCommentLabel: {
    fontSize: SIZES.fontSm,
    fontWeight: '600',
    color: COLORS.text,
    marginBottom: SIZES.xs,
  },
  previousCommentText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    lineHeight: 20,
  },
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
    maxHeight: '90%',
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: SIZES.md,
  },
  modalTitle: {
    fontSize: SIZES.fontLg,
    fontWeight: '700',
    color: COLORS.text,
    flex: 1,
  },
  modalScroll: {
    flexGrow: 0,
  },
  modalDescription: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    marginBottom: SIZES.lg,
  },
  questionContainer: {
    marginBottom: SIZES.lg,
    paddingBottom: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  questionNumber: {
    fontSize: SIZES.fontXs,
    color: COLORS.primary,
    fontWeight: '600',
    marginBottom: SIZES.xs,
  },
  questionText: {
    fontSize: SIZES.fontMd,
    fontWeight: '500',
    color: COLORS.text,
    marginBottom: SIZES.md,
  },
  requiredMark: {
    color: COLORS.danger,
    fontWeight: '700',
  },
  ratingWrapper: {
    alignItems: 'center',
  },
  starsContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginVertical: SIZES.sm,
  },
  star: {
    marginHorizontal: SIZES.xs,
  },
  ratingLabel: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    textAlign: 'center',
  },
  optionsContainer: {
    marginTop: SIZES.xs,
  },
  optionButton: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.md,
    marginBottom: SIZES.sm,
    borderRadius: SIZES.radiusSm,
    backgroundColor: COLORS.background,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  optionButtonSelected: {
    backgroundColor: COLORS.primaryLight,
    borderColor: COLORS.primary,
  },
  radioCircle: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 2,
    borderColor: COLORS.muted,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: SIZES.sm,
  },
  radioCircleSelected: {
    borderColor: COLORS.primary,
  },
  radioInner: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: COLORS.primary,
  },
  optionText: {
    fontSize: SIZES.fontMd,
    color: COLORS.text,
    flex: 1,
  },
  optionTextSelected: {
    color: COLORS.primary,
    fontWeight: '500',
  },
  yesNoContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: SIZES.md,
  },
  yesNoButton: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: SIZES.md,
    paddingHorizontal: SIZES.lg,
    borderRadius: SIZES.radiusSm,
    backgroundColor: COLORS.background,
    borderWidth: 1,
    borderColor: COLORS.success,
    gap: SIZES.xs,
  },
  yesNoButtonSelected: {
    backgroundColor: COLORS.success,
  },
  noButton: {
    borderColor: COLORS.danger,
  },
  noButtonSelected: {
    backgroundColor: COLORS.danger,
  },
  yesNoText: {
    fontSize: SIZES.fontMd,
    fontWeight: '500',
    color: COLORS.text,
  },
  yesNoTextSelected: {
    color: COLORS.white,
  },
  textInputQuestion: {
    backgroundColor: COLORS.background,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    borderWidth: 1,
    borderColor: COLORS.border,
    minHeight: 80,
  },
  commentSection: {
    marginTop: SIZES.md,
    marginBottom: SIZES.md,
  },
  commentLabel: {
    fontSize: SIZES.fontSm,
    fontWeight: '500',
    color: COLORS.text,
    marginBottom: SIZES.sm,
  },
  commentInput: {
    backgroundColor: COLORS.background,
    borderRadius: SIZES.radiusSm,
    padding: SIZES.md,
    fontSize: SIZES.fontMd,
    borderWidth: 1,
    borderColor: COLORS.border,
    minHeight: 100,
  },
  anonymousOption: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: SIZES.md,
  },
  anonymousText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    marginLeft: SIZES.sm,
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: COLORS.primary,
    paddingVertical: SIZES.md,
    borderRadius: SIZES.radiusSm,
    marginTop: SIZES.lg,
    gap: SIZES.sm,
  },
  submitButtonDisabled: {
    opacity: 0.5,
  },
  submitButtonText: {
    color: COLORS.white,
    fontSize: SIZES.fontMd,
    fontWeight: '600',
  },
});

export default SurveysScreen;
