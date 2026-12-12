import { vi } from "vitest";
import { setToken } from "../src/services/api";
import type { DatabaseHealthResponse, HealthResponse } from "../src/types/health";
import type { BusinessProfile, Member, User, WorkspaceWithRole } from "../src/types/auth";
import type { MetricSeries, Pnl, RankedReport, Scorecard } from "../src/types/analytics";
import type {
  AccountHealthReport,
  CohortReport,
  CustomerValue,
  RfmReport,
} from "../src/types/customers";
import type { Engagement, FeatureAdoption, Funnel, ProductRetention } from "../src/types/product";
import type { CompetitorList, FeatureGapList, Review, SentimentReport } from "../src/types/market";
import type {
  AnomalyReport,
  ChurnReport,
  Forecast,
  ModelDetail,
  ModelList,
} from "../src/types/predictive";
import type {
  Backlog,
  Experiment,
  Feature,
  Matrix,
  Releases,
  Roadmap,
  Story,
} from "../src/types/studio";
import type {
  DecisionSummary,
  Recommendation,
  RecommendationList,
  ScanResult,
} from "../src/types/decisions";

export const healthFixture: HealthResponse = {
  status: "ok",
  service: "DUO API",
  version: "0.1.0",
  environment: "test",
  timestamp: "2026-12-08T10:00:00Z",
};

export const dbHealthFixture: DatabaseHealthResponse = {
  status: "ok",
  database: "sqlite/duo",
  latency_ms: 0.42,
  timestamp: "2026-12-08T10:00:00Z",
};

export const userFixture: User = {
  id: 1,
  email: "duo@demo.example",
  full_name: "DUO Demo Owner",
  is_active: true,
  created_at: "2026-01-01T00:00:00",
};

export const workspacesFixture: WorkspaceWithRole[] = [
  {
    id: 1,
    name: "Northwind Goods",
    business_model: "b2c",
    slug: "northwind-goods",
    description: "Synthetic D2C store.",
    is_demo: true,
    created_at: "2026-01-01T00:00:00",
    role: "owner",
  },
  {
    id: 2,
    name: "Helios Analytics",
    business_model: "b2b",
    slug: "helios-analytics",
    description: "Synthetic SaaS company.",
    is_demo: true,
    created_at: "2026-01-02T00:00:00",
    role: "owner",
  },
];

/** Same workspaces, but the signed-in user is only a read-only viewer. */
export const viewerWorkspacesFixture: WorkspaceWithRole[] = workspacesFixture.map((workspace) => ({
  ...workspace,
  role: "viewer" as const,
}));

export const membersFixture: Member[] = [
  {
    id: 10,
    user_id: 1,
    role: "owner",
    created_at: "2026-01-01T00:00:00",
    email: "duo@demo.example",
    full_name: "DUO Demo Owner",
  },
  {
    id: 11,
    user_id: 2,
    role: "analyst",
    created_at: "2026-02-01T00:00:00",
    email: "analyst@demo.example",
    full_name: "DUO Demo Analyst",
  },
];

export const profileFixture: BusinessProfile = {
  id: 1,
  workspace_id: 1,
  legal_name: "Northwind Goods LLC",
  industry: "E-commerce / Retail",
  website: "https://northwind-goods.example",
  currency: "USD",
  timezone: "America/New_York",
  country: "US",
  founded_year: 2019,
  config: { target_repeat_rate: 0.35 },
};

/** Default B2C scorecard for workspace 1 (matches the backend's defaults). */
export const scorecardFixture: Scorecard = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  items: [
    {
      key: "revenue",
      label: "Revenue",
      unit: "currency",
      value: 1284.5,
      previous: 1100.25,
      change: 184.25,
      change_pct: 0.1675,
    },
    {
      key: "orders",
      label: "Orders",
      unit: "count",
      value: 42,
      previous: 40,
      change: 2,
      change_pct: 0.05,
    },
    {
      key: "aov",
      label: "Average order value",
      unit: "currency",
      value: 30.58,
      previous: 27.51,
      change: 3.07,
      change_pct: 0.1116,
    },
    {
      key: "active_customers",
      label: "Active customers",
      unit: "count",
      value: 31,
      previous: null,
      change: null,
      change_pct: null,
    },
  ],
};

/** Revenue trend + channel breakdown for workspace 1 (one fixture serves
 * both requests: they share a path and differ only by query string). */
export const trendFixture: MetricSeries = {
  metric: {
    key: "revenue",
    label: "Revenue",
    description: "Net revenue from paid orders in the period, excluding tax.",
    formula: "Σ (total − tax) over orders with status 'paid'",
    unit: "currency",
    category: "revenue",
    kind: "flow",
  },
  range: { from: "2026-12-08", to: "2026-12-10" },
  granularity: "day",
  points: [
    { period: "2026-12-08", value: 400 },
    { period: "2026-12-09", value: 500 },
    { period: "2026-12-10", value: 384.5 },
  ],
  total: 1284.5,
  stats: { count: 3, min: 384.5, max: 500, mean: 428.17, median: 400, p90: 484.5, stddev: 51.06 },
  comparison: { previous_total: 1100.25, change: 184.25, change_pct: 0.1675 },
  breakdown: [
    { key: "web", value: 700 },
    { key: "email", value: 384.5 },
    { key: "social", value: 200 },
  ],
  moving_average: null,
};

/** B2C profit & loss statement for workspace 1. */
export const pnlFixture: Pnl = {
  business_model: "b2c",
  range: { from: "2026-09-12", to: "2026-12-10" },
  rows: [
    {
      key: "revenue",
      label: "Revenue",
      unit: "currency",
      value: 1284.5,
      previous: 1100.25,
      change: 184.25,
      change_pct: 0.1675,
    },
    {
      key: "cogs",
      label: "Cost of goods sold",
      unit: "currency",
      value: 462.4,
      previous: 400,
      change: 62.4,
      change_pct: 0.156,
    },
    {
      key: "gross_margin",
      label: "Gross margin",
      unit: "currency",
      value: 822.1,
      previous: 700.25,
      change: 121.85,
      change_pct: 0.174,
    },
    {
      key: "margin_rate",
      label: "Margin rate",
      unit: "ratio",
      value: 0.64,
      previous: 0.6363,
      change: 0.0037,
      change_pct: 0.0058,
    },
    {
      key: "refunds",
      label: "Refunds",
      unit: "currency",
      value: 60,
      previous: 45.5,
      change: 14.5,
      change_pct: 0.3187,
    },
    {
      key: "net_revenue",
      label: "Net revenue",
      unit: "currency",
      value: 1224.5,
      previous: 1054.75,
      change: 169.75,
      change_pct: 0.1609,
    },
  ],
};

/** Top products by revenue for workspace 1. */
export const productReportFixture: RankedReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  total: 640,
  items: [
    { key: "SKU-1", label: "Widget", value: 320, share: 0.5 },
    { key: "SKU-2", label: "Gadget", value: 192, share: 0.3 },
    { key: "SKU-3", label: "Doohickey", value: 128, share: 0.2 },
  ],
};

/** B2B MRR waterfall for workspace 2 (used by the B2B overrides). */
export const b2bPnlFixture: Pnl = {
  business_model: "b2b",
  range: { from: "2026-09-12", to: "2026-12-10" },
  rows: [
    {
      key: "beginning_mrr",
      label: "Beginning MRR",
      unit: "currency",
      value: 4200,
      previous: 4000,
      change: 200,
      change_pct: 0.05,
    },
    {
      key: "new_mrr",
      label: "New MRR",
      unit: "currency",
      value: 800,
      previous: 600,
      change: 200,
      change_pct: 0.3333,
    },
    {
      key: "churned_mrr",
      label: "Churned MRR",
      unit: "currency",
      value: 500,
      previous: 400,
      change: 100,
      change_pct: 0.25,
    },
    {
      key: "net_new_mrr",
      label: "Net new MRR",
      unit: "currency",
      value: 300,
      previous: 200,
      change: 100,
      change_pct: 0.5,
    },
    {
      key: "ending_mrr",
      label: "Ending MRR",
      unit: "currency",
      value: 4500,
      previous: 4200,
      change: 300,
      change_pct: 0.0714,
    },
    {
      key: "arr",
      label: "ARR (ending)",
      unit: "currency",
      value: 54000,
      previous: 50400,
      change: 3600,
      change_pct: 0.0714,
    },
  ],
};

export const b2bTrendFixture: MetricSeries = {
  ...trendFixture,
  metric: { ...trendFixture.metric, key: "mrr", label: "MRR", kind: "stock" },
  total: 4500,
  breakdown: [
    { key: "mid", value: 2500 },
    { key: "smb", value: 2000 },
  ],
};

export const b2bScorecardFixture: Scorecard = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  items: [
    {
      key: "mrr",
      label: "MRR",
      unit: "currency",
      value: 4500,
      previous: 4200,
      change: 300,
      change_pct: 0.0714,
    },
    {
      key: "arr",
      label: "ARR",
      unit: "currency",
      value: 54000,
      previous: 50400,
      change: 3600,
      change_pct: 0.0714,
    },
    {
      key: "new_accounts",
      label: "New accounts",
      unit: "count",
      value: 4,
      previous: 3,
      change: 1,
      change_pct: 0.3333,
    },
    {
      key: "churn_rate",
      label: "Account churn rate",
      unit: "ratio",
      value: 0.05,
      previous: 0.04,
      change: 0.01,
      change_pct: 0.25,
    },
  ],
};

/** MRR concentration for workspace 2. */
export const mrrAccountFixture: RankedReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  total: 4500,
  items: [
    { key: "Acme GmbH", label: "Acme GmbH", value: 1500, share: 0.3333 },
    { key: "Globex Inc", label: "Globex Inc", value: 1200, share: 0.2667 },
    { key: "Initech", label: "Initech", value: 900, share: 0.2 },
    { key: "Umbrella", label: "Umbrella", value: 900, share: 0.2 },
  ],
};

type Route = { status?: number; body: unknown };

/** Customer value stats for workspace 1 (B2C). */
export const customerValueFixture: CustomerValue = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  paying_customers: 3,
  new_customers: 1,
  orders: 7,
  revenue: 640,
  revenue_per_customer: 213.33,
  avg_orders_per_customer: 2.3333,
  repeat_rate: 0.6667,
  avg_lifespan_days: 12.5,
  cac: null,
  note: "CAC is not computed: DUO stores no marketing spend, so there is nothing to divide by.",
};

/** RFM buyers and segments for workspace 1. */
export const rfmFixture: RfmReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  total_buyers: 3,
  customers: [
    {
      id: 1,
      label: "alice@example.com",
      recency_days: 2,
      frequency: 5,
      monetary: 320,
      r: 5,
      f: 5,
      m: 5,
      segment: "champions",
    },
    {
      id: 2,
      label: "carol@example.com",
      recency_days: 40,
      frequency: 3,
      monetary: 180,
      r: 3,
      f: 4,
      m: 3,
      segment: "loyal",
    },
    {
      id: 3,
      label: "bob@example.com",
      recency_days: 95,
      frequency: 1,
      monetary: 40,
      r: 1,
      f: 1,
      m: 1,
      segment: "hibernating",
    },
  ],
  segments: [
    { key: "champions", label: "Champions", customers: 1, share: 0.3333 },
    { key: "loyal", label: "Loyal", customers: 1, share: 0.3333 },
    { key: "hibernating", label: "Hibernating", customers: 1, share: 0.3333 },
  ],
};

/** Cohort retention for workspace 1 (December cohort decays to 50%). */
export const cohortFixture: CohortReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  cohorts: [
    {
      cohort: "2025-12",
      size: 2,
      periods: [
        { offset: 0, active: 2, retention: 1.0 },
        { offset: 1, active: 1, retention: 0.5 },
      ],
    },
    { cohort: "2026-01", size: 1, periods: [{ offset: 0, active: 1, retention: 1.0 }] },
  ],
};

/** Account health for workspace 2 (B2B). */
export const accountHealthFixture: AccountHealthReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  total_mrr: 700,
  accounts: [
    {
      id: 1,
      name: "Acme GmbH",
      segment: "mid",
      status: "active",
      health: "active",
      mrr: 500,
      seats: 3,
      tenure_days: 45,
      renewal_on: null,
      flags: [],
    },
    {
      id: 3,
      name: "Renewer Co",
      segment: "mid",
      status: "active",
      health: "renewal_due",
      mrr: 200,
      seats: 2,
      tenure_days: 192,
      renewal_on: "2026-12-31",
      flags: ["renewal_due"],
    },
    {
      id: 2,
      name: "Globex Inc",
      segment: "smb",
      status: "churned",
      health: "churned",
      mrr: 0,
      seats: 0,
      tenure_days: 4,
      renewal_on: null,
      flags: [],
    },
  ],
};

/** Engagement report for workspace 1 (B2C). */
export const engagementFixture: Engagement = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  events: 128,
  active_subjects: 42,
  total_subjects: 60,
  avg_dau: 3.4,
  peak_dau: 9,
  wau: 18,
  mau: 42,
  stickiness: 0.081,
  engagement_rate: 0.7,
  signup_subjects: 12,
  activated_subjects: 9,
  activation_rate: 0.75,
};

/** Default B2C funnel for workspace 1: both drop-offs are visible. */
export const funnelFixture: Funnel = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  steps: [
    { key: "page_view", subjects: 42, conversion: 1.0, overall: 1.0 },
    { key: "add_to_cart", subjects: 17, conversion: 0.4048, overall: 0.4048 },
    { key: "checkout", subjects: 8, conversion: 0.4706, overall: 0.1905 },
    { key: "purchase", subjects: 5, conversion: 0.625, overall: 0.119 },
  ],
};

/** Weekly event-based retention plus session statistics (workspace 1). */
export const productRetentionFixture: ProductRetention = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  sessions: { sessions: 64, events_per_session: 2.0, sessions_per_subject: 1.52 },
  retention: [
    {
      cohort: "2026-W37",
      size: 12,
      periods: [
        { offset: 0, active: 12, retention: 1.0 },
        { offset: 1, active: 7, retention: 0.5833 },
        { offset: 2, active: 5, retention: 0.4167 },
      ],
    },
    {
      cohort: "2026-W38",
      size: 8,
      periods: [
        { offset: 0, active: 8, retention: 1.0 },
        { offset: 1, active: 3, retention: 0.375 },
      ],
    },
  ],
};

/** Feature adoption for workspace 2 (B2B): one used, one untouched. */
export const featureAdoptionFixture: FeatureAdoption = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  total_accounts: 3,
  features: [
    { key: "dashboards", name: "Dashboards", accounts: 2, usage: 41, adoption_rate: 0.6667 },
    { key: "exports", name: "CSV exports", accounts: 1, usage: 6, adoption_rate: 0.3333 },
    { key: "sso", name: "SAML SSO", accounts: 0, usage: 0, adoption_rate: 0.0 },
  ],
};

/** Competitor profiles with products and prices (Phase 7). */
export const competitorListFixture: CompetitorList = {
  competitors: [
    {
      id: 1,
      name: "Acme Analytics",
      website: "https://acme.example",
      positioning: "Enterprise BI for large teams",
      notes: "",
      evidence_source: "import",
      products: [
        {
          id: 1,
          name: "Acme Insight",
          category: "bi",
          description: "",
          features: { sso: true, dashboards: true, audit_logs: true },
          evidence_source: "import",
          price: {
            plan_name: "pro",
            price_amount: 59,
            billing_period: "monthly",
            currency: "USD",
            effective_on: "2026-01-10",
            evidence_source: "import",
          },
          reviews: 2,
          avg_sentiment: 0.4,
        },
      ],
    },
    {
      id: 2,
      name: "Globex Reports",
      website: "",
      positioning: "",
      notes: "Pricing from their public page",
      evidence_source: "manual",
      products: [
        {
          id: 2,
          name: "Globex Suite",
          category: "bi",
          description: "",
          features: { sso: true, dashboards: true, audit_logs: false },
          evidence_source: "public_data",
          price: null,
          reviews: 0,
          avg_sentiment: null,
        },
      ],
    },
  ],
  totals: { manual: 3, import: 4, public_data: 1 },
  products: 2,
  price_points: 2,
};

/** Feature gaps for workspace 1: hand-scored by the documented formula. */
export const featureGapFixture: FeatureGapList = {
  competitor_products: 3,
  reviews: 4,
  our_features: [
    { key: "sso", name: "SSO", stage: "released" },
    { key: "dashboards", name: "Dashboards", stage: "planned" },
  ],
  gaps: [
    {
      key: "dashboards",
      competitor_share: 1,
      offered_by: ["Acme Analytics", "Globex Reports"],
      our_stage: "planned",
      demand: 0.25,
      opportunity: 0.7, // 0.6·1 + 0.4·0.25
    },
    {
      key: "audit_logs",
      competitor_share: 0.5,
      offered_by: ["Acme Analytics"],
      our_stage: null,
      demand: 0,
      opportunity: 0.3, // 0.6·0.5 + 0.4·0
    },
  ],
};

/** Locally computed sentiment for workspace 1 (Phase 7). */
export const sentimentFixture: SentimentReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  reviews: 4,
  avg_score: 0.25,
  labels: { positive: 2, neutral: 1, negative: 1 },
  themes: [
    { theme: "pricing", reviews: 2, share: 0.5 },
    { theme: "usability", reviews: 1, share: 0.25 },
  ],
  products: [
    { competitor_product_id: 1, product: "Acme Insight", reviews: 2, avg_score: 0.4 },
    { competitor_product_id: null, product: null, reviews: 2, avg_score: 0.1 },
  ],
  recent: [
    {
      id: 3,
      competitor_product_id: 1,
      product: "Acme Insight",
      source: "import",
      review_text: "Great dashboards, though the pricing is confusing",
      rating: 4,
      sentiment_score: 0.5,
      sentiment_label: "positive",
      themes: ["pricing", "usability"],
      reviewed_on: "2026-12-01",
    },
    {
      id: 2,
      competitor_product_id: null,
      product: null,
      source: "manual",
      review_text: "Slow and buggy, the export keeps failing",
      rating: 1,
      sentiment_score: -1,
      sentiment_label: "negative",
      themes: ["performance", "features"],
      reviewed_on: "2026-11-28",
    },
  ],
};

/** Analysed review returned by POST /reviews. */
export const createdReviewFixture: Review = {
  id: 9,
  competitor_product_id: null,
  product: null,
  source: "manual",
  review_text: "Excellent value and very intuitive",
  rating: 5,
  sentiment_score: 1,
  sentiment_label: "positive",
  themes: ["pricing", "usability"],
  reviewed_on: "2026-12-10",
};

/** Trend fitted with time-aware holdout (Phase 8). */
export const forecastFixture: Forecast = {
  metric: { ...trendFixture.metric },
  range: { from: "2026-12-01", to: "2026-12-10" },
  granularity: "day",
  horizon: 5,
  history: [
    { period: "2026-12-01", value: 10 },
    { period: "2026-12-02", value: 20 },
    { period: "2026-12-03", value: 30 },
    { period: "2026-12-04", value: 40 },
    { period: "2026-12-05", value: 50 },
  ],
  forecast: [
    { period: "2026-12-11", value: 60, lower: 58.5, upper: 61.5 },
    { period: "2026-12-12", value: 70, lower: 68.5, upper: 71.5 },
    { period: "2026-12-13", value: 80, lower: 78.5, upper: 81.5 },
    { period: "2026-12-14", value: 90, lower: 88.5, upper: 91.5 },
    { period: "2026-12-15", value: 100, lower: 98.5, upper: 101.5 },
  ],
  fit: { mae: 1.5, rmse: 1.8, mape: 2.4 },
  train_rows: 4,
  test_rows: 1,
  limitations: {
    small_dataset: true,
    filled_periods: 0,
    metric_unit: "currency",
    note: "Trained on 4 periods, validated on the last 1 (holdout). Small dataset: treat the projection as a trend line, not a commitment.",
  },
};

/** Modified z-score report with one flagged spike (Phase 8). */
export const anomalyFixture: AnomalyReport = {
  metric: { ...trendFixture.metric },
  range: { from: "2026-12-01", to: "2026-12-10" },
  granularity: "day",
  points: [
    { period: "2026-12-06", value: 40, z: 0, flagged: false },
    { period: "2026-12-07", value: 45, z: 0.15, flagged: false },
    { period: "2026-12-08", value: 42, z: 0.05, flagged: false },
    { period: "2026-12-09", value: 44, z: 0.1, flagged: false },
    { period: "2026-12-10", value: 300, z: 8.42, flagged: true },
  ],
  threshold: 3.5,
  median: 43,
  mad: 2,
  anomalies: 1,
};

/** Per-buyer churn risk with components and CLV (Phase 8, B2C). */
export const churnFixture: ChurnReport = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  customers_scored: 2,
  high: 1,
  medium: 0,
  low: 1,
  customers: [
    {
      customer_id: 2,
      email: "dormant@example.com",
      risk: 0.7344,
      label: "high",
      components: { recency: 0.99, frequency: 0.8, cadence: 0 },
      orders: 1,
      last_order_on: "2026-09-15",
      value: 120,
      clv_estimate: 154.32,
    },
    {
      customer_id: 1,
      email: "active@example.com",
      risk: 0.1833,
      label: "low",
      components: { recency: 0, frequency: 0.6, cadence: 0.0167 },
      orders: 4,
      last_order_on: "2026-12-09",
      value: 480,
      clv_estimate: 611.5,
    },
  ],
  note: "Risk is a transparent heuristic over recency (0.5), frequency (0.3) and order cadence (0.2) — not a trained classifier, because no outcome labels exist yet.",
};

/** Model registry with one trained model and its run history (Phase 8). */
export const modelListFixture: ModelList = {
  models: [
    {
      id: 1,
      model_key: "revenue_forecast",
      display_name: "Metric forecast",
      task_type: "forecasting",
      target: "metric_value",
      algorithm: "ordinary least-squares trend with time-aware holdout",
      runs: [
        {
          id: 1,
          version: 1,
          status: "succeeded",
          metrics: { mae: 1.5, rmse: 1.8, mape: 2.4 },
          limitations: { small_dataset: true },
          train_rows: 4,
          test_rows: 1,
          validation_strategy: "time-aware holdout: last 20% of periods, minimum 2",
          created_at: "2026-12-10T09:00:00",
        },
      ],
    },
  ],
};

/** Latest run's persisted predictions (Phase 8). */
export const modelDetailFixture: ModelDetail = {
  model: modelListFixture.models[0],
  predictions: [
    {
      id: 1,
      entity_type: "metric",
      entity_id: 0,
      score: 60,
      output: { period: "2026-12-11", lower: 58.5, upper: 61.5, metric: "revenue" },
      for_date: "2026-12-11T00:00:00",
    },
  ],
};

/** Second run returned by POST /models/revenue_forecast/train (Phase 8). */
export const trainedModelDetailFixture: ModelDetail = {
  model: {
    ...modelListFixture.models[0],
    runs: [
      {
        id: 2,
        version: 2,
        status: "succeeded",
        metrics: { mae: 1.5, rmse: 1.8, mape: 2.4 },
        limitations: { small_dataset: true },
        train_rows: 4,
        test_rows: 1,
        validation_strategy: "time-aware holdout: last 20% of periods, minimum 2",
        created_at: "2026-12-10T10:00:00",
      },
      ...modelListFixture.models[0].runs,
    ],
  },
  predictions: modelDetailFixture.predictions,
};

/** Backlog with resolved and unresolved evidence (Phase 9). */
export const backlogFixture: Backlog = {
  items: [
    {
      id: 1,
      title: "Export centre",
      description: "CSV export for every report",
      source: "analytics",
      evidence: {
        source: "analytics",
        ref: "revenue",
        resolved: true,
        label: "Metric: Revenue (currency)",
        note: "Linked to a metric in the shared registry.",
      },
      status: "requested",
      priority: "high",
      stage: "planned",
      rice: {
        reach: 1000,
        impact: 2,
        confidence: 0.8,
        effort: 2,
        score: 800,
        formula: "(reach x impact x confidence) / effort",
      },
      roadmap_id: 1,
      roadmap_name: "Q1 2026",
      feature_key: null,
      released_on: null,
      stories: [
        {
          id: 1,
          feature_request_id: 1,
          title: "Download CSV",
          description: "As an analyst I want to download the report",
          acceptance_criteria: ["CSV downloads when clicked", "Columns match the table"],
          status: "todo",
        },
      ],
      created_at: "2026-12-01T00:00:00",
    },
    {
      id: 2,
      title: "Gut feel button",
      description: "",
      source: "manual",
      evidence: {
        source: "manual",
        ref: "",
        resolved: false,
        label: null,
        note: "Manual assumption — not linked to measured evidence.",
      },
      status: "requested",
      priority: "medium",
      stage: "idea",
      rice: {
        reach: 100,
        impact: 1,
        confidence: 0.5,
        effort: 1,
        score: 50,
        formula: "(reach x impact x confidence) / effort",
      },
      roadmap_id: null,
      roadmap_name: null,
      feature_key: null,
      released_on: null,
      stories: [],
      created_at: "2026-12-02T00:00:00",
    },
  ],
  total: 2,
  stages: { idea: 1, planned: 1, in_progress: 0, released: 0, retired: 0 },
  formula: "(reach x impact x confidence) / effort",
};

/** Feature returned by POST /backlog (Phase 9). */
export const createdFeatureFixture: Feature = {
  id: 3,
  title: "Dark mode",
  description: "",
  source: "manual",
  evidence: {
    source: "manual",
    ref: "",
    resolved: false,
    label: null,
    note: "Manual assumption — not linked to measured evidence.",
  },
  status: "requested",
  priority: "medium",
  stage: "idea",
  rice: {
    reach: 1000,
    impact: 1,
    confidence: 1,
    effort: 1,
    score: 1000,
    formula: "(reach x impact x confidence) / effort",
  },
  roadmap_id: null,
  roadmap_name: null,
  feature_key: null,
  released_on: null,
  stories: [],
  created_at: "2026-12-11T00:00:00",
};

/** Story returned by POST /backlog/1/stories (Phase 9). */
export const createdStoryFixture: Story = {
  id: 2,
  feature_request_id: 1,
  title: "Keyboard shortcut",
  description: "",
  acceptance_criteria: ["Ctrl+E exports"],
  status: "todo",
};

/** Median-split impact/effort matrix (Phase 9). */
export const matrixFixture: Matrix = {
  points: [
    {
      id: 1,
      title: "A",
      reach: 100,
      impact: 3,
      effort: 1,
      score: 300,
      stage: "planned",
      quadrant: "quick_win",
    },
    {
      id: 2,
      title: "B",
      reach: 100,
      impact: 2,
      effort: 3,
      score: 66.6667,
      stage: "idea",
      quadrant: "fill_in",
    },
    {
      id: 3,
      title: "C",
      reach: 100,
      impact: 3,
      effort: 7,
      score: 42.8571,
      stage: "idea",
      quadrant: "quick_win",
    },
    {
      id: 4,
      title: "D",
      reach: 100,
      impact: 1,
      effort: 10,
      score: 10,
      stage: "idea",
      quadrant: "time_sink",
    },
    {
      id: 5,
      title: "E",
      reach: 100,
      impact: 3,
      effort: 9,
      score: 33.3333,
      stage: "idea",
      quadrant: "big_bet",
    },
  ],
  median_effort: 7,
  median_impact: 3,
  note: "Quadrants split at the median effort and median impact of the current backlog.",
};

/** One milestone with a linked feature (Phase 9). */
export const roadmapFixture: Roadmap = {
  milestones: [
    {
      id: 1,
      name: "Q1 2026",
      description: "First quarter",
      status: "planned",
      target_date: "2026-03-31",
      feature_count: 1,
      total_rice: 800,
      features: [{ id: 1, title: "Export centre", stage: "planned", rice_score: 800 }],
    },
  ],
  unassigned_features: 1,
};

/** One tracked release with usage and one untracked release (Phase 9). */
export const releasesFixture: Releases = {
  range: { from: "2026-01-01", to: "2026-03-31" },
  releases: [
    {
      feature_request_id: 1,
      title: "Dashboards",
      stage: "released",
      feature_key: "dashboards",
      released_on: "2026-01-01",
      usage: {
        users: 2,
        usage: 5,
        adoption_rate: 0.25,
        window_from: "2026-01-01",
        window_to: "2026-03-31",
      },
      note: "Usage measured from feature_events since release.",
    },
    {
      feature_request_id: 2,
      title: "Untracked ship",
      stage: "released",
      feature_key: null,
      released_on: "2026-02-01",
      usage: null,
      note: "Not tracked: link a feature_key and released_on to measure post-release usage.",
    },
  ],
  note: "Adoption = distinct subjects using the feature ÷ 8 active subjects in the workspace.",
};

/** One experiment with a significant local z-test (Phase 9). */
export const experimentsFixture: Experiment[] = [
  {
    id: 1,
    name: "New checkout button",
    hypothesis: "A green button converts better",
    primary_metric: "conversion",
    status: "running",
    started_on: "2026-12-01",
    ended_on: null,
    feature_request_id: null,
    results: [
      {
        id: 1,
        variant: "control",
        sample_size: 1000,
        metric_value: 0,
        conversion_rate: 0.2,
        lift: 0,
        p_value: null,
        is_significant: false,
        recorded_at: "2026-12-01T00:00:00",
      },
      {
        id: 2,
        variant: "green",
        sample_size: 1000,
        metric_value: 0,
        conversion_rate: 0.3,
        lift: 0.1,
        p_value: 0.0000003,
        is_significant: true,
        recorded_at: "2026-12-01T00:00:00",
      },
    ],
    note: "Lift and p-value are computed locally (two-proportion z-test, p < 0.05 significant) against the first recorded variant.",
  },
];

/** A detected revenue decline with hand-computed evidence (Phase 10). */
export const declineRecommendationFixture: Recommendation = {
  id: 1,
  title: "Revenue fell 50% versus the previous period",
  problem_detected:
    "Revenue reached 500.00 against 1,000.00 in the equal-length previous period (2026-01-01 to 2026-01-10) — a 50.0% fall, past the 10% alert threshold.",
  supporting_metrics: [
    {
      name: "revenue",
      value: 500,
      reference: 1000,
      change: -0.5,
      note: "vs 2026-01-01 – 2026-01-10",
    },
  ],
  evidence: {
    rule: "revenue_decline",
    metric: "revenue",
    range: { from: "2026-01-11", to: "2026-01-20" },
    facts: { growth: -0.5, threshold: -0.1, current: 500, previous: 1000 },
  },
  impact_estimate:
    "The gap to the previous period is -500.00 revenue; closing it restores the prior run-rate.",
  confidence: 0.9,
  suggested_action:
    "Find where the gap opened: compare channels, segments and top products against the previous period, then fix the largest contributor first.",
  priority: "critical",
  source_module: "rules",
  status: "detected",
  detected_at: "2026-01-20T09:00:00",
  resolved_at: null,
  outcomes: [],
  allowed_transitions: ["reviewed", "rejected"],
};

/** An implemented churn recommendation waiting for its outcome (Phase 10). */
export const implementedRecommendationFixture: Recommendation = {
  id: 2,
  title: "3 buyers at high churn risk",
  problem_detected:
    "3 of 40 buyers paying between 2026-01-01 and 2026-03-31 score at least 0.6 on the recency/frequency/cadence heuristic (highest 0.73). No outcome labels exist yet, so this is a transparent heuristic, not a trained classifier.",
  supporting_metrics: [
    {
      name: "churn_risk",
      value: 3,
      reference: 40,
      change: 0.7344,
      note: "buyers with risk ≥ 0.6; change = highest score",
    },
  ],
  evidence: {
    rule: "churn_risk",
    metric: null,
    range: { from: "2026-01-01", to: "2026-03-31" },
    facts: { threshold: 0.6, high_risk: 3, scored: 40 },
  },
  impact_estimate:
    "Buyers worth 300.00 in this range are the ones drifting away; winning them back costs less than replacing them.",
  confidence: 0.75,
  suggested_action:
    "Reach out to the at-risk buyers now: a targeted win-back offer beats re-acquiring them later.",
  priority: "medium",
  source_module: "rules",
  status: "implemented",
  detected_at: "2026-01-19T09:00:00",
  resolved_at: null,
  outcomes: [],
  allowed_transitions: [],
};

/** A recommendation whose outcome was measured and rated useful (Phase 10). */
export const measuredRecommendationFixture: Recommendation = {
  id: 3,
  title: "Revenue grew 25% versus the previous period",
  problem_detected:
    "Revenue reached 1,250.00 against 1,000.00 in the equal-length previous period (2026-02-01 to 2026-02-10) — a 25.0% rise, past the 20% opportunity threshold.",
  supporting_metrics: [
    {
      name: "revenue",
      value: 1250,
      reference: 1000,
      change: 0.25,
      note: "vs 2026-02-01 – 2026-02-10",
    },
  ],
  evidence: {
    rule: "revenue_growth",
    metric: "revenue",
    range: { from: "2026-02-11", to: "2026-02-20" },
    facts: { growth: 0.25, threshold: 0.2 },
  },
  impact_estimate: "The period added 250.00 revenue over the previous one.",
  confidence: 0.8,
  suggested_action: "Double down: identify what changed and repeat it.",
  priority: "high",
  source_module: "rules",
  status: "outcome_measured",
  detected_at: "2026-01-18T09:00:00",
  resolved_at: "2026-01-22T10:00:00",
  outcomes: [
    {
      id: 9,
      was_useful: true,
      metric_name: "revenue",
      metric_before: 40,
      metric_after: 65,
      delta: 25,
      notes: "Onboarding checklist shipped",
      measured_at: "2026-01-22T10:00:00",
    },
  ],
  allowed_transitions: [],
};

/** A measured outcome that was honestly never rated (Phase 10). */
export const unratedRecommendationFixture: Recommendation = {
  id: 4,
  title: "Metric anomaly on 2026-01-20",
  problem_detected:
    "1 of 20 day buckets deviate more than 3.5 modified z-scores from the range median of 100.00; the sharpest is 2026-01-20 at 500.00 (z = 269.8).",
  supporting_metrics: [
    { name: "revenue", value: 500, reference: 100, change: 269.8, note: "period 2026-01-20" },
  ],
  evidence: {
    rule: "metric_anomaly",
    metric: "revenue",
    range: { from: "2026-01-01", to: "2026-01-20" },
    facts: { threshold: 3.5, median: 100, mad: 1 },
  },
  impact_estimate: "The 2026-01-20 bucket ran 400.00 above the range median.",
  confidence: 0.7,
  suggested_action: "Reproduce what worked in the flagged period.",
  priority: "high",
  source_module: "rules",
  status: "outcome_measured",
  detected_at: "2026-01-17T09:00:00",
  resolved_at: "2026-01-21T11:00:00",
  outcomes: [
    {
      id: 10,
      was_useful: null,
      metric_name: "",
      metric_before: null,
      metric_after: null,
      delta: null,
      notes: "No baseline captured",
      measured_at: "2026-01-21T11:00:00",
    },
  ],
  allowed_transitions: [],
};

/** Four recommendations across the lifecycle (Phase 10). */
export const recommendationsFixture: RecommendationList = {
  items: [
    declineRecommendationFixture,
    implementedRecommendationFixture,
    measuredRecommendationFixture,
    unratedRecommendationFixture,
  ],
  total: 4,
  statuses: {
    detected: 1,
    reviewed: 0,
    accepted: 0,
    rejected: 0,
    implemented: 1,
    outcome_measured: 2,
  },
  priorities: { low: 0, medium: 1, high: 2, critical: 1 },
  note: "Newest first; status and priority counts are workspace-wide, not filtered.",
};

/** Lifecycle and outcome statistics for the four fixtures above (Phase 10). */
export const decisionSummaryFixture: DecisionSummary = {
  total: 4,
  statuses: {
    detected: 1,
    reviewed: 0,
    accepted: 0,
    rejected: 0,
    implemented: 1,
    outcome_measured: 2,
  },
  priorities: { low: 0, medium: 1, high: 2, critical: 1 },
  outcomes_recorded: 2,
  rated: 1,
  useful: 1,
  usefulness_rate: 1,
  avg_metric_delta: 25,
  note: "usefulness_rate counts only outcomes explicitly rated was_useful (unrated outcomes are excluded, never assumed); avg_metric_delta is the mean of after − before where both values were recorded.",
};

/** A scan that created one finding and skipped none (Phase 10). */
export const scanFixture: ScanResult = {
  created: [declineRecommendationFixture],
  created_count: 1,
  skipped_count: 0,
  rules: ["revenue_decline", "revenue_growth", "metric_anomaly", "churn_risk"],
  note: "Evaluated revenue_decline, revenue_growth, metric_anomaly, churn_risk over 2026-01-11 – 2026-01-20. A rule with an open recommendation is skipped, so re-scanning never duplicates advice.",
};

/** The decline recommendation after `detected → reviewed` (Phase 10). */
export const reviewedRecommendationFixture: Recommendation = {
  ...declineRecommendationFixture,
  status: "reviewed",
  allowed_transitions: ["accepted", "rejected"],
};

/** The implemented recommendation after an outcome was recorded (Phase 10). */
export const outcomeRecordedFixture: Recommendation = {
  ...implementedRecommendationFixture,
  status: "outcome_measured",
  resolved_at: "2026-01-23T12:00:00",
  outcomes: [
    {
      id: 11,
      was_useful: true,
      metric_name: "churn_risk",
      metric_before: 3,
      metric_after: 1,
      delta: -2,
      notes: "Win-back campaign",
      measured_at: "2026-01-23T12:00:00",
    },
  ],
};

/**
 * Stub `fetch` with URL-based responses for the endpoints DUO uses.
 *
 * Route keys may be prefixed with an HTTP method (`"POST /api/v1/workspaces"`)
 * to answer only that verb; unprefixed keys match any method.
 */
export function stubFetch(routes: Record<string, Route>): ReturnType<typeof vi.fn> {
  const mock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    // Analytics endpoints carry query strings (?from=…&to=…); match on the
    // path only so route keys stay stable regardless of parameters.
    const pathOnly = url.split("?")[0];

    const entries = Object.entries(routes);
    const match =
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === method && pathOnly.endsWith(path);
      }) ??
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === "" && pathOnly.endsWith(path);
      });

    if (!match) {
      return Promise.reject(new Error(`Unmocked request: ${method} ${url}`));
    }
    const { status = 200, body } = match[1];
    return Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

/** Endpoints every authenticated screen needs. */
export function authenticatedRoutes(): Record<string, Route> {
  return {
    "/api/v1/health": { body: healthFixture },
    "/api/v1/health/db": { body: dbHealthFixture },
    "/api/v1/auth/me": { body: userFixture },
    "/api/v1/workspaces": { body: workspacesFixture },
    // Overview's KPI strip; workspace 1 is the default (B2C) selection.
    "/api/v1/workspaces/1/scorecard": { body: scorecardFixture },
    // Business Intelligence reads for the default workspace.
    "/api/v1/workspaces/1/pnl": { body: pnlFixture },
    "/api/v1/workspaces/1/revenue-by-product": { body: productReportFixture },
    "/api/v1/workspaces/1/metrics/revenue/series": { body: trendFixture },
    // Customer Intelligence reads for the default workspace.
    "/api/v1/workspaces/1/customer-value": { body: customerValueFixture },
    "/api/v1/workspaces/1/rfm": { body: rfmFixture },
    "/api/v1/workspaces/1/cohorts": { body: cohortFixture },
    // Product Intelligence reads for the default workspace.
    "/api/v1/workspaces/1/engagement": { body: engagementFixture },
    "/api/v1/workspaces/1/funnel": { body: funnelFixture },
    "/api/v1/workspaces/1/retention": { body: productRetentionFixture },
    // Market Intelligence reads for the default workspace.
    "/api/v1/workspaces/1/competitors": { body: competitorListFixture },
    "/api/v1/workspaces/1/feature-gaps": { body: featureGapFixture },
    "/api/v1/workspaces/1/sentiment": { body: sentimentFixture },
    "POST /api/v1/workspaces/1/reviews": { body: createdReviewFixture },
    // Predictive Intelligence reads for the default workspace.
    "/api/v1/workspaces/1/forecast": { body: forecastFixture },
    "/api/v1/workspaces/1/anomalies": { body: anomalyFixture },
    "/api/v1/workspaces/1/churn-risk": { body: churnFixture },
    "/api/v1/workspaces/1/models/revenue_forecast": { body: modelDetailFixture },
    "/api/v1/workspaces/1/models": { body: modelListFixture },
    "POST /api/v1/workspaces/1/models/revenue_forecast/train": {
      body: trainedModelDetailFixture,
    },
    // Product Management Studio reads for the default workspace.
    "/api/v1/workspaces/1/backlog": { body: backlogFixture },
    "POST /api/v1/workspaces/1/backlog": { body: createdFeatureFixture },
    "POST /api/v1/workspaces/1/backlog/1/stories": { body: createdStoryFixture },
    "/api/v1/workspaces/1/rice-matrix": { body: matrixFixture },
    "/api/v1/workspaces/1/roadmap": { body: roadmapFixture },
    "/api/v1/workspaces/1/releases": { body: releasesFixture },
    "/api/v1/workspaces/1/experiments": { body: { experiments: experimentsFixture } },
    // Decision Intelligence reads and writes for the default workspace.
    "/api/v1/workspaces/1/decisions/recommendations": { body: recommendationsFixture },
    "/api/v1/workspaces/1/decisions/summary": { body: decisionSummaryFixture },
    "POST /api/v1/workspaces/1/decisions/scan": { body: scanFixture },
    "PATCH /api/v1/workspaces/1/decisions/recommendations/1": {
      body: reviewedRecommendationFixture,
    },
    "POST /api/v1/workspaces/1/decisions/recommendations/2/outcomes": {
      body: outcomeRecordedFixture,
    },
  };
}

/** Persist a session token so the app boots as a signed-in user. */
export function seedSession(token = "test-access-token"): void {
  setToken(token);
}

/** Boot the app signed in, with health + workspace endpoints stubbed. */
export function stubAuthenticated(overrides: Record<string, Route> = {}) {
  seedSession();
  return stubFetch({ ...authenticatedRoutes(), ...overrides });
}
