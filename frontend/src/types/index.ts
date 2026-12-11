export type RoleName =
  | 'super_admin'
  | 'security_admin'
  | 'security_officer'
  | 'investigator';

export interface User {
  id: string;
  email: string;
  full_name: string;
  badge_number?: string | null;
  department?: string | null;
  role: RoleName;
  role_display_name: string;
  permissions: string[];
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface RoleInfo {
  id: string;
  name: RoleName;
  display_name: string;
  description: string;
  permissions: string[];
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
}

export interface ProcessingParameters {
  upscale_factor: 1 | 2 | 4;
  auto_enhance: boolean;
  sharpen: number;
  denoise: number;
  deblur: number;
  contrast: number;
  brightness: number;
  restoration: boolean;
  prompt?: string | null;
  negative_prompt?: string | null;
  creativity?: number;
  steps?: number | null;
  seed?: number;
  face_enhance?: boolean;
}

export interface ProviderInfo {
  id: string;
  provider_name: string;
  model_name: string;
  display_name: string;
  group_label: string;
  processing_method: 'conventional' | 'ai_enhanced';
  model_version: string;
  description: string;
  configured: boolean;
  credentials_configured?: boolean;
  available: boolean;
  active: boolean;
  unavailable_reason?: string | null;
  disclosure: string;
  supports_prompt: boolean;
  supports_upscale_factor: boolean;
  supports_creativity: boolean;
  supports_face_enhance: boolean;
  is_local_cv: boolean;
  model_family: string;
  deployment_type: 'local' | 'hosted' | 'self_hosted';
  model_category:
    | 'local_processing'
    | 'hosted_image_editing'
    | 'self_hosted_image_editing'
    | 'hosted_preview_demo_only'
    | 'hosted_generation_only'
    | 'license_restricted';
  supports_image_editing: boolean;
  selectable: boolean;
  endpoint_url?: string | null;
  api_interface: string;
  license_name?: string | null;
  license_allowed_for_cctv?: boolean;
}

export interface ActiveProviderResponse {
  provider_name: string;
  model_name: string;
  provider_id: string;
  ai_provider_enabled: boolean;
  provider: ProviderInfo;
}

export interface ImageProcessingSummary {
  job_id: string;
  status: string;
  processing_method: 'conventional' | 'ai_enhanced';
  provider_id: string;
  model_name?: string | null;
  model_version?: string | null;
  output_width?: number | null;
  output_height?: number | null;
  output_file_size_bytes?: number | null;
  output_sha256_hash?: string | null;
  duration_ms?: number | null;
  completed_at?: string | null;
}

export interface AssociatedInvestigationRef {
  id: string;
  case_number: string;
  title: string;
  status: string;
}

export interface ImageAsset {
  id: string;
  original_filename: string;
  mime_type: string;
  image_format: string;
  file_size_bytes: number;
  width: number;
  height: number;
  sha256_hash: string;
  uploaded_by_id: string;
  uploaded_by_name?: string | null;
  status: 'uploaded' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled';
  is_archived: boolean;
  archived_at?: string | null;
  camera_label?: string | null;
  captured_at?: string | null;
  created_at: string;
  updated_at: string;
  latest_completed_job?: ImageProcessingSummary | null;
  investigations: AssociatedInvestigationRef[];
}

export interface ImageVerifyResult {
  image_id: string;
  expected_sha256: string;
  actual_sha256: string;
  intact: boolean;
  verified_at: string;
}

export interface ProcessingJob {
  id: string;
  image_id: string;
  image_filename?: string | null;
  original_width?: number | null;
  original_height?: number | null;
  input_width?: number | null;
  input_height?: number | null;
  input_file_size_bytes?: number | null;
  provider_input_width?: number | null;
  provider_input_height?: number | null;
  provider_input_file_size_bytes?: number | null;
  provider_input_downscaled?: boolean | null;
  initiated_by_id: string;
  initiated_by_name?: string | null;
  provider_id: string;
  provider_name?: string | null;
  processing_method: 'conventional' | 'ai_enhanced';
  model_name?: string | null;
  model_version?: string | null;
  parameters: ProcessingParameters;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled';
  request_status?: string | null;
  http_status?: number | null;
  progress_percent?: number | null;
  progress_stage?: string | null;
  estimated_seconds?: number | null;
  started_at?: string | null;
  completed_at?: string | null;
  duration_ms?: number | null;
  processing_duration_ms?: number | null;
  provider_duration_ms?: number | null;
  upload_duration_ms?: number | null;
  download_duration_ms?: number | null;
  cost_estimate?: number | null;
  error_message?: string | null;
  error_category?: string | null;
  error_details?: string | null;
  output_width?: number | null;
  output_height?: number | null;
  output_file_size_bytes?: number | null;
  output_sha256_hash?: string | null;
  disclosure: string;
  created_at: string;
}

export interface ProcessingHistoryEntry {
  id: string;
  image_id: string;
  image_filename?: string | null;
  job_id: string;
  initiated_by_id: string;
  initiated_by_name?: string | null;
  processing_method: 'conventional' | 'ai_enhanced';
  provider_id: string;
  provider_name?: string | null;
  model_name?: string | null;
  model_version?: string | null;
  parameters: Record<string, unknown>;
  original_width?: number | null;
  original_height?: number | null;
  input_width?: number | null;
  input_height?: number | null;
  input_file_size_bytes?: number | null;
  provider_input_width?: number | null;
  provider_input_height?: number | null;
  provider_input_file_size_bytes?: number | null;
  provider_input_downscaled?: boolean | null;
  status: string;
  request_status?: string | null;
  http_status?: number | null;
  duration_ms?: number | null;
  processing_duration_ms?: number | null;
  provider_duration_ms?: number | null;
  upload_duration_ms?: number | null;
  download_duration_ms?: number | null;
  cost_estimate?: number | null;
  output_width?: number | null;
  output_height?: number | null;
  output_file_size_bytes?: number | null;
  output_sha256_hash?: string | null;
  error_message?: string | null;
  error_category?: string | null;
  error_details?: string | null;
  recorded_at: string;
}

export type InvestigationCategory =
  | 'theft'
  | 'unauthorized_access'
  | 'property_damage'
  | 'suspicious_activity'
  | 'lost_property'
  | 'other';

export type InvestigationPriority = 'low' | 'medium' | 'high' | 'critical';
export type InvestigationStatus = 'open' | 'under_review' | 'pending' | 'resolved' | 'closed';

export interface Investigation {
  id: string;
  case_number: string;
  title: string;
  description: string;
  incident_date: string;
  incident_location: string;
  category: InvestigationCategory;
  priority: InvestigationPriority;
  status: InvestigationStatus;
  assigned_officer_id?: string | null;
  assigned_officer_name?: string | null;
  created_by_id: string;
  created_by_name: string;
  image_count: number;
  created_at: string;
  updated_at: string;
}

export interface InvestigationNote {
  id: string;
  investigation_id: string;
  author_id: string;
  author_name: string;
  content: string;
  created_at: string;
}

export interface InvestigationAttachment {
  id: string;
  investigation_id: string;
  image_id: string;
  attached_by_id: string;
  attached_by_name: string;
  notes?: string | null;
  attached_at: string;
  image: ImageAsset;
  processing_history: ProcessingHistoryEntry[];
}

export interface InvestigationDetail extends Investigation {
  notes: InvestigationNote[];
  attachments: InvestigationAttachment[];
}

export interface AssignableOfficer {
  id: string;
  full_name: string;
  email: string;
  badge_number?: string | null;
  role: string;
}

export interface DashboardSummary {
  total_investigations: number;
  total_images: number;
  total_processed_images: number;
  pending_jobs: number;
  failed_jobs: number;
  storage_usage_bytes: number;
  storage_originals_bytes: number;
  storage_processed_bytes: number;
  recent_investigations: Array<{
    id: string;
    case_number: string;
    title: string;
    category: string;
    priority: string;
    status: string;
    incident_date: string;
    incident_location: string;
    image_count: number;
    assigned_officer_name?: string | null;
  }>;
  recent_processing_activity: Array<{
    id: string;
    image_id: string;
    image_filename: string;
    processing_method: string;
    provider_id: string;
    status: string;
    progress_percent?: number | null;
    duration_ms?: number | null;
    created_at: string;
    initiated_by_name?: string | null;
  }>;
}

export interface AuditLogEntry {
  id: string;
  actor_id?: string | null;
  actor_email?: string | null;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  ip_address?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminStats {
  total_users: number;
  active_users: number;
  total_investigations: number;
  investigations_by_status: Record<string, number>;
  investigations_by_category: Record<string, number>;
  total_images: number;
  archived_images: number;
  total_jobs: number;
  jobs_by_status: Record<string, number>;
  storage_originals_bytes: number;
  storage_processed_bytes: number;
  storage_total_bytes: number;
}

export interface AppSettingItem {
  key: string;
  value: unknown;
  description: string;
  updated_at: string;
}
