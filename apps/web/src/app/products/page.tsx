"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type Product, type Store } from "@/lib/api";

export default function ProductsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [brand, setBrand] = useState("");
  const [gtin, setGtin] = useState("");
  const [importType, setImportType] = useState("products");
  const [importStoreId, setImportStoreId] = useState("");

  async function load(orgId: string, params: Record<string, string> = {}) {
    const page = await api.listProducts(orgId, params);
    setProducts(page.data);
    setTotal(page.total);
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          await load(orgs[0].id);
          setStores(await api.listStores(orgs[0].id));
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load products.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function applyFilters(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    const params: Record<string, string> = {};
    if (search) params.search = search;
    if (category) params.category = category;
    try {
      await load(organizations[0].id, params);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load products.");
    }
  }

  async function createProduct(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const product = await api.createProduct(organizations[0].id, { name, sku: sku || undefined, brand: brand || undefined, gtin: gtin || undefined, category: undefined });
      setProducts([product, ...products]);
      setTotal(total + 1);
      setName("");
      setSku("");
      setBrand("");
      setGtin("");
      setNotice(`Created ${product.name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the product.");
    }
  }

  async function uploadCsv(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    const input = document.getElementById("product-csv-file") as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    try {
      const result = await api.importProductCsv(organizations[0].id, importType, file, importStoreId || undefined);
      setNotice(
        `Import ${result.status}: ${result.rows_succeeded} of ${result.rows_total} rows imported, ${result.rows_failed} failed.`,
      );
      if (result.error_summary_json.errors.length > 0) {
        setError(result.error_summary_json.errors.slice(0, 5).join(" "));
      }
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Products</h1>
      <p className="mt-2 text-slate-600">
        Products come from synced store data or CSV imports. Nothing here is invented: a product only appears
        after it is synced or imported.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Add a product</h2>
        <form onSubmit={createProduct} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} required />
          <input className="rounded border px-3 py-2" placeholder="SKU (optional)" value={sku} onChange={(e) => setSku(e.target.value)} />
          <input className="rounded border px-3 py-2" placeholder="Brand (optional)" value={brand} onChange={(e) => setBrand(e.target.value)} />
          <input className="rounded border px-3 py-2" placeholder="GTIN (optional)" value={gtin} onChange={(e) => setGtin(e.target.value)} />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add product</button>
        </form>
      </section>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Import CSV</h2>
        <form onSubmit={uploadCsv} className="mt-2 flex flex-wrap gap-2">
          <select className="rounded border px-3 py-2" value={importType} onChange={(e) => setImportType(e.target.value)}>
            <option value="products">Products</option>
            <option value="inventory">Inventory</option>
            <option value="reviews">Reviews</option>
          </select>
          {importType === "inventory" ? (
            <select className="rounded border px-3 py-2" value={importStoreId} onChange={(e) => setImportStoreId(e.target.value)} required>
              <option value="">Select a store</option>
              {stores.map((store) => (
                <option key={store.id} value={store.id}>
                  {store.name} ({store.provider})
                </option>
              ))}
            </select>
          ) : null}
          <input id="product-csv-file" type="file" accept=".csv,text/csv" className="rounded border px-3 py-2" />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Import CSV</button>
        </form>
        <p className="mt-2 text-sm text-slate-600">
          CSV imports are limited to 5,000 rows and 1 MB. Product rows with an invalid GTIN check digit are rejected.
        </p>
      </section>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Products ({total})</h2>
        <form onSubmit={applyFilters} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Search name, SKU or brand" value={search} onChange={(e) => setSearch(e.target.value)} />
          <input className="rounded border px-3 py-2" placeholder="Category" value={category} onChange={(e) => setCategory(e.target.value)} />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Filter</button>
        </form>
        {products.length === 0 ? (
          <p className="mt-2 text-slate-600">No products yet. Add one above or import a CSV.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {products.map((product) => (
              <li key={product.id} className="rounded border p-3">
                <a className="font-semibold text-brand-600 underline" href={`/products/${product.id}`}>
                  {product.name}
                </a>
                {product.sku ? ` - SKU ${product.sku}` : ""}
                {product.brand ? ` - ${product.brand}` : ""}
                {product.category ? ` - ${product.category}` : ""}
                {product.gtin ? ` - GTIN ${product.gtin}` : ""}
                {` - ${product.status}`}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
