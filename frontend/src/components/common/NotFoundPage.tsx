import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <section className="rounded border border-gray-200 bg-white p-8 text-center">
      <p className="text-sm font-medium text-gray-500">404</p>
      <h1 className="mt-1 text-lg font-semibold text-gray-900">Page not found</h1>
      <p className="mt-1 text-sm text-gray-500">The page you requested does not exist in DUO.</p>
      <Link
        to="/"
        className="mt-4 inline-block rounded bg-accent-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-700"
      >
        Back to overview
      </Link>
    </section>
  );
}
