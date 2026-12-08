import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function PredictiveIntelligencePage() {
  return (
    <div>
      <PageHeader
        title="Predictive Intelligence"
        description="Trainable forecasting, churn and anomaly models with evaluation metrics and prediction history."
      />
      <ModulePending
        moduleName="Predictive Intelligence"
        phase={8}
        deliverables={[
          "Revenue/sales forecasting with time-aware validation",
          "Churn prediction and CLV estimation",
          "Anomaly detection and customer risk scoring",
          "Model registry with versions, metrics and run history",
          "Honest reporting when datasets are too small to model",
        ]}
      />
    </div>
  );
}
