"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import {
  API_ORIGIN,
  ApiClientError,
  type CVDocumentOut,
  type CVOptimizeDiffItem,
  type CVStructuredContent,
  type CVTemplateOut,
  exportCvDocument,
  getCvDocument,
  getCvExportDownloadLink,
  listCvTemplates,
  optimizeCvDocument,
  pollTaskUntilDone,
  tailorCvDocument,
  updateCvDocument,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function StudioEditor({ documentId }: { documentId: string }) {
  const router = useRouter();
  const [doc, setDoc] = useState<CVDocumentOut | null>(null);
  const [templates, setTemplates] = useState<CVTemplateOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Editable state
  const [title, setTitle] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [location, setLocation] = useState("");
  const [headline, setHeadline] = useState("");
  const [summary, setSummary] = useState("");
  const [skillsCsv, setSkillsCsv] = useState("");
  const [sectionOrder, setSectionOrder] = useState<string[]>([]);
  const [contentSnapshot, setContentSnapshot] = useState<CVStructuredContent | null>(null);

  // Optimize & Export
  const [targetJobTitle, setTargetJobTitle] = useState("");
  const [targetJobDesc, setTargetJobDesc] = useState("");
  const [suggestions, setSuggestions] = useState<CVOptimizeDiffItem[]>([]);
  const [optimizing, setOptimizing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);
  const [overflowWarnings, setOverflowWarnings] = useState<string[]>([]);

  const hydrate = useCallback((loaded: CVDocumentOut) => {
    setDoc(loaded);
    setTitle(loaded.title);
    setTemplateId(loaded.template_id ?? "");
    const c = loaded.content;
    setContentSnapshot(c);
    setFullName(c.contact?.full_name ?? "");
    setEmail(c.contact?.email ?? "");
    setLocation(c.contact?.location ?? "");
    setHeadline(c.headline ?? "");
    setSummary(c.summary ?? "");
    setSkillsCsv((c.skills ?? []).join(", "));
    setSectionOrder(c.section_order ?? ["summary", "skills", "experience", "education"]);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [loadedDoc, tplRes] = await Promise.all([
        getCvDocument(documentId),
        listCvTemplates(),
      ]);
      hydrate(loadedDoc);
      setTemplates(tplRes.items);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, [documentId, hydrate]);

  useEffect(() => {
    void load();
  }, [load]);

  function buildUpdatedContent(): CVStructuredContent {
    const base = contentSnapshot ?? {
      contact: { full_name: "" },
      headline: "",
      summary: "",
      skills: [],
      experience: [],
      education: [],
      projects: [],
      certifications: [],
      languages: [],
      awards: [],
      links: [],
      section_order: sectionOrder,
    };
    return {
      ...base,
      contact: {
        ...base.contact,
        full_name: fullName,
        email: email || null,
        location: location || null,
      },
      headline,
      summary,
      skills: skillsCsv
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      section_order: sectionOrder,
    };
  }

  function moveSection(index: number, dir: -1 | 1) {
    const target = index + dir;
    if (target < 0 || target >= sectionOrder.length) return;
    const copy = [...sectionOrder];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    setSectionOrder(copy);
  }

  async function handleSave() {
    setSaving(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      const updated = await updateCvDocument(documentId, {
        title,
        template_id: templateId || undefined,
        content: buildUpdatedContent(),
      });
      hydrate(updated);
      setDownloadUrl(null);
      setInfoMsg(`Perubahan tersimpan (v${updated.version_no}).`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setSaving(false);
    }
  }

  async function handleTailorCopy() {
    setErrorMsg(null);
    try {
      const copy = await tailorCvDocument(documentId, {
        title: targetJobTitle ? `${title} — ${targetJobTitle}` : `${title} (Tailored)`,
      });
      router.push(`/studio/${copy.document_id}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    }
  }

  async function handleOptimize(e: React.FormEvent) {
    e.preventDefault();
    setOptimizing(true);
    setErrorMsg(null);
    try {
      const res = await optimizeCvDocument(documentId, {
        job_title: targetJobTitle || undefined,
        job_description: targetJobDesc || undefined,
      });
      setSuggestions(res.suggestions);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setOptimizing(false);
    }
  }

  function applySuggestion(item: CVOptimizeDiffItem) {
    if (item.section === "summary") {
      setSummary(item.after_text);
    } else if (item.section === "skills") {
      setSkillsCsv(item.after_text);
    }
    setSuggestions((prev) => prev.filter((s) => s.id !== item.id));
    setInfoMsg(
      `Saran "${item.title}" diterapkan ke draft editor. Klik Simpan Perubahan untuk menyimpan versi baru.`
    );
  }

  async function handleExportPdf() {
    setExporting(true);
    setErrorMsg(null);
    try {
      const accepted = await exportCvDocument(documentId);
      setOverflowWarnings(accepted.overflow_warnings ?? []);
      await pollTaskUntilDone(accepted.task_id);
      const dl = await getCvExportDownloadLink(documentId);
      setOverflowWarnings(dl.overflow_warnings ?? []);
      setDownloadUrl(`${API_ORIGIN}${dl.download_url}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setExporting(false);
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">Memuat CV Studio...</p>;
  if (!doc) return <Alert variant="destructive">{errorMsg ?? "Dokumen CV tidak ditemukan."}</Alert>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{doc.title}</h1>
          <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
            <Badge variant="outline">v{doc.version_no}</Badge>
            <Badge variant="secondary">{doc.status}</Badge>
            <span>Template: {doc.template_slug ?? "default"}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={handleSave} disabled={saving}>
            {saving ? "Menyimpan..." : "Simpan Perubahan"}
          </Button>
          <Button variant="secondary" onClick={handleTailorCopy}>
            {id.studio.tailorButton}
          </Button>
          <Button variant="outline" onClick={handleExportPdf} disabled={exporting}>
            {exporting ? "Menyiapkan PDF..." : id.studio.exportButton}
          </Button>
          {downloadUrl && (
            <a href={downloadUrl} target="_blank" rel="noopener noreferrer">
              <Button>Unduh PDF</Button>
            </a>
          )}
        </div>
      </div>

      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}
      {infoMsg && <Alert>{infoMsg}</Alert>}
      {overflowWarnings.length > 0 && (
        <Alert variant="warning">
          <p className="font-semibold">Peringatan Tata Letak PDF</p>
          <ul className="mt-1 list-disc pl-5">
            {overflowWarnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Left: Structured Editor */}
        <Card>
          <CardHeader>
            <CardTitle>Editor Terstruktur</CardTitle>
            <CardDescription>Template hanya mengatur tampilan; konten tetap terstruktur.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Judul Dokumen" />
              <select
                className="h-10 rounded-md border border-input bg-background px-3 text-sm"
                value={templateId}
                onChange={(e) => setTemplateId(e.target.value)}
              >
                {templates.map((t) => (
                  <option key={t.template_id} value={t.template_id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Nama Lengkap" />
              <Input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" />
              <Input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Lokasi" />
            </div>

            <Input value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="Headline / Peran" />
            <Textarea value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Ringkasan profil..." />
            <Input
              value={skillsCsv}
              onChange={(e) => setSkillsCsv(e.target.value)}
              placeholder="Skills (pisahkan koma)"
            />

            <div className="space-y-2 border-t pt-3">
              <p className="text-xs font-semibold text-muted-foreground">Urutan Section</p>
              <div className="flex flex-wrap gap-2">
                {sectionOrder.map((sec, idx) => (
                  <div key={sec} className="flex items-center gap-1 rounded border px-2 py-1 text-xs">
                    <span className="capitalize">{sec}</span>
                    <button type="button" onClick={() => moveSection(idx, -1)} className="px-1">
                      ↑
                    </button>
                    <button type="button" onClick={() => moveSection(idx, 1)} className="px-1">
                      ↓
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Right: Preview + AI Optimize Diff */}
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Pratinjau CV</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div>
                <h3 className="text-lg font-bold text-primary">{fullName || "Nama Kandidat"}</h3>
                <p className="text-muted-foreground">{headline || "Headline"}</p>
                <p className="text-xs text-muted-foreground">
                  {[email, location].filter(Boolean).join(" · ")}
                </p>
              </div>
              {sectionOrder.map((sec) => {
                if (sec === "summary" && summary) {
                  return (
                    <div key={sec}>
                      <h4 className="font-semibold">Ringkasan</h4>
                      <p className="text-xs text-muted-foreground">{summary}</p>
                    </div>
                  );
                }
                if (sec === "skills" && skillsCsv) {
                  return (
                    <div key={sec}>
                      <h4 className="font-semibold">Keahlian</h4>
                      <p className="text-xs text-muted-foreground">{skillsCsv}</p>
                    </div>
                  );
                }
                return null;
              })}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{id.studio.optimizeButton}</CardTitle>
              <CardDescription>
                Saran perubahan tidak otomatis menimpa CV Anda; tinjau diff lalu setujui atau tolak.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleOptimize} className="space-y-3">
                <Input
                  placeholder="Judul Posisi Target (mis. Backend Engineer)"
                  value={targetJobTitle}
                  onChange={(e) => setTargetJobTitle(e.target.value)}
                />
                <Textarea
                  placeholder="Tempel deskripsi pekerjaan target..."
                  value={targetJobDesc}
                  onChange={(e) => setTargetJobDesc(e.target.value)}
                />
                <Button type="submit" size="sm" disabled={optimizing}>
                  {optimizing ? "Menganalisis..." : "Hasilkan Saran Diff"}
                </Button>
              </form>

              {suggestions.map((item) => (
                <div key={item.id} className="space-y-2 rounded-md border p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">{item.title}</span>
                    <Badge variant={item.requires_user_confirmation ? "warning" : "secondary"}>
                      {item.requires_user_confirmation
                        ? "Perlu Konfirmasi Fakta Anda"
                        : "Perbaikan Kalimat"}
                    </Badge>
                  </div>
                  <p className="text-muted-foreground">Sebelum: {item.before_text}</p>
                  <p className="font-medium text-primary">Sesudah: {item.after_text}</p>
                  <p className="text-muted-foreground">{item.rationale}</p>
                  <div className="flex gap-2 pt-1">
                    {(item.section === "summary" || item.section === "skills") && (
                      <Button size="sm" onClick={() => applySuggestion(item)}>
                        Setujui & Terapkan ke Draft
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setSuggestions((prev) => prev.filter((s) => s.id !== item.id))}
                    >
                      Tolak
                    </Button>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
