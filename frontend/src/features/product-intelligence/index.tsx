import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function ProductIntelligencePage() {
  return (
    <div>
      <PageHeader
        title="Product Intelligence"
        description="Engagement, activation, funnels and feature adoption computed from the internal event stream."
      />
      <ModulePending
        moduleName="Product Intelligence"
        phase={6}
        deliverables={[
          "DAU/WAU/MAU, activation and engagement rates",
          "Conversion funnels with drop-off analysis",
          "Feature adoption by account (B2B) and shopping funnel (B2C)",
          "User retention and session analysis",
          "A/B experiment analysis",
        ]}
      />
    </div>
  );
}
