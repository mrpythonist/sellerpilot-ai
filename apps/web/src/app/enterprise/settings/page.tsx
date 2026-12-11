"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type Organization,
  type OrganizationSettings,
} from "@/lib/api";

const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export default function OrganizationSettingsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [settings, setSettings] = useState<OrganizationSettings | null>(null);
  const [currency, setCurrency] = useState("");
  const [timezone, setTimezone] = useState("");
  const [language, setLanguage] = useState("");
  const [supportEmail, setSupportEmail] = useState("");
  const [notificationEmail, setNotificationEmail] = useState("");
  const [weeklyReportDay, setWeeklyReportDay] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  function fillForm(row: OrganizationSettings) {
    setCurrency(row.default_currency_code ?? "");
    setTimezone(row.default_timezone ?? "");
    setLanguage(row.default_language ?? "");
    setSupportEmail(row.support_email ?? "");
    setNotificationEmail(row.notification_email ?? "");
    setWeeklyReportDay(row.weekly_report_day ?? "");
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          const row = await api.getOrganizationSettings(orgs[0].id);
          setSettings(row);
          fillForm(row);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load organization settings.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function save() {
    if (organizations.length === 0) return;
    setError("");
    setNotice("");
    try {
      const patch: Record<string, unknown> = {};
      if (currency.trim()) patch.default_currency_code = currency.trim();
      if (timezone.trim()) patch.default_timezone = timezone.trim();
      if (language.trim()) patch.default_language = language.trim();
      if (supportEmail.trim()) patch.support_email = supportEmail.trim();
      if (notificationEmail.trim()) patch.notification_email = notificationEmail.trim();
      if (weeklyReportDay) patch.weekly_report_day = weeklyReportDay;
      const updated = await api.updateOrganizationSettings(organizations[0].id, patch);
      setSettings(updated);
      fillForm(updated);
      setNotice("Settings saved. Blank fields were left unchanged.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings.");
    }
  }

  if (loading) return <main className="p-8">Loading organization settings...</main>;

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Organization settings</h1>
      <p className="mt-2 text-sm text-gray-600">
        Default currency, timezone, language, contact emails, and the weekly report
        day for the first organization. Saving needs an admin role. All values come
        from stored data.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {notice && <p className="mt-4 text-green-700">{notice}</p>}
      {organizations.length === 0 && (
        <p className="mt-4">No organization yet. Create one from the dashboard first.</p>
      )}
      {settings && (
        <div className="mt-6 max-w-xl space-y-4">
          <label className="block">
            <span className="text-sm text-gray-600">Default currency code</span>
            <input
              className="mt-1 w-full border px-2 py-1"
              placeholder="USD"
              value={currency}
              onChange={(event) => setCurrency(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">Default timezone</span>
            <input
              className="mt-1 w-full border px-2 py-1"
              placeholder="UTC"
              value={timezone}
              onChange={(event) => setTimezone(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">Default language</span>
            <input
              className="mt-1 w-full border px-2 py-1"
              placeholder="en"
              value={language}
              onChange={(event) => setLanguage(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">Support email</span>
            <input
              className="mt-1 w-full border px-2 py-1"
              placeholder="support@example.com"
              value={supportEmail}
              onChange={(event) => setSupportEmail(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">Notification email</span>
            <input
              className="mt-1 w-full border px-2 py-1"
              placeholder="alerts@example.com"
              value={notificationEmail}
              onChange={(event) => setNotificationEmail(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">Weekly report day</span>
            <select
              className="mt-1 w-full border px-2 py-1"
              value={weeklyReportDay}
              onChange={(event) => setWeeklyReportDay(event.target.value)}
            >
              <option value="">Not set</option>
              {WEEKDAYS.map((day) => (
                <option key={day} value={day}>
                  {day}
                </option>
              ))}
            </select>
          </label>
          <button className="border px-3 py-1" onClick={save}>
            Save settings
          </button>
          <p className="text-sm text-gray-600">
            Last updated: {settings.updated_at}.
          </p>
        </div>
      )}
    </main>
  );
}
