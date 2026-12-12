"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert, Progress } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type AnalysisResultResponse,
  API_ORIGIN,
  ApiClientError,
  generateReport,
  getAnalysis,
  getReportDownloadLink,
  pollTaskUntilDone,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function AnalysisDashboard({ analysisId }: { analysisId: string }) {
  const [data, setData] = useState<AnalysisResultResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [reportLoading, setReportLoading] = useState(false);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);

  const loadAnalysis = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      let res = await getAnalysis(analysisId);
      let attempts = 0;
      while ((res.status === "queued" || res.status === "running") && attempts < 20) {
        await new Promise((r) => setTimeout(r, 700));
        res = await getAnalysis(analysisId);
        attempts++;
      }
      setData(res);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.status === 410 ? id.analysis.sessionExpired : err.message);
      } else {
        setErrorMsg(id.errors.GENERIC);
      }
    } finally {
      setLoading(false);
    }
  }, [analysisId]);

  useEffect(() => {
    void loadAnalysis();
  }, [loadAnalysis]);

  async function handleGenerateReport() {
    setReportLoading(true);
    setErrorMsg(null);
    try {
      const accepted = await generateReport(analysisId);
      await pollTaskUntilDone(accepted.task_id);
      const link = await getReportDownloadLink(accepted.report_id);
      setDownloadUrl(`${API_ORIGIN}${link.download_url}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setReportLoading(false);
    }
  }

  if (loading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Memuat hasil analisis...</CardTitle>
        </CardHeader>
        <CardContent>
          <Progress value={60} />
        </CardContent>
      </Card>
    );
  }

  if (errorMsg || !data) {
    return <Alert variant="destructive">{errorMsg ?? id.errors.GENERIC}</Alert>;
  }

  const jobTitle = String(data.job_snapshot?.title ?? "Posisi Target");
  const company = data.job_snapshot?.company ? String(data.job_snapshot.company) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{id.analysis.title}</h1>
          <p className="text-sm text-muted-foreground">
            {jobTitle}
            {company ? ` — ${company}` : ""} · Versi skor {data.score_version}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button onClick={handleGenerateReport} disabled={reportLoading}>
            {reportLoading ? id.analysis.generatingReport : id.analysis.downloadReportButton}
          </Button>
          {downloadUrl && (
            <a href={downloadUrl} target="_blank" rel="noopener noreferrer">
              <Button variant="outline">{id.analysis.downloadReady}</Button>
            </a>
          )}
        </div>
      </div>

      {/* 1. Summary / Score or Insufficient Info */}
      {data.insufficient_information ? (
        <Alert variant="warning">
          <p className="font-semibold">{id.analysis.insufficientTitle}</p>
          <p className="mt-1">{data.insufficient_reason}</p>
        </Alert>
      ) : (
        <Card>
          <CardHeader>
            <CardDescription>{id.analysis.scoreLabel}</CardDescription>
            <CardTitle className="text-4xl text-primary">{data.score}/100</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <div className="flex flex-wrap gap-4">
              <span>
                {id.analysis.confidenceLabel}: <strong>{Math.round(data.confidence * 100)}%</strong>
              </span>
              <span>
                {id.analysis.coverageLabel}: <strong>{Math.round(data.data_coverage * 100)}%</strong>
              </span>
            </div>
            <p className="text-xs">{id.brand.disclaimer}</p>
          </CardContent>
        </Card>
      )}

      {/* 2. Dimensions */}
      <Card>
        <CardHeader>
          <CardTitle>{id.analysis.dimensionsTitle}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          {(data.dimensions ?? []).map((dim) => (
            <div key={dim.name} className="space-y-2 rounded-md border p-4">
              <div className="flex items-center justify-between">
                <span className="font-medium capitalize">{dim.name.replace(/_/g, " ")}</span>
                <Badge variant="secondary">
                  Bobot {Math.round(dim.weight * 100)}% ·{" "}
                  {dim.score !== null ? `${dim.score}/100` : "-"}
                </Badge>
              </div>
              {dim.score !== null && <Progress value={dim.score} />}
              <p className="text-xs text-muted-foreground">{dim.explanation}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* 3. Findings */}
      <Card>
        <CardHeader>
          <CardTitle>{id.analysis.findingsTitle}</CardTitle>
          <CardDescription>{id.analysis.notFoundCaveat}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {(
            ["matched", "partial", "not_found_in_resume", "unclear"] as const
          ).map((statusKey) => {
            const list = data.findings?.[statusKey] ?? [];
            if (list.length === 0) return null;
            return (
              <div key={statusKey} className="space-y-2">
                <h4 className="text-sm font-semibold">{id.analysis.findingsGroups[statusKey]}</h4>
                <ul className="space-y-2">
                  {list.map((f) => (
                    <li key={f.id} className="rounded-md border p-3 text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">{f.label}</span>
                        <Badge variant="outline">{f.finding_type}</Badge>
                      </div>
                      {f.evidence_text && (
                        <p className="mt-1 text-xs text-muted-foreground">{f.evidence_text}</p>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </CardContent>
      </Card>

      {/* 4. Keywords */}
      <Card>
        <CardHeader>
          <CardTitle>{id.analysis.keywordsTitle}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <h4 className="text-sm font-semibold">{id.analysis.requiredKeywords}</h4>
            <div className="flex flex-wrap gap-2">
              {(data.keywords?.required ?? []).map((kw, idx) => (
                <Badge
                  key={`${kw.keyword}-${idx}`}
                  variant={
                    kw.match_type === "exact"
                      ? "default"
                      : kw.match_type === "semantic"
                        ? "warning"
                        : "outline"
                  }
                >
                  {kw.canonical_name ?? kw.keyword} ({kw.match_type})
                </Badge>
              ))}
            </div>
          </div>
          <div className="space-y-2">
            <h4 className="text-sm font-semibold">{id.analysis.preferredKeywords}</h4>
            <div className="flex flex-wrap gap-2">
              {(data.keywords?.preferred ?? []).map((kw, idx) => (
                <Badge
                  key={`${kw.keyword}-${idx}`}
                  variant={
                    kw.match_type === "exact"
                      ? "default"
                      : kw.match_type === "semantic"
                        ? "warning"
                        : "outline"
                  }
                >
                  {kw.canonical_name ?? kw.keyword} ({kw.match_type})
                </Badge>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 5. Recommendations */}
      <Card>
        <CardHeader>
          <CardTitle>{id.analysis.recommendationsTitle}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {(data.recommendations ?? []).map((rec) => (
            <div key={rec.id} className="space-y-1.5 rounded-md border p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{rec.title}</span>
                <Badge variant={rec.requires_user_confirmation ? "warning" : "secondary"}>
                  {rec.requires_user_confirmation
                    ? id.analysis.newClaimBadge
                    : id.analysis.wordingBadge}
                </Badge>
              </div>
              <p className="text-sm">{rec.suggestion}</p>
              <p className="text-xs text-muted-foreground">Bukti sumber: {rec.source_evidence}</p>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
