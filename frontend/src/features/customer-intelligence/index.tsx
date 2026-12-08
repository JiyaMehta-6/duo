import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function CustomerIntelligencePage() {
  return (
    <div>
      <PageHeader
        title="Customer Intelligence"
        description="RFM segmentation, CLV, retention, cohorts and churn analysis over customer and account data."
      />
      <ModulePending
        moduleName="Customer Intelligence"
        phase={5}
        deliverables={[
          "RFM scoring and customer segment distribution",
          "Customer lifetime value and acquisition cost",
          "Retention curves and cohort heatmaps",
          "B2C: purchase history, repeat purchase behaviour",
          "B2B: account health, renewals, expansion opportunities",
        ]}
      />
    </div>
  );
}
