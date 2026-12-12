"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import {
  ApiClientError,
  type ApplicationOut,
  type ApplicationStatus,
  createApplication,
  deleteApplication,
  getStoredUserToken,
  listApplications,
  updateApplication,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

const STATUSES: ApplicationStatus[] = [
  "Interested",
  "Preparing",
  "Applied",
  "Assessment",
  "Interview",
  "Offer",
  "Rejected",
];

export function ApplicationsTracker() {
  const [items, setItems] = useState<ApplicationOut[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [loggedIn, setLoggedIn] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [externalUrl, setExternalUrl] = useState("");
  const [notes, setNotes] = useState("");

  const load = useCallback(async () => {
    if (!getStoredUserToken()) {
      setLoggedIn(false);
      setLoading(false);
      return;
    }
    setLoggedIn(true);
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await listApplications(statusFilter || undefined);
      setItems(res.items);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await createApplication({
        company_snapshot: company,
        role_snapshot: role,
        external_url: externalUrl || undefined,
        notes: notes || undefined,
        status: "Interested",
      });
      setCompany("");
      setRole("");
      setExternalUrl("");
      setNotes("");
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleStatusChange(appId: string, nextStatus: ApplicationStatus) {
    setErrorMsg(null);
    try {
      await updateApplication(appId, { status: nextStatus });
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleDelete(appId: string) {
    setErrorMsg(null);
    try {
      await deleteApplication(appId);
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">Memuat tracker lamaran...</p>;

  if (!loggedIn) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{id.applications.title}</CardTitle>
          <CardDescription>Tracker lamaran tersedia untuk akun terdaftar.</CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/login">
            <Button>Masuk untuk Kelola Lamaran</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{id.applications.title}</h1>
        <p className="text-sm text-muted-foreground">{id.applications.subtitle}</p>
      </div>

      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Tambah Catatan Lamaran</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleAdd} className="grid gap-3 sm:grid-cols-2">
            <Input
              placeholder="Nama Perusahaan"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              required
            />
            <Input
              placeholder="Posisi (Role)"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              required
            />
            <Input
              placeholder="URL Lowongan (opsional)"
              value={externalUrl}
              onChange={(e) => setExternalUrl(e.target.value)}
            />
            <Textarea
              className="min-h-[40px]"
              placeholder="Catatan (opsional)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <div className="sm:col-span-2">
              <Button type="submit" size="sm">
                Simpan ke Tracker
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant={statusFilter === "" ? "default" : "outline"}
          onClick={() => setStatusFilter("")}
        >
          Semua
        </Button>
        {STATUSES.map((st) => (
          <Button
            key={st}
            size="sm"
            variant={statusFilter === st ? "default" : "outline"}
            onClick={() => setStatusFilter(st)}
          >
            {st}
          </Button>
        ))}
      </div>

      {items.length === 0 ? (
        <Alert>{id.applications.emptyState}</Alert>
      ) : (
        <div className="space-y-3">
          {items.map((app) => (
            <Card key={app.application_id}>
              <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-6">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{app.role_snapshot}</span>
                    <Badge>{app.status}</Badge>
                  </div>
                  <p className="text-sm text-muted-foreground">{app.company_snapshot}</p>
                  {app.notes && <p className="text-xs text-muted-foreground">{app.notes}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    className="h-9 rounded-md border border-input bg-background px-2 text-xs"
                    value={app.status}
                    onChange={(e) =>
                      handleStatusChange(app.application_id, e.target.value as ApplicationStatus)
                    }
                  >
                    {STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => handleDelete(app.application_id)}
                  >
                    Hapus
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
