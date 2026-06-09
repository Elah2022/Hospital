from django.urls import path, include
from rest_framework.routers import DefaultRouter

from ui import views
from ui.api_views import DoctorReviewViewSet, ClinicReviewViewSet

# API Router
router = DefaultRouter()
router.register(r'reviews', DoctorReviewViewSet, basename='doctor-review')
router.register(r'clinic-review', ClinicReviewViewSet, basename='clinic-review')

urlpatterns = [
    # API ViewSets
    path('', include(router.urls)),
    path("onboarding/", views.employee_onboarding, name="employee-onboarding"),
    path("dashboard-data/", views.dashboard_data, name="dashboard-data"),
    path("search/", views.global_search_api, name="global-search-api"),
    # Inventory API
    path("inventory/", views.api_inventory_list, name="api-inventory-list"),
    path("inventory/<int:pk>/", views.api_inventory_detail, name="api-inventory-detail"),
    path("inventory-categories/", views.api_inventory_categories, name="api-inventory-categories"),
    path("inventory-categories/<int:pk>/", views.api_inventory_category_detail, name="api-inventory-category-detail"),
    # Units API
    path("units/", views.api_units, name="api-units"),
    path("units/<int:pk>/", views.api_unit_detail, name="api-unit-detail"),
    # Pharmacy API
    path("pharmacy/", views.api_pharmacy_list, name="api-pharmacy-list"),
    path("pharmacy/<int:pk>/", views.api_pharmacy_detail, name="api-pharmacy-detail"),
    path("pharmacy/patient-search/", views.api_pharmacy_patient_search, name="api-pharmacy-patient-search"),
    path("pharmacy/ticket-info/<int:pk>/", views.api_pharmacy_ticket_info, name="api-pharmacy-ticket-info"),
    path("pharmacy/sale/", views.api_pharmacy_sale, name="api-pharmacy-sale"),
    # Patient Search (for scheduling)
    path("patient-search/", views.api_patient_search, name="api-patient-search"),
    # Laboratory API
    path("lab-orders/", views.api_lab_orders, name="api-lab-orders"),
    path("lab-orders/<int:pk>/", views.api_lab_order_detail, name="api-lab-order-detail"),
    path("lab-orders/<int:pk>/collect/", views.api_lab_order_collect, name="api-lab-order-collect"),
    path("lab-orders/<int:pk>/results/", views.api_lab_order_results, name="api-lab-order-results"),
    path("lab-orders/<int:pk>/validate/", views.api_lab_order_validate, name="api-lab-order-validate"),
    # Imaging Report API
    path("imaging-report/<int:pk>/", views.api_imaging_report, name="api-imaging-report"),
    path("imaging-take-exam/<int:pk>/", views.api_imaging_take_exam, name="api-imaging-take-exam"),
    path("imaging-add-images/<int:pk>/", views.api_imaging_add_images, name="api-imaging-add-images"),
    path("imaging-upload/<int:pk>/", views.api_imaging_add_images, name="api-imaging-upload"),
    path("imaging-delete-image/<int:pk>/", views.api_imaging_delete_image, name="api-imaging-delete-image"),
    path("imaging-send-to-specialist/<int:pk>/", views.api_imaging_send_to_specialist, name="api-imaging-send-to-specialist"),
    path("exams/", views.api_exams, name="api-exams"),
    path("exams/next-code/", views.api_exam_next_code, name="api-exam-next-code"),
    path("exams/<int:pk>/", views.api_exam_detail, name="api-exam-detail"),
    path("exams/<int:pk>/parameters/", views.api_exam_parameters, name="api-exam-parameters"),
    path("exams/<int:pk>/parameters/<int:param_id>/", views.api_exam_parameter_detail, name="api-exam-parameter-detail"),
    # Medical Options API (allergies, medications, conditions, family history)
    path("medical-options/", views.api_medical_options, name="api-medical-options"),
    path("medical-options/<int:pk>/", views.api_medical_option_detail, name="api-medical-option-detail"),
    # Calendar Events API
    path("calendar-events/", views.api_calendar_events, name="api-calendar-events"),
    path("calendar-events/<int:pk>/", views.api_calendar_event_detail, name="api-calendar-event-detail"),
    # Email API
    path("emails/", views.api_emails, name="api-emails"),
    path("emails/<int:pk>/", views.api_email_detail, name="api-email-detail"),
    path("email-labels/", views.api_email_labels, name="api-email-labels"),
    path("email-recipients/", views.api_email_recipients, name="api-email-recipients"),
    path("email-config/", views.api_email_config, name="api-email-config"),
    # Chat API
    path("conversations/", views.api_conversations, name="api-conversations"),
    path("conversations/<int:pk>/messages/", views.api_conversation_messages, name="api-conversation-messages"),
    path("conversations/<int:pk>/action/", views.api_conversation_action, name="api-conversation-action"),
    path("users-search/", views.api_users_search, name="api-users-search"),
    # Care Plans API
    path("care-plans/", views.api_care_plans, name="api-care-plans"),
    path("care-plans/<int:pk>/complete/", views.api_care_plan_complete, name="api-care-plan-complete"),
    # Cuidados de enfermeria: cambios de posicion y checklist
    path("position-changes/", views.api_position_changes, name="api-position-changes"),
    path("care-checklist/", views.api_care_checklist, name="api-care-checklist"),
    path("care-checklist/<int:pk>/", views.api_care_checklist_item, name="api-care-checklist-item"),
    # Nursing Notes API
    path("nursing-notes/", views.api_nursing_notes, name="api-nursing-notes"),
    path("nursing-notes/<int:pk>/", views.api_nursing_note_detail, name="api-nursing-note-detail"),
    # Nurse Tasks API
    path("nurse-tasks/", views.api_nurse_tasks, name="api-nurse-tasks"),
    path("nurse-tasks/<int:pk>/", views.api_nurse_task_detail, name="api-nurse-task-detail"),
    # Caja/Reception Queue API
    path("caja/available/", views.api_caja_available, name="api-caja-available"),
    path("caja/assign/", views.api_caja_assign, name="api-caja-assign"),
    path("caja/leave/", views.api_caja_leave, name="api-caja-leave"),
    path("caja/tickets/", views.api_caja_tickets, name="api-caja-tickets"),
    path("caja/tickets/<int:pk>/call/", views.api_ticket_call, name="api-ticket-call"),
    path("caja/tickets/<int:pk>/attend/", views.api_ticket_attend, name="api-ticket-attend"),
    path("caja/tickets/<int:pk>/complete/", views.api_ticket_complete, name="api-ticket-complete"),
    path("caja/tickets/<int:pk>/no-show/", views.api_ticket_no_show, name="api-ticket-no-show"),
    path("appointments/auto-no-show/", views.api_auto_mark_no_show, name="api-auto-no-show"),
    path("caja/tickets/<int:pk>/reassign/", views.api_ticket_reassign, name="api-ticket-reassign"),
    path("caja/tickets/<int:pk>/link-patient/", views.api_ticket_link_patient, name="api-ticket-link-patient"),
    path("caja/clear-tickets/", views.api_clear_today_tickets, name="api-clear-today-tickets"),
    path("consultorio/clear-tickets/", views.api_clear_consultorio_tickets, name="api-clear-consultorio-tickets"),
    path("clear-all-tickets/", views.api_clear_all_tickets, name="api-clear-all-tickets"),
    # Patient appointment check & doctor availability
    path("patient/check-appointment/", views.api_patient_check_appointment, name="api-patient-check-appointment"),
    path("doctors/available/", views.api_doctors_available, name="api-doctors-available"),
    path("consultorio/next-ticket/", views.api_next_consultorio_ticket, name="api-next-consultorio-ticket"),
    # Kiosk API
    path("kiosk/departments/", views.api_kiosk_departments, name="api-kiosk-departments"),
    path("kiosk/ticket/", views.api_kiosk_create_ticket, name="api-kiosk-create-ticket"),
    path("kiosk/queue-info/", views.api_kiosk_queue_info, name="api-kiosk-queue-info"),
    path("kiosk/patient-search/", views.api_kiosk_patient_search, name="api-kiosk-patient-search"),
    path("kiosk/check-lab-orders/", views.api_kiosk_check_lab_orders, name="api-kiosk-check-lab-orders"),
    path("kiosk/lab-ticket/", views.api_kiosk_create_lab_ticket, name="api-kiosk-create-lab-ticket"),
    path("kiosk/pharmacy-ticket/", views.api_kiosk_create_pharmacy_ticket, name="api-kiosk-create-pharmacy-ticket"),
    # TV Display API
    path("tv/current-ticket/", views.api_tv_current_ticket, name="api-tv-current-ticket"),
    # Admission API
    path("admissions/", views.api_admissions, name="api-admissions"),
    path("admissions/<int:pk>/", views.api_admission_detail, name="api-admission-detail"),
    path("rooms/available/", views.api_available_rooms, name="api-available-rooms"),
    path("rooms/stats/", views.api_room_stats, name="api-room-stats"),
    # Emergency to Admission API
    path("emergency-visits/<int:pk>/close-after-admission/", views.api_emergency_close_after_admission, name="api-emergency-close-after-admission"),
]
