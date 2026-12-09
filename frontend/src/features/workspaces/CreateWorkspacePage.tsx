import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ApiError } from "../../services/api";

const schema = z.object({
  name: z.string().min(2, "Workspace name must be at least 2 characters").max(120),
  business_model: z.enum(["b2b", "b2c"]),
  description: z.string().max(2000).optional(),
});

type FormValues = z.infer<typeof schema>;

/** Create a new B2B or B2C workspace. */
export function CreateWorkspacePage() {
  const { create } = useWorkspaces();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", business_model: "b2c", description: "" },
  });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      await create({
        name: values.name,
        business_model: values.business_model,
        description: values.description ?? "",
      });
      navigate("/", { replace: true });
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : "Could not create workspace");
    }
  }

  return (
    <div>
      <PageHeader
        title="New workspace"
        description="A workspace isolates one company's data. Choose the business model - it decides which metrics, dashboards and models apply."
      />

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="max-w-lg space-y-5 rounded border border-gray-200 bg-white p-5"
        noValidate
      >
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Workspace name</span>
          <input
            {...register("name")}
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
            placeholder="Northwind Goods"
          />
          {errors.name ? (
            <span className="mt-1 block text-xs text-danger-600">{errors.name.message}</span>
          ) : null}
        </label>

        <fieldset>
          <legend className="mb-1 text-xs font-medium text-gray-600">Business model</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="flex cursor-pointer gap-2 rounded border border-gray-200 p-3 hover:bg-gray-50">
              <input type="radio" value="b2c" {...register("business_model")} />
              <span>
                <span className="block text-sm font-medium text-gray-900">B2C</span>
                <span className="block text-xs text-gray-500">
                  E-commerce, retail, consumer apps
                </span>
              </span>
            </label>
            <label className="flex cursor-pointer gap-2 rounded border border-gray-200 p-3 hover:bg-gray-50">
              <input type="radio" value="b2b" {...register("business_model")} />
              <span>
                <span className="block text-sm font-medium text-gray-900">B2B</span>
                <span className="block text-xs text-gray-500">
                  SaaS, agencies, service providers
                </span>
              </span>
            </label>
          </div>
        </fieldset>

        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Description</span>
          <textarea
            {...register("description")}
            rows={3}
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
            placeholder="Optional context for your team"
          />
        </label>

        {formError ? (
          <p className="rounded border border-danger-600/25 bg-danger-50 px-3 py-2 text-sm text-danger-600">
            {formError}
          </p>
        ) : null}

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-60"
          >
            {isSubmitting ? "Creating…" : "Create workspace"}
          </button>
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="rounded border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
