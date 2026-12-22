"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type ChangeEvent, type FormEvent, Suspense, useEffect, useState } from "react";

import AuthLayout from "@/components/AuthLayout";
import { Button, ErrorNote, Field, inputClass, SuccessNote } from "@/components/ui";
import { api, fetchOfferedLanguages, type Language, safeNext } from "@/lib/api";

function SignupForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [f, setF] = useState({ first_name: "", last_name: "", email: "", password: "", target_exam_date: "", language: "" });
  const [languages, setLanguages] = useState<Language[]>([]);
  useEffect(() => { fetchOfferedLanguages().then(setLanguages).catch(() => {}); }, []);
  // From a teacher's class link (/join/<code>): the new account joins that teacher's class.
  const teacherCode = params.get("teacher");
  const [teacher, setTeacher] = useState<string | null>(null);
  useEffect(() => {
    if (teacherCode) api<{ teacher: string }>(`/public/join/${encodeURIComponent(teacherCode)}`).then((r) => setTeacher(r.teacher)).catch(() => {});
  }, [teacherCode]);
  const [today] = useState(() => new Date().toLocaleDateString("en-CA"));  // YYYY-MM-DD, local time
  const [accept, setAccept] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const set = (k: keyof typeof f) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      await api("/auth/signup", {
        method: "POST",
        json: { ...f, target_exam_date: f.target_exam_date || null, language: f.language || null, accept_terms: accept,
          teacher_code: teacherCode || null },
      });
      router.replace(safeNext(params.get("next"), "/dashboard"));
    } catch (err) {
      setError((err as Error).message);
      setLoading(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      {teacher && <SuccessNote>You are joining {teacher}&apos;s class.</SuccessNote>}
      <div className="grid grid-cols-2 gap-3">
        <Field label="First name" required maxLength={100} value={f.first_name} onChange={set("first_name")} autoComplete="given-name" />
        <Field label="Last name" maxLength={100} value={f.last_name} onChange={set("last_name")} autoComplete="family-name" />
      </div>
      <Field label="Email" type="email" required value={f.email} onChange={set("email")} autoComplete="email" />
      <Field label="Password" type="password" required minLength={8} value={f.password} onChange={set("password")}
        autoComplete="new-password" hint="At least 8 characters." />
      <label className="block"><span className="text-sm font-medium text-slate-700">Your CCL language</span>
        <select className={inputClass} value={f.language} onChange={set("language")} required>
          <option value="" disabled>Choose your language</option>
          {languages.map((l) => <option key={l.code} value={l.code}>{!l.native_name || l.native_name.startsWith(l.name) ? l.native_name || l.name : `${l.name} (${l.native_name})`}</option>)}
        </select></label>
      <Field label="Target exam date (optional)" type="date" min={today} value={f.target_exam_date} onChange={set("target_exam_date")} />
      <label className="flex items-start gap-2 text-sm text-slate-600">
        <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} required className="mt-0.5 accent-brand-600" />
        <span>I agree to the <Link href="/terms" className="text-brand-600 hover:underline">Terms</Link> and{" "}
          <Link href="/privacy" className="text-brand-600 hover:underline">Privacy Policy</Link>.</span>
      </label>
      {error && <ErrorNote>{error}</ErrorNote>}
      <Button type="submit" loading={loading} className="w-full">Create account</Button>
      <p className="text-center text-sm text-slate-500">Already have an account? <Link href="/login" className="font-medium text-brand-600 hover:underline">Sign in</Link></p>
    </form>
  );
}

export default function SignupPage() {
  return (
    <AuthLayout title="Create your account" subtitle="Start with the free introduction course and practice dialogue.">
      <Suspense><SignupForm /></Suspense>
    </AuthLayout>
  );
}
