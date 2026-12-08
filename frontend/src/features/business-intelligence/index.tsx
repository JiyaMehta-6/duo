import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function BusinessIntelligencePage() {
  return (
    <div>
      <PageHeader
        title="Business Intelligence"
        description="Revenue, margin, profitability and KPI scorecards calculated from stored transaction data."
      />
      <ModulePending
        moduleName="Business Intelligence"
        phase={4}
        deliverables={[
          "Revenue and expense dashboards with date-range comparison",
          "Gross/net margin and profit & loss analysis",
          "B2C: revenue per product, AOV, category and channel performance",
          "B2B: MRR/ARR, revenue concentration, subscription performance",
          "CSV/Excel report export reflecting active filters",
        ]}
      />
    </div>
  );
}
