# Build plan (work top to bottom; tick each box only when built AND verified)

Milestones map to client payments. Keep the app runnable after every task.

## M0. Foundation
- [x] 0.1 Read the existing demo (`README.md`, `SPEC.md`, `backend/app`, `frontend/src`). Write a short
      `docs/DEMO_REUSE.md`: what to keep, refactor, delete.
- [x] 0.2 `docker-compose.yml` for local dev: postgres, backend, frontend (+ worker, + redis if used).
      `.env.example` with every variable (DB, SECRET_KEY, S3_*, GROQ_API_KEY, GEMINI_API_KEY, STRIPE_*, EMAIL_*, APP_URL).
- [x] 0.3 Switch backend to PostgreSQL + Alembic. Remove Vercel/SQLite-in-/tmp hacks and TTS seeding from the prod path.
- [x] 0.4 Implement the data model in `docs/DATA_MODEL.md` (models + first migration). Seed: English, Filipino,
      LanguagePair EN<->FIL, a few topics, admin user from env, Filipino LanguageScoringConfig.
- [x] 0.5 Config: move CCL rules + penalties to `backend/config/ccl.yaml` / `scoring.yaml` matching SCORING_BRIEF.md
      (MU -1, LQ -0.5, Fluency -0.5, pause 3 s, delay 5 s, pass 63, min 29, dialogue max 45, pronunciation review-only).
- [x] 0.6 Test setup: pytest with a Postgres test DB; frontend `npm run build` + lint pass. Add a CI-style `make check`.

## M1. Accounts, payments, public site
- [x] 1.1 Auth: sign up, login, logout, password reset (token email), roles, httpOnly cookie sessions (reuse demo JWT).
- [x] 1.2 Access control helper: `requires_active_plan`, free-content flags respected.
- [x] 1.3 Stripe: Plan table, Checkout session endpoint, webhook (signature verified, idempotent),
      subscription_status updates, customer portal link. Test with Stripe test mode + CLI.
- [x] 1.4 Email service (provider interface + SMTP/Resend impl + console impl for dev). Templates: welcome, receipt,
      password reset, results ready. EmailLog.
- [x] 1.5 Public site: Home (offer, products, FAQ, sign-up), Self-Study and Coaching landing pages (description,
      included, price, reviews, CTA, Enrol -> checkout), pricing section, Terms, Privacy. Content from SiteContent /
      a content JSON, placeholders clearly marked. Responsive, SEO meta.

## M2. Content and admin import
- [x] 2.1 Admin shell + admin auth guard.
- [x] 2.2 Dialogue CSV import (format in MVP_SPEC.md): upload -> dry-run validation report (missing fields, enums,
      URL HEAD checks, duplicate keys) -> commit. Idempotent by dialogue_key/segment_no/mu_no. ImportJob records.
      Downloadable template + sample.
- [x] 2.3 Media ingest: on commit, download audio from URL, run the protected HLS pipeline from the demo, store in S3
      (boto3, configurable endpoint). Store waveform image. Background job with status in ImportJob.
- [x] 2.4 Course CSV import (course_key, lesson rows) with the same dry-run/commit flow.
- [x] 2.5 Admin content screens: list/edit/publish/hide dialogues (segments, MUs editable), courses and lessons with a
      sanitised HTML editor.
- [x] 2.6 Optional helper: "Suggest Meaning Units" button per segment (AI suggests, admin edits/approves).

## M3. Student experience
- [x] 3.1 Student dashboard: average score, available dialogues/mock tests, recent attempts, continue unfinished,
      quick start.
- [x] 3.2 Dialogue library: filters by topic/difficulty, status + best score per dialogue.
- [x] 3.3 Mock test player matching the NAATI practice test flow: Info 1, Info 2 (equipment check: test sound,
      mic record/playback), one page per segment (instructions left; waveform, source audio, record answer, attempt
      counter, Start, Finish Attempt right), chime then recording, precise timestamps captured, repeat tracking,
      autosave + resume, final summary of answered/skipped, Submit. Mock test = 2 dialogues.
- [x] 3.4 Recording upload: chunk-safe upload to S3, linked to SegmentAttempt; protected playback for student/admin.
- [x] 3.5 Courses: course list, lesson page (video + HTML), completion tracking, free/paid gating.

## M4. AI scoring, results, review
- [x] 4.1 STT provider interface; Groq Whisper Large V3 Turbo impl with word timestamps, language hint `tl`;
      fallback model via env. Store transcript + words.
- [x] 4.2 Audio timing analysis (code): speech start vs recording start (> 5 s), internal pauses (> 3 s), filler
      detection candidates from LanguageScoringConfig.hesitation_markers.
- [x] 4.3 LLM evaluator interface; Gemini Flash-Lite impl with JSON schema output; Pydantic validation; prompt
      versioned in `backend/app/prompts/`; Filipino guidance from LanguageScoringConfig; evaluates per MU and
      occurrence-based errors; returns explanations + suggested versions; never returns scores.
- [x] 4.4 Deduction engine (pure functions, unit-tested): apply config penalties, merge AI + programmatic events,
      pronunciation as review flag, segment/dialogue/attempt totals, floor at 0, Pass/Fail per brief.
- [x] 4.5 Background worker: score each SegmentAttempt after submit, retries, AIScoringRun logging, statuses,
      low-confidence -> needs review. Send "results ready" email when the attempt completes.
- [x] 4.6 Results page: total /90, Pass/Fail, breakdown by criterion, per-segment transcript, errors with
      explanations and suggested versions, recording playback, attempt history.
- [x] 4.7 Admin students list + attempt review: recordings, transcript, AI output, every deduction, override with
      note (AdminReview) and recalculation; subscription status visible.
- [x] 4.8 Accuracy check script: `scripts/eval_against_teacher.py` that runs N teacher-marked answers through the
      pipeline and prints AI vs teacher deductions per criterion (for the 10-sample test with the client).

## M5. Launch
- [x] 5.1 Production Dockerfiles, `docker-compose.prod.yml`, Caddy/Nginx HTTPS, health checks, logging.
- [x] 5.2 `docs/DEPLOY_HETZNER.md`: server setup, Postgres, backups, env, Stripe webhook URL, DNS.
- [x] 5.3 Security pass: rate limits, CSRF/cookie flags, upload limits, HTML sanitisation, secrets audit,
      admin-only routes, signed media URLs.
- [x] 5.4 End-to-end test: sign up -> pay (test mode) -> course lesson -> full mock test -> scoring -> results ->
      admin override -> emails logged.
- [x] 5.5 Update README with run, test and deploy instructions.

## M6. Scope additions (client request, 2026-10-20)
- [x] 6.1 Manual student enrolment (MVP_SPEC module 13): admin creates students (set password or emailed invite),
      grants Active/Trial access with an optional end date (expires automatically), bulk CSV enrolment with dry run,
      edit/extend/revoke/deactivate/resend invite, grant history. Stripe purchases take over from manual grants.
- [x] 6.2 Additional languages (module 14): seed Hindi, Mandarin, Punjabi, Arabic, Nepali, Vietnamese + EN pairs +
      starting LanguageScoringConfig per language; student language choice (sign-up, account); library, mock tests,
      courses filtered by language; Course.language_pair_id; admin language filters; RTL-safe text; no
      Filipino-only wording left in shared UI.
- [x] 6.3 Learning hub (module 15): Resource model + migration, private file upload/serving, admin CRUD, student hub
      with type/language filters and free/paid gating.

## M7. Gaps against the client's "CCL Project 2026" document (2026-10-30)
- [x] 7.1 Languages from the MVP scope page: Urdu, Gujarati, Malayalam, Japanese, Portuguese, Spanish (+ guidance).
- [x] 7.2 Teacher role (students, enrolment, review only) and Admin > Team.
- [x] 7.3 Email one or many students (queued per student, logged in EmailLog).
- [x] 7.4 Student activity log in the admin.
- [x] 7.5 Dashboard: average of the last 5 attempts; announcements carousel + Admin > Announcements.
- [x] 7.6 Fluency penalty: kept at the brief's 0.5, conflict noted in scoring.yaml and Open questions.
- [x] 7.7 Launch course shells (Introduction to CCL Test, Exam Preparation (Filipino to English)) as empty drafts.
- [x] 7.8 PDF handout per lesson (editor upload, courses.csv pdf_url, protected serving).
- [x] 7.9 Launch-size import check: 50 dialogues x 14 segments in one CSV.
- [x] 7.10 Teachers' own students (enrolled, joined by class link, or admin-assigned) and own courses shown only to
      their students.

## M8. Scoring validation (2026-10-30): prove the estimated score agrees with NAATI examiners
- [x] 8.1 Read NAATI's published CCL test and marking information directly; differences from the Scoring Brief recorded.
- [x] 8.2 Annotation guide, Label Studio labeling config, task generator and export converter.
- [x] 8.3 Evaluation harness: ICC(A,1), weighted kappa, Bland-Altman, error precision/recall vs examiners and the
      examiner ceiling, Pass/Fail at 29/63 with false-pass rate and calibration, WER (jiwer), timing, quotes, real
      exam results; student-cluster bootstrap CIs; rubric fidelity kept separate from error identification.
- [x] 8.4 Many-facet Rasch (student x rater x MU, AI as a rater) + FACETS/TAM exports; MU-count adjustment (off) with
      simulation evidence.
- [x] 8.5 Frozen by-student held-out split with checksum, held-out run ledger; acceptance bar (proposed).
- [x] 8.6 Per-language score gate: students see practice feedback without scores until a held-out report passes;
      `make check` fails when a validated language's report no longer matches the prompt/scoring config.
- [ ] 8.7 Run the study on real data: blocked on Benchmark (docs/validation/DATA_REQUEST.md).

## M9. Round 1 revision from the client's teacher (2026-11-02)
- [x] 9.1 Student sidebar groups, Mock Test page, course cards + overview + Start/Resume workflow, resource cards,
      dashboard redesign, Course Image and Resource Image fields.
- [ ] 9.2 CSV template changes: blocked on the meeting with Veine.

## M10. Gaps from the full check of the client document (2026-11-02)
- [x] 10.1 Course at a Glance HTML editor per course (replaces the six fixed claims; the section is hidden when empty).
- [x] 10.2 Lesson Notes (HTML, shown to students under the lesson text, same access as the lesson).
- [x] 10.3 Course Content: lesson search; lesson length as entered by staff, totalled per chapter and course.
- [x] 10.4 Formatting buttons on the HTML fields; ordinary YouTube links play in the lesson page.
- [x] 10.5 courses.csv: optional course_at_a_glance, lesson_notes, duration_minutes (blank leaves what staff entered).
- [x] 10.6 New accounts on the admin overview (ccl.yaml dashboard.new_accounts_days).

## Deferred (from the client brief "CCL Platform", parked 2026-10-20 at the user's request)
- [x] PDF attachment per course lesson (done in 7.8).
- [x] Admin dashboard: new accounts (done in 10.6). Revenue is the spec's later-phase sales/revenue dashboard.
- [ ] Admin dashboard: "leads", once Benchmark defines it.
- [ ] Score each segment as soon as it is answered in practice mode (brief: after one segment or the whole dialogue;
      the whole-dialogue option is what's built). Decision needed: see Open questions.
- [x] Show courses inside the learning hub (done in 9.1). Webinars are a later phase.

## Open questions (write here when blocked, then continue)
- Home page photo: the landing hero is built for a full-width photo like edubenchmark.com's, uploaded in Admin > Settings > Theme. Needs a photo Benchmark has the rights to; until then a red gradient shows.
- Number of courses at launch (spec assumes 2).
- Who sets up the Hetzner server (spec assumes we provide compose + deploy guide).
- Landing page content editable in admin, or file-based for MVP (spec: SiteContent records, simple admin form if time).
- Dialogue count at launch (36 ready, 50 planned): import handles any number.

- Stripe test keys + price IDs (STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_PRICE_SELF_STUDY): needed to run
  checkout end-to-end with `stripe listen`. Webhook handling is verified with locally signed test events.
- Plan model: monthly subscription or one-off payment for a fixed period? Both are supported
  (STRIPE_CHECKOUT_MODE=subscription|payment); one-off currently unlocks until an admin/expiry changes it.
- Plan prices: shown from the Stripe Price (or an admin-set display text); no prices are hard-coded.
- Public copy: backend/content/site_content.json holds factual default copy; reviews are empty until Benchmark supplies
  real, permitted reviews; Terms/Privacy are marked DRAFT for Benchmark's legal review. Coaching contact email needed
  (SiteContent "coaching".contact_email).
- S3: the boto3 backend (configurable endpoint for AWS/Hetzner/MinIO) is written but has only been exercised
  through the local storage backend here; verify against the real bucket once credentials exist.
- DECIDED 2026-10-20 (player): repeats beyond the 1 per dialogue are blocked (no penalty option); the camera stays an
  optional preview, never recorded; students can go back to earlier segments with Previous and answer them. All three
  are already how the player works.
- Repeat penalty: SCORING_BRIEF.md sets none, so repeats are tracked but cost 0 (scoring.yaml penalties.repeat).
- AI keys: GROQ_API_KEY and GEMINI_API_KEY are needed to run real STT/evaluation. Providers are tested with stubs;
  the 10-sample teacher comparison (4.8) is the real accuracy check. Gemini model name is GEMINI_MODEL.
- Scoring design (from the audit, docs/AUDIT.md §4.4): with a fixed 45-point budget and -1 per MU, a dialogue's
  difficulty depends on how many MUs it was split into (same student: 97% pass chance at 36 MUs, 14% at 80).
  Needs an MU-splitting guideline or a normalisation rule.
- Access during Stripe's payment retry window (past_due): keep or remove? Currently removed immediately.
- A play that fails to load still uses up the repeat. Keep (exam strictness) or refund the play?

Scope additions (2026-10-20), questions for Nipun:
- Teachers: BUILT 2026-10-30 as a separate role (students, enrolment, review, their own courses; no other content or
  settings), per the client's document listing Admin, Student and Teacher. Each teacher sees only their own students.
  Confirm that split. Should a student be able to move to another teacher's class by themselves (now: admin only)?
  Should teachers' courses go through admin approval before students see them (now: teachers publish directly)?
- Manual access: Trial and Active unlock the same content. Should a teacher-granted Trial be limited (e.g. a number of
  mock tests)? Should an end date be required for manual grants?
- Bulk enrolment skips existing emails. Should a re-upload instead update their access (e.g. extend a whole class)?
- Evaluator guidance for Hindi, Mandarin, Punjabi, Arabic, Nepali and Vietnamese (app/seed_languages.py, then the
  language_scoring_configs table) is a starting draft. A Benchmark teacher for each language should review the grammar,
  register and hesitation-marker lists, and the 10-sample teacher comparison (4.8) should be repeated per language.
- Arabic: which varieties are accepted (MSA only, or dialects such as Levantine/Egyptian)? Currently both are accepted.
  Punjabi: Gurmukhi and Shahmukhi transcripts are both accepted.
- Whisper is noticeably less accurate for Punjabi and Nepali than for the other languages; check transcripts on real
  student recordings before relying on scores in those two languages.
- Content: dialogues, mock tests and the exam preparation course are needed for each new language. The public copy now
  lists all seven languages; confirm they should be advertised before their content is ready.
- Pricing: one price for every language (as built), or per-language plans?
- Learning hub: which ebooks/resources exist, and may students download them, or should they be view-only (a
  view-only PDF can still be saved by a determined user; watermarking with the student's email is possible later)?
  Which resources are free? Max file size is 50 MB (RESOURCE_MAX_MB).

Questions from the client's "CCL Project 2026" document (2026-10-30):
- Fluency penalty: the Scoring Brief says -0.5 per occurrence, the "MVP Scope" page says -0.2. Built with 0.5 (the
  brief); switching is four values in backend/config/scoring.yaml. Which is right? Answered 2026-12-22 by the teacher: 0.5.
- Launch languages: the MVP scope page lists 13 LOTEs, the Q&A says Filipino only for Phase 1 and 6 more in Phase 2.
  All 13 are seeded; which should be advertised and sold at launch?
- "Leads" on the admin dashboard and the revenue dashboard are still deferred: what counts as a lead?
- Student emails are sent by the worker (or the site's job tick on Vercel); a deployment without a running worker
  queues them until it starts.

Scoring validation (2026-10-30), for Benchmark (docs/validation/DATA_REQUEST.md):
- Recordings with consent (40+ dialogue attempts), 2-3 certified examiners marking each independently, ~40 human
  transcripts with hand-marked timings, real NAATI results where students agree.
- Agree the acceptance bar in backend/validation/bar.yaml (proposed: ICC within 0.05 of examiners, false-pass rate
  <= 5%, quotes and timings 100%) before the held-out run.
- MU-count rule: splitting guideline, or turn on accuracy_normalisation (scoring.yaml)?
- Until a language passes, students see no estimated score in any language (this already applies to the live demo).
- NAATI gaps to test on the development set: indirect speech (no error type yet), English numerals penalised in
  Hindi/Gujarati/Malayalam/Punjabi by NAATI's language policy but not in our draft guidance.

Round 1 revision, questions for the meeting (2026-11-02):
- The mockup's dashboard shows scores, but the score gate hides them from students until a language is validated. Tell
  Benchmark, and decide whether the gate stays on for launch. Staff see the scores, labelled, so Veine can review it.
- Topics: the mockup has 10 (Healthcare, Legal and Immigration, ...), the seed has 12 (Health, Legal, Immigration,
  Community, ...). Which list is final? It also decides the CSV topic values. Not renamed yet.
- A practice dialogue at 29 to 31 is labelled Pass (engine: 29 minimum) but listed under Failed / Conditional (mockup:
  pass line 31.5). Which label should it have? What does Conditional mean to students?
- The mockup has an Enrol button and "Enrolled course". Courses have no enrolment step now: open courses show Start
  Course and locked ones Unlock. Is a separate enrol step wanted?
- The mockup's "Approx. 3 hours" on course cards has no data behind it, so only the lesson count is shown. Add a field?
- The mockup says "Module"; the admin and CSV say "Chapter". The student pages keep "Chapter" until confirmed.
- Should courses.csv and resources gain an image_url column?
- Lesson Notes are shown to students under the lesson text. Were they meant for students, or private teacher notes?
- Scoring right after each segment in practice mode: the brief allows it or the whole dialogue, and the whole dialogue
  is built. Per-segment would show the suggested answer while the student can still use a repeat on that segment, and
  needs extra rules for re-recording. Does Benchmark want it?

## Progress log
- 2026-10-19 0.1: read the demo, wrote docs/DEMO_REUSE.md (keep auth/HLS protection/STT/player; replace models, config, storage, worker; delete Hindi/TTS/Vercel).
- 2026-10-19 0.2: docker-compose.yml (postgres:17, minio, backend, worker, frontend) + root .env.example. Validated with `docker compose config`; could not run the stack here (Docker Desktop's WSL VM would not start), dev/tests used a local Postgres on :5433 instead.
- 2026-10-19 0.3: Postgres-only settings (psycopg 3), Alembic wired to app settings; Vercel/SQLite/bundled-media/TTS seeding removed.
- 2026-10-19 0.4: all DATA_MODEL.md tables + MockTest, Job queue, StripeEvent, PasswordResetToken; initial migration; idempotent `python -m app.seed`.
- 2026-10-19 0.5: config/scoring.yaml (penalties, 3 s pause, 5 s delay, 63/29/45/90, pronunciation review-only) and config/ccl.yaml (test flow).
- 2026-10-19 0.6: pytest on a real Postgres test DB (migrated once, truncated + seeded per test), ruff, `make check` / scripts/check.sh (backend lint+tests, frontend lint+build).
- 2026-10-19 1.1: signup/login/logout/forgot/reset (1 h single-use hashed tokens, session_version invalidates old cookies), /me, rate-limited; login/signup/forgot/reset pages; demo pages removed pending M3 rebuild.
- 2026-10-19 1.2: deps.requires_active_plan / ensure_access(is_free) / is_locked (Active+Trial unlock, admins always), 402 for locked content; unit tests.
- 2026-10-19 1.3: Plan/Subscription/Payment/StripeEvent; /api/public/plans, /billing/checkout, /billing/portal, /billing/status, signed + idempotent /stripe/webhook (checkout, subscription created/updated/deleted, invoice paid/failed); receipt email; account + billing success pages. Not run against live Stripe test mode (no keys yet, see Open questions).
- 2026-10-19 1.4: EmailProvider interface (console/SMTP/Resend), HTML+text templates (welcome, receipt, password reset, results ready), every send in EmailLog, failures logged not raised; provider tests with fakes.
- 2026-10-19 1.5: public Home, Self-Study and Coaching landing pages, Pricing, Terms, Privacy, Enrol -> signup -> Stripe Checkout; content from SiteContent with JSON defaults (no invented reviews/prices), server-rendered with SEO metadata, sitemap.xml, robots.txt; checked desktop + mobile in the browser.
- 2026-10-19 2.1: /api/admin router with require_admin on every route (401/403 tested), /admin shell (client guard redirects non-admins) and overview page.
- 2026-10-19 2.2: dialogues.csv import: upload -> dry-run report (missing fields, enums, language codes, consistency across repeated rows, duplicate keys, URL HEAD/range-GET checks) -> commit; idempotent upsert by dialogue_key/segment_no/mu_no (missing items deactivated, version bump on change); ImportJob history; template + sample downloads; admin import UI. S3/local storage service added.
- 2026-10-19 2.3: Postgres job queue (SKIP LOCKED, retries with backoff, failure hooks) + `python -m app.worker`; per-segment ingest job: download (size-capped) -> chime -> AES-128 HLS (demo pipeline) -> storage; waveform from CSV URL or drawn by ffmpeg; unchanged audio skipped by hash; ImportJob progress/failures. Tested with real ffmpeg.
- 2026-10-19 2.4: courses.csv import with the same dry-run/commit flow (ImportJob), lesson HTML sanitised with nh3 allow-list (warns when content was stripped), idempotent by course_key/lesson_no, missing lessons archived.
- 2026-10-19 2.5: admin dialogue list/editor (details, publish/hide with readiness checks, segment transcript, MU table add/remove/renumber, re-process audio, waveform preview), mock test definitions (2 dialogues, same pair), course + lesson editor with sanitised HTML and live server-side preview. Checked in the browser.
- 2026-10-19 2.6: LLM provider layer (Gemini default, Anthropic Opus 5.5 / OpenAI optional, mock; strict JSON schema output, typed retryable errors); 'Suggest with AI' per segment fills the MU editor for the admin to edit and save (never auto-saved); prompt in app/prompts/suggest_meaning_units_v1.md.
- 2026-10-19 3.1: student API (dashboard, library, mock tests, attempts with resume, server-counted plays + RepeatEvents, session-bound HLS media ported from the demo, chunked recording upload, submit) with 8 player tests; dashboard page (averages, availability, continue unfinished, quick start, recent attempts, free-plan banner; webinars slot left empty) + My attempts page.
- 2026-10-19 3.2: dialogue library with topic/difficulty filters, status (not started / in progress / completed), best score, free/locked badges, start/continue; mock tests list page.
- 2026-10-19 3.3: player /attempt/[id]: Information 1, Information 2 (test tone + mic record/playback), one page per segment (instructions left; protected waveform, no-seek source audio, answer area, plays/recording counters, Start, Finish Attempt, Repeat, Skip) with chime -> auto-record, client timestamps (chime end, record start/stop, first speech), server-side autosave/resume, summary of answered/skipped, Submit. Walked through in the browser with real encrypted HLS (mic stubbed: the browser pane blocks capture).
- 2026-10-19 3.4: recordings uploaded in 3 s parts while speaking (idempotent part PUTs, retries/backoff, retry-saving button), joined server-side into storage, linked to the SegmentAttempt; owner/admin-only playback endpoint. Verified the joined WebM decodes (12.2 s).
- 2026-10-19 3.5: courses API (published courses/lessons, free = course or lesson flag, 402 on paid lessons, idempotent completion) + course list with progress, course outline, lesson page (embed/mp4 video, sanitised HTML, mark complete, previous/next with lock).
- 2026-10-19 4.1: STT interface; Groq whisper-large-v3-turbo (verbose_json, word+segment timestamps, language hint from Language.stt_code, e.g. tl) with STT_FALLBACK_MODEL retry; recordings normalised to 16 kHz FLAC; transcript, words, provider/model and an AIScoringRun(kind=stt) stored per segment; labelled mock provider for keyless dev.
- 2026-10-19 4.2: timing.py: energy VAD (adaptive noise floor, hangover) on decoded 16 kHz PCM, speech start incl. chime->recorder gap, StartDelay > 5 s and Pause > 3 s from scoring.yaml, Whisper word timings as fallback, filler candidates from LanguageScoringConfig markers (multi-word too). Tested on synthesised audio.
- 2026-10-19 4.3: evaluator with versioned prompt app/prompts/evaluate_segment_v1.md (brief's MU / insertion / LQ / fluency rules, meaning not wording, pauses left to code), Filipino guidance from LanguageScoringConfig, Pydantic schema with no score fields, every MU exactly once (corrective retry), quotes checked against the transcript, explanation + suggested version per item; Gemini via get_llm (Anthropic/OpenAI optional), mock text-match evaluator for dev.
- 2026-10-19 4.4: engine.py pure functions (config penalties, MU weight switch, insertion, pronunciation review-only switch, admin override per item, floor 0, dialogue pass >= Dialogue.passing_score, mock pass >= 63 total and every dialogue >= its minimum) with 11 unit tests incl. the brief's example; records.py stores AI + audio-analysis events as error rows with platform-set deductions and recalculates segment/dialogue/mock totals (exercised by the 4.5 pipeline tests).
- 2026-10-19 4.5: score_segment worker job: STT -> VAD timing -> evaluator -> error records -> engine; retryable provider errors retried (4 tries, backoff), final failure marks the segment Failed + needs review; every STT/evaluation call logged in AIScoringRun; skipped or silent answers = all MUs omitted (silent flagged for review); low AI/STT confidence, poor transcript or unmatched quotes -> needs review; dialogue/mock finalised under row locks once all segments are done; results-ready email once. Fixed: alembic fileConfig was disabling app loggers.
- 2026-10-19 4.6: results API + page: estimated total /90 (or /45), Pass/Fail with reasons, criterion breakdown per attempt and dialogue, per segment: source (config switch), what we heard, recording playback, feedback, every MU/insertion/LQ/fluency item with explanation, suggested version and deduction, review badges; live polling while scoring; attempt history; dev-mode banner when providers are mocked. Checked in the browser.
- 2026-10-19 4.7: admin students list (search, subscription filter, attempts, average) and detail (subscriptions, payments, lessons, attempts); review queue (needs review / failed); attempt review with recordings, transcripts, word timings, every deduction, raw AI runs (request/raw/processed), per-item override with required note -> AdminReview -> segment/dialogue/mock recalculation, teacher-added errors, mark reviewed (also completes a failed segment scored by hand), re-score.
- 2026-10-19 4.8: scripts/eval_against_teacher.py (+ teacher_samples_template.csv): runs teacher-marked answers (audio or transcript) through STT -> timing -> evaluator -> engine without DB writes, prints AI vs teacher per criterion, mean |diff|, bias, exact/within-0.5 counts, optional per-sample CSV with the AI's errors. Needs real keys for a meaningful run.
- 2026-10-19 5.1: docker-compose.prod.yml (postgres, backend x2 uvicorn workers with migrations+seed on start, worker with graceful stop, Next.js standalone frontend, Caddy auto-HTTPS), deploy/Caddyfile (/api -> FastAPI, HSTS, 25 MB body cap, JSON logs), healthchecks on every service, rotated json-file logs, frontend multi-stage Dockerfile. Validated with docker compose config and a local standalone build; images not built here (Docker daemon unavailable on this machine).
- 2026-10-19 5.2: docs/DEPLOY_HETZNER.md (server + firewall, Docker, DNS, Hetzner/AWS object storage, .env table, start + first admin steps, Stripe live webhook URL/events/portal, backups with deploy/backup.sh + restore, updates, operations).
- 2026-10-19 5.3: security pass (docs/SECURITY.md): Origin check middleware for unsafe /api requests, security headers + no-store, API docs off in production, Secure cookies forced and long SECRET_KEY required in production, play and AI-suggestion rate limits, route-by-route admin authorisation test (33 routes), secrets scan test; existing upload limits, sanitisation, signed session-bound media reviewed.
- 2026-10-19 5.4: tests/test_e2e.py: admin creates a mock test -> student signs up (locked content) -> checkout + signed test-mode webhooks (checkout.session.completed, invoice.paid) -> lesson opened and completed -> full 2-dialogue mock test with real audio -> worker scores 4 segments -> results 86/90 Pass -> admin override -> 87/90 -> welcome, receipt and results emails logged. Stripe and AI providers are stubbed (no keys); the UI parts were checked separately in the browser.
- 2026-10-19 5.5: README rewritten (architecture, scoring flow, run with/without Docker, content import, tests, teacher comparison, deploy); frontend README; outdated demo SPEC.md removed.
- 2026-10-19 audit: docs/AUDIT.md (traceability matrix with real/stubbed/manual/none labels, defects, tool results, scoring validity plan, outside-evidence criteria). Fixed 7 confirmed defects with failing-first regression tests: inflated score on failed segments, re-score discarding teacher work, MU weight edits re-scoring old attempts, out-of-order Stripe events, double subscription, discarded-take audio overwriting the answer, Next.js critical advisories.
- 2026-10-20 6.1: manual enrolment: POST/PATCH /api/admin/students, access grants (Active/Trial/None, optional end date in APP_TIMEZONE, expires automatically via effective_status) recorded as manual Subscription rows, set-password invite email (ENROLMENT_INVITE_HOURS) or admin-set password, deactivate signs out, bulk CSV with dry run (existing emails skipped); a teacher-granted student can still buy, and Stripe then replaces the grant. 14 API tests. Admin UI (Add student, Bulk enrol, access/account cards, grant history) type-checked, linted and built; not clicked through in the browser (signing in as admin was blocked here).
- 2026-10-20 6.2: Hindi, Mandarin, Punjabi, Arabic, Nepali, Vietnamese seeded with English pairs, Whisper hints and draft evaluator guidance (app/seed_languages.py, teacher review pending); language at sign-up and in Account; library, mock tests, courses filtered by the student's language (switchable, or all); Course.language_pair_id (+ courses.csv lote_language, admin course editor); admin dialogue language filter; /api/public/languages; filler matching fixed for Indic vowel signs, Arabic and unspaced Chinese; Whisper language names mapped; bdi/dir=auto for right-to-left text; Filipino-only wording removed. 12 tests.
- 2026-10-20 6.3: learning hub: Resource model + migration (Ebook/Glossary/Worksheet/Audio/Video/Article/Link, optional language and topic, free/paid, Draft/Published/Archived); private file upload with extension allow-list checked against the first bytes and RESOURCE_MAX_MB (Caddy allows 110 MB on that route only); files served only through /api/resources/{id}/file with plan check, no-store, same-origin framing for the inline PDF viewer; articles sanitised; publish blocked until content matches the type; admin page and student hub with type/language filters. 9 tests.
- 2026-10-20 browser check (dev, test accounts on localhost, since deactivated): sign-up language list, library language switch (found and fixed a stale-response race on all filtered lists), hub list and inline PDF, admin Add student (Trial until 31 Dec, Arabic, invite) and the student access/account cards. Not checked: bulk-enrol modal, resource audio/video playback, Safari/iOS, a real Arabic transcript in the results view.
- 2026-10-20 CSV uploads: every CSV upload (dialogues, courses, bulk enrol) now has "Download CSV format" (header row) and "Download example" buttons (shared CsvFormatButtons); new students example file; tests check each example passes its own validation. Checked in the browser.
- 2026-10-20 player rebuilt to match the NAATI test in the client's Loom walkthrough: exam header, breadcrumb with page counter, title bar with Help, progress strip, Previous/Next; Information 2 example segment (sound, speak, Finish attempt, Play back) checking speakers, microphone and camera; webcam preview (never recorded) with red border while recording; source waveform with playhead and live microphone trace; Attempts counter; repeat = Start again after Finish attempt, 1 per dialogue (configurable), only the last attempt stored (earlier recording deleted) and scored; resume returns to the first unanswered segment. Backend tests for the repeat rule. Walked through in the browser with a synthetic mic/camera (the pane blocks real devices): example segment, a segment with real encrypted audio, a repeat, Start disabled after the repeat, server keeps only try2, summary, reload/resume, phone width.
- 2026-10-20 player decisions recorded: extra repeats blocked, camera optional preview, going back to earlier segments allowed (no code change needed).
- 2026-10-20 Settings page (MVP_SPEC 16): theme (brand colour with generated palette and a contrast check, name, tagline, logo) applied app-wide via CSS variables from the root layout and used in emails; email delivery (SMTP with STARTTLS/SSL/none, or Resend) saved in platform_settings, secrets Fernet-encrypted and write-only, overriding .env; test email shows the provider's error. 12 tests. Checked in the browser: preset colour saved and the whole admin turned indigo after reload; SMTP saved, password hidden, test against a closed port showed the connection error; then reset to defaults.
- 2026-10-21 course chapters (client mockup): CourseChapter + Lesson.chapter_id (migration); one outline order (chapters, then chapterless lessons) for the course page, lesson sidebar and Previous/Next, numbered 1.1/2.1; admin editor groups lessons by chapter with add/rename/reorder/delete and a chapter picker per lesson; courses.csv chapter_no/chapter_title (upserted; chapters dropped from the file are removed, their lessons kept); lesson page rebuilt with a collapsible Course Content sidebar (remembered), video, text, Mark as complete, Previous/Next; course overview grouped by chapter with progress and Start/Continue. 6 tests. Checked in the browser on the dev course (chapters left in place as a demo).
- 2026-10-22 demo data: `python -m app.demo_data` (dev only, refuses production; `--reset` removes it): 9 DEMO dialogues in all 7 languages with synthetic speech-like audio packaged through the real HLS pipeline, Filipino and Hindi mock tests, 2 courses with chapters, 4 hub resources incl. a PDF, 4 demo students (Active, Trial, free, expired trial) with attempts scored by the real pipeline using a demo stand-in evaluator that plants omissions, distortions, a grammar slip and a hesitation, plus start delays and pauses measured from the audio. Demo jobs are held back from a running worker. Translations unreviewed (marked). 4 tests; loaded into the dev DB and checked in the browser.
- 2026-10-23 Vercel deploy: naati-ccl-web.vercel.app (Next.js) + naati-ccl-api (FastAPI) on a Neon Postgres; files in Postgres (STORAGE_BACKEND=db), migrate+seed on start (AUTO_MIGRATE), queued jobs run via /api/jobs/tick from the site and a daily cron. AI keys not set yet, so transcription and scoring use the mock providers.
- 2026-10-30 7.1-7.9 (gaps against the client's "CCL Project 2026" doc): 6 more languages (13 LOTEs) with draft guidance and Japanese kana filler matching; Teacher role (require_staff vs require_admin, Admin > Team with invites/roles/deactivate, trimmed staff nav); email one or many students (queued jobs, {first_name}, EmailLog); ActivityEvent log merged with emails/payments/access on the student page; dashboard last-5 averages + announcements carousel (Admin > Announcements); fluency -0.5 vs -0.2 noted; launch course drafts seeded; lesson PDF (upload, courses.csv pdf_url job, protected inline serving, Caddy route); 50-dialogue import test (~3 s). 3 migrations. 347 backend tests, lint and frontend build pass. Checked in the browser with dev QA accounts (since deactivated): announcement form + carousel (desktop and phone), Team page, email from a student page landing in the activity log, lesson PDF inline, teacher redirected from admin-only pages. Not clicked: bulk "Email selected", Team add/role change, courses.csv pdf_url against a real URL.
- 2026-10-30 M8 scoring validation: NAATI pages read (no published point values; deductions by impact; indirect speech and English numerals policies noted); backend/validation/ (dataset, AI runs cached by prompt/model/config key, metrics with student-cluster bootstrap, report with examiner ceiling and rubric-fidelity split, many-facet Rasch + FACETS/TAM export, frozen by-student held-out split + ledger, gate + approve + check), Label Studio config + annotation guide, data request, MU-count adjustment (off) + simulation, per-language score gate (students: practice feedback only; staff unchanged; email/dashboard/library/attempts redacted). No real data: nothing measured, docs/SCORING_VALIDATION.md says so. 364 backend tests (validation harness on synthetic data, gate), lint and frontend build pass.
- 2026-10-30 7.10 Teachers' classes: users.teacher_id + join_code, courses.owner_id (1 migration; existing teacher
  enrolments backfilled); services/teachers.py scopes students, attempts, review queue, overview and messages to a
  teacher's own students (404 for others); class link (/join/<code>, signup ?teacher=, join while signed in, regenerate);
  admin teacher filter/column, teacher picker on add/bulk enrol, Teacher card on the student page; course routes moved
  to admin_courses.py (require_staff + ownership), student course list/lesson/PDF limited to Benchmark + own teacher's.
  6 new tests; full suite, lint and frontend build pass. Checked in the browser with dev QA accounts (since
  deactivated): teacher overview + class link, signup through it, student sees the teacher's course, second teacher
  sees neither, admin filter/column and moving a student.
- 2026-11-02 M9 Round 1 revision: sidebar groups, Mock Test page (/dialogues redirects to it), course cards + overview +
  Start/Resume to the next lesson, resource cards, dashboard performance summary (services/performance.py), cover images
  (services/content_images.py, 1 migration, admin fields). Average window now 3 attempts, per the mockup. Tests, lint and
  build pass. Checked in the browser with dev QA data (removed): all five pages at 1440 px, dashboard and Mock Test at
  phone width, gated student dashboard, image upload and removal on a course. Resource image: API test only.
- 2026-11-02 M10 document gaps: Course at a Glance editor, lesson Notes and length (1 migration), lesson search, chapter and course totals, formatting buttons on HTML fields, YouTube watch links, 3 optional courses.csv columns, New accounts on the overview. Webinars, booking, campaigns, coupons and revenue stay later phases per this spec.
- 2026-11-03 live Vercel test fixes: scratch folder moved to /tmp on Vercel (audio import and scoring failed with a read-only error), upload limits capped at 4 MB there with a clear 413 message, courses.csv re-import keeps staff's video, text, free flag and hidden lessons when cells are blank, CSV values too big for the database or non-finite MU weights fail the dry run, 200 KB fields read, no SQL in staff errors, "Completed with errors" import status, plain review queue reason. Sitemap URL and email provider on Vercel still need env vars.
- 2026-12-04 OpenAI integration: client's OpenAI key in .env; speech-to-text can now use OpenAI whisper-1 (word timestamps) and auto picks it when only OPENAI_API_KEY is set; evaluator already used gpt-5-mini. Live calls checked, 418 tests pass. Docker Postgres host port configurable (POSTGRES_HOST_PORT). Key expires about 30 Dec 2026.
- 2026-12-04 AssemblyAI as backup speech-to-text: if the main provider (OpenAI whisper-1) fails, AssemblyAI transcribes the same audio (Tagalog via universal-2, word times converted from ms); the STT run records who answered and why. STT_BACKUP_PROVIDER=none turns it off. Live-checked both paths; 425 tests pass. Tests now read TEST_DATABASE_URL from .env.
- 2026-12-04 First deploy to the Hetzner server (62.238.54.234) at https://62-238-54-234.sslip.io until the client's domain is ready: Docker from Ubuntu packages, default nginx disabled, app in /opt/ccl, STORAGE_BACKEND=local (storage volume) until S3 credentials arrive, email on console (no SMTP yet), Stripe not set. Fixed: unstyled pages on a fresh database (empty theme CSS broke hydration), Caddy failing with an empty ACME_EMAIL. Production .env copy kept locally in .env.production.local (gitignored).
- 2026-12-04 Nightly database backup on the Hetzner server: root cron at 16:15 UTC (about 3am Sydney) runs deploy/backup.sh into /opt/ccl/backups (root-only, 14 days kept). First backup restored into a scratch database and matched the live one. Off-server copy still waits on S3/Object Storage credentials (BACKUP_S3_URI).
- 2026-12-04 Restyled to match Benchmark Education's main site (edubenchmark.com) at the client's request: red #d6303c default theme (admin can still change it), their wordmark when no logo is uploaded, Open Sans throughout, flatter corners, light landing page with red section strips, charcoal app sidebar and red auth panel.
- 2026-12-05 Landing page laid out like edubenchmark.com: full-width hero (admin-uploaded photo, red gradient fallback) with "Click Here" quick links, outlined course tiles, pill links beside a "Why choose us?" column, narrower centred column, Courses dropdown and Contact link in the header, floating Contact us button (NEXT_PUBLIC_CONTACT_URL). Theme images generalised: /api/admin/settings/theme/{logo|hero}.
- 2026-12-10 First client test audio on the live server: one "Skin specialist referral" dialogue each in Filipino, Hindi, Punjabi and Urdu (keys fil|hi|pa|ur-d00001-skin-specialist, 14 segments each; the English intro S00 went into the description). Transcripts by whisper-1 with obvious mishearings fixed; meaning units AI-drafted (gpt-5-mini, suggest_meaning_units_v1) and need teacher review. Title, topic and difficulty are placeholders until the client sends them. Audio was served to the worker from a temporary local HTTP server, so the stored source URLs no longer resolve: re-uploading audio needs a new URL. Also fixed on the server: media/, recordings/, resources/ and waveforms/ in the storage volume were root-owned (created before the containers ran as uid 1000), so new audio failed with Permission denied; chowned to app.
- 2026-12-15 Fix: admin theme colour (and other server-rendered content) not showing on production; the frontend container only had API_URL at build time, so per-request fetches went to 127.0.0.1. Now set at run time in docker-compose.prod.yml and the Dockerfile.
- 2026-12-15 App sidebar now follows the admin's brand colour (darkest shade); stays charcoal with the default red. Settings preview matches.
- 2026-12-16 Client feedback (CCL Project 2026 doc), courses/admin and marking: course banner image separate from the thumbnail (recommended sizes in the editor); lesson "PDF handout" replaced by Links and Downloads (files + URLs, Download button, no embed; migration b5d2f8e1a930 copies existing handouts and follows the still-uncommitted e3b7c2a9d416); delete lesson; broader HTML allow-list (styles, h1-h6, figures, YouTube/Vimeo/Drive/Loom embeds); chapter/lesson numbers removed from display. STT: hint falls back to the language code, config/stt.yaml script check with one retry (Punjabi: whisper-large-v3 + Gurmukhi priming sentence), script_mismatch recorded in the STT run. Evaluator prompt v2 and MU suggestion prompt v2: idioms judged and suggested by meaning. Needs a real Punjabi recording on the server to confirm the STT fix.
- 2026-12-16 Client feedback, test player: camera optional (only a blocked microphone stops the test; message that the real test may require a camera); headings Information 1/2, Segment n, End of Dialogue; brand colours instead of the online test's teal; Upgrade buttons for students without a plan (sidebar, phone top bar, player header); results rows read "Segment n ... X issues"; delete icon on each lesson in the course editor; app sidebar collapses to an icon rail. Dialogue introduction audio (migration c8a4e6d2f157): optional CSV column intro_audio_url or the admin dialogue editor, packaged as protected HLS without a chime, played once before Segment 1's first Start (not on repeats); a failed intro blocks publishing. The client's S00 intros (2026-12-10, now in the description text) can be added this way once they have a URL.
- 2026-12-16 Admin > Plans and pricing (migration d2f9b4a7c613): create, edit, reorder, hide and delete plans (plans anyone paid for can only be hidden); card text (name, tagline, included items, description, button text, "Most popular"), price shown, Stripe price ID with a "Check price in Stripe" button, or contact-only with an email. Migration copies the current card text from site_content.json. Pricing, home and plan pages list every visible plan in the admin's order; seed no longer overwrites an admin-set Stripe price with the env value.
- 2026-12-16 Default brand colour green (#17805f; OET green #20ad87 as shade 500), red kept as a Settings > Theme preset. Signed-in platform styled after edubenchmark.com/oet/dashboard: system font with Montserrat headings, blue page titles, navy sidebar, navy dashboard cards with a green label strip, grey rounded panels. Public sales pages unchanged (Open Sans, edubenchmark.com/course/oet).
- 2026-12-16 Review of the day's commits (four independent reviewers), fixes: seed stops re-creating plans / restoring env prices once an admin changes plans (platform setting plans.admin_managed) and gives new default plans their card text; renewals keep their plan after a price change; plan pages follow the admin (button, contact email, badge; hidden plan = 404); plan form resets after save; migration d2f9b4a7c613 prefers saved site content. Sanitizer strips positioning classes, fixes iframe allow, removes blocked iframes with text; CSV handout links without a file type get .pdf; course editor loads lesson links in one query. STT: Groq model names only sent to Groq. Intro audio: old CSVs without the column keep the intro; a stale ingest result is dropped; no duplicate jobs on save; a failed intro plays the segment. Player: mock segments numbered per dialogue, dark view keeps 4.5:1 contrast; deleting a lesson keeps unsaved course details. Theme: app heading rules in @layer base (course banner title white again); saved red keeps its palette and charcoal sidebar.
- 2026-12-16 Low-impact review items: the admin attempt view shows segments whose transcript is still in the wrong script (badge + note per segment); Groq falls back to the default model when a language starts on the fallback (Punjabi); the player hides Upgrade while audio plays or records; the dashboard "scores appear once checked" note hides when scores are shown; the first segment's link gets extra time equal to the intro's length; stored images and lesson files are deleted only after the database commit (storage.delete_after_commit).
- 2026-12-16 Admin > Payments (admins only): every Stripe-confirmed payment with student, plan, amount, receipt; totals this month / filtered / average, by month (last 12, business time zone) and by plan, kept per currency; filters by month, plan and student; CSV export of all matching payments. Refunds and disputes stay in Stripe (not recorded here).
- 2026-12-17 Plan-specific access: courses, lessons, dialogues, mock tests and resources get plan_keys (Free / any paid plan / only chosen plans, e.g. Coaching only; a lesson must satisfy its course's plans too); users.plan_id records the student's plan (set by Stripe checkout and subscription events, price first so portal plan switches follow, or by staff in manual access / new student / bulk CSV `plan`; none = all plans, so existing access is unchanged). Admin editors use one Access picker; dialogue and course CSVs take an optional `plans` column (keys split by | or ;, "any" = any paid plan). Students see a plan badge and "Upgrade to Coaching" on items their plan does not open; the server returns 402 naming the plan. Deleting a plan strips it from items; a plan students hold cannot be deleted. Migration f4a8c2d6e913.
- 2026-12-17 Admin: delete dialogues and mock tests that nobody has attempted (otherwise hide/Archive), hide/show from the dialogue list, staff play-back of processed audio (AdminAudio) in the dialogue, attempt, import, course and student views.
- 2026-12-17 Client feedback doc (naati.docx): dashboard announcements are a slim one-line strip above "What would you like to do today?"; a guided onboarding tour (spotlight + arrow card, 9 steps over the action cards, performance summary, attempts and sidebar; opens once per user, "Take the tour" reopens it); Admin > Plans > "What <plan> unlocks" ticks courses, mock tests, dialogues and resources into a plan, keeping their other plans (one item can be in several plans; taking an item out of its only plan is refused); Admin > Settings > Scores shows students the estimated total, deductions and Pass/Fail for every language (default, as the client's teachers confirmed the AI evaluation) or only chosen ones (plus validated_languages.yaml); resource thumbnails show the whole image instead of cropping it.
- 2026-12-18 Script + audio import (Admin > Import > Script and audio): upload Venie's Drive script workbooks (.xlsx), language audio (.zip/.mp3) and the CCL Dialogue Master File; segments keep the model answer; the AI splits meaning units in the background (split_meaning_units_v1, references copied from the model answer) and a teacher approves each segment before the dialogue can be published. Re-import updates in place (also the earlier fil-d00001-skin-specialist test dialogues). OpenAI default model gpt-5-mini (retired) -> gpt-5.4-mini.
- 2026-12-18 Live server: imported Venie's Drive dialogues D00001-D00045, D00047, D00050 except D00038/39 (not shared) and D00041 (its sheet is empty) = 44 dialogues x 9 languages (FIL, HIN, ZHO, PAN, ARA, NEP, VIE, URD, GUJ), 5,530 segments, with the master file's title/topic/difficulty, run server-side through scripts.parse/commit (one ImportJob per language, shown in Admin > Import). Drive's BEN, FAS, KOR, SIN, TAM, TEL, YUE are not platform languages, so not imported. All new dialogues are Draft; the hi/pa/ur D00001 test dialogues went back to Draft (script text changed). Audio packaging and AI meaning-unit drafts run in the worker (several hours); teachers then approve each segment before publishing.
- 2026-12-18 Live server: removed the 9 demo dialogues (demo-*), their 6 practice attempts and recordings, and the 2 demo mock tests (with 1 mock attempt). Demo students, courses and resources kept. The live site now has no published dialogues or mock tests until teachers approve the imported ones.
- 2026-12-20 Lesson HTML: inline CSS grid now survives the sanitizer (our own style filter; nh3 cut nested functions like repeat(3, minmax(0, 1fr))), more grid/flex properties, safe inline SVG (no script, foreignObject, animate or external links). Default brand colour back to Benchmark red with the charcoal sidebar; green stays a preset. The live server's saved theme (Green #15803d) must be switched in Settings > Theme.
- 2026-12-21 Deployed f31d7c1 (CI tests, build and deploy passed). Live theme switched from Green (#15803d) to Benchmark red (#d6303c) on the server; name and tagline unchanged.
- 2026-12-21 Full click-through QA on a scratch database (every page and control, all roles, offline, bad input, API fuzzing). Fixed: deleting a mock test showed an error, endless "Loading" when the server is unreachable, API crashes on junk input, blank names and past exam dates accepted at signup, unsafe resource links accepted in drafts, Deactivate / make admin without confirmation, unclear form messages. 533 backend tests pass. Not deployed.
- 2026-12-21 Pushed and deployed the QA fixes (b47f9f5); live site checked read-only, all pages load. Found there: the admin dialogue list took about 3.5 s with 396 dialogues (5,941 queries). Now 14 queries, 3.8 s to 1.1 s locally; same fix for the student list. 535 backend tests pass. Not deployed yet.
- 2026-12-22 Faster meaning unit review (Venie's request, instead of direct database access): the dialogue page shows every segment's meaning units on one page with one Save and approve all button (all or nothing, refused if someone else saved since); Admin > Dialogues has checkboxes to approve and publish many drafts at once, skipping and listing any with missing audio or a failed AI split. Publishing with only spot checks still needs Nipun's OK. 537 backend tests, lint and build pass; checked in the browser on a scratch database. Not deployed.
- 2026-12-22 Client's Round 3 revision. Player: Next locked while a segment plays and while answering, introduction and Segment 1 share one waveform (a repeat plays both), no extra notes in the repeat prompt, Exit Test button, Information 2 spacing back. Mock tests draw 2 random unattempted dialogues (longest-ago ones only when too few are left); migration b8e2d5f1c947 drops the fixed assignments, adds one published Full Mock Test per language with 2+ published dialogues and no mock test, and queues intro waveforms. Dashboard greeting back, red cards, pill buttons everywhere. 546 backend tests, lint and build pass; checked in the browser. Not deployed. Open: which landing page the client expects; the "tttt" announcement is live data to delete in Admin > Announcements.
- 2026-12-22 Home page redesigned (Round 3 "landing page is not updated"): pitch beside the worked feedback example, languages in their own script, a playable example segment, features, mock test format, steps, plans, FAQ; the "Click Here" rows, red strips and grey blocks are gone. Same admin-edited content and anchors; a hero photo still goes behind the hero. All public-page buttons are pills. Lint and build pass; checked on desktop and mobile, with a photo and with no content. Not deployed.
- 2026-12-22 Client's bug list of 22 December and the teacher's scoring answers (fluency error 0.5, pause 3 s, indirect speech = invalid response). Scoring: prompt v3, one mistake charged once (code enforces it; charge_same_mistake_once in scoring.yaml), Invalid tag with the reason, which a teacher can set or clear; a transcript in the wrong script is retried, then sent to the backup speech provider, then held for a teacher. Students: only languages with published dialogues on offer, player clock counts time in the player (counts up with "+" past the limit), camera choice remembered, pass mark 29/45, "not enough speech to judge", clearer empty texts, Recent Attempts opens where the newest attempt is. Admin: plans paid once for N days, courses need a published lesson to be published and can be deleted, lesson edits are not lost silently, dialogue list in pages of 50. Migration c5e9a1d7b382. Backend tests, lint and build pass; checked in the browser. Not tried with the real AI, real Punjabi audio or a real Stripe account. Not deployed.
- 2026-12-22 Review before the deploy, fixed: an old subscription's Stripe events no longer end days paid for with a single payment; a held segment stays in the review queue until Mark reviewed, also after a teacher corrects it; marks of a held segment no longer count in the totals and summary a student gets; a fact added inside a long misquoted sentence is charged; the resource form lists every topic again. Backend tests, lint and build pass.
- 2026-12-22 Deployed the client's bug list (778f2e1, migration c5e9a1d7b382; database backed up first). Live check with the real model on a real Filipino answer: indirect speech is detected; it still lists small emphasis words as insertions at times and a wrong word inside a distorted phrase also as a grammar error (question for the teacher below). Follow-up fix: one or two extra words inside a distorted phrase are not charged again.
- 2026-12-22 Scoring: a wrong word inside a phrase already marked as a distortion is not charged again as a language error (also when quoted with a word or so around it); a separate error in or around it still is. Backend tests pass. Old and new rule compared with the real model on 10 real answers: 2 double charges removed, the one unrelated language error kept. Not deployed.
- 2026-12-23 Mock Test page empty after Venie published all dialogues: migration b8e2d5f1c947 only added a mock test to languages that already had published dialogues, and the live site had none then. Publishing (one or bulk) now adds a published Full Mock Test to a language with 2+ published dialogues and no mock test (services/mock_tests.py); migration d3f7b1c8a426 does it for the 9 languages already published. Lint passes; backend tests pass in CI. Deployed (5f2bbb9); 9 mock tests checked on the live site.
- 2026-12-23 Course ratings (client): a working Rate This Course form (1 to 10 stars, optional review, editable) replaces the pasted block that the sanitiser strips (marked by class ccl-rating), and closes the last lesson of every other course; course_reviews table (migration e9b4c6d2a735), GET/PUT /api/courses/{id}/review, and Ratings and reviews in the admin course editor. Dashboard Go to Courses opens the Courses page. Lint and build pass; form checked in the browser against a stand-in API; backend tests pass in CI. Deployed (3e7488c); placeholder links in the What's Next? lesson filled in on the live site.
- 2026-12-23 Player (client): a 1 s pause, seen and heard, between the introduction and Segment 1 (segment.intro_gap_seconds); the segment waveform now ends with the silence and the chime, at their real place on the timeline; Repeat prompt icon in the brand colour without the dots. No audio re-processing needed. Lint and build pass; played through in the browser with a stand-in API. The client's picture of the Repeat prompt layout was not seen: confirm it matches. Not deployed.
- 2026-12-23 Practice and player (client): an unfinished practice dialogue shows Retry and always starts over (the old attempt is kept as Abandoned, hidden from the student, "Not finished" in the admin); mock tests still show Continue. The countdown (timer.show) and the time limit on an answer (segment.response_window_seconds: null) are off in practice and mock tests; recording.safety_stop_seconds (10 min) ends a recording left running, so it stays under the upload limit. Deployed (ecec9ae, with cda3da3). Follow-up: the 10 s limit of the example segment on Information 2 is removed too (camera.example_record_seconds: null); not deployed.

Questions from the bug list of 2026-12-22:
- Essentials ($29), Pro ($59), Pro Max ($200): which run 30 days and which 90, and what does each include? The Stripe keys and one-off prices are needed too.
- Teacher: check the item 4 examples ("worried" for "nervous", "a bit worried" for "not sure") against the new scoring. One misheard word that affects several meaning units now costs 1 mark in total; is that right next to "1 per meaning unit"?
- May a teacher give full access with no payment and no end date? Which languages launch in January? Is the free offer one practice dialogue (as the site says now) or a mock test?
- Teacher, to confirm: a wrong word inside a phrase already charged as a distortion (e.g. "mahuhang") now costs only the distortion's 1 mark, not 0.5 for grammar as well.
- The only published dialogue (Urdu, d00036-ur) is not marked free, so the free practice dialogue promised on the home page does not exist yet, and sign-up offers only Urdu until more is published.
- Seen in the real answers: the speech service sometimes writes "Thanks for watching!" that the student probably never said, and it is charged as an insertion.
