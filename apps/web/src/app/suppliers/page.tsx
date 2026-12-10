"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type Supplier, type SupplierProduct } from "@/lib/api";

export default function SuppliersPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [selected, setSelected] = useState<Supplier | null>(null);
  const [products, setProducts] = useState<SupplierProduct[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [supplierName, setSupplierName] = useState("");
  const [importType, setImportType] = useState("supplier_catalog");

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          setSuppliers(await api.listSuppliers(orgs[0].id));
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load suppliers.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
  }, [router]);

  async function createSupplier(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const supplier = await api.createSupplier(organizations[0].id, supplierName);
      setSuppliers([...suppliers, supplier]);
      setSupplierName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the supplier.");
    }
  }

  async function selectSupplier(supplier: Supplier) {
    setSelected(supplier);
    if (organizations.length === 0) return;
    try {
      setProducts(await api.listSupplierProducts(organizations[0].id, supplier.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load supplier products.");
    }
  }

  async function uploadCsv(event: React.FormEvent) {
    event.preventDefault();
    if (!selected || organizations.length === 0) return;
    const input = document.getElementById("csv-file") as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    try {
      const result = await api.importSupplierCsv(organizations[0].id, selected.id, importType, file);
      setNotice(
        `Import ${result.status}: ${result.rows_succeeded} of ${result.rows_total} rows imported, ${result.rows_failed} failed.`,
      );
      if (result.error_summary_json.errors.length > 0) {
        setError(result.error_summary_json.errors.slice(0, 5).join(" "));
      }
      setProducts(await api.listSupplierProducts(organizations[0].id, selected.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Suppliers</h1>
      <p className="mt-2 text-slate-600">
        Suppliers are loaded from CSV imports or a configured supplier API. No AliExpress integration exists:
        permitted access requires a Drop Shipping app and approved developer account, which do not exist yet.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Add a supplier</h2>
        <form onSubmit={createSupplier} className="mt-2 flex gap-2">
          <input
            className="rounded border px-3 py-2"
            placeholder="Supplier name"
            value={supplierName}
            onChange={(e) => setSupplierName(e.target.value)}
            required
          />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add supplier</button>
        </form>
      </section>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Suppliers ({suppliers.length})</h2>
        {suppliers.length === 0 ? <p className="mt-2 text-slate-600">No suppliers yet.</p> : null}
        <ul className="mt-2 space-y-2">
          {suppliers.map((supplier) => (
            <li key={supplier.id}>
              <button className="rounded border px-3 py-1" onClick={() => selectSupplier(supplier)}>
                {supplier.name} ({supplier.status})
              </button>
            </li>
          ))}
        </ul>
      </section>
      {selected ? (
        <section className="mt-6">
          <h2 className="text-lg font-semibold">Supplier: {selected.name}</h2>
          <form onSubmit={uploadCsv} className="mt-2 flex flex-wrap gap-2">
            <select
              className="rounded border px-3 py-2"
              value={importType}
              onChange={(e) => setImportType(e.target.value)}
            >
              <option value="supplier_catalog">Catalog</option>
              <option value="supplier_prices">Prices</option>
              <option value="supplier_availability">Availability</option>
            </select>
            <input id="csv-file" type="file" accept=".csv,text/csv" className="rounded border px-3 py-2" />
            <button className="rounded bg-brand-600 px-4 py-2 text-white">Import CSV</button>
          </form>
          <p className="mt-2 text-sm text-slate-600">
            CSV imports are limited to 5,000 rows and 1 MB. Each row is validated and reported separately.
          </p>
          <h3 className="mt-4 font-semibold">Products ({products.length})</h3>
          {products.length === 0 ? (
            <p className="mt-2 text-slate-600">No supplier products yet. Import a catalog CSV.</p>
          ) : (
            <ul className="mt-2 space-y-2 text-sm">
              {products.map((product) => (
                <li key={product.id} className="rounded border p-3">
                  {product.name} - SKU {product.sku || "none"}
                  {product.price_minor !== null
                    ? ` - ${(product.price_minor / 100).toFixed(2)} ${product.currency_code}`
                    : ""}
                  {product.stock_quantity !== null ? ` - stock ${product.stock_quantity}` : ""}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}
