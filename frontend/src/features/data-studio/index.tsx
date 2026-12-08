import { ModulePending } from "../../components/common/ModulePending";
import { PageHeader } from "../../components/common/PageHeader";

export function DataStudioPage() {
  return (
    <div>
      <PageHeader
        title="Data Studio"
        description="Import, validate, map and version the datasets that feed every DUO module."
      />
      <ModulePending
        moduleName="Data Studio"
        phase={2}
        deliverables={[
          "CSV and Excel upload with schema detection",
          "Column mapping to DUO standard fields",
          "Missing value, duplicate, outlier and date validation",
          "Dataset preview, versioning and import history",
          "Data quality reports and audit logs",
        ]}
      />
    </div>
  );
}
