"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type ReportItem } from "@/lib/api";

const REPORT_TYPES = ["daily_summary", "weekly_report", "profit", "inventory", "agent_activity", "automation"];

export default function ReportsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [reportType, setReportType] = useState(REPORT_TYPES[0]);
  const [days, setDays] = useState("30");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setReports(await api.listReports(orgId));
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          await load(orgs[0].id);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load reports.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function generate() {
    if (organizations.length === 0) return;
    try {
      setError("");
      const parsedDays = Number.parseInt(days, 10);
      const report = await api.generateReport(
        organizations[0].id,
        reportType,
        Number.isNaN(parsedDays) ? undefined : parsedDays,
      );
      setReports([report, ...reports]);
      setNotice(`Report ${report.report_type} generated.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate the report.");
    }
  }

  async function exportCsv(reportId: string, reportTypeName: string) {
    if (organizations.length === 0) return;
    try {
      setError("");
      const csv = await api.exportReportCsv(organizations[0].id, reportId);
      const blob = new Blob([csv], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `report-${reportTypeName}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export the report.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Reports</h1>
      <p className="mt-2 text-slate-600">
        Daily summaries, weekly reports, and profit, inventory, agent activity, and automation
        reports, all computed from stored data only. Sections with no data are marked unavailable
        in the summary, never filled with invented figures. Scheduled reports run through Celery
        tasks; the schedule itself is a deployment setting.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}

      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
        <select className="rounded border px-2 py-1" value={reportType} onChange={(event) => setReportType(event.target.value)}>
          {REPORT_TYPES.map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1">
          Days
          <input
            className="w-20 rounded border px-2 py-1"
            value={days}
            onChange={(event) => setDays(event.target.value)}
          />
        </label>
        <button className="rounded bg-brand-600 px-3 py-1 text-white" onClick={generate}>
          Generate report
        </button>
      </div>

      {reports.length === 0 ? (
        <p className="mt-4 text-sm text-slate-600">No reports yet.</p>
      ) : (
        <ul className="mt-4 space-y-4">
          {reports.map((report) => (
            <li key={report.id} className="rounded border p-4">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="font-medium">
                    {report.report_type}{" "}
                    <span className="text-xs font-normal text-slate-500">
                      ({report.status}, {report.created_at})
                    </span>
                  </p>
                  <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
                    {JSON.stringify(report.summary, null, 2)}
                  </pre>
                </div>
                <button
                  className="shrink-0 rounded border px-2 py-1 text-sm"
                  onClick={() => exportCsv(report.id, report.report_type)}
                >
                  Export CSV
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
