import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { useAuth } from "./AuthProvider";
import { AppShell } from "../components/layout/AppShell";
import { LoadingState } from "../components/common/states";
import { NotFoundPage } from "../components/common/NotFoundPage";
import { AuthForm } from "../features/auth/AuthForm";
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
import { CreateWorkspacePage } from "../features/workspaces/CreateWorkspacePage";

/** Redirects anonymous visitors to the login screen. */
function ProtectedRoute() {
  const { status } = useAuth();

  if (status === "loading") {
    return (
      <div className="flex h-full items-center justify-center">
        <LoadingState label="Checking your session…" />
      </div>
    );
  }
  if (status === "anonymous") {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
}

/** Authenticated visitors never need the login/register screens again. */
function PublicOnlyRoute() {
  const { status } = useAuth();

  if (status === "loading") {
    return (
      <div className="flex h-full items-center justify-center">
        <LoadingState label="Checking your session…" />
      </div>
    );
  }
  if (status === "authenticated") {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

/** Route table. One route per module, all nested inside the app shell. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<AuthForm mode="login" />} />
        <Route path="/register" element={<AuthForm mode="register" />} />
      </Route>

      <Route element={<ProtectedRoute />}>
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
          <Route path="/workspaces/new" element={<CreateWorkspacePage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
