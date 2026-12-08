import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function SettingsPage() {
  return (
    <div>
      <PageHeader
        title="Settings"
        description="Workspaces, members, roles, data sources and application configuration."
      />
      <ModulePending
        moduleName="Settings"
        phase={1}
        deliverables={[
          "B2B and B2C workspace creation and switching",
          "Members and role-based permissions",
          "Business profile configuration",
          "Environment and data-source configuration",
          "Audit log viewer",
        ]}
      />
    </div>
  );
}
