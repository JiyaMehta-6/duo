import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { EmptyState, ErrorState, LoadingState } from "../../components/common/states";
import { ApiError } from "../../services/api";
import {
  addMember,
  fetchMembers,
  fetchProfile,
  removeMember,
  updateMemberRole,
  updateProfile,
  updateWorkspace,
} from "../../services/workspaces";
import type { BusinessProfile as BusinessProfileData, Member, MemberRole } from "../../types/auth";

const ROLES: MemberRole[] = ["owner", "admin", "analyst", "viewer"];

type ProfileForm = {
  legal_name: string;
  industry: string;
  website: string;
  currency: string;
  timezone: string;
  country: string;
};

const EMPTY_PROFILE: ProfileForm = {
  legal_name: "",
  industry: "",
  website: "",
  currency: "USD",
  timezone: "UTC",
  country: "",
};

function toProfileForm(profile: BusinessProfileData): ProfileForm {
  return {
    legal_name: profile.legal_name,
    industry: profile.industry,
    website: profile.website,
    currency: profile.currency,
    timezone: profile.timezone,
    country: profile.country,
  };
}

/** Workspace settings: details, business profile and membership (RBAC-aware). */
export function SettingsPage() {
  const { current, refresh } = useWorkspaces();
  const queryClient = useQueryClient();

  if (!current) {
    return (
      <div>
        <PageHeader title="Settings" description="Workspace configuration." />
        <EmptyState
          title="No workspace selected"
          description="Create or select a workspace to configure it."
        />
      </div>
    );
  }

  const canManage = current.role === "owner" || current.role === "admin";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description={`Manage the '${current.name}' workspace (${current.business_model.toUpperCase()}) - details, business profile and team access.`}
      />

      <WorkspaceDetails
        key={current.id}
        workspaceId={current.id}
        initialName={current.name}
        initialDescription={current.description}
        role={current.role}
        canEdit={canManage}
        onSaved={() => void refresh()}
      />
      <BusinessProfile workspaceId={current.id} canEdit={canManage} />
      <MembersSection
        workspaceId={current.id}
        currentRole={current.role}
        onChanged={() => void queryClient.invalidateQueries({ queryKey: ["members", current.id] })}
      />
    </div>
  );
}

function WorkspaceDetails({
  workspaceId,
  initialName,
  initialDescription,
  role,
  canEdit,
  onSaved,
}: {
  workspaceId: number;
  initialName: string;
  initialDescription: string;
  role: MemberRole;
  canEdit: boolean;
  onSaved: () => void;
}) {
  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setMessage(null);
    setError(null);
    try {
      await updateWorkspace(workspaceId, { name, description });
      setMessage("Workspace details saved.");
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save changes");
    }
  }

  return (
    <section className="rounded border border-gray-200 bg-white p-5">
      <h2 className="text-sm font-semibold text-gray-800">Workspace details</h2>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Name</span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            disabled={!canEdit}
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm disabled:bg-gray-50 disabled:text-gray-400"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="mb-1 block text-xs font-medium text-gray-600">Description</span>
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            disabled={!canEdit}
            rows={2}
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm disabled:bg-gray-50 disabled:text-gray-400"
          />
        </label>
      </div>
      {!canEdit ? (
        <p className="mt-2 text-xs text-gray-400">
          Your role ({role}) cannot edit workspace details.
        </p>
      ) : null}
      <div className="mt-3 flex items-center gap-3">
        {canEdit ? (
          <button
            type="button"
            onClick={() => void save()}
            className="rounded bg-accent-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-700"
          >
            Save changes
          </button>
        ) : null}
        {message ? <span className="text-xs text-success-600">{message}</span> : null}
        {error ? <span className="text-xs text-danger-600">{error}</span> : null}
      </div>
    </section>
  );
}

function BusinessProfile({ workspaceId, canEdit }: { workspaceId: number; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["profile", workspaceId],
    queryFn: () => fetchProfile(workspaceId),
  });

  // Local edits live in `draft`; until the user types, the server copy is
  // rendered directly - no synchronisation effect required.
  const [draft, setDraft] = useState<ProfileForm | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const form: ProfileForm = draft ?? (query.data ? toProfileForm(query.data) : EMPTY_PROFILE);

  function update(key: keyof ProfileForm, value: string) {
    setDraft({ ...form, [key]: value });
  }

  async function save() {
    setMessage(null);
    setError(null);
    try {
      const saved = await updateProfile(workspaceId, form);
      queryClient.setQueryData(["profile", workspaceId], saved);
      setDraft(null);
      setMessage("Business profile saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save profile");
    }
  }

  if (query.isPending) return <LoadingState label="Loading business profile…" />;
  if (query.isError) {
    return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  }

  return (
    <section className="rounded border border-gray-200 bg-white p-5">
      <h2 className="text-sm font-semibold text-gray-800">Business profile</h2>
      <p className="mt-1 text-xs text-gray-500">
        Configures currency, region and business-model specific targets.
      </p>
      <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(
          [
            ["legal_name", "Legal name"],
            ["industry", "Industry"],
            ["website", "Website"],
            ["currency", "Currency"],
            ["timezone", "Timezone"],
            ["country", "Country (ISO)"],
          ] as const
        ).map(([key, label]) => (
          <label key={key} className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">{label}</span>
            <input
              value={form[key]}
              onChange={(event) => update(key, event.target.value)}
              disabled={!canEdit}
              className="w-full rounded border border-gray-300 px-3 py-2 text-sm disabled:bg-gray-50 disabled:text-gray-400"
            />
          </label>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-3">
        {canEdit ? (
          <button
            type="button"
            onClick={() => void save()}
            className="rounded bg-accent-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-700"
          >
            Save profile
          </button>
        ) : null}
        {message ? <span className="text-xs text-success-600">{message}</span> : null}
        {error ? <span className="text-xs text-danger-600">{error}</span> : null}
      </div>
    </section>
  );
}

function MembersSection({
  workspaceId,
  currentRole,
  onChanged,
}: {
  workspaceId: number;
  currentRole: MemberRole;
  onChanged: () => void;
}) {
  const query = useQuery({
    queryKey: ["members", workspaceId],
    queryFn: () => fetchMembers(workspaceId),
  });
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<MemberRole>("viewer");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const canManage = currentRole === "owner" || currentRole === "admin";

  const invalidate = () => {
    onChanged();
    void query.refetch();
  };

  const invite = async () => {
    setError(null);
    setMessage(null);
    try {
      await addMember(workspaceId, inviteEmail.trim(), inviteRole);
      setInviteEmail("");
      setMessage("Member added.");
      invalidate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add member");
    }
  };

  const changeRole = async (member: Member, role: MemberRole) => {
    setError(null);
    setMessage(null);
    try {
      await updateMemberRole(workspaceId, member.id, role);
      setMessage(`Role updated to ${role}.`);
      invalidate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update role");
      void query.refetch();
    }
  };

  const remove = async (member: Member) => {
    setError(null);
    setMessage(null);
    try {
      await removeMember(workspaceId, member.id);
      setMessage("Member removed.");
      invalidate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not remove member");
    }
  };

  return (
    <section className="rounded border border-gray-200 bg-white p-5">
      <h2 className="text-sm font-semibold text-gray-800">Team &amp; access</h2>
      <p className="mt-1 text-xs text-gray-500">
        Roles: owner (full control) · admin (manage data &amp; members) · analyst (write data) ·
        viewer (read-only).
      </p>

      {query.isPending ? (
        <div className="mt-4">
          <LoadingState label="Loading members…" />
        </div>
      ) : query.isError ? (
        <div className="mt-4">
          <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                <th className="py-2 pr-4 font-medium">Member</th>
                <th className="py-2 pr-4 font-medium">Role</th>
                <th className="py-2 pr-4 font-medium">Joined</th>
                <th className="py-2 font-medium">{canManage ? "Actions" : ""}</th>
              </tr>
            </thead>
            <tbody>
              {(query.data ?? []).map((member) => (
                <tr key={member.id} className="border-b border-gray-100">
                  <td className="py-2.5 pr-4">
                    <p className="font-medium text-gray-800">{member.full_name || member.email}</p>
                    <p className="text-xs text-gray-500">{member.email}</p>
                  </td>
                  <td className="py-2.5 pr-4">
                    {canManage ? (
                      <select
                        value={member.role}
                        onChange={(event) =>
                          void changeRole(member, event.target.value as MemberRole)
                        }
                        className="rounded border border-gray-300 px-2 py-1 text-sm"
                        aria-label={`Role for ${member.email}`}
                      >
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="text-sm text-gray-600">{member.role}</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-gray-500">
                    {new Date(member.created_at).toISOString().slice(0, 10)}
                  </td>
                  <td className="py-2.5 text-right">
                    {canManage && member.role !== "owner" ? (
                      <button
                        type="button"
                        onClick={() => void remove(member)}
                        className="text-xs font-medium text-danger-600 hover:underline"
                      >
                        Remove
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {canManage ? (
        <div className="mt-4 flex flex-wrap items-end gap-2 border-t border-gray-100 pt-4">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">
              Invite by email (existing account)
            </span>
            <input
              type="email"
              value={inviteEmail}
              onChange={(event) => setInviteEmail(event.target.value)}
              placeholder="teammate@company.com"
              className="w-64 rounded border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Role</span>
            <select
              value={inviteRole}
              onChange={(event) => setInviteRole(event.target.value as MemberRole)}
              className="rounded border border-gray-300 px-2 py-2 text-sm"
            >
              {ROLES.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => void invite()}
            disabled={!inviteEmail.trim()}
            className="rounded bg-accent-600 px-3 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            Add member
          </button>
        </div>
      ) : null}

      {message ? <p className="mt-3 text-xs text-success-600">{message}</p> : null}
      {error ? <p className="mt-3 text-xs text-danger-600">{error}</p> : null}
    </section>
  );
}
