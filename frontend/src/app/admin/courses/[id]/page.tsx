"use client";

import { ArrowDown, ArrowUp, FileText, FolderPlus, Link2, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import CourseReviews from "@/components/CourseReviews";
import HtmlEditor from "@/components/HtmlEditor";
import ImageField from "@/components/ImageField";
import { AccessBadges, AccessPicker } from "@/components/AccessPicker";
import { Badge, Button, Card, cx, ErrorNote, Field, inputClass, PageHeader, Spinner, SuccessNote } from "@/components/ui";
import { statusTone } from "@/lib/admin";
import { api, fetchLanguages, type Language } from "@/lib/api";
import { fileSize } from "@/lib/resources";

type Lesson = { id: string; lesson_number: number; title: string; video_url: string; html_content: string; notes_html: string; duration_minutes: number | null; is_free: boolean; plan_keys: string[]; status: string;
  chapter_id: string | null; number: string | null; links: LessonLink[] };
type LessonLink = { id: string; kind: "file" | "url"; label: string; title: string; url: string; file_name: string | null; size: number | null };
type Chapter = { id: string; number: number; title: string };
type Course = { id: string; image_url: string | null; banner_url: string | null; key: string; title: string; description: string; at_a_glance_html: string; status: string; is_free: boolean; plan_keys: string[]; sort_order: number; language: string | null; chapters: Chapter[]; lessons: Lesson[] };

// The six boxes from the client's Round 1 mockup, as a starting point for staff to edit per course.
/** The course fields the top form edits, as saved: the form is "changed" when it differs from these. */
const courseFields = (x: Course) => ({ title: x.title, description: x.description, at_a_glance_html: x.at_a_glance_html, sort_order: x.sort_order,
  language: x.language ?? "", is_free: x.is_free, plan_keys: x.plan_keys });
/** The lesson fields the lesson editor saves (links are saved on their own). */
const lessonFields = ({ lesson_number, title, chapter_id, video_url, duration_minutes, html_content, notes_html, is_free, plan_keys, status }: Lesson) =>
  ({ lesson_number, title, chapter_id, video_url, duration_minutes, html_content, notes_html, is_free, plan_keys, status });
const same = (a: object, b: object) => JSON.stringify(a) === JSON.stringify(b);

/** Asks before closing or reloading the tab while there are unsaved changes. */
function useLeaveWarning(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}

/** Next to a Save button: says whether there is anything to save. */
function SaveState({ dirty, saved }: { dirty: boolean; saved: boolean }) {
  if (dirty) return <span className="text-sm text-amber-700">Unsaved changes</span>;
  return saved ? <span className="text-sm text-emerald-700">All changes saved</span> : <span className="text-sm text-slate-400">No changes</span>;
}

const GLANCE_STARTER = `<ul>
  <li><strong>Self-paced</strong> Learn on your schedule</li>
  <li><strong>Structured lessons</strong> Step-by-step instruction</li>
  <li><strong>Practical activities</strong> Apply interpreting techniques</li>
  <li><strong>Exam focused</strong> Targeted preparation</li>
  <li><strong>Track progress</strong> Pick up where you left off</li>
  <li><strong>Skill development</strong> Build confidence</li>
</ul>
`;

export default function CourseEditor() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [c, setC] = useState<Course | null>(null);
  const [form, setForm] = useState({ title: "", description: "", at_a_glance_html: "", sort_order: 0, language: "", is_free: false, plan_keys: [] as string[] });
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [languages, setLanguages] = useState<Language[]>([]);
  useEffect(() => { fetchLanguages().then(setLanguages).catch(() => {}); }, []);
  const [selected, setSelected] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok?: string; err?: string }>({});

  const apply = useCallback((x: Course) => {
    setC(x);
    setForm(courseFields(x));
  }, []);
  // Reloads lessons/chapters/images only: unsaved edits in the course form above are kept.
  const load = useCallback(() => api<Course>(`/admin/courses/${id}`).then(setC), [id]);
  useEffect(() => {
    api<Course>(`/admin/courses/${id}`).then(apply).catch((e) => setMsg({ err: e.message }));
  }, [id, apply]);

  const patchCourse = async (patch: object) => {
    setMsg({});
    try { setC(await api<Course>(`/admin/courses/${id}`, { method: "PATCH", json: patch })); setMsg({ ok: "Saved." }); }
    catch (e) { setMsg({ err: (e as Error).message }); }
  };

  const dirty = !!c && !same(form, courseFields(c));
  useLeaveWarning(dirty);

  /** Saves the top form, then shows what the server kept (e.g. sanitised HTML), so nothing is left "changed". */
  const saveCourse = async () => {
    setSaving(true);
    setMsg({});
    try { apply(await api<Course>(`/admin/courses/${id}`, { method: "PATCH", json: { ...form, language: form.language || null } })); setSaved(true); }
    catch (e) { setMsg({ err: (e as Error).message }); }
    setSaving(false);
  };

  // The lesson editor holds its own unsaved text; opening another lesson would drop it without a word.
  const [lessonDirty, setLessonDirty] = useState(false);
  const mayLeaveLesson = () => !lessonDirty
    || confirm("This lesson has unsaved changes. Leave it and lose them?\n\nChoose Cancel to go back and press Save lesson first.");
  const openLesson = (lessonId: string) => { if (lessonId !== selected && mayLeaveLesson()) setSelected(lessonId); };

  const deleteCourse = async () => {
    if (!c) return;
    const n = c.lessons.length;
    if (!confirm(`Delete the course "${c.title}" for good? Its ${n} lesson${n === 1 ? "" : "s"}, files, images and students' completion ticks are removed. This cannot be undone. (To take it off the site but keep it, use Hide.)`)) return;
    setMsg({});
    try { await api(`/admin/courses/${id}`, { method: "DELETE" }); router.push("/admin/courses"); }
    catch (e) { setMsg({ err: (e as Error).message }); }
  };

  const addLesson = async (chapterId: string | null = null) => {
    if (!mayLeaveLesson()) return;
    try {
      const l = await api<Lesson>(`/admin/courses/${id}/lessons`, { method: "POST", json: { status: "Draft", chapter_id: chapterId } });
      await load();
      setSelected(l.id);
    } catch (e) { setMsg({ err: (e as Error).message }); }
  };

  /** Same delete as the lesson editor's button: for good, with its files and students' completion ticks. */
  const deleteLesson = async (l: Lesson) => {
    if (!confirm(`Delete the lesson "${l.title}" for good? Its text, Links and Downloads files and students' completion ticks are removed. This cannot be undone. (To hide it but keep it, set its status to Archived.)`)) return;
    setMsg({});
    try {
      setC(await api<Course>(`/admin/lessons/${l.id}`, { method: "DELETE" }));  // keeps unsaved course details
      if (selected === l.id) setSelected(null);
      setMsg({ ok: "Lesson deleted." });
    } catch (e) { setMsg({ err: (e as Error).message }); }
  };

  const chapterAction = async (path: string, init: Parameters<typeof api>[1]) => {
    setMsg({});
    try { setC(await api<Course>(path, init)); } catch (e) { setMsg({ err: (e as Error).message }); }
  };
  const addChapter = () => {
    const title = prompt("Chapter title");
    if (title?.trim()) chapterAction(`/admin/courses/${id}/chapters`, { method: "POST", json: { title: title.trim() } });
  };
  const renameChapter = (ch: Chapter) => {
    const title = prompt("Chapter title", ch.title);
    if (title?.trim() && title.trim() !== ch.title) chapterAction(`/admin/chapters/${ch.id}`, { method: "PATCH", json: { title: title.trim() } });
  };

  if (!c) return msg.err ? <ErrorNote>{msg.err}</ErrorNote> : <Spinner />;
  const lesson = c.lessons.find((l) => l.id === selected);
  return (
    <>
      <PageHeader back="/admin/courses" title={c.title} subtitle={<><span className="font-mono">{c.key}</span> · <Link href="/admin/courses" className="text-brand-600 hover:underline">All courses</Link></>}
        actions={<div className="flex items-center gap-2"><Badge tone={statusTone(c.status)}>{c.status}</Badge>
          {c.status !== "Published" ? <Button size="sm" onClick={() => patchCourse({ status: "Published" })}>Publish</Button>
            : <Button size="sm" variant="secondary" onClick={() => patchCourse({ status: "Archived" })}>Hide</Button>}
          <Button size="sm" variant="ghost" className="text-rose-600" onClick={deleteCourse}><Trash2 className="size-4" /> Delete</Button></div>} />
      {c.status === "Published" && !c.lessons.some((l) => l.status === "Published") && (
        <p className="mb-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">Students see this course but it has no published lessons. Publish a lesson, or hide the course.</p>
      )}
      {msg.ok && <div className="mb-4"><SuccessNote>{msg.ok}</SuccessNote></div>}
      {msg.err && <div className="mb-4"><ErrorNote>{msg.err}</ErrorNote></div>}
      <Card className="mb-6 grid gap-4 p-6 sm:grid-cols-[2fr_1fr]">
        <Field label="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <Field label="Sort order" type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} />
        <label className="block sm:col-span-2"><span className="text-sm font-medium text-slate-700">Language</span>
          <select className={inputClass} value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
            <option value="">All languages (e.g. the introduction course)</option>
            {languages.map((l) => <option key={l.code} value={l.code}>{l.name} only</option>)}
          </select></label>
        <label className="block sm:col-span-2"><span className="text-sm font-medium text-slate-700">Description</span>
          <textarea className={cx(inputClass, "h-20 py-2")} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
        <div className="sm:col-span-2">
          <HtmlEditor label="Course at a Glance (shown on the course overview page, hidden when empty)" value={form.at_a_glance_html} heightClass="h-72" previewClass="glance-html"
            onChange={(at_a_glance_html) => setForm((x) => ({ ...x, at_a_glance_html }))} />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Button size="sm" variant="secondary" onClick={() => { if (!form.at_a_glance_html.trim() || confirm("Replace the current Course at a Glance text with the six-box starter?")) setForm((x) => ({ ...x, at_a_glance_html: GLANCE_STARTER })); }}>Use six-box starter</Button>
            <p className="text-xs text-slate-500">Each item of a bulleted list becomes a box: the bold part is its title. Icons go by position. Edit the wording so it is true for this course.</p>
          </div>
        </div>
        <div className="grid gap-4 sm:col-span-2 sm:grid-cols-2">
          <ImageField<Course> label="Course thumbnail" url={c.image_url} apiPath={`/admin/courses/${id}/image`}
            hint="Shown on the course card in the course list. Recommended: portrait, 900 × 1200 px (3:4). PNG, JPEG or WebP, up to 4 MB." onSaved={setC} />
          <ImageField<Course> label="Course banner" url={c.banner_url} apiPath={`/admin/courses/${id}/banner`}
            hint="Shown across the top of the Course Overview page. Recommended: landscape, 1920 × 600 px (about 3:1); keep the middle clear, the edges may be cropped on phones. PNG, JPEG or WebP, up to 4 MB." onSaved={setC} />
        </div>
        <div className="sm:col-span-2">
          <AccessPicker value={form} onChange={(v) => setForm((x) => ({ ...x, ...v }))} freeLabel="Free: every lesson is free"
            note="Applies to every lesson. A lesson can be made free on its own, or limited further to some of these plans." />
        </div>
        <div className="flex items-center justify-end gap-3 sm:col-span-2">
          <SaveState dirty={dirty} saved={saved} />
          {dirty && <Button variant="ghost" onClick={() => setForm(courseFields(c))} disabled={saving}>Discard</Button>}
          <Button onClick={saveCourse} loading={saving} disabled={!dirty}>Save course</Button>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
        <Card className="h-fit overflow-hidden">
          {[...c.chapters.map((ch) => ({ ch, lessons: c.lessons.filter((l) => l.chapter_id === ch.id) })),
            { ch: null as Chapter | null, lessons: c.lessons.filter((l) => !l.chapter_id || !c.chapters.some((ch) => ch.id === l.chapter_id)) }]
            .filter((g) => g.ch || g.lessons.length || !c.chapters.length)
            .map(({ ch, lessons }, gi, groups) => (
              <div key={ch?.id ?? "loose"} className="border-b border-slate-100 last:border-0">
                {(ch || c.chapters.length > 0) && (
                  <div className="flex items-center gap-1 bg-slate-50 px-3 py-2">
                    <span className="flex-1 truncate text-xs font-semibold uppercase tracking-wide text-slate-600">{ch ? ch.title : "Not in a chapter"}</span>
                    {ch && <>
                      <button title="Rename" onClick={() => renameChapter(ch)} className="rounded p-1 text-slate-400 hover:bg-white hover:text-ink"><Pencil className="size-3.5" /></button>
                      <button title="Move up" disabled={gi === 0} onClick={() => chapterAction(`/admin/chapters/${ch.id}`, { method: "PATCH", json: { move: "up" } })} className="rounded p-1 text-slate-400 hover:bg-white hover:text-ink disabled:opacity-30"><ArrowUp className="size-3.5" /></button>
                      <button title="Move down" disabled={!groups[gi + 1]?.ch} onClick={() => chapterAction(`/admin/chapters/${ch.id}`, { method: "PATCH", json: { move: "down" } })} className="rounded p-1 text-slate-400 hover:bg-white hover:text-ink disabled:opacity-30"><ArrowDown className="size-3.5" /></button>
                      <button title="Delete chapter (its lessons are kept)" onClick={() => { if (confirm(`Delete chapter "${ch.title}"? Its lessons are kept and move to "Not in a chapter".`)) chapterAction(`/admin/chapters/${ch.id}`, { method: "DELETE" }); }} className="rounded p-1 text-slate-400 hover:bg-white hover:text-rose-600"><Trash2 className="size-3.5" /></button>
                    </>}
                  </div>
                )}
                <ul className="divide-y divide-slate-100">
                  {lessons.map((l) => (
                    <li key={l.id} className={cx("group flex items-center hover:bg-slate-50", selected === l.id && "bg-brand-50")}>
                      <button onClick={() => openLesson(l.id)} className="flex min-w-0 flex-1 items-center justify-between gap-2 py-3 pl-4 pr-1 text-left text-sm">
                        <span className="min-w-0 truncate">{l.title}</span>
                        <span className="shrink-0 space-x-1"><AccessBadges value={l} />{l.status !== "Published" && <Badge tone={statusTone(l.status)}>{l.status}</Badge>}</span>
                      </button>
                      <button title="Delete lesson" aria-label={`Delete lesson ${l.title}`} onClick={() => deleteLesson(l)}
                        className="mr-2 shrink-0 rounded p-1 text-slate-400 hover:bg-white hover:text-rose-600"><Trash2 className="size-3.5" /></button>
                    </li>
                  ))}
                </ul>
                <div className="px-2 py-1.5"><Button size="sm" variant="ghost" onClick={() => addLesson(ch?.id ?? null)}><Plus className="size-4" /> Add lesson</Button></div>
              </div>
            ))}
          <div className="border-t border-slate-100 p-2"><Button size="sm" variant="secondary" onClick={addChapter}><FolderPlus className="size-4" /> Add chapter</Button></div>
        </Card>
        {lesson ? <LessonEditor key={lesson.id} lesson={lesson} chapters={c.chapters} onSaved={() => load()} onDirty={setLessonDirty}
          onDeleted={(x) => { setSelected(null); apply(x); setMsg({ ok: "Lesson deleted." }); }} /> : <Card className="p-6 text-sm text-slate-500">Select a lesson to edit it.</Card>}
      </div>
      <CourseReviews courseId={id} />
    </>
  );
}

/** The lesson's Links and Downloads: files (shown to students with a Download button) and web addresses. Each change is
 * saved at once (separately from the lesson's Save button). */
function LessonLinks({ lesson, onSaved }: { lesson: Lesson; onSaved: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try { await fn(); onSaved(); return true; } catch (e) { setError((e as Error).message); return false; } finally { setBusy(false); }
  };
  const add = (file?: File) => {
    const fd = new FormData();
    if (file) fd.append("file", file); else fd.append("url", url);
    fd.append("label", label);
    return run(() => api(`/admin/lessons/${lesson.id}/links`, { method: "POST", body: fd })).then((ok) => { if (ok) { setLabel(""); setUrl(""); } });
  };
  const patch = (x: LessonLink, json: object) => run(() => api(`/admin/lessons/${lesson.id}/links/${x.id}`, { method: "PATCH", json }));
  const rename = (x: LessonLink) => {
    const v = prompt("Label shown to students (leave empty to show the file name or address)", x.label);
    if (v !== null) patch(x, { label: v });
  };
  const remove = (x: LessonLink) => {
    if (confirm(`Remove "${x.title}" from this lesson?`)) run(() => api(`/admin/lessons/${lesson.id}/links/${x.id}`, { method: "DELETE" }));
  };
  return (
    <div className="rounded-lg border border-slate-200 p-4 text-sm">
      <div className="font-medium text-slate-700">Links and Downloads (optional)</div>
      {lesson.links.length > 0 && (
        <ul className="mt-2 divide-y divide-slate-100 rounded-lg ring-1 ring-slate-200">
          {lesson.links.map((x, i) => (
            <li key={x.id} className="flex flex-wrap items-center gap-2 px-3 py-2">
              {x.kind === "file" ? <FileText className="size-4 text-brand-600" /> : <Link2 className="size-4 text-brand-600" />}
              <a href={x.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate text-brand-600 hover:underline">{x.title}</a>
              {x.size ? <span className="text-xs text-slate-500">{fileSize(x.size)}</span> : null}
              <button type="button" title="Rename" onClick={() => rename(x)} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink"><Pencil className="size-3.5" /></button>
              <button type="button" title="Move up" disabled={i === 0 || busy} onClick={() => patch(x, { move: "up" })} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink disabled:opacity-30"><ArrowUp className="size-3.5" /></button>
              <button type="button" title="Move down" disabled={i === lesson.links.length - 1 || busy} onClick={() => patch(x, { move: "down" })} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink disabled:opacity-30"><ArrowDown className="size-3.5" /></button>
              <button type="button" title="Remove" onClick={() => remove(x)} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-rose-600"><Trash2 className="size-3.5" /></button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_1fr]">
        <Field label="Label (optional)" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Week 1 glossary" />
        <Field label="Web address" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://..." />
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <Button size="sm" variant="secondary" disabled={!url.trim()} loading={busy} onClick={() => add()}><Link2 className="size-4" /> Add link</Button>
        <label className="cursor-pointer text-brand-600 hover:underline">or upload a file
          <input type="file" className="sr-only" disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) add(f); }} /></label>
      </div>
      <p className="mt-2 text-xs text-slate-500">Students see these under the lesson text: files with a Download button (PDF, Word, Excel, PowerPoint, audio, video, images), links open in a new tab. The CSV import&apos;s <code>pdf_url</code> column adds a file here.</p>
      {error && <div className="mt-2"><ErrorNote>{error}</ErrorNote></div>}
    </div>
  );
}

function LessonEditor({ lesson, chapters, onSaved, onDeleted, onDirty }: { lesson: Lesson; chapters: Chapter[]; onSaved: () => void; onDirty: (dirty: boolean) => void; onDeleted: (c: Course) => void }) {
  const [f, setF] = useState(lesson);
  const [base, setBase] = useState(lesson);  // the lesson as last saved
  const [msg, setMsg] = useState<{ ok?: string; err?: string }>({});
  const [busy, setBusy] = useState(false);
  const dirty = !same(lessonFields(f), lessonFields(base));
  useLeaveWarning(dirty);
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);

  const save = async () => {
    setBusy(true);
    setMsg({});
    try {
      const { id, number: _display, links: _links, ...body } = f;  // eslint-disable-line @typescript-eslint/no-unused-vars
      const next = { ...f, ...(await api<Partial<Lesson>>(`/admin/lessons/${id}`, { method: "PATCH", json: body })) };
      setF(next);
      setBase(next);
      setMsg({ ok: "Lesson saved." });
      onSaved();
    } catch (e) { setMsg({ err: (e as Error).message }); }
    setBusy(false);
  };

  const remove = async () => {
    if (!confirm(`Delete the lesson "${lesson.title}" for good? Its text, Links and Downloads files and students' completion ticks are removed. This cannot be undone. (To hide it but keep it, set its status to Archived.)`)) return;
    setBusy(true);
    setMsg({});
    try { onDeleted(await api<Course>(`/admin/lessons/${lesson.id}`, { method: "DELETE" })); }
    catch (e) { setMsg({ err: (e as Error).message }); setBusy(false); }
  };

  return (
    <Card className="space-y-4 p-6">
      <div className="grid gap-4 sm:grid-cols-[6rem_1fr]">
        <Field label="Order" type="number" min={1} value={f.lesson_number} onChange={(e) => setF({ ...f, lesson_number: Number(e.target.value) })} />
        <Field label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      </div>
      <label className="block"><span className="text-sm font-medium text-slate-700">Chapter</span>
        <select className={inputClass} value={f.chapter_id ?? ""} onChange={(e) => setF({ ...f, chapter_id: e.target.value || null })}>
          <option value="">Not in a chapter</option>
          {chapters.map((ch) => <option key={ch.id} value={ch.id}>{ch.title}</option>)}
        </select></label>
      <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
        <Field label="YouTube link or video URL" value={f.video_url} onChange={(e) => setF({ ...f, video_url: e.target.value })} placeholder="https://www.youtube.com/watch?v=..." />
        <Field label="Length (minutes)" type="number" min={1} max={6000} value={f.duration_minutes ?? ""}
          onChange={(e) => setF({ ...f, duration_minutes: e.target.value ? Number(e.target.value) : null })} />
      </div>
      <HtmlEditor label="Lesson text (HTML)" value={f.html_content} onChange={(html_content) => setF((x) => ({ ...x, html_content }))} heightClass="h-72" />
      <HtmlEditor label="Notes (shown to students under the lesson text)" value={f.notes_html} onChange={(notes_html) => setF((x) => ({ ...x, notes_html }))} />
      <LessonLinks lesson={lesson} onSaved={onSaved} />
      <AccessPicker value={f} onChange={(v) => setF({ ...f, ...v })} freeLabel="Free lesson: any signed-in student, no plan needed"
        note="The course's own plan choice also applies: a lesson in a Coaching-only course stays Coaching-only unless it is free." />
      <div className="flex flex-wrap items-center gap-6 text-sm">
        <label className="flex items-center gap-2">Status
          <select className={cx(inputClass, "mt-0 w-36")} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
            <option>Draft</option><option>Published</option><option>Archived</option>
          </select></label>
      </div>
      {msg.err && <ErrorNote>{msg.err}</ErrorNote>}
      <div className="flex items-center justify-between gap-3"><Button variant="ghost" onClick={remove} disabled={busy} className="text-rose-600"><Trash2 className="size-4" /> Delete lesson</Button>
        <div className="flex items-center gap-3"><SaveState dirty={dirty} saved={!!msg.ok} />
          {dirty && <Button variant="ghost" onClick={() => setF(base)} disabled={busy}>Discard</Button>}
          <Button onClick={save} loading={busy} disabled={!dirty}>Save lesson</Button></div></div>
    </Card>
  );
}
