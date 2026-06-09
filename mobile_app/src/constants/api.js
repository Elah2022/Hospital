// Configuracion de la API Django
// En desarrollo: tu IP local. En produccion: el dominio HTTPS del backend.
//
// Se puede sobreescribir sin tocar codigo usando app.json:
//   "expo": { "extra": { "apiBaseUrl": "https://hospital.onrender.com" } }
// o la variable de entorno EXPO_PUBLIC_API_BASE_URL al hacer el build.
import Constants from 'expo-constants';

const DEV_API_BASE_URL = 'http://192.168.20.20:8000'; // Tu IP local (emulador Android: 10.0.2.2)
const PROD_API_BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL ||
  Constants?.expoConfig?.extra?.apiBaseUrl ||
  '';

export const API_BASE_URL = (PROD_API_BASE_URL || DEV_API_BASE_URL).replace(/\/$/, '');

export const API_ENDPOINTS = {
  // Autenticacion
  login: '/api/mobile/login/',
  me: '/api/mobile/me/',
  deviceToken: '/api/mobile/device-token/',
  // Enfermera
  nursePatients: '/api/mobile/nurse/patients/',
  nursePatientDetail: (id) => `/api/mobile/nurse/patients/${id}/`,
  nurseVitals: '/api/mobile/nurse/vitals/',
  nurseTasks: '/api/mobile/nurse/tasks/',
  nurseTaskToggle: (id) => `/api/mobile/nurse/tasks/${id}/toggle/`,
  nurseTaskEdit: (id) => `/api/mobile/nurse/tasks/${id}/edit/`,
  nurseTaskDelete: (id) => `/api/mobile/nurse/tasks/${id}/delete/`,
  nurseNotes: (id) => `/api/mobile/nurse/patients/${id}/notes/`,
  nurseNoteEdit: (id) => `/api/mobile/nurse/notes/${id}/edit/`,
  nurseNoteDelete: (id) => `/api/mobile/nurse/notes/${id}/delete/`,
  nurseCarePlan: (id) => `/api/mobile/nurse/patients/${id}/care-plan/`,
  nurseCarePlanToggle: (id) => `/api/mobile/nurse/care-plan/${id}/toggle/`,
  nurseAlerts: '/api/mobile/nurse/alerts/',
  nurseCrisis: '/api/mobile/nurse/crisis/',
  nurseRounds: '/api/mobile/nurse/rounds/',
  nurseMedsPatients: '/api/mobile/nurse/medications/',
  nurseNotesOverview: '/api/mobile/nurse/notes-overview/',
  nurseFinishRound: (id) => `/api/mobile/nurse/rounds/${id}/finish/`,
  nurseHandoverOptions: '/api/mobile/nurse/handover/options/',
  nurseHandover: '/api/mobile/nurse/handover/',
  nurseHandoverIncoming: '/api/mobile/nurse/handover/incoming/',
  nurseHandoverRespond: '/api/mobile/nurse/handover/respond/',
  nurseHandoverCancel: '/api/mobile/nurse/handover/cancel/',
  // Notificaciones del personal
  staffNotifications: '/api/mobile/staff/notifications/',
  staffNotificationsReadAll: '/api/mobile/staff/notifications/read-all/',
  staffNotificationsClear: '/api/mobile/staff/notifications/clear/',
  staffNotificationRead: (id) => `/api/mobile/staff/notifications/${id}/read/`,
  staffNotificationDelete: (id) => `/api/mobile/staff/notifications/${id}/delete/`,
  // Doctor
  doctorPatients: '/api/mobile/doctor/patients/',
  doctorPatientDetail: (id) => `/api/mobile/doctor/patients/${id}/`,
  doctorAgenda: '/api/mobile/doctor/agenda/',
  // Conserje
  conciergeTasks: '/api/mobile/concierge/tasks/',
  conciergeTaskDone: (id) => `/api/mobile/concierge/tasks/${id}/done/`,
  // Chat (personal)
  chatConversations: '/api/mobile/chat/conversations/',
  chatRecipients: '/api/mobile/chat/recipients/',
  chatStart: '/api/mobile/chat/start/',
  chatGroup: '/api/mobile/chat/group/',
  chatDepartments: '/api/mobile/chat/departments/',
  chatDelete: (id) => `/api/mobile/chat/conversations/${id}/delete/`,
  chatAction: (id) => `/api/mobile/chat/conversations/${id}/action/`,
  chatInfo: (id) => `/api/mobile/chat/conversations/${id}/info/`,
  chatMessageDelete: (id) => `/api/mobile/chat/messages/${id}/delete/`,
  chatForward: (id) => `/api/mobile/chat/messages/${id}/forward/`,
  chatMessages: (id) => `/api/mobile/chat/conversations/${id}/messages/`,
  logout: '/api/mobile/logout/',
  profile: '/api/mobile/profile/',

  // Citas
  myAppointments: '/api/mobile/appointments/',
  requestAppointment: '/api/mobile/appointments/request/',
  cancelAppointment: (id) => `/api/mobile/appointments/${id}/cancel/`,

  // Doctores
  doctors: '/api/mobile/doctors/',
  doctorDetail: (id) => `/api/mobile/doctors/${id}/`,
  rateDoctor: (id) => `/api/mobile/doctors/${id}/rate/`,
  doctorAvailability: (id) => `/api/mobile/doctors/${id}/availability/`,

  // Especialidades
  specialties: '/api/mobile/specialties/',

  // Horarios disponibles
  availableSlots: '/api/mobile/available-slots/',
  checkSlot: '/api/mobile/check-slot/',

  // Configuracion del hospital
  settings: '/api/mobile/settings/',

  // Encuestas
  surveys: '/api/mobile/surveys/',
  submitSurvey: (id) => `/api/mobile/surveys/${id}/submit/`,

  // Notificaciones
  notifications: '/api/mobile/notifications/',
  markNotificationRead: (id) => `/api/mobile/notifications/${id}/read/`,
  deleteNotification: (id) => `/api/mobile/notifications/${id}/delete/`,
  markAllNotificationsRead: '/api/mobile/notifications/read-all/',
  clearNotifications: '/api/mobile/notifications/clear/',

  // Turnos/Queue
  queueRequest: '/api/mobile/queue/request/',
  queueStatus: '/api/mobile/queue/status/',
  queueCancel: '/api/mobile/queue/cancel/',
  departments: '/api/mobile/departments/',

  // Historia clínica
  medicalHistory: '/api/mobile/medical-history/',

  // Doctores para calificar
  doctorsToRate: '/api/mobile/doctors-to-rate/',

  // Enfermeras para calificar
  nursesToRate: '/api/mobile/nurses-to-rate/',
  rateNurse: (id) => `/api/mobile/nurses/${id}/rate/`,

  // Órdenes médicas
  medicalOrders: '/api/mobile/orders/',

  // Prescripciones/Medicamentos
  doctorReviews: (id) => `/api/mobile/doctors/${id}/reviews/`,
  prescriptions: '/api/mobile/prescriptions/',
  hidePrescription: (id) => `/api/mobile/prescriptions/${id}/hide/`,
  clearPrescriptions: '/api/mobile/prescriptions/clear/',

  // Departamentos y doctores para citas
  departmentsList: '/api/mobile/departments/list/',
  doctorsByDepartment: '/api/mobile/doctors/by-department/',
};

export default { API_BASE_URL, API_ENDPOINTS };
