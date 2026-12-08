import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function MarketIntelligencePage() {
  return (
    <div>
      <PageHeader
        title="Market Intelligence"
        description="Competitor profiles, pricing and feature comparison, plus locally computed review sentiment."
      />
      <ModulePending
        moduleName="Market Intelligence"
        phase={7}
        deliverables={[
          "Competitor and product comparison tables",
          "Pricing and feature matrix comparison",
          "Local sentiment analysis of imported reviews",
          "Product gap identification and opportunity scoring",
          "Clear separation of imported evidence vs. manual assumptions",
        ]}
      />
    </div>
  );
}
