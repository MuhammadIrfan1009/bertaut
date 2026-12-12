"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import {
  ApiClientError,
  deleteAccountData,
  getStoredGuestToken,
  getStoredUserToken,
  getWorkspaceOverview,
  listSavedJobs,
  logoutAccount,
  type SavedJobOut,
  transferGuestData,
  updateCareerProfile,
  type WorkspaceOverviewResponse,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function WorkspaceView() {
  const router = useRouter();
  const [data, setData] = useState<WorkspaceOverviewResponse | null>(null);
  const [savedJobs, setSavedJobs] = useState<SavedJobOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const [headline, setHeadline] = useState("");
  const [summary, setSummary] = useState("");
  const [guestToken, setGuestToken] = useState<string | null>(null);
  const [guestTransferIds, setGuestTransferIds] = useState("");
  const [consentChecked, setConsentChecked] = useState(false);

  const load = useCallback(async () => {
    if (!getStoredUserToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const [ws, sj] = await Promise.all([getWorkspaceOverview(), listSavedJobs()]);
      setData(ws);
      setSavedJobs(sj.items);
      setHeadline(ws.career_profile.headline ?? "");
      setSummary(ws.career_profile.summary ?? "");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setGuestToken(getStoredGuestToken());
    void load();
  }, [load]);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await updateCareerProfile({ headline, summary });
      setInfoMsg("Profil karier berhasil diperbarui.");
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleTransferGuest(e: React.FormEvent) {
    e.preventDefault();
    if (!guestToken) return;
    setErrorMsg(null);
    try {
      const resumeIds = guestTransferIds
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await transferGuestData({
        guest_session_token: guestToken,
        consent_confirmed: consentChecked,
        resume_ids: resumeIds,
        analysis_ids: [],
      });
      setInfoMsg(
        `Berhasil memindahkan ${res.transferred_resume_ids.length} resume ke akun Anda.`
      );
      await load();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleDeleteAccount() {
    if (!window.confirm("Yakin hapus akun dan seluruh data CV/analisis secara permanen?")) return;
    try {
      await deleteAccountData();
      router.push("/");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">Memuat Workspace...</p>;

  if (!data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{id.workspace.title}</CardTitle>
          <CardDescription>{id.workspace.loginRequired}</CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/login">
            <Button>Masuk atau Daftar Akun</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {id.workspace.title} — {data.user.display_name}
          </h1>
          <p className="text-sm text-muted-foreground">{data.user.email}</p>
        </div>
        <div className="flex gap-2">
          <Link href="/analyze">
            <Button size="sm">Unggah CV Baru</Button>
          </Link>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              logoutAccount();
              router.push("/login");
            }}
          >
            Keluar
          </Button>
        </div>
      </div>

      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}
      {infoMsg && <Alert>{infoMsg}</Alert>}

      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>CV Tersimpan</CardDescription>
            <CardTitle>{data.resumes.length}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Riwayat Analisis</CardDescription>
            <CardTitle>{data.analyses.length}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Saved Jobs</CardDescription>
            <CardTitle>{data.saved_jobs_count}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Lamaran Dilacak</CardDescription>
            <CardTitle>{data.applications_count}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Profil Karier</CardTitle>
          <CardDescription>Tahap karier: {data.career_profile.career_stage}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveProfile} className="space-y-3">
            <Input
              placeholder="Headline karier (mis. Backend Engineer)"
              value={headline}
              onChange={(e) => setHeadline(e.target.value)}
            />
            <Textarea
              placeholder="Ringkasan profil..."
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
            <Button type="submit" size="sm" variant="secondary">
              Simpan Profil
            </Button>
          </form>
        </CardContent>
      </Card>

      {guestToken && (
        <Card>
          <CardHeader>
            <CardTitle>Pindahkan Data dari Sesi Tamu</CardTitle>
            <CardDescription>
              Pemindahan data bersifat opsional dan memerlukan persetujuan eksplisit Anda.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleTransferGuest} className="space-y-3">
              <Input
                placeholder="ID Resume tamu (pisahkan koma) yang ingin dipindahkan"
                value={guestTransferIds}
                onChange={(e) => setGuestTransferIds(e.target.value)}
              />
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={consentChecked}
                  onChange={(e) => setConsentChecked(e.target.checked)}
                />
                Saya menyetujui pemindahan data sesi tamu terpilih ke akun saya.
              </label>
              <Button type="submit" size="sm">
                Pindahkan Data Terpilih
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Resume Tersimpan</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.resumes.length === 0 ? (
              <p className="text-sm text-muted-foreground">Belum ada resume tersimpan.</p>
            ) : (
              data.resumes.map((r) => (
                <div key={r.resume_id} className="flex items-center justify-between rounded border p-3 text-sm">
                  <div>
                    <p className="font-medium">{r.title}</p>
                    <p className="text-xs text-muted-foreground">Status: {r.parse_status}</p>
                  </div>
                  <Link href={`/analyze/${r.resume_id}/review`}>
                    <Button size="sm" variant="outline">
                      Buka
                    </Button>
                  </Link>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Riwayat Analisis & Saved Jobs</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.analyses.map((a) => (
              <div key={a.analysis_id} className="flex items-center justify-between rounded border p-3 text-sm">
                <div>
                  <p className="font-medium">{String(a.job_snapshot?.title ?? "Analisis")}</p>
                  <Badge variant="outline">
                    {a.insufficient_information ? "Info minim" : `Skor ${a.score ?? "-"}/100`}
                  </Badge>
                </div>
                <Link href={`/analysis/${a.analysis_id}`}>
                  <Button size="sm" variant="outline">
                    Hasil
                  </Button>
                </Link>
              </div>
            ))}
            {savedJobs.map((sj) => (
              <div key={sj.saved_job_id} className="flex items-center justify-between rounded border p-3 text-sm">
                <div>
                  <p className="font-medium">{sj.title}</p>
                  <p className="text-xs text-muted-foreground">{sj.company_name}</p>
                </div>
                <Link href={`/jobs/${sj.job_id}`}>
                  <Button size="sm" variant="outline">
                    Detail
                  </Button>
                </Link>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-destructive">Kontrol Privasi</CardTitle>
          <CardDescription>
            Penghapusan akun akan menghapus seluruh berkas CV, analisis, laporan, dan lamaran secara permanen.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="destructive" size="sm" onClick={handleDeleteAccount}>
            {id.workspace.deleteAccount}
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
