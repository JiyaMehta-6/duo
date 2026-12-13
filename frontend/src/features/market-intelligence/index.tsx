import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Globe, Plus, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  createReview,
  fetchCompetitors,
  fetchFeatureGaps,
  fetchSentiment,
} from "../../services/market";
import type { CompetitorProduct, EvidenceSource } from "../../types/market";

const EVIDENCE_STYLES: Record<EvidenceSource, string> = {
  import: "bg-emerald-50 text-emerald-700",
  public_data: "bg-sky-50 text-sky-700",
  manual: "bg-amber-50 text-amber-700",
};

const LABEL_STYLES: Record<string, string> = {
  positive: "bg-emerald-50 text-emerald-700",
  neutral: "bg-gray-100 text-gray-600",
  negative: "bg-rose-50 text-rose-700",
};

function EvidenceBadge({ source }: { source: EvidenceSource }) {
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide ${EVIDENCE_STYLES[source] ?? "bg-gray-100 text-gray-600"}`}
      data-testid={`evidence-${source}`}
    >
      {source.replace("_", " ")}
    </span>
  );
}

function pct(value: number | null, digits = 1): string {
  if (value === null) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

/** Market Intelligence: competitors, gaps and local review sentiment. */
export function MarketIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id;
  const queryClient = useQueryClient();

  const competitors = useQuery({
    queryKey: ["market", "competitors", workspaceId],
    queryFn: () => fetchCompetitors(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });
  const gaps = useQuery({
    queryKey: ["market", "gaps", workspaceId],
    queryFn: () => fetchFeatureGaps(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });
  const sentiment = useQuery({
    queryKey: ["market", "sentiment", workspaceId, from, to],
    queryFn: () => fetchSentiment(workspaceId!, { from, to }),
    enabled: !!workspaceId,
    retry: 1,
  });

  const [text, setText] = useState("");
  const [productId, setProductId] = useState<string>("");
  const [formError, setFormError] = useState<string | null>(null);

  const submit = useMutation({
    mutationFn: () =>
      createReview(workspaceId!, {
        review_text: text,
        competitor_product_id: productId ? Number(productId) : null,
        source: "manual",
      }),
    onSuccess: () => {
      setText("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["market", "sentiment"] });
      void queryClient.invalidateQueries({ queryKey: ["market", "competitors"] });
      void queryClient.invalidateQueries({ queryKey: ["market", "gaps"] });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  if (competitors.isLoading || gaps.isLoading || sentiment.isLoading) {
    return <LoadingState />;
  }
  if (competitors.isError) {
    return <ErrorState message={(competitors.error as Error).message} />;
  }
  const competitorData = competitors.data;
  const gapData = gaps.data;
  const sentimentData = sentiment.data;
  if (!competitorData || !gapData || !sentimentData) return null;

  const totals = competitorData.totals;
  const evidenceRows: { source: EvidenceSource; count: number }[] = [
    { source: "import", count: totals.import ?? 0 },
    { source: "public_data", count: totals.public_data ?? 0 },
    { source: "manual", count: totals.manual ?? 0 },
  ];
  const labelRows = ["positive", "neutral", "negative"].map((label) => ({
    label,
    count: sentimentData.labels[label] ?? 0,
  }));

  return (
    <div>
      <PageHeader
        title="Market Intelligence"
        description="Competitor profiles, pricing and feature comparison, plus locally computed review sentiment."
      />

      {/* Evidence vs. assumption: every stored row says where it came from. */}
      <section className="flex flex-wrap items-center gap-4 rounded-lg border border-gray-100 bg-white px-5 py-3 shadow-sm">
        <span className="flex items-center gap-2 text-sm font-medium text-gray-700">
          <ShieldCheck className="h-4 w-4 text-emerald-600" aria-hidden />
          Evidence
        </span>
        {evidenceRows.map((row) => (
          <span key={row.source} className="flex items-center gap-2 text-sm text-gray-500">
            <EvidenceBadge source={row.source} />
            <span className="tabular-nums" data-testid={`total-${row.source}`}>
              {row.count}
            </span>
            rows
          </span>
        ))}
        <span className="text-sm text-gray-400">
          {competitorData.products} products · {competitorData.price_points} price points
        </span>
      </section>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-900">Competitors</h2>
          {competitorData.competitors.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">No competitors tracked yet.</p>
          ) : (
            <ul className="mt-4 space-y-5">
              {competitorData.competitors.map((competitor) => (
                <li
                  key={competitor.id}
                  className="border-t border-gray-50 pt-4 first:border-0 first:pt-0"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-gray-900">{competitor.name}</h3>
                    <EvidenceBadge source={competitor.evidence_source} />
                    {competitor.website && (
                      <span className="flex items-center gap-1 text-xs text-gray-400">
                        <Globe className="h-3 w-3" aria-hidden />
                        {competitor.website.replace(/^https?:\/\//, "")}
                      </span>
                    )}
                  </div>
                  {competitor.positioning && (
                    <p className="mt-1 text-xs text-gray-500">{competitor.positioning}</p>
                  )}
                  <div className="mt-3 space-y-3">
                    {competitor.products.map((product) => (
                      <ProductRow key={product.id} product={product} />
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-900">
            Feature gaps
            <span className="ml-2 font-normal text-gray-500">
              {gapData.competitor_products} competitor products · {gapData.reviews} reviews
            </span>
          </h2>
          {gapData.gaps.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">
              No competitor feature is missing from what you ship.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-sm" data-testid="gap-table">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="py-1 font-medium">Feature</th>
                    <th className="py-1 text-right font-medium">Competitors</th>
                    <th className="py-1 text-right font-medium">Demand</th>
                    <th className="py-1 text-right font-medium">Our stage</th>
                    <th className="py-1 text-right font-medium">Opportunity</th>
                  </tr>
                </thead>
                <tbody>
                  {gapData.gaps.map((gap) => (
                    <tr key={gap.key} className="border-t border-gray-50">
                      <td className="py-1.5 text-gray-700">
                        {gap.key}
                        <span className="ml-2 text-xs text-gray-400">
                          {gap.offered_by.join(", ")}
                        </span>
                      </td>
                      <td className="py-1.5 text-right tabular-nums">
                        {pct(gap.competitor_share, 0)}
                      </td>
                      <td className="py-1.5 text-right tabular-nums">{pct(gap.demand, 0)}</td>
                      <td className="py-1.5 text-right">
                        <span className="rounded bg-gray-100 px-1.5 py-0.5 text-xs text-gray-600">
                          {gap.our_stage ?? "missing"}
                        </span>
                      </td>
                      <td className="py-1.5 text-right font-medium tabular-nums">
                        {(gap.opportunity * 100).toFixed(0)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <h2 className="text-sm font-semibold text-gray-900">
            Review sentiment
            <span className="ml-2 font-normal text-gray-500">
              analysed locally — no external service
            </span>
          </h2>
          <div className="mt-4 grid grid-cols-2 gap-4 last:col-span-2 sm:grid-cols-5 sm:last:col-span-1">
            <Stat label="Reviews" value={sentimentData.reviews} />
            <Stat
              label="Avg score"
              value={sentimentData.avg_score === null ? "—" : sentimentData.avg_score.toFixed(2)}
            />
            {labelRows.map((row) => (
              <div key={row.label} className="rounded-lg bg-gray-50 p-3">
                <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-gray-400">
                  {row.label === "positive" && <ThumbsUp className="h-3 w-3" aria-hidden />}
                  {row.label === "negative" && <ThumbsDown className="h-3 w-3" aria-hidden />}
                  {row.label}
                </div>
                <div className="mt-1 text-xl font-semibold tabular-nums text-gray-900">
                  {row.count}
                </div>
              </div>
            ))}
          </div>

          {sentimentData.themes.length > 0 && (
            <div className="mt-5 space-y-2" data-testid="theme-list">
              {sentimentData.themes.map((theme) => (
                <div key={theme.theme} className="flex items-center gap-3 text-sm">
                  <span className="w-24 capitalize text-gray-600">{theme.theme}</span>
                  <div className="h-2 flex-1 rounded bg-gray-100">
                    <div
                      className="h-2 rounded bg-indigo-500"
                      style={{ width: `${Math.round((theme.share ?? 0) * 100)}%` }}
                    />
                  </div>
                  <span className="w-14 text-right tabular-nums text-gray-500">
                    {theme.reviews} ({pct(theme.share, 0)})
                  </span>
                </div>
              ))}
            </div>
          )}

          <ul className="mt-5 space-y-3">
            {sentimentData.recent.map((review) => (
              <li key={review.id} className="border-t border-gray-50 pt-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded px-1.5 py-0.5 text-xs font-medium ${LABEL_STYLES[review.sentiment_label] ?? ""}`}
                  >
                    {review.sentiment_label}
                  </span>
                  <span className="font-medium tabular-nums text-gray-700">
                    {review.sentiment_score.toFixed(2)}
                  </span>
                  <span className="text-xs text-gray-400">
                    {review.product ?? "unattributed"} · {review.source}
                  </span>
                  <span className="ml-auto flex gap-1">
                    {review.themes.map((theme) => (
                      <span
                        key={theme}
                        className="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-500"
                      >
                        {theme}
                      </span>
                    ))}
                  </span>
                </div>
                <p className="mt-1 text-gray-600">{review.review_text}</p>
              </li>
            ))}
            {sentimentData.recent.length === 0 && (
              <li className="text-sm text-gray-500">No reviews in this range.</li>
            )}
          </ul>
        </section>

        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-900">Analyse a review</h2>
          <p className="mt-1 text-xs text-gray-500">
            Scored on-prem with the local lexicon (ADR-021) — nothing leaves this machine.
          </p>
          <form
            className="mt-4 space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (!text.trim()) {
                setFormError("Write a review first.");
                return;
              }
              submit.mutate();
            }}
          >
            <textarea
              className="w-full rounded-md border border-gray-200 p-2 text-sm focus:border-indigo-500 focus:outline-none"
              rows={4}
              placeholder="Paste a customer review…"
              value={text}
              onChange={(event) => setText(event.target.value)}
              aria-label="Review text"
            />
            <select
              className="w-full rounded-md border border-gray-200 p-2 text-sm"
              value={productId}
              onChange={(event) => setProductId(event.target.value)}
              aria-label="Competitor product"
            >
              <option value="">Unattributed (own product)</option>
              {competitorData.competitors.flatMap((competitor) =>
                competitor.products.map((product) => (
                  <option key={product.id} value={product.id}>
                    {competitor.name} — {product.name}
                  </option>
                )),
              )}
            </select>
            <button
              type="submit"
              disabled={submit.isPending}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" aria-hidden />
              {submit.isPending ? "Analysing…" : "Analyse & store"}
            </button>
            {formError && (
              <p className="flex items-start gap-1.5 text-sm text-rose-600" role="alert">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                {formError}
              </p>
            )}
            {submit.isSuccess && (
              <p className="text-sm text-emerald-600" data-testid="review-saved">
                Stored: {submit.data.sentiment_label} ({submit.data.sentiment_score.toFixed(2)})
              </p>
            )}
          </form>
        </section>
      </div>
    </div>
  );
}

function ProductRow({ product }: { product: CompetitorProduct }) {
  const entries = Object.entries(product.features);
  return (
    <div className="rounded-md border border-gray-50 bg-gray-50/50 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium text-gray-800">{product.name}</span>
        <EvidenceBadge source={product.evidence_source} />
        <span className="text-xs text-gray-400">{product.category}</span>
        <span className="ml-auto text-sm tabular-nums text-gray-700">
          {product.price
            ? `${product.price.currency} ${product.price.price_amount.toFixed(2)} / ${product.price.billing_period}`
            : "no price recorded"}
        </span>
      </div>
      {entries.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {entries.map(([feature, enabled]) => (
            <span
              key={feature}
              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                enabled
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-gray-100 text-gray-400 line-through"
              }`}
              data-testid={`feature-${feature}`}
            >
              {feature}
            </span>
          ))}
        </div>
      )}
      <div className="mt-2 text-xs text-gray-500" data-testid="product-reviews">
        {product.reviews} reviews
        {product.avg_sentiment !== null && ` · avg ${product.avg_sentiment.toFixed(2)}`}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div
      className="rounded-lg bg-gray-50 p-3"
      data-testid={`stat-${label.toLowerCase().replace(/\s+/g, "-")}`}
    >
      <div className="text-xs font-medium uppercase tracking-wide text-gray-400">{label}</div>
      <div className="mt-1 text-xl font-semibold tabular-nums text-gray-900">{value}</div>
    </div>
  );
}
