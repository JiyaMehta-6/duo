import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated, viewerWorkspacesFixture } from "./fixtures";
import type {
  CommitResult,
  DataImport,
  Dataset,
  DatasetDetail,
  DatasetKindInfo,
  DatasetPreview,
  QualityReport,
  VersionDetail,
} from "../src/types/dataStudio";

const kindsFixture: DatasetKindInfo[] = [
  {
    value: "customers",
    label: "B2C customers",
    fields: [
      { name: "customer_id", label: "Customer ID", type: "string", required: true },
      { name: "email", label: "Email", type: "string", required: false },
      { name: "country", label: "Country", type: "string", required: false },
      { name: "lifetime_value", label: "Lifetime value", type: "number", required: false },
    ],
  },
  { value: "custom", label: "Custom (free-form columns)", fields: [] },
];

const datasetsFixture: Dataset[] = [
  {
    id: 7,
    name: "Customers",
    kind: "customers",
    source_type: "csv",
    source_name: "customers.csv",
    status: "completed",
    row_count: 12480,
    current_version: 1,
    notes: "",
    created_at: "2026-12-01T00:00:00",
    updated_at: "2026-12-02T00:00:00",
    score: 0.88,
  },
];

const qualityFixture: QualityReport = {
  rows_total: 2,
  rows_valid: 1,
  rows_rejected: 1,
  completeness: 1,
  validity: 0.9,
  uniqueness: 1,
  consistency: 0.5,
  score: 0.85,
  has_identifier: false,
  weights: { completeness: 0.25, validity: 0.35, uniqueness: 0.2, consistency: 0.2 },
  columns: [
    {
      name: "region",
      type: "string",
      required: false,
      unique: false,
      nulls: 0,
      filled: 2,
      distinct: 2,
      duplicates: 0,
      type_errors: 0,
      distinct_tracked_up_to: null,
    },
    {
      name: "orders",
      type: "integer",
      required: false,
      unique: false,
      nulls: 0,
      filled: 2,
      distinct: 2,
      duplicates: 0,
      type_errors: 1,
      distinct_tracked_up_to: null,
    },
  ],
};

const stagedDataset: Dataset = {
  id: 11,
  name: "Regions",
  kind: "custom",
  source_type: "csv",
  source_name: "regions.csv",
  status: "pending",
  row_count: 0,
  current_version: 0,
  notes: "",
  created_at: "2026-12-09T00:00:00",
  updated_at: "2026-12-09T00:00:00",
  score: null,
};

const stagedImport: DataImport = {
  id: 9,
  dataset_id: 11,
  filename: "regions.csv",
  source_type: "csv",
  status: "pending",
  rows_total: 0,
  rows_valid: 0,
  rows_rejected: 0,
  mapping: {},
  issues: [],
  profile: {
    columns: [
      {
        name: "region",
        inferred_type: "string",
        nullable: false,
        null_count: 0,
        distinct_count: 2,
        sample_size: 2,
        matched_ratio: 1,
        sample_values: ["EMEA", "APAC"],
      },
      {
        name: "orders",
        inferred_type: "integer",
        nullable: false,
        null_count: 0,
        distinct_count: 2,
        sample_size: 2,
        matched_ratio: 1,
        sample_values: ["10", "7"],
      },
    ],
    preview: [
      ["EMEA", "10"],
      ["APAC", "7"],
    ],
    total_rows: 2,
    meta: { delimiter: ",", encoding: "utf-8" },
    suggested_mapping: { region: "region", orders: "orders" },
    sample_size: 2,
  },
  error_message: "",
  created_at: "2026-12-09T00:00:00",
  finished_at: null,
};

const createdFixture = { dataset: stagedDataset, import_record: stagedImport };

/** A customers import whose suggested mapping lacks the required identifier. */
const customersImport: DataImport = {
  ...stagedImport,
  id: 12,
  dataset_id: 13,
  filename: "leads.csv",
  profile: {
    columns: [
      {
        name: "email",
        inferred_type: "string",
        nullable: false,
        null_count: 0,
        distinct_count: 1,
        sample_size: 1,
        matched_ratio: 1,
        sample_values: ["a@example.com"],
      },
    ],
    preview: [["a@example.com"]],
    total_rows: 1,
    meta: { delimiter: ",", encoding: "utf-8" },
    suggested_mapping: { email: "email" },
    sample_size: 1,
  },
};

const customersCreated = {
  dataset: { ...stagedDataset, id: 13, name: "Leads", kind: "customers" as const },
  import_record: customersImport,
};

const dryRunFixture: CommitResult = {
  status: "completed",
  dry_run: true,
  rows_total: 2,
  rows_valid: 1,
  rows_rejected: 1,
  issues: [
    {
      row: 3,
      column: "orders",
      issue: "invalid_type",
      message: "expected a whole number, got 'many'",
      value: "many",
    },
  ],
  issue_count: 1,
  quality: qualityFixture,
  version: null,
  checksum: "",
  target_names: ["region", "orders"],
  message: "Dry run only: 1 of 2 rows would import (1 rejected)",
};

const commitFixture: CommitResult = {
  ...dryRunFixture,
  dry_run: false,
  version: 1,
  checksum: "d".repeat(64),
  message: "Version 1 committed: 1 of 2 rows imported (1 rejected)",
};

const committedDetail: DatasetDetail = {
  ...stagedDataset,
  status: "completed",
  row_count: 1,
  current_version: 1,
  score: 0.85,
  versions: [
    {
      id: 61,
      version: 1,
      row_count: 1,
      checksum: "d".repeat(64),
      notes: "Import of regions.csv",
      created_at: "2026-12-09T00:00:00",
      score: 0.85,
    },
  ],
};

const committedPreview: DatasetPreview = {
  columns: ["region", "orders"],
  rows: [["EMEA", "10"]],
  total_rows: 1,
  version: 1,
};

const committedVersion: VersionDetail = {
  id: 61,
  dataset_id: 11,
  version: 1,
  row_count: 1,
  columns: [
    { source: "region", name: "region", type: "string", required: false, unique: false },
    { source: "orders", name: "orders", type: "integer", required: false, unique: false },
  ],
  quality: qualityFixture,
  checksum: "d".repeat(64),
  notes: "Import of regions.csv",
  created_at: "2026-12-09T00:00:00",
};

const existingDetail: DatasetDetail = {
  ...datasetsFixture[0],
  versions: [
    {
      id: 50,
      version: 1,
      row_count: 12480,
      checksum: "b".repeat(64),
      notes: "Import of customers.csv",
      created_at: "2026-12-02T00:00:00",
      score: 0.88,
    },
  ],
};

const existingPreview: DatasetPreview = {
  columns: ["customer_id", "email"],
  rows: [
    ["C-1", "ana@example.com"],
    ["C-2", "bo@example.com"],
  ],
  total_rows: 12480,
  version: 1,
};

const existingVersion: VersionDetail = {
  id: 50,
  dataset_id: 7,
  version: 1,
  row_count: 12480,
  columns: [
    { source: "client_code", name: "customer_id", type: "string", required: true, unique: true },
    { source: "email", name: "email", type: "string", required: false, unique: false },
  ],
  quality: qualityFixture,
  checksum: "b".repeat(64),
  notes: "Import of customers.csv",
  created_at: "2026-12-02T00:00:00",
};

const fieldsRoute = { "GET /api/v1/workspaces/1/dataset-fields": { body: kindsFixture } };

async function uploadFile(user: ReturnType<typeof userEvent.setup>, fileName = "regions.csv") {
  const input = await screen.findByLabelText("File");
  await user.upload(
    input,
    new File(["region,orders\nEMEA,10\nAPAC,7\n"], fileName, { type: "text/csv" }),
  );
  await user.click(screen.getByRole("button", { name: /Upload & map columns/ }));
}

describe("data studio registry", () => {
  it("lists datasets with rows, version and quality score", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: datasetsFixture },
    });
    window.history.replaceState({}, "", "/data-studio");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Data Studio" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Customers" })).toBeInTheDocument();
    expect(screen.getByText("12480")).toBeInTheDocument();
    expect(screen.getByText("v1")).toBeInTheDocument();
    expect(screen.getByText("88%")).toBeInTheDocument();
    expect(screen.getByText("completed")).toBeInTheDocument();
    expect(screen.getByText("customers.csv")).toBeInTheDocument();
  });

  it("shows an empty state before any import", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
    });
    window.history.replaceState({}, "", "/data-studio");
    render(<App />);

    expect(await screen.findByText("No datasets yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & map columns/ })).toBeInTheDocument();
  });

  it("hides import controls from a viewer", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces": { body: viewerWorkspacesFixture },
      "GET /api/v1/workspaces/1/datasets": { body: datasetsFixture },
    });
    window.history.replaceState({}, "", "/data-studio");
    render(<App />);

    // Reading still works...
    expect(await screen.findByRole("button", { name: "Customers" })).toBeInTheDocument();
    // ...but there is no upload form for a read-only member.
    expect(screen.queryByLabelText("File")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Upload & map columns/ })).not.toBeInTheDocument();
  });
});

describe("data studio import flow", () => {
  it("uploads a file and opens the mapping screen with suggested targets", async () => {
    const fetchMock = stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
      "POST /api/v1/workspaces/1/datasets": { status: 201, body: createdFixture },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await uploadFile(user);

    expect(
      await screen.findByRole("heading", { name: "Map & validate columns" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/regions\.csv · 2 rows · 2 columns detected/),
    ).toBeInTheDocument();
    // The profiler's suggestion is pre-selected and can be overridden.
    expect(await screen.findByLabelText("Target for region")).toHaveValue("region");
    expect(await screen.findByLabelText("Target for orders")).toHaveValue("orders");

    // The file travels as multipart FormData, never as JSON.
    const uploadCall = fetchMock.mock.calls.find(
      (call) =>
        call[1]?.method === "POST" && String(call[0]).endsWith("/api/v1/workspaces/1/datasets"),
    );
    expect(uploadCall?.[1]?.body).toBeInstanceOf(FormData);
  });

  it("validates with a dry run before anything is committed", async () => {
    const fetchMock = stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
      "POST /api/v1/workspaces/1/datasets": { status: 201, body: createdFixture },
      "POST /api/v1/workspaces/1/imports/9/commit": { body: dryRunFixture },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await uploadFile(user);
    await user.click(await screen.findByRole("button", { name: "Validate only" }));

    expect(
      await screen.findByText("Dry run only: 1 of 2 rows would import (1 rejected)"),
    ).toBeInTheDocument();
    expect(screen.getByText("Validation result")).toBeInTheDocument();
    expect(screen.getByText("First problems")).toBeInTheDocument();
    expect(screen.getByText("expected a whole number, got 'many'")).toBeInTheDocument();

    const commitCall = fetchMock.mock.calls.find(
      (call) => call[1]?.method === "POST" && String(call[0]).endsWith("/imports/9/commit"),
    );
    expect(JSON.parse(String(commitCall?.[1]?.body))).toMatchObject({ dry_run: true });
  });

  it("commits the import and shows the new version with preview and quality", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
      "POST /api/v1/workspaces/1/datasets": { status: 201, body: createdFixture },
      "POST /api/v1/workspaces/1/imports/9/commit": { body: commitFixture },
      "GET /api/v1/workspaces/1/datasets/11": { body: committedDetail },
      "GET /api/v1/workspaces/1/datasets/11/preview": { body: committedPreview },
      "GET /api/v1/workspaces/1/datasets/11/versions/1": { body: committedVersion },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await uploadFile(user);
    await user.click(await screen.findByRole("button", { name: "Commit import" }));

    // Landed on the dataset detail page for the new version.
    expect(await screen.findByRole("heading", { name: "Regions" })).toBeInTheDocument();
    expect(await screen.findByText("v1")).toBeInTheDocument();
    // The quality score of the freshly committed version (shown in three places).
    expect((await screen.findAllByText("85%")).length).toBeGreaterThan(0);
    // Preview of the committed rows.
    expect(await screen.findByText("EMEA")).toBeInTheDocument();
    expect(screen.getByText("Showing 1 of 1 rows.")).toBeInTheDocument();
    // Quality breakdown of the version.
    expect(screen.getByText("Data quality - version 1")).toBeInTheDocument();
    expect(screen.getByText("Completeness")).toBeInTheDocument();
    expect(screen.getByText("Type errors")).toBeInTheDocument();
  });

  it("blocks committing while a required field is unmapped", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
      "POST /api/v1/workspaces/1/datasets": { status: 201, body: customersCreated },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    const kindSelect = await screen.findByLabelText("Dataset kind");
    await user.selectOptions(kindSelect, "customers");
    await uploadFile(user, "leads.csv");

    // The suggestion only covers email; customer_id is required and unmapped.
    expect(
      await screen.findByText(/Required field not mapped: Customer ID \(customer_id\)/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Validate only" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Commit import" })).toBeDisabled();
    // The target control is a select fed by the canonical field registry.
    expect(await screen.findByLabelText("Target for email")).toHaveValue("email");
  });

  it("surfaces a backend rejection from the mapping step", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: [] },
      "POST /api/v1/workspaces/1/datasets": { status: 201, body: createdFixture },
      "POST /api/v1/workspaces/1/imports/9/commit": {
        status: 422,
        body: { detail: "The mapping references an unknown column 'region'." },
      },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await uploadFile(user);
    await user.click(await screen.findByRole("button", { name: "Commit import" }));

    expect(
      await screen.findByText("The mapping references an unknown column 'region'."),
    ).toBeInTheDocument();
    // Still on the mapping screen so the user can fix it.
    expect(screen.getByRole("heading", { name: "Map & validate columns" })).toBeInTheDocument();
  });
});

describe("data studio dataset detail", () => {
  it("shows version history, quality report and preview", async () => {
    stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: datasetsFixture },
      "GET /api/v1/workspaces/1/datasets/7": { body: existingDetail },
      "GET /api/v1/workspaces/1/datasets/7/preview": { body: existingPreview },
      "GET /api/v1/workspaces/1/datasets/7/versions/1": { body: existingVersion },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Customers" }));

    expect(await screen.findByRole("heading", { name: "Customers" })).toBeInTheDocument();
    expect(await screen.findByText("Version history")).toBeInTheDocument();
    expect(await screen.findByText("12480")).toBeInTheDocument();
    expect(await screen.findByText("bbbbbbbbbbbb…")).toBeInTheDocument();
    expect(await screen.findByText("Data quality - version 1")).toBeInTheDocument();
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(screen.getByText("Showing 2 of 12480 rows.")).toBeInTheDocument();
    // An owner may delete; the first click only arms the confirmation.
    expect(screen.getByRole("button", { name: "Delete dataset" })).toBeInTheDocument();
  });

  it("deletes a dataset only after confirmation", async () => {
    const fetchMock = stubAuthenticated({
      ...fieldsRoute,
      "GET /api/v1/workspaces/1/datasets": { body: datasetsFixture },
      "GET /api/v1/workspaces/1/datasets/7": { body: existingDetail },
      "GET /api/v1/workspaces/1/datasets/7/preview": { body: existingPreview },
      "GET /api/v1/workspaces/1/datasets/7/versions/1": { body: existingVersion },
      "DELETE /api/v1/workspaces/1/datasets/7": { status: 204, body: undefined },
    });
    window.history.replaceState({}, "", "/data-studio");
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Customers" }));
    await user.click(await screen.findByRole("button", { name: "Delete dataset" }));
    // First click arms the button; nothing is sent yet.
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);

    await user.click(screen.getByRole("button", { name: "Confirm delete" }));

    expect(await screen.findByRole("heading", { name: "Data Studio" })).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(true),
    );
  });
});
