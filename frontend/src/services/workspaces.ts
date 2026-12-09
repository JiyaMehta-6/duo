import { api } from "./api";
import type {
  BusinessProfile,
  Member,
  MemberRole,
  Workspace,
  WorkspaceWithRole,
} from "../types/auth";

export function fetchWorkspaces(): Promise<WorkspaceWithRole[]> {
  return api.get<WorkspaceWithRole[]>("/api/v1/workspaces");
}

export function createWorkspace(payload: {
  name: string;
  business_model: "b2b" | "b2c";
  description?: string;
}): Promise<WorkspaceWithRole> {
  return api.post<WorkspaceWithRole>("/api/v1/workspaces", {
    description: "",
    ...payload,
  });
}

export function fetchWorkspace(id: number): Promise<Workspace> {
  return api.get<Workspace>(`/api/v1/workspaces/${id}`);
}

export function updateWorkspace(
  id: number,
  payload: { name?: string; description?: string },
): Promise<Workspace> {
  return api.patch<Workspace>(`/api/v1/workspaces/${id}`, payload);
}

export function fetchMembers(workspaceId: number): Promise<Member[]> {
  return api.get<Member[]>(`/api/v1/workspaces/${workspaceId}/members`);
}

export function addMember(workspaceId: number, email: string, role: MemberRole): Promise<Member> {
  return api.post<Member>(`/api/v1/workspaces/${workspaceId}/members`, { email, role });
}

export function updateMemberRole(
  workspaceId: number,
  memberId: number,
  role: MemberRole,
): Promise<Member> {
  return api.patch<Member>(`/api/v1/workspaces/${workspaceId}/members/${memberId}`, { role });
}

export function removeMember(workspaceId: number, memberId: number): Promise<void> {
  return api.delete<void>(`/api/v1/workspaces/${workspaceId}/members/${memberId}`);
}

export function fetchProfile(workspaceId: number): Promise<BusinessProfile> {
  return api.get<BusinessProfile>(`/api/v1/workspaces/${workspaceId}/profile`);
}

export function updateProfile(
  workspaceId: number,
  payload: Partial<
    Pick<
      BusinessProfile,
      "legal_name" | "industry" | "website" | "currency" | "timezone" | "country"
    >
  >,
): Promise<BusinessProfile> {
  return api.patch<BusinessProfile>(`/api/v1/workspaces/${workspaceId}/profile`, payload);
}
