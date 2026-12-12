"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiClientError,
  getStoredGuestToken,
  loginAccount,
  registerAccount,
} from "@/lib/api/client";
import { id } from "@/lib/i18n/id";

export function AuthForm() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [careerStage, setCareerStage] = useState<
    "student" | "fresh_graduate" | "job_seeker" | "professional" | "career_switcher"
  >("job_seeker");
  const [hasGuestData, setHasGuestData] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setHasGuestData(Boolean(getStoredGuestToken()));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    try {
      if (mode === "login") {
        await loginAccount({ email, password });
      } else {
        await registerAccount({
          email,
          password,
          display_name: displayName,
          career_stage: careerStage,
        });
      }
      router.push("/workspace");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : id.errors.GENERIC);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          {mode === "login" ? id.auth.loginTitle : id.auth.registerTitle}
        </h1>
        <p className="text-sm text-muted-foreground">{id.auth.subtitle}</p>
      </div>

      {hasGuestData && (
        <Alert>
          Anda memiliki sesi tamu aktif. Setelah masuk, Anda dapat memilih CV/analisis dari sesi
          tamu untuk dipindahkan ke Workspace secara eksplisit.
        </Alert>
      )}
      {errorMsg && <Alert variant="destructive">{errorMsg}</Alert>}

      <Card>
        <CardHeader>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant={mode === "login" ? "default" : "outline"}
              onClick={() => setMode("login")}
            >
              {id.auth.loginTab}
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "register" ? "default" : "outline"}
              onClick={() => setMode("register")}
            >
              {id.auth.registerTab}
            </Button>
          </div>
          <CardTitle className="pt-2">
            {mode === "login" ? id.auth.loginTab : id.auth.registerTab}
          </CardTitle>
          <CardDescription>Akun opsional — analisis tamu tetap dapat digunakan tanpa login.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium">Nama Tampilan</label>
                  <Input
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Contoh: Budi Santoso"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-sm font-medium">Tahap Karier</label>
                  <select
                    className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    value={careerStage}
                    onChange={(e) => setCareerStage(e.target.value as typeof careerStage)}
                  >
                    <option value="student">Mahasiswa / Pelajar</option>
                    <option value="fresh_graduate">Fresh Graduate</option>
                    <option value="job_seeker">Pencari Kerja Aktif</option>
                    <option value="professional">Profesional</option>
                    <option value="career_switcher">Career Switcher</option>
                  </select>
                </div>
              </>
            )}

            <div className="space-y-1.5">
              <label className="text-sm font-medium">Email</label>
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="nama@email.com"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-sm font-medium">Kata Sandi</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "Minimal 8 karakter" : "Kata sandi Anda"}
                required
              />
            </div>

            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? "Memproses..." : mode === "login" ? id.auth.loginTab : id.auth.registerTab}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
