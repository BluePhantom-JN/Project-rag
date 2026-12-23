export type UserRole = 'super_admin' | 'org_admin' | 'kb_admin' | 'editor' | 'viewer';

export interface User {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface Organization {
  org_id: string;
  name: string;
  slug: string;
  role?: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  display_name: string;
  organization_name?: string;
}

export interface AuthState {
  user: User | null;
  activeOrg: Organization | null;
  organizations: Organization[];
  isAuthenticated: boolean;
  isLoading: boolean;
}
