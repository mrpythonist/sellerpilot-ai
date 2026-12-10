"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AppNotification,
  type NotificationPreferences,
  type Organization,
} from "@/lib/api";

export default function NotificationsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [preferences, setPreferences] = useState<NotificationPreferences | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string, onlyUnread: boolean) {
    const result = await api.listNotifications(orgId, onlyUnread);
    setNotifications(result.data);
    setUnreadCount(result.unread_count);
    setPreferences(await api.getNotificationPreferences(orgId));
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          await load(orgs[0].id, false);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load notifications.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function refresh() {
    if (organizations.length === 0) return;
    await load(organizations[0].id, unreadOnly);
  }

  async function markRead(notificationId: string) {
    if (organizations.length === 0) return;
    try {
      await api.markNotificationRead(organizations[0].id, notificationId);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark the notification read.");
    }
  }

  async function markAllRead() {
    if (organizations.length === 0) return;
    try {
      const result = await api.markAllNotificationsRead(organizations[0].id);
      setNotice(`${result.marked_read} notifications marked read.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark all notifications read.");
    }
  }

  async function toggleUnreadOnly() {
    if (organizations.length === 0) return;
    const next = !unreadOnly;
    setUnreadOnly(next);
    await load(organizations[0].id, next);
  }

  async function updatePreferences(updates: Partial<NotificationPreferences>) {
    if (organizations.length === 0 || !preferences) return;
    try {
      const updated = await api.updateNotificationPreferences(organizations[0].id, updates);
      setPreferences(updated);
      setNotice("Preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save preferences.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Notifications</h1>
      <p className="mt-2 text-slate-600">
        In-app notifications and email notifications. A delivery is shown as delivered only when
        its channel actually received it. In development, email goes to the dev outbox file, not
        to a real mailbox.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}

      <div className="mt-4 flex items-center gap-4 text-sm">
        <span>
          Unread: <strong>{unreadCount}</strong>
        </span>
        <button className="rounded border px-3 py-1" onClick={toggleUnreadOnly}>
          {unreadOnly ? "Show all" : "Show unread only"}
        </button>
        <button className="rounded border px-3 py-1" onClick={markAllRead}>
          Mark all read
        </button>
      </div>

      {notifications.length === 0 ? (
        <p className="mt-4 text-sm text-slate-600">No notifications yet.</p>
      ) : (
        <ul className="mt-4 space-y-4">
          {notifications.map((notification) => (
            <li key={notification.id} className="rounded border p-4">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="font-medium">
                    {notification.title}{" "}
                    <span className="text-xs font-normal text-slate-500">
                      ({notification.notification_type}, {notification.severity}, {notification.status})
                    </span>
                  </p>
                  <p className="mt-1 text-sm text-slate-600">{notification.body}</p>
                  <p className="mt-1 text-xs text-slate-500">{notification.created_at}</p>
                </div>
                {notification.status === "unread" ? (
                  <button className="shrink-0 rounded border px-2 py-1 text-sm" onClick={() => markRead(notification.id)}>
                    Mark read
                  </button>
                ) : null}
              </div>
              <div className="mt-2 text-xs text-slate-500">
                Deliveries:{" "}
                {notification.deliveries.length === 0
                  ? "none recorded"
                  : notification.deliveries
                      .map((delivery) => `${delivery.channel}: ${delivery.status}`)
                      .join(", ")}
              </div>
            </li>
          ))}
        </ul>
      )}

      <h2 className="mt-8 text-lg font-semibold">Notification preferences</h2>
      {preferences ? (
        <div className="mt-2 space-y-2 text-sm">
          {(
            [
              ["email_enabled", "Email notifications"],
              ["in_app_enabled", "In-app notifications"],
              ["daily_summary", "Daily summary"],
              ["weekly_report", "Weekly report"],
              ["critical_alerts", "Critical alerts"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={preferences[key]}
                onChange={(event) => updatePreferences({ [key]: event.target.checked })}
              />
              {label}
            </label>
          ))}
        </div>
      ) : (
        <p className="mt-2 text-sm text-slate-600">Create an organization first.</p>
      )}
    </div>
  );
}
