export default function Home() {
  return (
    <div>
      <h1 className="text-3xl font-bold">SellerPilot AI</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        An agentic ecommerce operations platform. It watches connected stores, finds problems and
        opportunities, prepares decisions, and carries out only the actions a seller has authorised.
      </p>
      <p className="mt-4 max-w-2xl text-slate-600">
        This version covers the platform foundation: accounts, organizations, roles, and store
        ownership. Marketplace connections, agents, profit calculations, and billing are later
        versions. No marketplace is connected yet, and no dashboard metric is shown from sample data.
      </p>
      <div className="mt-6 flex gap-4">
        <a href="/register" className="rounded bg-brand-600 px-4 py-2 text-white">Create an account</a>
        <a href="/login" className="rounded border px-4 py-2">Log in</a>
      </div>
    </div>
  );
}
