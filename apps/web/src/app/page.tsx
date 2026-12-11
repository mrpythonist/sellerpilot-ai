export default function Home() {
  return (
    <div>
      <h1 className="text-3xl font-bold">SellerPilot AI</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        An agentic ecommerce operations platform for sellers on eBay, Amazon, and Shopify. Eight
        agents watch connected stores, find problems and opportunities, prepare decisions, and
        carry out only the actions a seller has authorised. Every step follows the same cycle:
        observe, analyze, decide, approve, execute, verify, report.
      </p>
      <p className="mt-4 max-w-2xl text-slate-600">
        The agents cover product research, competitor intelligence, listing optimization, inventory,
        profit, supplier intelligence, customer support, and order operations. Profit figures are
        always calculated deterministically from stored data, never invented by a language model.
        Publishing a listing, sending a message, or changing an order needs human approval first.
      </p>
      <p className="mt-4 max-w-2xl text-slate-600">
        Status: in development, preparing for a closed beta. No real seller, real store, or live
        marketplace connection exists yet, and no customer or revenue figure is claimed. Plan
        prices are not set yet.
      </p>
      <div className="mt-6 flex flex-wrap gap-4">
        <a href="/register" className="rounded bg-brand-600 px-4 py-2 text-white">Create an account</a>
        <a href="/login" className="rounded border px-4 py-2">Log in</a>
        <a href="/pricing" className="rounded border px-4 py-2">See plans</a>
        <a href="/demo" className="rounded border px-4 py-2">View the demo</a>
      </div>
      <h2 className="mt-10 text-xl font-semibold">What the platform does today</h2>
      <ul className="mt-3 max-w-2xl list-disc space-y-2 pl-6 text-slate-600">
        <li>Connects stores through official marketplace APIs and CSV import, with credentials encrypted at rest.</li>
        <li>Runs eight agents through a shared decision engine with approval interrupts and an emergency stop.</li>
        <li>Calculates profit deterministically, with inputs, assumptions, and formula version stored on every calculation.</li>
        <li>Automates inventory reordering and listing optimization workflows, with spending limits enforced at execution time.</li>
        <li>Meters usage against configurable plan limits and bills in Stripe test mode only.</li>
      </ul>
      <p className="mt-6 max-w-2xl text-slate-600">
        Read the <a className="text-brand-600 underline" href="/help">help pages</a> to get started, the{" "}
        <a className="text-brand-600 underline" href="/terms">terms of service</a> and{" "}
        <a className="text-brand-600 underline" href="/privacy">privacy policy</a> (both drafts, pending
        lawyer review), or try the <a className="text-brand-600 underline" href="/demo">demo environment</a>,
        which shows clearly labelled sample data.
      </p>
    </div>
  );
}
