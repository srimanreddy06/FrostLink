export type UserRole = 'donor' | 'ngo' | 'beneficiary' | 'volunteer' | 'admin'

export interface UserProfile {
  user_id: string
  email: string
  full_name: string
  role: UserRole
  org_id?: string | null
  org_name?: string | null
  area_code?: string | null
  phone?: string | null
  profile_image_url?: string | null
  verification_doc_url?: string | null
  is_active: boolean
  is_verified: boolean
  is_demo: boolean
  created_at: string
}

export interface AuthResponse {
  access_token: string
  refresh_token?: string
  token_type: string
  user: UserProfile
}

export interface Organisation {
  org_id: string
  name: string
  org_type: string
  area_code: string
  area_name: string
  address: string
  latitude: number
  longitude: number
  capacity: number
  safety_stock_units: number
  verified: boolean
  transport_available: boolean
  contact_email?: string | null
  is_demo: boolean
}

export interface Donation {
  donation_id: string
  donor_id: string
  target_org_id?: string | null
  title: string
  category: string
  ai_suggested_category?: string | null
  ai_confidence?: number | null
  quantity: number
  condition: string
  description?: string | null
  image_url?: string | null
  pickup_location: string
  area_code: string
  availability_date: string
  expiry_date?: string | null
  scheduled_collection_at?: string | null
  status: string
  rejection_reason?: string | null
  is_demo: boolean
  created_at: string
  updated_at: string
}

export interface ReliefRequest {
  request_id: string
  requester_id: string
  org_id?: string | null
  area_code: string
  area_name: string
  latitude: number
  longitude: number
  people_affected: number
  category: string
  required_quantity: number
  fulfilled_quantity: number
  available_supplies: number
  shelter_availability: string
  vulnerability_level: string
  vulnerability_details?: string | null
  living_conditions?: string | null
  description: string
  status: string
  urgency_score: number
  priority_level: 'Critical' | 'High' | 'Moderate' | 'Low' | string
  urgency_breakdown?: {
    normalized: Record<string, number>
    weights: Record<string, number>
    weighted_points: Record<string, number>
    unmet_quantity: number
    wait_hours: number
  } | null
  urgency_reasons?: string[] | null
  urgency_overridden: boolean
  override_reason?: string | null
  ai_summary?: string | null
  weather_temp_c?: number | null
  weather_condition?: string | null
  is_demo: boolean
  submitted_at: string
  updated_at: string
}

export interface InventoryItem {
  inventory_id: string
  org_id: string
  org_name?: string | null
  area_code?: string | null
  source_donation_id?: string | null
  item_name: string
  category: string
  quantity_total: number
  quantity_available: number
  quantity_reserved: number
  safety_stock: number
  condition: string
  expiry_date?: string | null
  status: 'available' | 'quarantined' | 'expired' | string
  version: number
  is_demo: boolean
  created_at: string
  updated_at: string
}

export interface Allocation {
  allocation_id: string
  request_id: string
  inventory_id: string
  source_org_id: string
  source_org_name?: string | null
  target_org_id?: string | null
  target_area?: string | null
  category: string
  recommended_quantity: number
  approved_quantity: number
  matching_score: number
  estimated_distance_km: number
  explanation: string
  unmet_demand_after: number
  status: string
  approved_by?: string | null
  is_demo: boolean
  created_at: string
}

export interface ResourceTransfer {
  transfer_id: string
  source_org_id: string
  source_org_name?: string | null
  target_org_id: string
  target_org_name?: string | null
  inventory_id: string
  category: string
  quantity: number
  matching_score: number
  estimated_distance_km: number
  reason: string
  status: string
  requested_by?: string | null
  approved_by?: string | null
  is_demo: boolean
  created_at: string
  updated_at: string
}

export interface Delivery {
  delivery_id: string
  allocation_id?: string | null
  transfer_id?: string | null
  donation_id?: string | null
  source_org_id?: string | null
  target_org_id?: string | null
  volunteer_id?: string | null
  category: string
  quantity: number
  pickup_location: string
  dropoff_location: string
  status: string
  evidence_url?: string | null
  beneficiary_confirmed: boolean
  notes?: string | null
  timeline: Array<{
    event: string
    status: string
    timestamp: string
    actor_role: string
    note?: string
  }>
  is_demo: boolean
  created_at: string
  updated_at: string
}

export interface WeatherArea {
  area_code: string
  area_name: string
  latitude: number
  longitude: number
  temperature_c: number
  feels_like_c: number
  wind_speed_kmh: number
  precipitation_mm: number
  min_forecast_temp_c: number
  cold_wave_risk: string
  risk_score: number
  is_official_warning: boolean
  advisory_note: string
  source: string
  recorded_at: string
}

export interface NotificationItem {
  notification_id: string
  title: string
  message: string
  category: string
  severity: string
  is_read: boolean
  related_entity_id?: string | null
  created_at: string
}
