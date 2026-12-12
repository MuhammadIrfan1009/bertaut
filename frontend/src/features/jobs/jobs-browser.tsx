"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiClientError, type JobListResponse, listJobs } from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function JobsBrowser() {
  const [q, setQ] = useState("");
  const [location, setLocation] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [employmentType, setEmploymentType] = useState("");
  const [includeStale, setIncludeStale] = useState(false);
  const [page, setPage] = useState(1);

  const [data, setData] = useState<JobListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchJobs = useCallback(async (targetPage: number) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await listJobs({
        q,
        location,
        work_mode: workMode,
        employment_type: employmentType,
        include_stale: includeStale,
        page: targetPage,
        limit: 10,
      });
      setData(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, [employmentType, includeStale, location, q, workMode]);

  useEffect(() => {
    void fetchJobs(page);
  }, [fetchJobs, page]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    void fetchJobs(1);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{id.jobs.title}</h1>
        <p className="text-sm text-muted-foreground">{id.jobs.subtitle}</p>
      </div>

      <Card>
        <CardContent className="pt-6">
          <form onSubmit={handleSearchSubmit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Input
              placeholder={id.jobs.searchPlaceholder}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <Input
              placeholder={id.jobs.locationPlaceholder}
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value)}
            >
              <option value="">Semua mode kerja</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">Onsite</option>
            </select>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={employmentType}
              onChange={(e) => setEmploymentType(e.target.value)}
            >
              <option value="">Semua tipe kerja</option>
              <option value="full-time">Full-time</option>
              <option value="internship">Internship</option>
              <option value="contract">Contract</option>
            </select>
            <Button type="submit" disabled={loading}>
              Cari Lowongan
            </Button>
          </form>

          <label className="mt-3 inline-flex items-center gap-2 text-xs text-muted-foreground">
            <input
              type="checkbox"
              checked={includeStale}
              onChange={(e) => {
                setIncludeStale(e.target.checked);
                setPage(1);
              }}
            />
            Tampilkan juga listing lama / kedaluwarsa
          </label>
        </CardContent>
      </Card>

      {data?.provider_status === "degraded" && (
        <Alert variant="warning">
          {data.provider_message ?? "Sebagian sumber lowongan sedang tidak tersedia; menampilkan data tersimpan."}
        </Alert>
      )}
      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}

      {loading ? (
        <p className="text-sm text-muted-foreground">Memuat daftar lowongan...</p>
      ) : !data || data.items.length === 0 ? (
        <Card>
          <CardContent className="space-y-3 pt-6">
            <p className="text-sm text-muted-foreground">{id.jobs.emptyState}</p>
            <Link href="/analyze">
              <Button variant="outline">Tempel Deskripsi Pekerjaan Secara Manual</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {data.items.map((job) => (
            <Card key={job.job_id}>
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="text-lg">
                      <Link href={`/jobs/${job.job_id}`} className="hover:underline">
                        {job.title}
                      </Link>
                    </CardTitle>
                    <CardDescription>
                      {job.company_name}
                      {job.location ? ` · ${job.location}` : ""}
                      {job.work_mode ? ` · ${job.work_mode}` : ""}
                      {job.employment_type ? ` · ${job.employment_type}` : ""}
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {job.is_stale && <Badge variant="warning">{id.jobs.staleBadge}</Badge>}
                    <Badge variant="outline">{job.provider.name}</Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-xs text-muted-foreground">
                  {job.salary_min || job.salary_max ? (
                    <span>
                      Gaji: {job.currency ?? "IDR"} {job.salary_min?.toLocaleString("id-ID") ?? "?"} –{" "}
                      {job.salary_max?.toLocaleString("id-ID") ?? "?"}
                    </span>
                  ) : (
                    <span>Gaji tidak dicantumkan oleh sumber</span>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link href={`/jobs/${job.job_id}`}>
                    <Button size="sm">Lihat Detail & Cek Cocok</Button>
                  </Link>
                  <a href={job.canonical_url} target="_blank" rel="noopener noreferrer">
                    <Button size="sm" variant="outline">
                      {id.jobs.applyOriginal}
                    </Button>
                  </a>
                </div>
              </CardContent>
            </Card>
          ))}

          <div className="flex items-center justify-between pt-2 text-sm">
            <span className="text-muted-foreground">
              Menampilkan halaman {data.page} · Total {data.total} lowongan
            </span>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Sebelumnya
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!data.has_next}
                onClick={() => setPage((p) => p + 1)}
              >
                Berikutnya
              </Button>
            </div>
          </div>
        </div>
      )}

      {(data?.external_search_links?.length ?? 0) > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Cari di Portal Eksternal (Link-out)</CardTitle>
            <CardDescription>
              Anda juga dapat membuka pencarian langsung di portal resmi lalu menempel JD ke bertaut.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {(data?.external_search_links ?? []).map((lk) => (
              <a key={lk.label} href={lk.url} target="_blank" rel="noopener noreferrer">
                <Button size="sm" variant="secondary">
                  {lk.label}
                </Button>
              </a>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
