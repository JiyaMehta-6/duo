/** Wire types for the Market Intelligence endpoints (Phase 7). */

import type { DateRange } from "./analytics";

export type EvidenceSource = "manual" | "import" | "public_data";

export interface Price {
  plan_name: string;
  price_amount: number;
  billing_period: string;
  currency: string;
  effective_on: string | null;
  evidence_source: EvidenceSource;
}

export interface CompetitorProduct {
  id: number;
  name: string;
  category: string;
  description: string;
  features: Record<string, boolean>;
  evidence_source: EvidenceSource;
  price: Price | null;
  reviews: number;
  avg_sentiment: number | null;
}

export interface Competitor {
  id: number;
  name: string;
  website: string;
  positioning: string;
  notes: string;
  evidence_source: EvidenceSource;
  products: CompetitorProduct[];
}

export interface CompetitorList {
  competitors: Competitor[];
  totals: Record<string, number>;
  products: number;
  price_points: number;
}

export interface FeatureGap {
  key: string;
  competitor_share: number;
  offered_by: string[];
  our_stage: string | null;
  demand: number | null;
  opportunity: number;
}

export interface FeatureGapList {
  competitor_products: number;
  reviews: number;
  our_features: { key: string; name: string; stage: string }[];
  gaps: FeatureGap[];
}

export interface Theme {
  theme: string;
  reviews: number;
  share: number | null;
}

export interface Review {
  id: number;
  competitor_product_id: number | null;
  product: string | null;
  source: string;
  review_text: string;
  rating: number | null;
  sentiment_score: number;
  sentiment_label: "positive" | "neutral" | "negative";
  themes: string[];
  reviewed_on: string | null;
}

export interface SentimentReport {
  range: DateRange;
  reviews: number;
  avg_score: number | null;
  labels: Record<string, number>;
  themes: Theme[];
  products: {
    competitor_product_id: number | null;
    product: string | null;
    reviews: number;
    avg_score: number | null;
  }[];
  recent: Review[];
}

export interface ReviewInput {
  review_text: string;
  rating?: number | null;
  competitor_product_id?: number | null;
  source?: string;
}
