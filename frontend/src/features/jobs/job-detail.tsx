"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiClientError,
  createApplication,
  getJobDetail,
  getStoredUserToken,
  type JobDetailOut,
  matchJobWithResume,
  pollTaskUntilDone,
  saveJob,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function JobDetailView({ jobId }: { jobId: string }) {
  const router = useRouter();
  const [job, setJob] = useState<JobDetailOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [matching, setMatching] = useState(false);
  const [saved, setSaved] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await getJobDetail(jobId);
      setJob(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleMatch() {
    setMatching(true);
    setErrorMsg(null);
    try {
      const accepted = await matchJobWithResume(jobId, { locale: "id-ID" });
      await pollTaskUntilDone(accepted.task_id);
      router.push(`/analysis/${accepted.analysis_id}`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg(id.errors.GENERIC);
      }
    } finally {
      setMatching(false);
    }
  }

  async function handleSave() {
    if (!getStoredUserToken()) {
      router.push("/login");
      return;
    }
    setErrorMsg(null);
    try {
      await saveJob(jobId);
      setSaved(true);
      setInfoMsg("Lowongan disimpan ke Workspace Anda.");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleTrack() {
    if (!getStoredUserToken()) {
      router.push("/login");
      return;
    }
    setErrorMsg(null);
    try {
      await createApplication({ job_id: jobId, status: "Interested" });
      setInfoMsg("Ditambahkan ke Application Tracker dengan status Interested.");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">Memuat detail lowongan...</p>;
  if (!job) return <Alert variant="destructive">{errorMsg ?? "Lowongan tidak ditemukan."}</Alert>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/jobs" className="text-xs text-muted-foreground hover:underline">
            ← Kembali ke Discover Jobs
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{job.title}</h1>
          <p className="text-sm text-muted-foreground">
            {job.company_name}
            {job.location ? ` · ${job.location}` : ""}
            {job.work_mode ? ` · ${job.work_mode}` : ""}
            {job.employment_type ? ` · ${job.employment_type}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {job.is_stale && <Badge variant="warning">{id.jobs.staleBadge}</Badge>}
          <Badge variant="outline">Sumber: {job.provider.name}</Badge>
        </div>
      </div>

      {errorMsg && (
        <Alert variant="destructive">
          <p>{errorMsg}</p>
          {errorMsg.includes("Belum ada CV") && (
            <Link href="/analyze" className="mt-2 inline-block underline">
              Unggah atau buat CV dulu di sini →
            </Link>
          )}
        </Alert>
      )}
      {infoMsg && <Alert>{infoMsg}</Alert>}

      <div className="flex flex-wrap gap-2">
        <Button onClick={handleMatch} disabled={matching}>
          {matching ? "Menghitung kecocokan..." : id.jobs.matchButton}
        </Button>
        <Button variant="secondary" onClick={handleSave} disabled={saved}>
          {saved ? id.jobs.savedDone : id.jobs.saveButton}
        </Button>
        <Button variant="outline" onClick={handleTrack}>
          {id.jobs.trackButton}
        </Button>
        <a href={job.canonical_url} target="_blank" rel="noopener noreferrer">
          <Button variant="outline">{id.jobs.applyOriginal}</Button>
        </a>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Deskripsi Pekerjaan</CardTitle>
          <CardDescription>
            Diambil pada {new Date(job.fetched_at).toLocaleString("id-ID")} · Terakhir terlihat{" "}
            {new Date(job.last_seen_at).toLocaleString("id-ID")}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
            {job.description_text}
          </pre>

          {(job.requirements?.length ?? 0) > 0 && (
            <div className="space-y-2 border-t pt-4">
              <h4 className="text-sm font-semibold">Persyaratan Terdeteksi</h4>
              <div className="flex flex-wrap gap-2">
                {(job.requirements ?? []).map((req, idx) => (
                  <Badge
                    key={`${req.text}-${idx}`}
                    variant={req.importance === "required" ? "default" : "secondary"}
                  >
                    {req.text} ({req.importance})
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
