"""
Management command to populate Función Orgánica exams with parameters and prices.
Run with: python manage.py populate_funcion_organica
"""
from django.core.management.base import BaseCommand
from ui.models import MedicalExam, LabParameter, ExamCategory


FUNCION_ORGANICA_EXAMS = [
    # ==========================================
    # FUNCIÓN HEPÁTICA (Liver Function)
    # ==========================================
    {
        "code": "FO-001",
        "name": "Perfil Hepático Completo",
        "price": 45000,
        "delivery_time": "24h",
        "description": "Evaluación completa de la función del hígado",
        "parameters": [
            {"name": "AST (TGO)", "unit": "U/L", "min": 10, "max": 40},
            {"name": "ALT (TGP)", "unit": "U/L", "min": 7, "max": 56},
            {"name": "Fosfatasa Alcalina", "unit": "U/L", "min": 44, "max": 147},
            {"name": "GGT", "unit": "U/L", "min": 9, "max": 48},
            {"name": "Bilirrubina Total", "unit": "mg/dL", "min": 0.1, "max": 1.2},
            {"name": "Bilirrubina Directa", "unit": "mg/dL", "min": 0, "max": 0.3},
            {"name": "Bilirrubina Indirecta", "unit": "mg/dL", "min": 0.1, "max": 0.9},
            {"name": "Albúmina", "unit": "g/dL", "min": 3.5, "max": 5.0},
            {"name": "Proteínas Totales", "unit": "g/dL", "min": 6.0, "max": 8.3},
        ]
    },
    {
        "code": "FO-002",
        "name": "Transaminasas (AST/ALT)",
        "price": 18000,
        "delivery_time": "12h",
        "description": "Enzimas hepáticas AST y ALT",
        "parameters": [
            {"name": "AST (TGO)", "unit": "U/L", "min": 10, "max": 40},
            {"name": "ALT (TGP)", "unit": "U/L", "min": 7, "max": 56},
        ]
    },
    {
        "code": "FO-003",
        "name": "Bilirrubinas (Total, Directa, Indirecta)",
        "price": 15000,
        "delivery_time": "12h",
        "description": "Medición de bilirrubinas en sangre",
        "parameters": [
            {"name": "Bilirrubina Total", "unit": "mg/dL", "min": 0.1, "max": 1.2},
            {"name": "Bilirrubina Directa", "unit": "mg/dL", "min": 0, "max": 0.3},
            {"name": "Bilirrubina Indirecta", "unit": "mg/dL", "min": 0.1, "max": 0.9},
        ]
    },
    {
        "code": "FO-004",
        "name": "Fosfatasa Alcalina",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Enzima presente en hígado y huesos",
        "parameters": [
            {"name": "Fosfatasa Alcalina", "unit": "U/L", "min": 44, "max": 147},
        ]
    },
    {
        "code": "FO-005",
        "name": "GGT (Gamma Glutamil Transferasa)",
        "price": 14000,
        "delivery_time": "12h",
        "description": "Marcador de daño hepático",
        "parameters": [
            {"name": "GGT", "unit": "U/L", "min": 9, "max": 48},
        ]
    },
    {
        "code": "FO-006",
        "name": "Albúmina Sérica",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Proteína sintetizada por el hígado",
        "parameters": [
            {"name": "Albúmina", "unit": "g/dL", "min": 3.5, "max": 5.0},
        ]
    },

    # ==========================================
    # FUNCIÓN RENAL (Kidney Function)
    # ==========================================
    {
        "code": "FO-007",
        "name": "Perfil Renal Completo",
        "price": 42000,
        "delivery_time": "24h",
        "description": "Evaluación completa de la función renal",
        "parameters": [
            {"name": "Creatinina", "unit": "mg/dL", "min": 0.7, "max": 1.3},
            {"name": "BUN", "unit": "mg/dL", "min": 7, "max": 20},
            {"name": "Nitrógeno Ureico", "unit": "mg/dL", "min": 6, "max": 20},
            {"name": "Ácido Úrico", "unit": "mg/dL", "min": 3.5, "max": 7.2},
            {"name": "Relación BUN/Creatinina", "unit": "", "min": 10, "max": 20},
            {"name": "TFG Estimada", "unit": "mL/min/1.73m²", "min": 90, "max": 120},
        ]
    },
    {
        "code": "FO-008",
        "name": "Creatinina Sérica",
        "price": 10000,
        "delivery_time": "12h",
        "description": "Indicador de función renal",
        "parameters": [
            {"name": "Creatinina", "unit": "mg/dL", "min": 0.7, "max": 1.3},
        ]
    },
    {
        "code": "FO-009",
        "name": "BUN (Nitrógeno Ureico)",
        "price": 10000,
        "delivery_time": "12h",
        "description": "Producto de desecho del metabolismo de proteínas",
        "parameters": [
            {"name": "BUN", "unit": "mg/dL", "min": 7, "max": 20},
        ]
    },
    {
        "code": "FO-010",
        "name": "Ácido Úrico",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Producto del metabolismo de purinas",
        "parameters": [
            {"name": "Ácido Úrico", "unit": "mg/dL", "min": 3.5, "max": 7.2},
        ]
    },
    {
        "code": "FO-011",
        "name": "Depuración de Creatinina (24h)",
        "price": 25000,
        "delivery_time": "48h",
        "description": "Mide la capacidad del riñón para filtrar",
        "parameters": [
            {"name": "Creatinina en Orina", "unit": "mg/24h", "min": 800, "max": 2000},
            {"name": "Creatinina en Suero", "unit": "mg/dL", "min": 0.7, "max": 1.3},
            {"name": "Depuración de Creatinina", "unit": "mL/min", "min": 90, "max": 140},
        ]
    },
    {
        "code": "FO-012",
        "name": "Microalbuminuria",
        "price": 22000,
        "delivery_time": "24h",
        "description": "Detección temprana de daño renal",
        "parameters": [
            {"name": "Microalbúmina", "unit": "mg/L", "min": 0, "max": 30},
            {"name": "Relación Albúmina/Creatinina", "unit": "mg/g", "min": 0, "max": 30},
        ]
    },

    # ==========================================
    # FUNCIÓN TIROIDEA (Thyroid Function)
    # ==========================================
    {
        "code": "FO-013",
        "name": "Perfil Tiroideo Completo",
        "price": 65000,
        "delivery_time": "24h",
        "description": "Evaluación completa de la tiroides",
        "parameters": [
            {"name": "TSH", "unit": "mUI/L", "min": 0.4, "max": 4.0},
            {"name": "T4 Total", "unit": "µg/dL", "min": 4.5, "max": 12.5},
            {"name": "T4 Libre", "unit": "ng/dL", "min": 0.8, "max": 1.8},
            {"name": "T3 Total", "unit": "ng/dL", "min": 80, "max": 200},
            {"name": "T3 Libre", "unit": "pg/mL", "min": 2.3, "max": 4.2},
        ]
    },
    {
        "code": "FO-014",
        "name": "TSH (Hormona Estimulante de Tiroides)",
        "price": 25000,
        "delivery_time": "24h",
        "description": "Principal marcador de función tiroidea",
        "parameters": [
            {"name": "TSH", "unit": "mUI/L", "min": 0.4, "max": 4.0},
        ]
    },
    {
        "code": "FO-015",
        "name": "T4 Libre",
        "price": 25000,
        "delivery_time": "24h",
        "description": "Hormona tiroidea activa",
        "parameters": [
            {"name": "T4 Libre", "unit": "ng/dL", "min": 0.8, "max": 1.8},
        ]
    },
    {
        "code": "FO-016",
        "name": "T3 Total",
        "price": 25000,
        "delivery_time": "24h",
        "description": "Hormona tiroidea triyodotironina",
        "parameters": [
            {"name": "T3 Total", "unit": "ng/dL", "min": 80, "max": 200},
        ]
    },
    {
        "code": "FO-017",
        "name": "Anticuerpos Antitiroideos",
        "price": 55000,
        "delivery_time": "48h",
        "description": "Detección de enfermedad autoinmune tiroidea",
        "parameters": [
            {"name": "Anti-TPO", "unit": "UI/mL", "min": 0, "max": 35},
            {"name": "Anti-Tiroglobulina", "unit": "UI/mL", "min": 0, "max": 40},
        ]
    },
    {
        "code": "FO-018",
        "name": "Tiroglobulina",
        "price": 45000,
        "delivery_time": "48h",
        "description": "Marcador tumoral tiroideo",
        "parameters": [
            {"name": "Tiroglobulina", "unit": "ng/mL", "min": 0, "max": 55},
        ]
    },

    # ==========================================
    # FUNCIÓN CARDÍACA (Cardiac Function)
    # ==========================================
    {
        "code": "FO-019",
        "name": "Perfil Cardíaco Completo",
        "price": 85000,
        "delivery_time": "6h",
        "description": "Marcadores de daño cardíaco",
        "parameters": [
            {"name": "Troponina I", "unit": "ng/mL", "min": 0, "max": 0.04},
            {"name": "Troponina T", "unit": "ng/mL", "min": 0, "max": 0.01},
            {"name": "CK-MB", "unit": "ng/mL", "min": 0, "max": 5},
            {"name": "CK Total", "unit": "U/L", "min": 30, "max": 200},
            {"name": "Mioglobina", "unit": "ng/mL", "min": 0, "max": 90},
            {"name": "BNP", "unit": "pg/mL", "min": 0, "max": 100},
        ]
    },
    {
        "code": "FO-020",
        "name": "Troponina I de Alta Sensibilidad",
        "price": 45000,
        "delivery_time": "2h",
        "description": "Marcador específico de daño miocárdico",
        "parameters": [
            {"name": "Troponina I hs", "unit": "ng/mL", "min": 0, "max": 0.04},
        ]
    },
    {
        "code": "FO-021",
        "name": "CK-MB (Creatina Quinasa MB)",
        "price": 28000,
        "delivery_time": "4h",
        "description": "Isoenzima cardíaca",
        "parameters": [
            {"name": "CK-MB", "unit": "ng/mL", "min": 0, "max": 5},
            {"name": "CK Total", "unit": "U/L", "min": 30, "max": 200},
            {"name": "Índice CK-MB/CK", "unit": "%", "min": 0, "max": 5},
        ]
    },
    {
        "code": "FO-022",
        "name": "BNP (Péptido Natriurético)",
        "price": 55000,
        "delivery_time": "6h",
        "description": "Marcador de insuficiencia cardíaca",
        "parameters": [
            {"name": "BNP", "unit": "pg/mL", "min": 0, "max": 100},
        ]
    },
    {
        "code": "FO-023",
        "name": "Pro-BNP",
        "price": 65000,
        "delivery_time": "6h",
        "description": "Fragmento N-terminal del BNP",
        "parameters": [
            {"name": "NT-proBNP", "unit": "pg/mL", "min": 0, "max": 125},
        ]
    },
    {
        "code": "FO-024",
        "name": "Homocisteína",
        "price": 48000,
        "delivery_time": "24h",
        "description": "Factor de riesgo cardiovascular",
        "parameters": [
            {"name": "Homocisteína", "unit": "µmol/L", "min": 5, "max": 15},
        ]
    },

    # ==========================================
    # PERFIL LIPÍDICO (Lipid Profile)
    # ==========================================
    {
        "code": "FO-025",
        "name": "Perfil Lipídico Completo",
        "price": 35000,
        "delivery_time": "12h",
        "description": "Evaluación de grasas en sangre",
        "preparation": "Ayuno de 12 horas",
        "parameters": [
            {"name": "Colesterol Total", "unit": "mg/dL", "min": 0, "max": 200},
            {"name": "Colesterol HDL", "unit": "mg/dL", "min": 40, "max": 60},
            {"name": "Colesterol LDL", "unit": "mg/dL", "min": 0, "max": 100},
            {"name": "Colesterol VLDL", "unit": "mg/dL", "min": 5, "max": 40},
            {"name": "Triglicéridos", "unit": "mg/dL", "min": 0, "max": 150},
            {"name": "Índice Aterogénico", "unit": "", "min": 0, "max": 4.5},
        ]
    },
    {
        "code": "FO-026",
        "name": "Colesterol Total",
        "price": 10000,
        "delivery_time": "12h",
        "description": "Nivel total de colesterol",
        "preparation": "Ayuno de 12 horas",
        "parameters": [
            {"name": "Colesterol Total", "unit": "mg/dL", "min": 0, "max": 200},
        ]
    },
    {
        "code": "FO-027",
        "name": "Colesterol HDL",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Colesterol bueno",
        "preparation": "Ayuno de 12 horas",
        "parameters": [
            {"name": "Colesterol HDL", "unit": "mg/dL", "min": 40, "max": 60},
        ]
    },
    {
        "code": "FO-028",
        "name": "Colesterol LDL",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Colesterol malo",
        "preparation": "Ayuno de 12 horas",
        "parameters": [
            {"name": "Colesterol LDL", "unit": "mg/dL", "min": 0, "max": 100},
        ]
    },
    {
        "code": "FO-029",
        "name": "Triglicéridos",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Grasas en sangre",
        "preparation": "Ayuno de 12 horas",
        "parameters": [
            {"name": "Triglicéridos", "unit": "mg/dL", "min": 0, "max": 150},
        ]
    },

    # ==========================================
    # ELECTROLITOS (Electrolytes)
    # ==========================================
    {
        "code": "FO-030",
        "name": "Panel de Electrolitos Completo",
        "price": 38000,
        "delivery_time": "12h",
        "description": "Medición de minerales en sangre",
        "parameters": [
            {"name": "Sodio", "unit": "mEq/L", "min": 136, "max": 145},
            {"name": "Potasio", "unit": "mEq/L", "min": 3.5, "max": 5.0},
            {"name": "Cloro", "unit": "mEq/L", "min": 98, "max": 106},
            {"name": "Calcio", "unit": "mg/dL", "min": 8.5, "max": 10.5},
            {"name": "Magnesio", "unit": "mg/dL", "min": 1.7, "max": 2.2},
            {"name": "Fósforo", "unit": "mg/dL", "min": 2.5, "max": 4.5},
        ]
    },
    {
        "code": "FO-031",
        "name": "Sodio Sérico",
        "price": 10000,
        "delivery_time": "12h",
        "description": "Electrolito principal extracelular",
        "parameters": [
            {"name": "Sodio", "unit": "mEq/L", "min": 136, "max": 145},
        ]
    },
    {
        "code": "FO-032",
        "name": "Potasio Sérico",
        "price": 10000,
        "delivery_time": "12h",
        "description": "Electrolito principal intracelular",
        "parameters": [
            {"name": "Potasio", "unit": "mEq/L", "min": 3.5, "max": 5.0},
        ]
    },
    {
        "code": "FO-033",
        "name": "Calcio Sérico",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Mineral esencial para huesos",
        "parameters": [
            {"name": "Calcio Total", "unit": "mg/dL", "min": 8.5, "max": 10.5},
        ]
    },
    {
        "code": "FO-034",
        "name": "Calcio Iónico",
        "price": 18000,
        "delivery_time": "12h",
        "description": "Calcio libre en sangre",
        "parameters": [
            {"name": "Calcio Iónico", "unit": "mmol/L", "min": 1.12, "max": 1.32},
        ]
    },
    {
        "code": "FO-035",
        "name": "Magnesio Sérico",
        "price": 14000,
        "delivery_time": "12h",
        "description": "Mineral esencial para músculos",
        "parameters": [
            {"name": "Magnesio", "unit": "mg/dL", "min": 1.7, "max": 2.2},
        ]
    },
    {
        "code": "FO-036",
        "name": "Fósforo Sérico",
        "price": 12000,
        "delivery_time": "12h",
        "description": "Mineral esencial",
        "parameters": [
            {"name": "Fósforo", "unit": "mg/dL", "min": 2.5, "max": 4.5},
        ]
    },

    # ==========================================
    # FUNCIÓN PANCREÁTICA (Pancreatic Function)
    # ==========================================
    {
        "code": "FO-037",
        "name": "Perfil Pancreático",
        "price": 32000,
        "delivery_time": "12h",
        "description": "Evaluación de función pancreática",
        "parameters": [
            {"name": "Amilasa", "unit": "U/L", "min": 28, "max": 100},
            {"name": "Lipasa", "unit": "U/L", "min": 0, "max": 160},
        ]
    },
    {
        "code": "FO-038",
        "name": "Amilasa Sérica",
        "price": 16000,
        "delivery_time": "12h",
        "description": "Enzima pancreática",
        "parameters": [
            {"name": "Amilasa", "unit": "U/L", "min": 28, "max": 100},
        ]
    },
    {
        "code": "FO-039",
        "name": "Lipasa Sérica",
        "price": 18000,
        "delivery_time": "12h",
        "description": "Enzima específica del páncreas",
        "parameters": [
            {"name": "Lipasa", "unit": "U/L", "min": 0, "max": 160},
        ]
    },

    # ==========================================
    # DIABETES Y METABOLISMO
    # ==========================================
    {
        "code": "FO-040",
        "name": "Perfil Glucémico Completo",
        "price": 45000,
        "delivery_time": "24h",
        "description": "Evaluación completa de control de glucosa",
        "preparation": "Ayuno de 8-12 horas",
        "parameters": [
            {"name": "Glucosa en Ayunas", "unit": "mg/dL", "min": 70, "max": 100},
            {"name": "Hemoglobina Glicosilada (HbA1c)", "unit": "%", "min": 4.0, "max": 5.6},
            {"name": "Insulina Basal", "unit": "µUI/mL", "min": 2.6, "max": 24.9},
            {"name": "Índice HOMA", "unit": "", "min": 0, "max": 2.5},
        ]
    },
    {
        "code": "FO-041",
        "name": "Glucosa en Ayunas",
        "price": 8000,
        "delivery_time": "6h",
        "description": "Nivel de azúcar en sangre",
        "preparation": "Ayuno de 8-12 horas",
        "parameters": [
            {"name": "Glucosa", "unit": "mg/dL", "min": 70, "max": 100},
        ]
    },
    {
        "code": "FO-042",
        "name": "Hemoglobina Glicosilada (HbA1c)",
        "price": 28000,
        "delivery_time": "24h",
        "description": "Control de glucosa a 3 meses",
        "parameters": [
            {"name": "HbA1c", "unit": "%", "min": 4.0, "max": 5.6},
            {"name": "Glucosa Promedio Estimada", "unit": "mg/dL", "min": 68, "max": 114},
        ]
    },
    {
        "code": "FO-043",
        "name": "Curva de Tolerancia a la Glucosa",
        "price": 35000,
        "delivery_time": "4h",
        "description": "Prueba de tolerancia oral a la glucosa",
        "preparation": "Ayuno de 10-12 horas",
        "parameters": [
            {"name": "Glucosa Basal", "unit": "mg/dL", "min": 70, "max": 100},
            {"name": "Glucosa 30 min", "unit": "mg/dL", "min": 0, "max": 200},
            {"name": "Glucosa 60 min", "unit": "mg/dL", "min": 0, "max": 200},
            {"name": "Glucosa 90 min", "unit": "mg/dL", "min": 0, "max": 200},
            {"name": "Glucosa 120 min", "unit": "mg/dL", "min": 0, "max": 140},
        ]
    },
    {
        "code": "FO-044",
        "name": "Insulina Basal",
        "price": 32000,
        "delivery_time": "24h",
        "description": "Nivel de insulina en ayunas",
        "preparation": "Ayuno de 8-12 horas",
        "parameters": [
            {"name": "Insulina", "unit": "µUI/mL", "min": 2.6, "max": 24.9},
        ]
    },
    {
        "code": "FO-045",
        "name": "Péptido C",
        "price": 45000,
        "delivery_time": "48h",
        "description": "Indicador de producción de insulina",
        "parameters": [
            {"name": "Péptido C", "unit": "ng/mL", "min": 0.8, "max": 3.1},
        ]
    },

    # ==========================================
    # HORMONAS
    # ==========================================
    {
        "code": "FO-046",
        "name": "Cortisol AM",
        "price": 35000,
        "delivery_time": "24h",
        "description": "Hormona del estrés - muestra matutina",
        "parameters": [
            {"name": "Cortisol AM", "unit": "µg/dL", "min": 6.2, "max": 19.4},
        ]
    },
    {
        "code": "FO-047",
        "name": "Testosterona Total",
        "price": 38000,
        "delivery_time": "24h",
        "description": "Hormona masculina",
        "parameters": [
            {"name": "Testosterona Total", "unit": "ng/dL", "min": 270, "max": 1070},
        ]
    },
    {
        "code": "FO-048",
        "name": "Estradiol",
        "price": 35000,
        "delivery_time": "24h",
        "description": "Hormona femenina principal",
        "parameters": [
            {"name": "Estradiol", "unit": "pg/mL", "min": 15, "max": 350},
        ]
    },
    {
        "code": "FO-049",
        "name": "FSH y LH",
        "price": 48000,
        "delivery_time": "24h",
        "description": "Hormonas gonadotrópicas",
        "parameters": [
            {"name": "FSH", "unit": "mUI/mL", "min": 1.5, "max": 12.4},
            {"name": "LH", "unit": "mUI/mL", "min": 1.7, "max": 8.6},
        ]
    },
    {
        "code": "FO-050",
        "name": "Prolactina",
        "price": 32000,
        "delivery_time": "24h",
        "description": "Hormona de la lactancia",
        "parameters": [
            {"name": "Prolactina", "unit": "ng/mL", "min": 4.0, "max": 23.0},
        ]
    },

    # ==========================================
    # VITAMINAS Y MINERALES
    # ==========================================
    {
        "code": "FO-051",
        "name": "Vitamina D (25-OH)",
        "price": 55000,
        "delivery_time": "48h",
        "description": "Vitamina D total",
        "parameters": [
            {"name": "Vitamina D 25-OH", "unit": "ng/mL", "min": 30, "max": 100},
        ]
    },
    {
        "code": "FO-052",
        "name": "Vitamina B12",
        "price": 42000,
        "delivery_time": "24h",
        "description": "Cobalamina",
        "parameters": [
            {"name": "Vitamina B12", "unit": "pg/mL", "min": 200, "max": 900},
        ]
    },
    {
        "code": "FO-053",
        "name": "Ácido Fólico",
        "price": 38000,
        "delivery_time": "24h",
        "description": "Vitamina B9",
        "parameters": [
            {"name": "Ácido Fólico", "unit": "ng/mL", "min": 3.0, "max": 17.0},
        ]
    },
    {
        "code": "FO-054",
        "name": "Hierro Sérico",
        "price": 15000,
        "delivery_time": "12h",
        "description": "Nivel de hierro en sangre",
        "parameters": [
            {"name": "Hierro Sérico", "unit": "µg/dL", "min": 60, "max": 170},
        ]
    },
    {
        "code": "FO-055",
        "name": "Ferritina",
        "price": 28000,
        "delivery_time": "24h",
        "description": "Reserva de hierro",
        "parameters": [
            {"name": "Ferritina", "unit": "ng/mL", "min": 12, "max": 300},
        ]
    },
    {
        "code": "FO-056",
        "name": "Perfil de Hierro Completo",
        "price": 52000,
        "delivery_time": "24h",
        "description": "Evaluación completa del metabolismo del hierro",
        "parameters": [
            {"name": "Hierro Sérico", "unit": "µg/dL", "min": 60, "max": 170},
            {"name": "Ferritina", "unit": "ng/mL", "min": 12, "max": 300},
            {"name": "Transferrina", "unit": "mg/dL", "min": 200, "max": 360},
            {"name": "Saturación de Transferrina", "unit": "%", "min": 20, "max": 50},
            {"name": "TIBC", "unit": "µg/dL", "min": 250, "max": 370},
        ]
    },

    # ==========================================
    # MARCADORES TUMORALES
    # ==========================================
    {
        "code": "FO-057",
        "name": "PSA Total y Libre",
        "price": 55000,
        "delivery_time": "24h",
        "description": "Marcador de próstata",
        "parameters": [
            {"name": "PSA Total", "unit": "ng/mL", "min": 0, "max": 4.0},
            {"name": "PSA Libre", "unit": "ng/mL", "min": 0, "max": 1.0},
            {"name": "Relación PSA Libre/Total", "unit": "%", "min": 15, "max": 100},
        ]
    },
    {
        "code": "FO-058",
        "name": "CA 125",
        "price": 48000,
        "delivery_time": "48h",
        "description": "Marcador tumoral de ovario",
        "parameters": [
            {"name": "CA 125", "unit": "U/mL", "min": 0, "max": 35},
        ]
    },
    {
        "code": "FO-059",
        "name": "CA 19-9",
        "price": 48000,
        "delivery_time": "48h",
        "description": "Marcador tumoral pancreático",
        "parameters": [
            {"name": "CA 19-9", "unit": "U/mL", "min": 0, "max": 37},
        ]
    },
    {
        "code": "FO-060",
        "name": "CEA (Antígeno Carcinoembrionario)",
        "price": 45000,
        "delivery_time": "48h",
        "description": "Marcador tumoral general",
        "parameters": [
            {"name": "CEA", "unit": "ng/mL", "min": 0, "max": 3.0},
        ]
    },
    {
        "code": "FO-061",
        "name": "AFP (Alfa Fetoproteína)",
        "price": 42000,
        "delivery_time": "48h",
        "description": "Marcador hepático y germinal",
        "parameters": [
            {"name": "AFP", "unit": "ng/mL", "min": 0, "max": 10},
        ]
    },

    # ==========================================
    # COAGULACIÓN
    # ==========================================
    {
        "code": "FO-062",
        "name": "Perfil de Coagulación",
        "price": 38000,
        "delivery_time": "12h",
        "description": "Evaluación de la hemostasia",
        "parameters": [
            {"name": "TP (Tiempo de Protrombina)", "unit": "segundos", "min": 11, "max": 13.5},
            {"name": "INR", "unit": "", "min": 0.8, "max": 1.2},
            {"name": "TTP (Tiempo de Tromboplastina)", "unit": "segundos", "min": 25, "max": 35},
            {"name": "Fibrinógeno", "unit": "mg/dL", "min": 200, "max": 400},
        ]
    },
    {
        "code": "FO-063",
        "name": "TP e INR",
        "price": 15000,
        "delivery_time": "6h",
        "description": "Tiempo de protrombina",
        "parameters": [
            {"name": "TP", "unit": "segundos", "min": 11, "max": 13.5},
            {"name": "INR", "unit": "", "min": 0.8, "max": 1.2},
        ]
    },
    {
        "code": "FO-064",
        "name": "TTP (Tiempo de Tromboplastina Parcial)",
        "price": 15000,
        "delivery_time": "6h",
        "description": "Vía intrínseca de coagulación",
        "parameters": [
            {"name": "TTP", "unit": "segundos", "min": 25, "max": 35},
        ]
    },
    {
        "code": "FO-065",
        "name": "Dímero D",
        "price": 48000,
        "delivery_time": "12h",
        "description": "Marcador de trombosis",
        "parameters": [
            {"name": "Dímero D", "unit": "ng/mL", "min": 0, "max": 500},
        ]
    },
]


class Command(BaseCommand):
    help = 'Populate Función Orgánica exams with parameters and prices'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing Función Orgánica exams before populating',
        )

    def handle(self, *args, **options):
        if options['clear']:
            deleted, _ = MedicalExam.objects.filter(category=ExamCategory.FUNCION_ORGANICA).delete()
            self.stdout.write(self.style.WARNING(f'Deleted {deleted} existing Función Orgánica exams'))

        created_count = 0
        updated_count = 0
        param_count = 0

        for exam_data in FUNCION_ORGANICA_EXAMS:
            params_data = exam_data.pop('parameters', [])

            exam, created = MedicalExam.objects.update_or_create(
                code=exam_data['code'],
                defaults={
                    'name': exam_data['name'],
                    'category': ExamCategory.FUNCION_ORGANICA,
                    'price': exam_data['price'],
                    'delivery_time': exam_data.get('delivery_time', '24h'),
                    'description': exam_data.get('description', ''),
                    'preparation': exam_data.get('preparation', ''),
                    'is_active': True,
                }
            )

            if created:
                created_count += 1
            else:
                updated_count += 1

            # Clear existing parameters and create new ones
            exam.parameters.all().delete()

            for order, param_data in enumerate(params_data):
                LabParameter.objects.create(
                    exam=exam,
                    name=param_data['name'],
                    unit=param_data.get('unit', ''),
                    reference_min=param_data.get('min'),
                    reference_max=param_data.get('max'),
                    reference_text=param_data.get('text', ''),
                    order=order,
                    is_active=True,
                )
                param_count += 1

        self.stdout.write(self.style.SUCCESS(
            f'\nFunción Orgánica exams populated successfully!'
            f'\n  - Created: {created_count} exams'
            f'\n  - Updated: {updated_count} exams'
            f'\n  - Parameters: {param_count} total'
            f'\n  - Total exams: {len(FUNCION_ORGANICA_EXAMS)}'
        ))
