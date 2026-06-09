import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS, SIZES, SHADOWS } from '../constants/theme';
import api from '../services/api';

const ORDER_TYPE_ICONS = {
  REFERRAL: 'swap-horizontal',
  LAB: 'flask',
  IMAGING: 'scan',
  THERAPY: 'fitness',
  PRESCRIPTION: 'medkit',
  OTHER: 'document-text',
};

const ORDER_TYPE_LABELS = {
  REFERRAL: 'Referencia',
  LAB: 'Laboratorio',
  IMAGING: 'Imagen',
  THERAPY: 'Terapia',
  PRESCRIPTION: 'Receta',
  OTHER: 'Otro',
};

const ORDER_STATUS_COLORS = {
  PENDING: COLORS.warning,
  IN_PROGRESS: COLORS.primary,
  COMPLETED: COLORS.success,
  CANCELLED: COLORS.danger,
};

export default function OrdersScreen({ navigation }) {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState('all');
  const [tab, setTab] = useState('orders'); // 'orders' or 'results'

  const loadOrders = async () => {
    try {
      const data = await api.getMedicalOrders();
      setOrders(data.orders || []);
    } catch (error) {
      console.error('Error loading orders:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadOrders();
  }, []);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadOrders();
  }, []);

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleDateString('es', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  };

  // Filtrar órdenes según la pestaña activa
  const filteredOrders = orders.filter(order => {
    // En pestaña de resultados, solo mostrar lab/imaging completados
    if (tab === 'results') {
      return (order.order_type === 'LAB' || order.order_type === 'IMAGING') && order.status === 'COMPLETED';
    }
    // En pestaña de órdenes, aplicar filtro normal
    if (filter === 'all') return true;
    if (filter === 'pending') return order.status === 'PENDING';
    if (filter === 'completed') return order.status === 'COMPLETED';
    return true;
  });

  // Contar resultados disponibles
  const resultsCount = orders.filter(o =>
    (o.order_type === 'LAB' || o.order_type === 'IMAGING') && o.status === 'COMPLETED'
  ).length;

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
        <Text style={styles.headerTitle}>Órdenes y Resultados</Text>
      </View>

      {/* Pestañas principales */}
      <View style={styles.tabsContainer}>
        <TouchableOpacity
          style={[styles.mainTab, tab === 'orders' && styles.mainTabActive]}
          onPress={() => setTab('orders')}
        >
          <Ionicons name="clipboard-outline" size={18} color={tab === 'orders' ? COLORS.primary : COLORS.textSecondary} />
          <Text style={[styles.mainTabText, tab === 'orders' && styles.mainTabTextActive]}>
            Órdenes
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.mainTab, tab === 'results' && styles.mainTabActive]}
          onPress={() => setTab('results')}
        >
          <Ionicons name="document-text-outline" size={18} color={tab === 'results' ? COLORS.primary : COLORS.textSecondary} />
          <Text style={[styles.mainTabText, tab === 'results' && styles.mainTabTextActive]}>
            Resultados
          </Text>
          {resultsCount > 0 && (
            <View style={styles.badge}>
              <Text style={styles.badgeText}>{resultsCount}</Text>
            </View>
          )}
        </TouchableOpacity>
      </View>

      {/* Filtros solo para órdenes */}
      {tab === 'orders' && (
        <View style={styles.filterContainer}>
          <TouchableOpacity
            style={[styles.filterButton, filter === 'all' && styles.filterButtonActive]}
            onPress={() => setFilter('all')}
          >
            <Text style={[styles.filterText, filter === 'all' && styles.filterTextActive]}>
              Todas
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.filterButton, filter === 'pending' && styles.filterButtonActive]}
            onPress={() => setFilter('pending')}
          >
            <Text style={[styles.filterText, filter === 'pending' && styles.filterTextActive]}>
              Pendientes
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.filterButton, filter === 'completed' && styles.filterButtonActive]}
            onPress={() => setFilter('completed')}
          >
            <Text style={[styles.filterText, filter === 'completed' && styles.filterTextActive]}>
              Completadas
            </Text>
          </TouchableOpacity>
        </View>
      )}

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[COLORS.primary]} />
        }
      >
        {filteredOrders.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons
              name={tab === 'results' ? 'document-text-outline' : 'clipboard-outline'}
              size={64}
              color={COLORS.muted}
            />
            <Text style={styles.emptyTitle}>
              {tab === 'results' ? 'Sin resultados disponibles' : 'Sin órdenes médicas'}
            </Text>
            <Text style={styles.emptyText}>
              {tab === 'results'
                ? 'Los resultados de tus exámenes de laboratorio e imagen aparecerán aquí cuando estén listos.'
                : 'Las órdenes que te envíen los doctores aparecerán aquí.'
              }
            </Text>
          </View>
        ) : (
          filteredOrders.map((order, index) => (
            <View key={order.id || index} style={styles.orderCard}>
              <View style={styles.orderHeader}>
                <View style={[styles.typeIcon, { backgroundColor: COLORS.primaryLight }]}>
                  <Ionicons
                    name={ORDER_TYPE_ICONS[order.order_type] || 'document-text'}
                    size={20}
                    color={COLORS.primary}
                  />
                </View>
                <View style={styles.orderHeaderInfo}>
                  <Text style={styles.orderType}>
                    {ORDER_TYPE_LABELS[order.order_type] || order.order_type}
                  </Text>
                  <Text style={styles.orderDate}>{formatDate(order.created_at)}</Text>
                </View>
                <View style={[
                  styles.statusBadge,
                  { backgroundColor: (ORDER_STATUS_COLORS[order.status] || COLORS.muted) + '20' }
                ]}>
                  <Text style={[
                    styles.statusText,
                    { color: ORDER_STATUS_COLORS[order.status] || COLORS.muted }
                  ]}>
                    {order.status_display || order.status}
                  </Text>
                </View>
              </View>

              <View style={styles.orderBody}>
                <View style={styles.doctorRow}>
                  <Ionicons name="person" size={16} color={COLORS.textSecondary} />
                  <Text style={styles.doctorText}>Dr. {order.doctor_name}</Text>
                </View>

                <Text style={styles.orderTitle}>{order.title}</Text>

                {order.description && (
                  <Text style={styles.orderDescription}>{order.description}</Text>
                )}

                {order.order_type === 'REFERRAL' && order.referral_specialty && (
                  <View style={styles.referralInfo}>
                    <Ionicons name="arrow-forward-circle" size={16} color={COLORS.primary} />
                    <Text style={styles.referralText}>
                      Referido a: {order.referral_specialty}
                    </Text>
                  </View>
                )}

                {order.notes && (
                  <View style={styles.notesContainer}>
                    <Text style={styles.notesLabel}>Notas:</Text>
                    <Text style={styles.notesText}>{order.notes}</Text>
                  </View>
                )}

                {order.valid_until && (
                  <Text style={styles.validUntil}>
                    Válido hasta: {formatDate(order.valid_until)}
                  </Text>
                )}
              </View>
            </View>
          ))
        )}
        <View style={{ height: SIZES.xxl }} />
      </ScrollView>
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
    padding: SIZES.md,
    paddingTop: SIZES.xxl + SIZES.sm,
    backgroundColor: COLORS.white,
  },
  headerTitle: {
    fontSize: SIZES.fontXl,
    fontWeight: '700',
    color: COLORS.text,
  },
  tabsContainer: {
    flexDirection: 'row',
    backgroundColor: COLORS.white,
    paddingHorizontal: SIZES.md,
    paddingBottom: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    gap: SIZES.sm,
  },
  mainTab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: SIZES.xs,
    paddingVertical: SIZES.sm,
    paddingHorizontal: SIZES.md,
    borderRadius: SIZES.radius,
    backgroundColor: COLORS.background,
  },
  mainTabActive: {
    backgroundColor: COLORS.primaryLight,
  },
  mainTabText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
    fontWeight: '500',
  },
  mainTabTextActive: {
    color: COLORS.primary,
    fontWeight: '600',
  },
  badge: {
    backgroundColor: COLORS.success,
    borderRadius: 10,
    minWidth: 20,
    height: 20,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 6,
  },
  badgeText: {
    color: COLORS.white,
    fontSize: 11,
    fontWeight: '700',
  },
  filterContainer: {
    flexDirection: 'row',
    padding: SIZES.md,
    gap: SIZES.sm,
    backgroundColor: COLORS.white,
  },
  filterButton: {
    paddingHorizontal: SIZES.md,
    paddingVertical: SIZES.xs,
    borderRadius: SIZES.radiusSm,
    backgroundColor: COLORS.background,
  },
  filterButtonActive: {
    backgroundColor: COLORS.primary,
  },
  filterText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  filterTextActive: {
    color: COLORS.white,
    fontWeight: '600',
  },
  content: {
    flex: 1,
    padding: SIZES.md,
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
  orderCard: {
    backgroundColor: COLORS.white,
    borderRadius: SIZES.radius,
    marginBottom: SIZES.md,
    overflow: 'hidden',
    ...SHADOWS.small,
  },
  orderHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: SIZES.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  typeIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    justifyContent: 'center',
    alignItems: 'center',
  },
  orderHeaderInfo: {
    flex: 1,
    marginLeft: SIZES.sm,
  },
  orderType: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
  },
  orderDate: {
    fontSize: SIZES.fontXs,
    color: COLORS.muted,
  },
  statusBadge: {
    paddingHorizontal: SIZES.sm,
    paddingVertical: 4,
    borderRadius: SIZES.radiusSm,
  },
  statusText: {
    fontSize: SIZES.fontXs,
    fontWeight: '600',
  },
  orderBody: {
    padding: SIZES.md,
  },
  doctorRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.xs,
    marginBottom: SIZES.sm,
  },
  doctorText: {
    fontSize: SIZES.fontSm,
    color: COLORS.textSecondary,
  },
  orderTitle: {
    fontSize: SIZES.fontMd,
    fontWeight: '600',
    color: COLORS.text,
    marginBottom: SIZES.xs,
  },
  orderDescription: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
    lineHeight: 20,
  },
  referralInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SIZES.xs,
    marginTop: SIZES.sm,
    padding: SIZES.sm,
    backgroundColor: COLORS.primaryLight,
    borderRadius: SIZES.radiusSm,
  },
  referralText: {
    fontSize: SIZES.fontSm,
    color: COLORS.primary,
    fontWeight: '500',
  },
  notesContainer: {
    marginTop: SIZES.sm,
    padding: SIZES.sm,
    backgroundColor: COLORS.background,
    borderRadius: SIZES.radiusSm,
  },
  notesLabel: {
    fontSize: SIZES.fontXs,
    color: COLORS.textSecondary,
    marginBottom: 4,
  },
  notesText: {
    fontSize: SIZES.fontSm,
    color: COLORS.text,
  },
  validUntil: {
    fontSize: SIZES.fontXs,
    color: COLORS.text,
    marginTop: SIZES.sm,
  },
});
