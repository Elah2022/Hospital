"""
URL patterns for the patient mobile API.
"""
from django.urls import path

from patients.mobile_api import (
    patient_login,
    patient_logout,
    patient_profile,
    patient_appointments,
    patient_request_appointment,
    patient_cancel_appointment,
    get_doctors,
    get_doctor_detail,
    rate_doctor,
    get_doctor_reviews,
    get_specialties,
    get_available_slots,
    check_appointment_slot,
    get_hospital_settings,
    get_patient_surveys,
    submit_survey_response,
    get_doctor_availability,
    get_patient_notifications,
    mark_notification_read,
    mark_all_notifications_read,
    delete_notification,
    clear_all_notifications,
    patient_request_queue_ticket,
    patient_queue_status,
    patient_cancel_queue_ticket,
    get_departments_for_queue,
    get_medical_history,
    get_doctors_to_rate,
    get_nurses_to_rate,
    rate_nurse,
    get_medical_orders,
    get_patient_prescriptions,
    hide_prescription,
    clear_prescriptions,
    get_departments_list,
    get_doctors_by_department,
)

from patients.mobile_auth import (
    mobile_login, mobile_me, staff_notifications, staff_notifications_read_all,
    staff_notification_read, staff_notification_delete, staff_notifications_clear,
)
from patients.mobile_push import register_device
from patients.mobile_nurse_api import (
    nurse_patients, nurse_patient_detail, nurse_record_vitals,
    nurse_tasks, nurse_task_toggle, nurse_notes,
    nurse_care_plan, nurse_care_plan_toggle, nurse_alerts, nurse_crisis, nurse_rounds,
    nurse_handover_options, nurse_handover_create, nurse_handover_incoming,
    nurse_handover_respond, nurse_finish_round, nurse_handover_cancel,
    nurse_meds_patients, nurse_notes_overview, nurse_note_edit, nurse_note_delete,
    nurse_task_edit, nurse_task_delete,
)
from patients.mobile_doctor_api import (
    doctor_patients, doctor_patient_detail, doctor_agenda,
)
from patients.mobile_concierge_api import concierge_tasks, concierge_task_done
from patients.mobile_chat_api import (
    chat_conversations, chat_messages, chat_recipients, chat_start,
    chat_create_group, chat_delete, chat_departments, chat_action, chat_info,
    chat_message_delete, chat_forward,
)

urlpatterns = [
    # Authentication
    # Login unificado por rol (paciente + enfermera/doctor/conserje)
    path('login/', mobile_login, name='mobile-login'),
    path('me/', mobile_me, name='mobile-me'),
    # Notificaciones del personal
    path('staff/notifications/', staff_notifications, name='mobile-staff-notifications'),
    path('staff/notifications/read-all/', staff_notifications_read_all, name='mobile-staff-notifications-read-all'),
    path('staff/notifications/clear/', staff_notifications_clear, name='mobile-staff-notifications-clear'),
    path('staff/notifications/<int:notif_id>/read/', staff_notification_read, name='mobile-staff-notification-read'),
    path('staff/notifications/<int:notif_id>/delete/', staff_notification_delete, name='mobile-staff-notification-delete'),
    # Notificaciones push: registrar token del dispositivo
    path('device-token/', register_device, name='mobile-device-token'),

    # ===== App Enfermera =====
    path('nurse/patients/', nurse_patients, name='mobile-nurse-patients'),
    path('nurse/patients/<int:patient_id>/', nurse_patient_detail, name='mobile-nurse-patient-detail'),
    path('nurse/vitals/', nurse_record_vitals, name='mobile-nurse-vitals'),
    path('nurse/tasks/', nurse_tasks, name='mobile-nurse-tasks'),
    path('nurse/tasks/<int:task_id>/toggle/', nurse_task_toggle, name='mobile-nurse-task-toggle'),
    path('nurse/tasks/<int:task_id>/edit/', nurse_task_edit, name='mobile-nurse-task-edit'),
    path('nurse/tasks/<int:task_id>/delete/', nurse_task_delete, name='mobile-nurse-task-delete'),
    path('nurse/patients/<int:patient_id>/notes/', nurse_notes, name='mobile-nurse-notes'),
    path('nurse/notes/<int:note_id>/edit/', nurse_note_edit, name='mobile-nurse-note-edit'),
    path('nurse/notes/<int:note_id>/delete/', nurse_note_delete, name='mobile-nurse-note-delete'),
    path('nurse/patients/<int:patient_id>/care-plan/', nurse_care_plan, name='mobile-nurse-care-plan'),
    path('nurse/care-plan/<int:item_id>/toggle/', nurse_care_plan_toggle, name='mobile-nurse-care-plan-toggle'),
    path('nurse/alerts/', nurse_alerts, name='mobile-nurse-alerts'),
    path('nurse/crisis/', nurse_crisis, name='mobile-nurse-crisis'),
    path('nurse/rounds/', nurse_rounds, name='mobile-nurse-rounds'),
    path('nurse/medications/', nurse_meds_patients, name='mobile-nurse-meds-patients'),
    path('nurse/notes-overview/', nurse_notes_overview, name='mobile-nurse-notes-overview'),
    path('nurse/rounds/<int:patient_id>/finish/', nurse_finish_round, name='mobile-nurse-finish-round'),
    path('nurse/handover/options/', nurse_handover_options, name='mobile-nurse-handover-options'),
    path('nurse/handover/', nurse_handover_create, name='mobile-nurse-handover-create'),
    path('nurse/handover/incoming/', nurse_handover_incoming, name='mobile-nurse-handover-incoming'),
    path('nurse/handover/respond/', nurse_handover_respond, name='mobile-nurse-handover-respond'),
    path('nurse/handover/cancel/', nurse_handover_cancel, name='mobile-nurse-handover-cancel'),

    # ===== App Doctor =====
    path('doctor/patients/', doctor_patients, name='mobile-doctor-patients'),
    path('doctor/patients/<int:patient_id>/', doctor_patient_detail, name='mobile-doctor-patient-detail'),
    path('doctor/agenda/', doctor_agenda, name='mobile-doctor-agenda'),

    # ===== App Conserje =====
    path('concierge/tasks/', concierge_tasks, name='mobile-concierge-tasks'),
    path('concierge/tasks/<int:task_id>/done/', concierge_task_done, name='mobile-concierge-task-done'),

    # ===== Chat (personal) =====
    path('chat/conversations/', chat_conversations, name='mobile-chat-conversations'),
    path('chat/recipients/', chat_recipients, name='mobile-chat-recipients'),
    path('chat/start/', chat_start, name='mobile-chat-start'),
    path('chat/group/', chat_create_group, name='mobile-chat-group'),
    path('chat/departments/', chat_departments, name='mobile-chat-departments'),
    path('chat/conversations/<int:conversation_id>/delete/', chat_delete, name='mobile-chat-delete'),
    path('chat/conversations/<int:conversation_id>/action/', chat_action, name='mobile-chat-action'),
    path('chat/conversations/<int:conversation_id>/info/', chat_info, name='mobile-chat-info'),
    path('chat/messages/<int:message_id>/delete/', chat_message_delete, name='mobile-chat-message-delete'),
    path('chat/messages/<int:message_id>/forward/', chat_forward, name='mobile-chat-forward'),
    path('chat/conversations/<int:conversation_id>/messages/', chat_messages, name='mobile-chat-messages'),
    # Login legacy solo-paciente (se mantiene por compatibilidad)
    path('patient-login/', patient_login, name='patient-login'),
    path('logout/', patient_logout, name='patient-logout'),

    # Profile
    path('profile/', patient_profile, name='patient-profile'),

    # Appointments
    path('appointments/', patient_appointments, name='patient-appointments'),
    path('appointments/request/', patient_request_appointment, name='patient-request-appointment'),
    path('appointments/<int:appointment_id>/cancel/', patient_cancel_appointment, name='patient-cancel-appointment'),

    # Doctors
    path('doctors/', get_doctors, name='patient-doctors'),
    path('doctors/<int:doctor_id>/', get_doctor_detail, name='patient-doctor-detail'),
    path('doctors/<int:doctor_id>/rate/', rate_doctor, name='patient-rate-doctor'),
    path('doctors/<int:doctor_id>/reviews/', get_doctor_reviews, name='patient-doctor-reviews'),

    # Specialties
    path('specialties/', get_specialties, name='patient-specialties'),

    # Available slots
    path('available-slots/', get_available_slots, name='patient-available-slots'),
    path('check-slot/', check_appointment_slot, name='patient-check-slot'),

    # Hospital settings
    path('settings/', get_hospital_settings, name='patient-settings'),

    # Doctor availability
    path('doctors/<int:doctor_id>/availability/', get_doctor_availability, name='patient-doctor-availability'),

    # Surveys
    path('surveys/', get_patient_surveys, name='patient-surveys'),
    path('surveys/<int:survey_id>/submit/', submit_survey_response, name='patient-submit-survey'),

    # Notifications
    path('notifications/', get_patient_notifications, name='patient-notifications'),
    path('notifications/<int:notification_id>/read/', mark_notification_read, name='patient-mark-notification-read'),
    path('notifications/<int:notification_id>/delete/', delete_notification, name='patient-delete-notification'),
    path('notifications/read-all/', mark_all_notifications_read, name='patient-mark-all-notifications-read'),
    path('notifications/clear/', clear_all_notifications, name='patient-clear-notifications'),

    # Queue/Turnos
    path('queue/request/', patient_request_queue_ticket, name='patient-request-queue'),
    path('queue/status/', patient_queue_status, name='patient-queue-status'),
    path('queue/cancel/', patient_cancel_queue_ticket, name='patient-cancel-queue'),
    path('departments/', get_departments_for_queue, name='patient-departments'),

    # Historia clínica
    path('medical-history/', get_medical_history, name='patient-medical-history'),

    # Doctores para calificar
    path('doctors-to-rate/', get_doctors_to_rate, name='patient-doctors-to-rate'),

    # Enfermeras para calificar
    path('nurses-to-rate/', get_nurses_to_rate, name='patient-nurses-to-rate'),
    path('nurses/<int:nurse_id>/rate/', rate_nurse, name='patient-rate-nurse'),

    # Órdenes médicas
    path('orders/', get_medical_orders, name='patient-medical-orders'),

    # Prescripciones/Medicamentos
    path('prescriptions/', get_patient_prescriptions, name='patient-prescriptions'),
    path('prescriptions/<int:prescription_id>/hide/', hide_prescription, name='patient-hide-prescription'),
    path('prescriptions/clear/', clear_prescriptions, name='patient-clear-prescriptions'),

    # Departamentos y doctores para citas
    path('departments/list/', get_departments_list, name='patient-departments-list'),
    path('doctors/by-department/', get_doctors_by_department, name='patient-doctors-by-department'),
]
