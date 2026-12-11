const SAMPLE_STORES = [
  { name: "Demo Store One", provider: "shopify", orders: 42, revenue_minor: 486000, listings: 18 },
  { name: "Demo Store Two", provider: "ebay", orders: 27, revenue_minor: 219500, listings: 11 },
];

const SAMPLE_AGENTS = [
  { name: "Product Research", runs: 12, completed: 11, failed: 1 },
  { name: "Competitor Intelligence", runs: 8, completed: 8, failed: 0 },
  { name: "Listing Optimization", runs: 5, completed: 4, failed: 0 },
  { name: "Order Operations", runs: 9, completed: 9, failed: 0 },
];

const SAMPLE_DECISIONS = [
  { trigger: "supplier_price_change", recommendation: "Keep the current supplier.", confidence: 1.0, impact_minor: -60000 },
  { trigger: "low_stock", recommendation: "Reorder 26 units from Supplier B.", confidence: 0.92, impact_minor: 104000 },
  { trigger: "competitor_price_drop", recommendation: "Hold the current price; margin stays positive.", confidence: 0.81, impact_minor: 0 },
];

export default function DemoPage() {
  return (
    <div>
      <div className="rounded border border-amber-400 bg-amber-50 p-4">
        <p className="font-semibold text-amber-800">Demo environment: sample data only</p>
        <p className="mt-1 text-amber-800">
          Every figure on this page is invented sample data for demonstration. It is not a real
          business, not a real store, and not connected to any marketplace. Nothing here is stored
          in any organization, and no demo figure ever appears in a real dashboard.
        </p>
        <a href="/" className="mt-2 inline-block text-brand-600 underline">Exit demo mode</a>
      </div>
      <h1 className="mt-8 text-3xl font-bold">Demo: what a seller would see</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        Two sample stores, four sample agents, and three sample decisions. In the real product
        every one of these figures comes from stored data, and a figure with no data behind it is
        shown as unavailable instead of guessed.
      </p>
      <h2 className="mt-8 text-xl font-semibold">Sample stores</h2>
      <table className="mt-3 w-full max-w-2xl border text-left text-sm">
        <thead>
          <tr className="border-b">
            <th className="p-2">Store</th>
            <th className="p-2">Provider</th>
            <th className="p-2">Orders</th>
            <th className="p-2">Revenue</th>
            <th className="p-2">Listings</th>
          </tr>
        </thead>
        <tbody>
          {SAMPLE_STORES.map((store) => (
            <tr key={store.name} className="border-b">
              <td className="p-2">{store.name}</td>
              <td className="p-2">{store.provider}</td>
              <td className="p-2">{store.orders}</td>
              <td className="p-2">${(store.revenue_minor / 100).toFixed(2)}</td>
              <td className="p-2">{store.listings}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 className="mt-8 text-xl font-semibold">Sample agent runs</h2>
      <table className="mt-3 w-full max-w-2xl border text-left text-sm">
        <thead>
          <tr className="border-b">
            <th className="p-2">Agent</th>
            <th className="p-2">Runs</th>
            <th className="p-2">Completed</th>
            <th className="p-2">Failed</th>
          </tr>
        </thead>
        <tbody>
          {SAMPLE_AGENTS.map((agent) => (
            <tr key={agent.name} className="border-b">
              <td className="p-2">{agent.name}</td>
              <td className="p-2">{agent.runs}</td>
              <td className="p-2">{agent.completed}</td>
              <td className="p-2">{agent.failed}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 className="mt-8 text-xl font-semibold">Sample decisions</h2>
      <ul className="mt-3 max-w-2xl list-disc space-y-2 pl-6 text-slate-600">
        {SAMPLE_DECISIONS.map((decision) => (
          <li key={decision.trigger}>
            {decision.trigger}: {decision.recommendation} Confidence {decision.confidence.toFixed(2)}.
            Estimated impact ${(decision.impact_minor / 100).toFixed(2)}.
          </li>
        ))}
      </ul>
      <p className="mt-8 max-w-2xl text-slate-600">
        To use the real product, <a className="text-brand-600 underline" href="/register">create an account</a>{" "}
        and follow the onboarding steps. Real marketplace connections are not available yet; stores
        can be added as stub or test connections, or data can be imported by CSV.
      </p>
    </div>
  );
}
