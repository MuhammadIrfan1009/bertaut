"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Alert, Progress } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import {
  ApiClientError,
  createAnalysis,
  getResume,
  pollTaskUntilDone,
  type ResumeMetadataResponse,
  startResumeParse,
  type StructuredResumeContent,
  updateResumeVersion,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function ReviewWorkspace({ resumeId }: { resumeId: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialTaskId = searchParams.get("taskId");

  const [resume, setResume] = useState<ResumeMetadataResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [parseProgress, setParseProgress] = useState(15);
  const [parseError, setParseError] = useState<string | null>(null);

  // Editable CV state
  const [headline, setHeadline] = useState("");
  const [summary, setSummary] = useState("");
  const [skillsCsv, setSkillsCsv] = useState("");
  const [experiencesText, setExperiencesText] = useState("");
  const [educationsText, setEducationsText] = useState("");
  const [savingVersion, setSavingVersion] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  // Job Description input state
  const [jdTitle, setJdTitle] = useState("");
  const [jdCompany, setJdCompany] = useState("");
  const [jdDescription, setJdDescription] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const hydrateFromResume = useCallback((data: ResumeMetadataResponse) => {
    setResume(data);
    const content = data.active_version?.structured_content;
    if (content) {
      setHeadline(content.headline ?? "");
      setSummary(content.summary ?? "");
      setSkillsCsv((content.skills ?? []).map((s) => s.name).join(", "));
      setExperiencesText(
        (content.experiences ?? [])
          .map((e) => {
            const header = `${e.role_title}${e.company ? ` - ${e.company}` : ""}`;
            const dates =
              e.start_date || e.end_date
                ? ` (${e.start_date ?? ""} - ${e.is_current ? "Sekarang" : (e.end_date ?? "")})`
                : "";
            return `${header}${dates}:\n${e.description}`;
          })
          .join("\n\n")
      );
      setEducationsText(
        (content.educations ?? [])
          .map((ed) => {
            const main = `${ed.institution}${ed.degree ? ` — ${ed.degree}` : ""}`;
            const dates =
              ed.start_date || ed.end_date
                ? ` (${ed.start_date ?? ""} - ${ed.end_date ?? ""})`
                : "";
            return `${main}${dates}`;
          })
          .join("\n")
      );
    }
  }, []);

  const loadAndEnsureParsed = useCallback(async () => {
    setLoading(true);
    setParseError(null);
    try {
      let data = await getResume(resumeId);
      if (data.parse_status === "uploaded") {
        const task = await startResumeParse(resumeId);
        const done = await pollTaskUntilDone(task.task_id, {
          onTick: (t) => setParseProgress(t.progress),
        });
        if (done.status === "failed") {
          setParseError(
            done.error ? (id.errors[done.error.code] ?? done.error.message) : id.review.parsingFailed
          );
        }
        data = await getResume(resumeId);
      } else if (data.parse_status === "queued" || data.parse_status === "parsing") {
        if (initialTaskId) {
          const done = await pollTaskUntilDone(initialTaskId, {
            onTick: (t) => setParseProgress(t.progress),
          });
          if (done.status === "failed") {
            setParseError(
              done.error ? (id.errors[done.error.code] ?? done.error.message) : id.review.parsingFailed
            );
          }
        } else {
          for (let i = 0; i < 15; i++) {
            await new Promise((r) => setTimeout(r, 600));
            data = await getResume(resumeId);
            if (data.parse_status === "parsed" || data.parse_status === "failed") break;
          }
        }
        data = await getResume(resumeId);
      } else if (data.parse_status === "failed") {
        setParseError(id.review.parsingFailed);
      }
      hydrateFromResume(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setParseError(id.errors[err.code] ?? err.message);
      } else {
        setParseError(id.errors.GENERIC);
      }
    } finally {
      setLoading(false);
    }
  }, [hydrateFromResume, initialTaskId, resumeId]);

  useEffect(() => {
    void loadAndEnsureParsed();
  }, [loadAndEnsureParsed]);

  function buildEditedContent(): StructuredResumeContent {
    const existing = resume?.active_version?.structured_content;
    const skills = skillsCsv
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((name) => ({ name, confidence: 1.0 }));

    const experiences =
      experiencesText.trim().length > 0
        ? experiencesText
            .split(/\n{2,}/)
            .map((block) => block.trim())
            .filter(Boolean)
            .map((block) => {
              const [firstLine, ...rest] = block.split(":");
              const [roleTitle, company] = firstLine.split(" - ");
              return {
                role_title: (roleTitle ?? "").trim(),
                company: (company ?? "").trim(),
                description: rest.join(":").trim() || block,
                achievements: [],
                is_current: false,
                confidence: 1.0,
              };
            })
        : existing?.experiences ?? [];

    const educations =
      educationsText.trim().length > 0
        ? educationsText
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean)
            .map((line) => {
              const [inst, deg] = line.split("—");
              return {
                institution: (inst ?? "").trim(),
                degree: deg ? deg.trim() : null,
                confidence: 1.0,
              };
            })
        : existing?.educations ?? [];

    return {
      headline: headline || null,
      summary: summary || null,
      location: existing?.location ?? null,
      languages: existing?.languages ?? [],
      certifications: existing?.certifications ?? [],
      projects: existing?.projects ?? [],
      experiences,
      educations,
      skills,
      low_confidence_fields: [],
      extraction_warnings: [],
    };
  }

  async function handleSaveCorrection() {
    if (!resume?.active_version_id) return;
    setSavingVersion(true);
    setSavedMsg(null);
    setActionError(null);
    try {
      const updated = await updateResumeVersion(resume.active_version_id, {
        title: resume.title,
        structured_content: buildEditedContent(),
      });
      const refreshed = await getResume(resumeId);
      hydrateFromResume(refreshed);
      setSavedMsg(`${id.review.savedNotice} (v${updated.version_no})`);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setSavingVersion(false);
    }
  }

  async function handleRunAnalysis(e: React.FormEvent) {
    e.preventDefault();
    if (!resume?.active_version_id) {
      setActionError("Versi CV belum tersedia. Simpan atau lengkapi CV terlebih dahulu.");
      return;
    }
    if (!jdTitle.trim() || jdDescription.trim().length < 10) {
      setActionError("Mohon isi judul posisi dan deskripsi pekerjaan.");
      return;
    }
    setAnalyzing(true);
    setActionError(null);
    try {
      const accepted = await createAnalysis({
        resume_version_id: resume.active_version_id,
        job: {
          source: "pasted_jd",
          title: jdTitle.trim(),
          company: jdCompany.trim() || undefined,
          description: jdDescription.trim(),
        },
        locale: "id-ID",
      });
      await pollTaskUntilDone(accepted.task_id);
      router.push(`/analysis/${accepted.analysis_id}`);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setAnalyzing(false);
    }
  }

  if (loading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{id.review.parsingInProgress}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Progress value={parseProgress} />
          <p className="text-xs text-muted-foreground">{parseProgress}%</p>
        </CardContent>
      </Card>
    );
  }

  const lowConf = resume?.active_version?.structured_content?.low_confidence_fields ?? [];
  const rawPlainText = resume?.active_version?.plain_text ?? "";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{id.review.title}</h1>
          <p className="text-sm text-muted-foreground">{id.review.subtitle}</p>
        </div>
        {resume?.active_version && (
          <Badge variant="outline">
            Versi v{resume.active_version.version_no} ({resume.active_version.source_type})
          </Badge>
        )}
      </div>

      {parseError && <Alert variant="warning">{parseError}</Alert>}
      {actionError && <Alert variant="destructive">{actionError}</Alert>}
      {savedMsg && <Alert>{savedMsg}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle>Struktur CV Terbaca</CardTitle>
          <CardDescription>
            Perubahan akan disimpan sebagai versi baru tanpa menimpa riwayat versi sebelumnya.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-sm font-medium">Headline / Peran</label>
            <Input value={headline} onChange={(e) => setHeadline(e.target.value)} />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center gap-2">
              <label className="text-sm font-medium">Ringkasan (Summary)</label>
              {lowConf.includes("summary") && (
                <Badge variant="warning">{id.review.lowConfidenceBadge}</Badge>
              )}
            </div>
            <Textarea value={summary} onChange={(e) => setSummary(e.target.value)} />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center gap-2">
              <label className="text-sm font-medium">Skill (pisahkan koma)</label>
              {lowConf.includes("skills") && (
                <Badge variant="warning">{id.review.lowConfidenceBadge}</Badge>
              )}
            </div>
            <Input value={skillsCsv} onChange={(e) => setSkillsCsv(e.target.value)} />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center gap-2">
              <label className="text-sm font-medium">Pengalaman Kerja & Organisasi</label>
              {lowConf.includes("experiences") && (
                <Badge variant="warning">{id.review.lowConfidenceBadge}</Badge>
              )}
            </div>
            <Textarea
              className="min-h-[160px]"
              value={experiencesText}
              onChange={(e) => setExperiencesText(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-sm font-medium">Pendidikan (Education)</label>
            <Textarea
              className="min-h-[90px]"
              value={educationsText}
              onChange={(e) => setEducationsText(e.target.value)}
            />
          </div>

          {rawPlainText && (
            <details className="rounded-md border bg-muted/30 p-3 text-xs">
              <summary className="cursor-pointer font-medium">
                Lihat Teks Mentah Hasil Ekstraksi PDF ({rawPlainText.length} karakter)
              </summary>
              <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap font-sans text-muted-foreground">
                {rawPlainText}
              </pre>
            </details>
          )}

          <Button
            type="button"
            variant="secondary"
            onClick={handleSaveCorrection}
            disabled={savingVersion || !resume?.active_version_id}
          >
            {savingVersion ? id.review.savingCorrection : id.review.saveCorrectionButton}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{id.review.jdSectionTitle}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleRunAnalysis} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-sm font-medium">{id.review.jdTitleLabel}</label>
                <Input
                  placeholder={id.review.jdTitlePlaceholder}
                  value={jdTitle}
                  onChange={(e) => setJdTitle(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-sm font-medium">{id.review.jdCompanyLabel}</label>
                <Input
                  placeholder={id.review.jdCompanyPlaceholder}
                  value={jdCompany}
                  onChange={(e) => setJdCompany(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-sm font-medium">{id.review.jdTextLabel}</label>
              <Textarea
                className="min-h-[180px]"
                placeholder={id.review.jdTextPlaceholder}
                value={jdDescription}
                onChange={(e) => setJdDescription(e.target.value)}
                required
              />
            </div>

            <Button type="submit" disabled={analyzing || !resume?.active_version_id}>
              {analyzing ? id.review.runningAnalysis : id.review.runAnalysisButton}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
