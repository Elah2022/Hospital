import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
  RefreshControl,
  Switch,
  Image,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS, SIZES } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { useNotifications } from '../context/NotificationContext';
import api from '../services/api';

export default function ProfileScreen() {
  const { user, logout } = useAuth();
  const { soundEnabled, vibrationEnabled, toggleSound, toggleVibration } = useNotifications();
  const [profile, setProfile] = useState(null);
  const [hospitalSettings, setHospitalSettings] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);

  const loadProfile = async () => {
    try {
      const [profileData, settingsData] = await Promise.all([
        api.getProfile(),
        api.getSettings().catch(() => null),
      ]);
      setProfile(profileData);
      setHospitalSettings(settingsData);
    } catch (error) {
      console.error('Error loading profile:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadProfile();
  }, []);

  const onRefresh = () => {
    setRefreshing(true);
    loadProfile();
  };

  const handleLogout = () => {
    Alert.alert(
      'Cerrar Sesion',
      'Estas seguro que deseas cerrar sesion?',
      [
        { text: 'Cancelar', style: 'cancel' },
        {
          text: 'Cerrar Sesion',
          style: 'destructive',
          onPress: logout,
        },
      ]
    );
  };

  const ProfileItem = ({ icon, label, value }) => (
    <View style={styles.profileItem}>
      <View style={styles.profileItemIcon}>
        <Ionicons name={icon} size={20} color={COLORS.primary} />
      </View>
      <View style={styles.profileItemContent}>
        <Text style={styles.profileItemLabel}>{label}</Text>
        <Text style={styles.profileItemValue}>{value || '-'}</Text>
      </View>
    </View>
  );

  const displayProfile = profile || user;

  return (
    <ScrollView
      style={styles.container}
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
      }
    >
      {/* Header */}
      <View style={styles.header}>
        {displayProfile?.foto ? (
          <Image source={{ uri: displayProfile.foto }} style={styles.avatar} />
        ) : (
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>
              {displayProfile?.first_name?.[0] || displayProfile?.nombre?.[0] || 'P'}
              {displayProfile?.last_name?.[0] || displayProfile?.apellido?.[0] || ''}
            </Text>
          </View>
        )}
        <Text style={styles.name}>
          {displayProfile?.first_name || displayProfile?.nombre || ''}{' '}
          {displayProfile?.last_name || displayProfile?.apellido || 'Paciente'}
        </Text>
        <Text style={styles.email}>
          {displayProfile?.email || 'paciente@hospital.com'}
        </Text>
      </View>

      {/* Profile Info */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Informacion Personal</Text>
        <View style={styles.card}>
          <ProfileItem
            icon="card-outline"
            label="Cedula"
            value={displayProfile?.cedula}
          />
          <ProfileItem
            icon="call-outline"
            label="Telefono"
            value={displayProfile?.phone || displayProfile?.telefono}
          />
          <ProfileItem
            icon="mail-outline"
            label="Email"
            value={displayProfile?.email}
          />
          <ProfileItem
            icon="calendar-outline"
            label="Fecha de Nacimiento"
            value={displayProfile?.birth_date || displayProfile?.fecha_nacimiento}
          />
          <ProfileItem
            icon="location-outline"
            label="Direccion"
            value={displayProfile?.address || displayProfile?.direccion}
          />
        </View>
      </View>

      {/* Medical Info */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Informacion Medica</Text>
        <View style={styles.card}>
          <ProfileItem
            icon="water-outline"
            label="Tipo de Sangre"
            value={displayProfile?.blood_type || displayProfile?.tipo_sangre}
          />
          <ProfileItem
            icon="alert-circle-outline"
            label="Alergias"
            value={displayProfile?.allergies?.join(', ') || displayProfile?.alergias}
          />
          <ProfileItem
            icon="fitness-outline"
            label="Condiciones"
            value={displayProfile?.conditions?.join(', ') || displayProfile?.condiciones}
          />
        </View>
      </View>

      {/* Hospital Info */}
      {hospitalSettings && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Información del Hospital</Text>
          <View style={styles.card}>
            <ProfileItem
              icon="time-outline"
              label="Horario de Atención"
              value={hospitalSettings.schedule || `${hospitalSettings.appointment_open_hour || 8}:00 - ${hospitalSettings.appointment_close_hour || 18}:00`}
            />
            <ProfileItem
              icon="call-outline"
              label="Emergencias 24/7"
              value={hospitalSettings.emergency_phone || hospitalSettings.phone_number}
            />
            <ProfileItem
              icon="location-outline"
              label="Dirección"
              value={hospitalSettings.address}
            />
          </View>
        </View>
      )}

      {/* Notification Settings */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Configuración de Notificaciones</Text>
        <View style={styles.card}>
          <View style={styles.settingItem}>
            <View style={styles.settingLeft}>
              <View style={styles.profileItemIcon}>
                <Ionicons name="volume-high-outline" size={20} color={COLORS.primary} />
              </View>
              <View style={styles.settingContent}>
                <Text style={styles.settingLabel}>Sonido de notificaciones</Text>
                <Text style={styles.settingDescription}>
                  Reproducir sonido al recibir notificaciones
                </Text>
              </View>
            </View>
            <Switch
              value={soundEnabled}
              onValueChange={toggleSound}
              trackColor={{ false: COLORS.border, true: COLORS.primaryLight }}
              thumbColor={soundEnabled ? COLORS.primary : '#f4f3f4'}
            />
          </View>
          <View style={styles.settingItem}>
            <View style={styles.settingLeft}>
              <View style={styles.profileItemIcon}>
                <Ionicons name="phone-portrait-outline" size={20} color={COLORS.primary} />
              </View>
              <View style={styles.settingContent}>
                <Text style={styles.settingLabel}>Vibración</Text>
                <Text style={styles.settingDescription}>
                  Vibrar al recibir notificaciones
                </Text>
              </View>
            </View>
            <Switch
              value={vibrationEnabled}
              onValueChange={toggleVibration}
              trackColor={{ false: COLORS.border, true: COLORS.primaryLight }}
              thumbColor={vibrationEnabled ? COLORS.primary : '#f4f3f4'}
            />
          </View>
        </View>
      </View>

      {/* Actions */}
      <View style={styles.section}>
        <TouchableOpacity style={styles.logoutButton} onPress={handleLogout}>
          <Ionicons name="log-out-outline" size={20} color="#fff" />
          <Text style={styles.logoutButtonText}>Cerrar Sesion</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.footer}>
        <Text style={styles.footerText}>Hospital App v1.0.0</Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  header: {
    backgroundColor: COLORS.primary,
    paddingTop: SIZES.xl,
    paddingBottom: SIZES.xl * 1.5,
    alignItems: 'center',
  },
  avatar: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: '#fff',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: SIZES.md,
  },
  avatarText: {
    fontSize: 28,
    fontWeight: 'bold',
    color: COLORS.primary,
  },
  name: {
    fontSize: 22,
    fontWeight: 'bold',
    color: '#fff',
  },
  email: {
    fontSize: 14,
    color: 'rgba(255, 255, 255, 0.8)',
    marginTop: 4,
  },
  section: {
    padding: SIZES.md,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: COLORS.text,
    marginBottom: SIZES.sm,
  },
  card: {
    backgroundColor: COLORS.card,
    borderRadius: SIZES.radius,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  profileItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  profileItemIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: COLORS.primaryLight,
    justifyContent: 'center',
    alignItems: 'center',
  },
  profileItemContent: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  profileItemLabel: {
    fontSize: 12,
    color: COLORS.textSecondary,
  },
  profileItemValue: {
    fontSize: 15,
    color: COLORS.text,
    marginTop: 2,
  },
  settingItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  settingLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  settingContent: {
    flex: 1,
    marginLeft: SIZES.md,
  },
  settingLabel: {
    fontSize: 15,
    color: COLORS.text,
    fontWeight: '500',
  },
  settingDescription: {
    fontSize: 12,
    color: COLORS.textSecondary,
    marginTop: 2,
  },
  logoutButton: {
    backgroundColor: COLORS.danger,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: SIZES.md,
    borderRadius: SIZES.radius,
  },
  logoutButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
    marginLeft: SIZES.sm,
  },
  footer: {
    alignItems: 'center',
    padding: SIZES.lg,
  },
  footerText: {
    fontSize: 12,
    color: COLORS.textSecondary,
  },
});
