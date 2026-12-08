import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function ProductManagementPage() {
  return (
    <div>
      <PageHeader
        title="Product Management Studio"
        description="Roadmap, backlog, user stories and RICE prioritisation connected to real product evidence."
      />
      <ModulePending
        moduleName="Product Management Studio"
        phase={9}
        deliverables={[
          "Feature backlog with user stories and acceptance criteria",
          "RICE scoring with visible calculation breakdown",
          "Impact/effort matrix and roadmap milestones",
          "Release tracking with post-release performance monitoring",
          "Priorities linked to Product & Decision Intelligence evidence",
        ]}
      />
    </div>
  );
}
