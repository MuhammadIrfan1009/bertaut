"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiClientError,
  createCvDocument,
  type CVDocumentOut,
  type CVTemplateOut,
  listCvDocuments,
  listCvTemplates,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function StudioHome() {
  const router = useRouter();
  const [docs, setDocs] = useState<CVDocumentOut[]>([]);
  const [templates, setTemplates] = useState<CVTemplateOut[]>([]);
  const [newTitle, setNewTitle] = useState("CV Utama Saya");
  const [selectedTemplate, setSelectedTemplate] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [tplRes, docRes] = await Promise.all([listCvTemplates(), listCvDocuments()]);
      setTemplates(tplRes.items);
      setDocs(docRes.items);
      if (tplRes.items[0] && !selectedTemplate) {
        setSelectedTemplate(tplRes.items[0].template_id);
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? (id.errors[err.code] ?? err.message) : id.errors.GENERIC);
    } finally {
      setLoading(false);
    }
  }, [selectedTemplate]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    setErrorMsg(null);
    try {
      const created = await createCvDocument({
        title: newTitle || "CV Baru",
        template_id: selectedTemplate || undefined,
      });
      router.push(`/studio/${created.document_id}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? (id.errors[err.code] ?? err.message) : id.errors.GENERIC);
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{id.studio.title}</h1>
        <p className="text-sm text-muted-foreground">{id.studio.subtitle}</p>
      </div>

      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle>{id.studio.createBlank}</CardTitle>
          <CardDescription>
            Sesi tamu mendukung hingga 2 draft CV; akun terdaftar dapat menyimpan tanpa batas.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-3">
            <Input
              placeholder="Judul Dokumen CV"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              required
            />
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={selectedTemplate}
              onChange={(e) => setSelectedTemplate(e.target.value)}
            >
              {templates.map((t) => (
                <option key={t.template_id} value={t.template_id}>
                  {t.name}
                </option>
              ))}
            </select>
            <Button type="submit" disabled={creating || loading}>
              {creating ? "Membuat..." : "Buat & Buka Editor"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <div className="space-y-3">
        <h2 className="text-lg font-semibold">Dokumen CV Anda</h2>
        {loading ? (
          <p className="text-sm text-muted-foreground">Memuat dokumen CV...</p>
        ) : docs.length === 0 ? (
          <Alert>Belum ada dokumen CV Studio. Silakan buat CV baru di atas.</Alert>
        ) : (
          docs.map((doc) => (
            <Card key={doc.document_id}>
              <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-6">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{doc.title}</span>
                    <Badge variant="outline">v{doc.version_no}</Badge>
                    <Badge variant="secondary">{doc.status}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Template: {doc.template_slug ?? "default"} · Diperbarui{" "}
                    {new Date(doc.updated_at).toLocaleString("id-ID")}
                  </p>
                </div>
                <Link href={`/studio/${doc.document_id}`}>
                  <Button size="sm">Buka Editor</Button>
                </Link>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
