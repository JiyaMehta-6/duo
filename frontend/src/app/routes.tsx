import { Route, Routes } from "react-router-dom";
import { AppShell } from "../components/layout/AppShell";
import { NotFoundPage } from "../components/common/NotFoundPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { BusinessIntelligencePage } from "../features/business-intelligence";
import { CustomerIntelligencePage } from "../features/customer-intelligence";
import { DataStudioPage } from "../features/data-studio";
import { DecisionIntelligencePage } from "../features/decision-intelligence";
import { MarketIntelligencePage } from "../features/market-intelligence";
import { PredictiveIntelligencePage } from "../features/predictive-intelligence";
import { ProductIntelligencePage } from "../features/product-intelligence";
import { ProductManagementPage } from "../features/product-management";
import { SettingsPage } from "../features/settings";

/** Route table. One route per module, all nested inside the app shell. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/business-intelligence" element={<BusinessIntelligencePage />} />
        <Route path="/customer-intelligence" element={<CustomerIntelligencePage />} />
        <Route path="/product-intelligence" element={<ProductIntelligencePage />} />
        <Route path="/market-intelligence" element={<MarketIntelligencePage />} />
        <Route path="/predictive-intelligence" element={<PredictiveIntelligencePage />} />
        <Route path="/product-management" element={<ProductManagementPage />} />
        <Route path="/decision-intelligence" element={<DecisionIntelligencePage />} />
        <Route path="/data-studio" element={<DataStudioPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
