import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "../../app/AuthProvider";
import { ApiError } from "../../services/api";

const baseSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  // Always present in state; only required (and rendered) on register.
  full_name: z.string().max(120),
});

// Login never asks for a name, so an empty one must pass validation there.
const loginSchema = baseSchema;
const registerSchema = baseSchema.superRefine((values, ctx) => {
  if (values.full_name.trim().length === 0) {
    ctx.addIssue({
      code: "custom",
      path: ["full_name"],
      message: "Tell us your name",
    });
  }
});

type FormValues = z.infer<typeof registerSchema>;

/** Shared login / registration form. */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const isRegister = mode === "register";
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register: registerField,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(isRegister ? registerSchema : loginSchema),
    defaultValues: { email: "", password: "", full_name: "" },
  });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      if (isRegister) {
        await register(values.email, values.password, values.full_name.trim());
      } else {
        await login(values.email, values.password);
      }
      navigate("/", { replace: true });
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : "Something went wrong");
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded bg-accent-600 text-sm font-bold text-white">
            D
          </span>
          <div>
            <p className="text-sm font-semibold text-gray-900">DUO</p>
            <p className="text-xs text-gray-500">Two markets. One intelligence.</p>
          </div>
        </div>

        <div className="rounded border border-gray-200 bg-white p-5">
          <h1 className="text-base font-semibold text-gray-900">
            {isRegister ? "Create your account" : "Sign in to DUO"}
          </h1>
          <p className="mt-1 text-sm text-gray-500">
            {isRegister
              ? "Start with a workspace in the next step."
              : "Use your DUO account credentials."}
          </p>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
            {isRegister ? (
              <Field
                label="Full name"
                error={errors.full_name?.message}
                input={
                  <input
                    {...registerField("full_name")}
                    className={inputClass}
                    autoComplete="name"
                    placeholder="Ada Lovelace"
                  />
                }
              />
            ) : null}

            <Field
              label="Email"
              error={errors.email?.message}
              input={
                <input
                  {...registerField("email")}
                  type="email"
                  className={inputClass}
                  autoComplete="email"
                  placeholder="you@company.com"
                />
              }
            />

            <Field
              label="Password"
              error={errors.password?.message}
              input={
                <input
                  {...registerField("password")}
                  type="password"
                  className={inputClass}
                  autoComplete={isRegister ? "new-password" : "current-password"}
                  placeholder="At least 8 characters"
                />
              }
            />

            {formError ? (
              <p className="rounded border border-danger-600/25 bg-danger-50 px-3 py-2 text-sm text-danger-600">
                {formError}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded bg-accent-600 px-3 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-60"
            >
              {isSubmitting ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
            </button>
          </form>
        </div>

        <p className="mt-4 text-center text-sm text-gray-500">
          {isRegister ? (
            <>
              Already have an account?{" "}
              <Link to="/login" className="font-medium text-accent-600 hover:underline">
                Sign in
              </Link>
            </>
          ) : (
            <>
              New to DUO?{" "}
              <Link to="/register" className="font-medium text-accent-600 hover:underline">
                Create an account
              </Link>
            </>
          )}
        </p>
      </div>
    </div>
  );
}

const inputClass =
  "w-full rounded border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder:text-gray-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500";

function Field({ label, input, error }: { label: string; input: React.ReactNode; error?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-gray-600">{label}</span>
      {input}
      {error ? <span className="mt-1 block text-xs text-danger-600">{error}</span> : null}
    </label>
  );
}
