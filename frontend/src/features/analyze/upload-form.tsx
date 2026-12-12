"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Alert, Progress } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { useGuestSession } from "@/features/guest/use-guest-session";
import {
  ApiClientError,
  createManualResume,
  startResumeParse,
  uploadResumePdf,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function UploadForm() {
  const router = useRouter();
  const { token, loading: sessionLoading, error: sessionError } = useGuestSession();

  const [file, setFile] = useState<File | null>(null);
  const [resumeTitle, setResumeTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Manual CV fallback state
  const [manualTitle, setManualTitle] = useState("");
  const [manualHeadline, setManualHeadline] = useState("");
  const [manualSummary, setManualSummary] = useState("");
  const [manualSkills, setManualSkills] = useState("");
  const [manualSubmitting, setManualSubmitting] = useState(false);

  async function handlePdfSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setErrorMsg("Silakan pilih berkas PDF CV terlebih dahulu.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    setProgress(25);
    try {
      const uploaded = await uploadResumePdf(file, resumeTitle);
      setProgress(65);
      const parseTask = await startResumeParse(uploaded.resume_id);
      setProgress(100);
      router.push(`/analyze/${uploaded.resume_id}/review?taskId=${parseTask.task_id}`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(id.errors[err.code] ?? err.message);
      } else {
        setErrorMsg(id.errors.GENERIC);
      }
      setProgress(0);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    setManualSubmitting(true);
    setErrorMsg(null);
    try {
      const parsedSkills = manualSkills
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
        .map((name) => ({ name, confidence: 1.0 }));

      const created = await createManualResume(manualTitle || "CV Manual", {
        headline: manualHeadline || undefined,
        summary: manualSummary || undefined,
        skills: parsedSkills,
        experiences: [],
        educations: [],
        languages: [],
        certifications: [],
        projects: [],
        low_confidence_fields: [],
        extraction_warnings: [],
      });
      router.push(`/analyze/${created.resume_id}/review`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(id.errors[err.code] ?? err.message);
      } else {
        setErrorMsg(id.errors.GENERIC);
      }
    } finally {
      setManualSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{id.analyze.title}</h1>
          <p className="text-sm text-muted-foreground">{id.analyze.subtitle}</p>
        </div>
        {sessionLoading ? (
          <Badge variant="secondary">{id.home.ctaCheckingSession}</Badge>
        ) : token ? (
          <Badge>{id.home.guestBadge}</Badge>
        ) : null}
      </div>

      {(sessionError || errorMsg) && (
        <Alert variant="destructive">{errorMsg ?? sessionError}</Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle>{id.analyze.uploadLabel}</CardTitle>
          <CardDescription>{id.analyze.uploadHint}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handlePdfSubmit} className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium" htmlFor="cv-title">
                Judul CV (opsional)
              </label>
              <Input
                id="cv-title"
                placeholder="Misal: CV Backend Engineer 2026"
                value={resumeTitle}
                onChange={(e) => setResumeTitle(e.target.value)}
                disabled={submitting}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium" htmlFor="cv-file">
                Berkas PDF
              </label>
              <Input
                id="cv-file"
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                disabled={submitting}
              />
            </div>

            {submitting && (
              <div className="space-y-1">
                <Progress value={progress} />
                <p className="text-xs text-muted-foreground">{id.analyze.uploading}</p>
              </div>
            )}

            <Button type="submit" disabled={submitting || sessionLoading}>
              {submitting ? id.analyze.uploading : id.analyze.uploadButton}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{id.analyze.manualFallbackTitle}</CardTitle>
          <CardDescription>{id.analyze.manualFallbackDesc}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleManualSubmit} className="space-y-4">
            <Input
              placeholder={id.analyze.manualTitlePlaceholder}
              value={manualTitle}
              onChange={(e) => setManualTitle(e.target.value)}
              disabled={manualSubmitting}
            />
            <Input
              placeholder="Target / Headline (contoh: Backend Engineer)"
              value={manualHeadline}
              onChange={(e) => setManualHeadline(e.target.value)}
              disabled={manualSubmitting}
            />
            <Textarea
              placeholder={id.analyze.manualSummaryPlaceholder}
              value={manualSummary}
              onChange={(e) => setManualSummary(e.target.value)}
              disabled={manualSubmitting}
            />
            <Input
              placeholder={id.analyze.manualSkillsPlaceholder}
              value={manualSkills}
              onChange={(e) => setManualSkills(e.target.value)}
              disabled={manualSubmitting}
            />
            <Button type="submit" variant="secondary" disabled={manualSubmitting || sessionLoading}>
              {id.analyze.manualButton}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
