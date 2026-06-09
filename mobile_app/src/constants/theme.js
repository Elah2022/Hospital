// Colores del sistema web - mismos que usa Django templates
export const COLORS = {
  // Primarios
  primary: '#2563eb',      // Azul principal
  primaryDark: '#1d4ed8',  // Azul oscuro
  primaryLight: '#dbeafe', // Azul claro

  // Acentos
  success: '#10b981',      // Verde
  warning: '#f59e0b',      // Amarillo/Naranja
  danger: '#ef4444',       // Rojo
  purple: '#8b5cf6',       // Morado

  // Neutrales
  background: '#f0f4f8',   // Fondo general
  card: '#ffffff',         // Fondo tarjetas
  text: '#1e293b',         // Texto principal
  textSecondary: '#64748b', // Texto secundario
  border: '#e2e8f0',       // Bordes
  muted: '#94a3b8',        // Texto apagado

  // Estados
  white: '#ffffff',
  black: '#000000',
};

export const FONTS = {
  regular: 'System',
  medium: 'System',
  bold: 'System',
};

export const SIZES = {
  // Espaciado
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 40,

  // Bordes
  radiusSm: 8,
  radius: 12,
  radiusLg: 16,
  radiusXl: 24,

  // Fuentes
  fontXs: 12,
  fontSm: 14,
  fontMd: 16,
  fontLg: 18,
  fontXl: 24,
  fontXxl: 32,
};

export const SHADOWS = {
  small: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.08,
    shadowRadius: 4,
    elevation: 2,
  },
  medium: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.12,
    shadowRadius: 8,
    elevation: 4,
  },
  large: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.15,
    shadowRadius: 16,
    elevation: 8,
  },
};

export default { COLORS, FONTS, SIZES, SHADOWS };
