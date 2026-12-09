/** Auth and workspace types (mirrors backend/app/schemas). */

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type BusinessModel = "b2b" | "b2c";
export type MemberRole = "owner" | "admin" | "analyst" | "viewer";

export interface Workspace {
  id: number;
  name: string;
  business_model: BusinessModel;
  slug: string;
  description: string;
  is_demo: boolean;
  created_at: string;
}

export interface WorkspaceWithRole extends Workspace {
  role: MemberRole;
}

export interface Member {
  id: number;
  user_id: number;
  role: MemberRole;
  created_at: string;
  email: string;
  full_name: string;
}

export interface BusinessProfile {
  id: number;
  workspace_id: number;
  legal_name: string;
  industry: string;
  website: string;
  currency: string;
  timezone: string;
  country: string;
  founded_year: number | null;
  config: Record<string, unknown>;
}
