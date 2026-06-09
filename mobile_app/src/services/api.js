import { API_BASE_URL, API_ENDPOINTS } from '../constants/api';
import * as SecureStore from 'expo-secure-store';

class ApiService {
  constructor() {
    this.baseUrl = API_BASE_URL;
    this.token = null;
  }

  async getToken() {
    if (!this.token) {
      this.token = await SecureStore.getItemAsync('authToken');
    }
    return this.token;
  }

  async setToken(token) {
    this.token = token;
    if (token) {
      await SecureStore.setItemAsync('authToken', token);
    } else {
      await SecureStore.deleteItemAsync('authToken');
    }
  }

  async request(endpoint, options = {}) {
    const token = await this.getToken();

    const headers = {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
      ...options.headers,
    };

    if (token) {
      headers['Authorization'] = `Token ${token}`;
    }

    let response;
    try {
      response = await fetch(`${this.baseUrl}${endpoint}`, {
        ...options,
        headers,
      });
    } catch (networkError) {
      // Network error (no connection, timeout, etc.)
      console.warn('Network error:', networkError.message);
      throw new Error('Error de conexión. Verifica tu red.');
    }

    // Get response as text first to handle non-JSON responses
    let text;
    try {
      text = await response.text();
    } catch (e) {
      text = '';
    }

    let data;
    try {
      data = text ? JSON.parse(text) : {};
    } catch (parseError) {
      // Response is not JSON - log only if not a 401 (expected when not logged in)
      if (response.status !== 401) {
        console.warn('API response is not JSON:', text.substring(0, 100));
      }
      if (!response.ok) {
        throw new Error(`Error del servidor (${response.status})`);
      }
      return {};
    }

    if (!response.ok) {
      // Don't log 401 errors (expected when not authenticated)
      if (response.status !== 401) {
        console.warn('API error:', data.error || data.detail);
      }
      throw new Error(data.error || data.detail || 'Error en la solicitud');
    }

    return data;
  }

  // Autenticacion
  // Login unificado: 'identifier' puede ser cedula (paciente) o usuario (personal)
  async login(identifier, password) {
    const data = await this.request(API_ENDPOINTS.login, {
      method: 'POST',
      body: JSON.stringify({ identifier, cedula: identifier, username: identifier, password }),
    });

    if (data.token) {
      await this.setToken(data.token);
    }

    return data;
  }

  // Perfil + rol del actor logueado (sirve para los 4 roles)
  async getMe() {
    return this.request(API_ENDPOINTS.me);
  }

  // Registrar el token push (Expo) del dispositivo
  async registerDevice(expoToken, platform) {
    return this.request(API_ENDPOINTS.deviceToken, {
      method: 'POST',
      body: JSON.stringify({ expo_token: expoToken, platform }),
    });
  }

  // ===== Enfermera =====
  async getNursePatients() {
    return this.request(API_ENDPOINTS.nursePatients);
  }
  async getNursePatientDetail(id) {
    return this.request(API_ENDPOINTS.nursePatientDetail(id));
  }
  async recordVitals(payload) {
    return this.request(API_ENDPOINTS.nurseVitals, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }
  async getNurseTasks() {
    return this.request(API_ENDPOINTS.nurseTasks);
  }
  async createNurseTask(payload) {
    return this.request(API_ENDPOINTS.nurseTasks, { method: 'POST', body: JSON.stringify(payload) });
  }
  async toggleNurseTask(id) {
    return this.request(API_ENDPOINTS.nurseTaskToggle(id), { method: 'POST' });
  }
  async editNurseTask(id, payload) {
    return this.request(API_ENDPOINTS.nurseTaskEdit(id), { method: 'POST', body: JSON.stringify(payload) });
  }
  async deleteNurseTask(id) {
    return this.request(API_ENDPOINTS.nurseTaskDelete(id), { method: 'POST' });
  }
  async getNurseNotes(patientId) {
    return this.request(API_ENDPOINTS.nurseNotes(patientId));
  }
  async createNurseNote(patientId, payload) {
    return this.request(API_ENDPOINTS.nurseNotes(patientId), { method: 'POST', body: JSON.stringify(payload) });
  }
  async editNurseNote(noteId, payload) {
    return this.request(API_ENDPOINTS.nurseNoteEdit(noteId), { method: 'POST', body: JSON.stringify(payload) });
  }
  async deleteNurseNote(noteId) {
    return this.request(API_ENDPOINTS.nurseNoteDelete(noteId), { method: 'POST' });
  }
  async getCarePlan(patientId) {
    return this.request(API_ENDPOINTS.nurseCarePlan(patientId));
  }
  async toggleCarePlan(itemId) {
    return this.request(API_ENDPOINTS.nurseCarePlanToggle(itemId), { method: 'POST' });
  }
  async getNurseAlerts() {
    return this.request(API_ENDPOINTS.nurseAlerts);
  }
  async getNurseCrisis() {
    return this.request(API_ENDPOINTS.nurseCrisis);
  }
  async getNurseRounds() {
    return this.request(API_ENDPOINTS.nurseRounds);
  }
  async getMedsPatients() {
    return this.request(API_ENDPOINTS.nurseMedsPatients);
  }
  async getNotesOverview() {
    return this.request(API_ENDPOINTS.nurseNotesOverview);
  }
  async finishRound(patientId) {
    return this.request(API_ENDPOINTS.nurseFinishRound(patientId), { method: 'POST' });
  }
  async getHandoverOptions() {
    return this.request(API_ENDPOINTS.nurseHandoverOptions);
  }
  async createHandover(nurseId) {
    return this.request(API_ENDPOINTS.nurseHandover, { method: 'POST', body: JSON.stringify({ nurse_id: nurseId }) });
  }
  async getIncomingHandovers() {
    return this.request(API_ENDPOINTS.nurseHandoverIncoming);
  }
  async respondHandover(handoverId, action) {
    return this.request(API_ENDPOINTS.nurseHandoverRespond, { method: 'POST', body: JSON.stringify({ handover_id: handoverId, action }) });
  }
  async cancelHandover() {
    return this.request(API_ENDPOINTS.nurseHandoverCancel, { method: 'POST' });
  }
  async getStaffNotifications() {
    return this.request(API_ENDPOINTS.staffNotifications);
  }
  async markStaffNotificationsRead() {
    return this.request(API_ENDPOINTS.staffNotificationsReadAll, { method: 'POST' });
  }
  async clearStaffNotifications() {
    return this.request(API_ENDPOINTS.staffNotificationsClear, { method: 'POST' });
  }
  async markStaffNotificationRead(id) {
    return this.request(API_ENDPOINTS.staffNotificationRead(id), { method: 'POST' });
  }
  async deleteStaffNotification(id) {
    return this.request(API_ENDPOINTS.staffNotificationDelete(id), { method: 'POST' });
  }

  // ===== Doctor =====
  async getDoctorPatients() {
    return this.request(API_ENDPOINTS.doctorPatients);
  }
  async getDoctorPatientDetail(id) {
    return this.request(API_ENDPOINTS.doctorPatientDetail(id));
  }
  async getDoctorAgenda() {
    return this.request(API_ENDPOINTS.doctorAgenda);
  }

  // ===== Conserje =====
  async getConciergeTasks() {
    return this.request(API_ENDPOINTS.conciergeTasks);
  }
  async createConciergeTask(payload) {
    return this.request(API_ENDPOINTS.conciergeTasks, { method: 'POST', body: JSON.stringify(payload) });
  }
  async doneConciergeTask(id) {
    return this.request(API_ENDPOINTS.conciergeTaskDone(id), { method: 'POST' });
  }

  // ===== Chat =====
  async getChatConversations() {
    return this.request(API_ENDPOINTS.chatConversations);
  }
  async getChatRecipients() {
    return this.request(API_ENDPOINTS.chatRecipients);
  }
  async startChat(userId, create = false) {
    return this.request(API_ENDPOINTS.chatStart, { method: 'POST', body: JSON.stringify({ user_id: userId, create }) });
  }
  async getChatDepartments() {
    return this.request(API_ENDPOINTS.chatDepartments);
  }
  async createGroup(name, participantIds) {
    return this.request(API_ENDPOINTS.chatGroup, { method: 'POST', body: JSON.stringify({ name, participant_ids: participantIds }) });
  }
  async deleteConversation(id) {
    return this.request(API_ENDPOINTS.chatDelete(id), { method: 'POST' });
  }
  async chatAction(id, action) {
    return this.request(API_ENDPOINTS.chatAction(id), { method: 'POST', body: JSON.stringify({ action }) });
  }
  async getChatInfo(id) {
    return this.request(API_ENDPOINTS.chatInfo(id));
  }
  async deleteChatMessage(messageId, scope) {
    return this.request(API_ENDPOINTS.chatMessageDelete(messageId), { method: 'POST', body: JSON.stringify({ scope }) });
  }
  async forwardChatMessage(messageId, conversationId) {
    return this.request(API_ENDPOINTS.chatForward(messageId), { method: 'POST', body: JSON.stringify({ conversation_id: conversationId }) });
  }
  async sendChatAttachment(conversationId, file, messageType, extra = {}) {
    const token = await this.getToken();
    const form = new FormData();
    form.append('attachment', { uri: file.uri, name: file.name || 'archivo', type: file.type || 'application/octet-stream' });
    form.append('message_type', messageType || 'image');
    if (extra.group_id) form.append('group_id', extra.group_id);
    if (extra.content) form.append('content', extra.content);
    const res = await fetch(`${this.baseUrl}${API_ENDPOINTS.chatMessages(conversationId)}`, {
      method: 'POST',
      headers: { 'Authorization': `Token ${token}`, 'Accept': 'application/json' },
      body: form,
    });
    if (!res.ok) throw new Error('No se pudo enviar el adjunto');
    return res.json();
  }
  async getChatMessages(id) {
    return this.request(API_ENDPOINTS.chatMessages(id));
  }
  async sendChatMessage(id, content) {
    return this.request(API_ENDPOINTS.chatMessages(id), { method: 'POST', body: JSON.stringify({ content }) });
  }

  async logout() {
    try {
      await this.request(API_ENDPOINTS.logout, { method: 'POST' });
    } catch (e) {
      // Ignorar errores de logout
    }
    await this.setToken(null);
  }

  async getProfile() {
    return this.request(API_ENDPOINTS.profile);
  }

  // Citas
  async getMyAppointments() {
    return this.request(API_ENDPOINTS.myAppointments);
  }

  async requestAppointment(data) {
    return this.request(API_ENDPOINTS.requestAppointment, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async cancelAppointment(id, reason = '') {
    return this.request(API_ENDPOINTS.cancelAppointment(id), {
      method: 'POST',
      body: JSON.stringify({ reason }),
    });
  }

  // Doctores
  async getDoctors() {
    return this.request(API_ENDPOINTS.doctors);
  }

  async getDoctorDetail(id) {
    return this.request(API_ENDPOINTS.doctorDetail(id));
  }

  async rateDoctor(id, rating, comment = '') {
    return this.request(API_ENDPOINTS.rateDoctor(id), {
      method: 'POST',
      body: JSON.stringify({ rating, comment }),
    });
  }

  // Especialidades
  async getSpecialties() {
    return this.request(API_ENDPOINTS.specialties);
  }

  // Horarios disponibles
  async getAvailableSlots(doctorId, date) {
    return this.request(`${API_ENDPOINTS.availableSlots}?doctor=${doctorId}&date=${date}`);
  }

  async checkAppointmentSlot(doctorId, date, time) {
    return this.request(`${API_ENDPOINTS.checkSlot}?doctor=${doctorId}&date=${date}&time=${encodeURIComponent(time)}`);
  }

  // Disponibilidad del doctor
  async getDoctorAvailability(doctorId, date) {
    return this.request(`${API_ENDPOINTS.doctorAvailability(doctorId)}?date=${date}`);
  }

  // Configuracion del hospital
  async getSettings() {
    return this.request(API_ENDPOINTS.settings);
  }

  // Encuestas
  async getSurveys() {
    return this.request(API_ENDPOINTS.surveys);
  }

  async submitSurvey(surveyId, data) {
    return this.request(API_ENDPOINTS.submitSurvey(surveyId), {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  // Notificaciones
  async getNotifications() {
    return this.request(API_ENDPOINTS.notifications);
  }

  async markNotificationRead(notificationId) {
    return this.request(API_ENDPOINTS.markNotificationRead(notificationId), {
      method: 'POST',
    });
  }

  async deleteNotification(notificationId) {
    return this.request(API_ENDPOINTS.deleteNotification(notificationId), {
      method: 'DELETE',
    });
  }

  async markAllNotificationsRead() {
    return this.request(API_ENDPOINTS.markAllNotificationsRead, {
      method: 'POST',
    });
  }

  async clearAllNotifications() {
    return this.request(API_ENDPOINTS.clearNotifications, { method: 'POST' });
  }

  // Turnos/Queue
  async requestQueueTicket(data = {}) {
    return this.request(API_ENDPOINTS.queueRequest, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async getQueueStatus() {
    return this.request(API_ENDPOINTS.queueStatus);
  }

  async cancelQueueTicket() {
    return this.request(API_ENDPOINTS.queueCancel, { method: 'POST' });
  }

  async getDepartments() {
    return this.request(API_ENDPOINTS.departments);
  }

  // Historia clínica
  async getMedicalHistory() {
    return this.request(API_ENDPOINTS.medicalHistory);
  }

  // Doctores para calificar (solo los que han atendido al paciente)
  async getDoctorsToRate() {
    return this.request(API_ENDPOINTS.doctorsToRate);
  }

  // Enfermeras para calificar (solo las que han atendido al paciente)
  async getNursesToRate() {
    return this.request(API_ENDPOINTS.nursesToRate);
  }

  async rateNurse(id, rating, comment = '') {
    return this.request(API_ENDPOINTS.rateNurse(id), {
      method: 'POST',
      body: JSON.stringify({ rating, comment }),
    });
  }

  // Órdenes médicas
  async getMedicalOrders() {
    return this.request(API_ENDPOINTS.medicalOrders);
  }

  // Prescripciones/Medicamentos
  async getDoctorReviews(doctorId) {
    return this.request(API_ENDPOINTS.doctorReviews(doctorId));
  }

  async getPrescriptions() {
    return this.request(API_ENDPOINTS.prescriptions);
  }

  async hidePrescription(id) {
    return this.request(API_ENDPOINTS.hidePrescription(id), { method: 'POST' });
  }

  async clearPrescriptions() {
    return this.request(API_ENDPOINTS.clearPrescriptions, { method: 'POST' });
  }

  // Departamentos para citas
  async getDepartmentsList() {
    return this.request(API_ENDPOINTS.departmentsList);
  }

  // Doctores por departamento
  async getDoctorsByDepartment(departmentId, date = null) {
    let url = `${API_ENDPOINTS.doctorsByDepartment}?department=${departmentId}`;
    if (date) {
      url += `&date=${date}`;
    }
    return this.request(url);
  }
}

export const api = new ApiService();
export default api;
