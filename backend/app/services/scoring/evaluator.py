"""Pipeline step 3: the AI evaluator. It identifies and classifies errors; it never returns scores.

The request (source, Meaning Units, transcript, language guidance) and the model's raw output are stored in
AIScoringRun by the caller. Output is validated with Pydantic, and every active Meaning Unit must be evaluated
exactly once; otherwise the model is asked again with the problem spelled out.
"""
import json
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ...models import LanguageScoringConfig, Segment
from ...settings import BASE_DIR, scoring_config
from ..ai.llm import LLMError, LLMProvider, LLMResult, get_llm

# v2: idioms and fixed expressions (client, 2026-12-15). v3: one mistake charged once, synonyms and contractions are not
# errors, indirect speech (client bug list and teacher's answers, 2026-12-22).
PROMPT_VERSION = "evaluate_segment_v3"
MAX_TRIES = 2


class IdiomItem(BaseModel):
    """An expression in the source that must not be interpreted literally (an idiom, figurative or set phrase)."""
    model_config = ConfigDict(extra="forbid")
    source_expression: str
    meaning: str
    natural_rendering: str


class MUItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meaning_unit: int
    result: Literal["correct", "omission", "distortion"]
    student_interpretation: str
    explanation: str
    suggested_version: str
    confidence: float = Field(ge=0, le=1)
    same_mistake_as: int | None = None  # the MU where this same wrong word is already charged


class InsertionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_text: str
    explanation: str
    confidence: float = Field(ge=0, le=1)


class LanguageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: Literal["grammar", "unidiomatic_usage", "register", "sentence_structure", "pronunciation"]
    student_text: str
    suggested_version: str
    explanation: str
    confidence: float = Field(ge=0, le=1)


class FluencyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: Literal["hesitation", "self_correction"]
    transcript_excerpt: str
    explanation: str
    confidence: float = Field(ge=0, le=1)


class IndirectSpeech(BaseModel):
    """The candidate reported the speaker ("he says he is worried") instead of speaking as them ("I am worried")."""
    model_config = ConfigDict(extra="forbid")
    detected: bool = False
    quote: str = ""
    explanation: str = ""


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idioms: list[IdiomItem] = Field(default_factory=list)  # optional: an omitted list is not a reason to retry
    meaning_units: list[MUItem]
    insertions: list[InsertionItem]
    language_quality: list[LanguageItem]
    fluency: list[FluencyItem]
    indirect_speech: IndirectSpeech = Field(default_factory=IndirectSpeech)
    transcript_quality: Literal["good", "uncertain", "poor"]
    overall_feedback: str
    confidence: float = Field(ge=0, le=1)


@dataclass
class EvaluationOutcome:
    evaluation: Evaluation
    request: dict
    results: list[LLMResult] = field(default_factory=list)  # one per try
    quote_problems: list[str] = field(default_factory=list)

    @property
    def last(self) -> LLMResult:
        return self.results[-1]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'-]", " ", (s or "").lower())).strip()


def build_request(segment: Segment, transcript: str, fillers: list[dict], config: LanguageScoringConfig | None) -> dict:
    mus = [m for m in segment.meaning_units if m.active]
    guidance = ""
    if config:
        parts = [("Grammar guidance", config.grammar_guidelines), ("Register guidance", config.register_guidelines),
                 ("Additional guidance", config.ai_prompt_addition)]
        guidance = "## Guidance for " + segment.target_language.name + "\n" + "\n".join(
            f"- {label}: {text}" for label, text in parts if text)
    system = (BASE_DIR / "app" / "prompts" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8").format(
        source_language=segment.source_language.name, target_language=segment.target_language.name,
        language_guidance=guidance)
    user = {
        "source_segment": segment.transcript,
        "meaning_units": [{"meaning_unit": m.meaning_unit_number, "meaning": m.meaning,
                           "reference_rendering": m.reference_interpretation} for m in mus],
        "candidate_transcript": transcript,
        "candidate_filler_words": [f["text"] for f in fillers],
    }
    return {"system": system, "user": json.dumps(user, ensure_ascii=False, indent=1),
            "mu_numbers": [m.meaning_unit_number for m in mus]}


def coverage_problem(ev: Evaluation, mu_numbers: list[int]) -> str:
    got = [m.meaning_unit for m in ev.meaning_units]
    missing = sorted(set(mu_numbers) - set(got))
    extra = sorted(set(got) - set(mu_numbers))
    dupes = sorted({n for n in got if got.count(n) > 1})
    problems = []
    if missing:
        problems.append(f"Meaning units {missing} were not evaluated.")
    if extra:
        problems.append(f"Meaning units {extra} do not exist.")
    if dupes:
        problems.append(f"Meaning units {dupes} were evaluated more than once.")
    return " ".join(problems)


def quote_problems(ev: Evaluation, transcript: str) -> list[str]:
    """Quotes that do not appear in the transcript (kept, but the segment is flagged for review)."""
    t = _norm(transcript)
    quotes = [m.student_interpretation for m in ev.meaning_units] + [i.student_text for i in ev.insertions] + \
             [i.student_text for i in ev.language_quality] + [i.transcript_excerpt for i in ev.fluency]
    return [q for q in quotes if q and _norm(q) and _norm(q) not in t]


# Contractions with one clear full form. "'s" and "'d" are ambiguous, so both readings are tried ("it's" = it is / it has).
_CONTRACTIONS = (("won't", ("will not",)), ("can't", ("cannot", "can not")), ("n't", (" not",)), ("'re", (" are",)),
                 ("'ve", (" have",)), ("'ll", (" will",)), ("'m", (" am",)), ("'s", (" is", " has")),
                 ("'d", (" would", " had")))


def _spoken_forms(text: str) -> set[str]:
    forms = {_norm((text or "").replace("\u2019", "'"))}
    for short, fulls in _CONTRACTIONS:
        forms = {f.replace(short, full) for f in forms for full in (fulls if short in f else (short,))}
    return {_norm(f) for f in forms}


def _only_contraction(student: str, suggested: str) -> bool:
    """"it's" against "it is": the same words, so not a language error (client, 2026-12-22)."""
    return bool(_norm(student) and _norm(suggested)) and bool(_spoken_forms(student) & _spoken_forms(suggested))


def charge_once(ev: Evaluation) -> Evaluation:
    """Enforce "one mistake is charged once" on what the model returned, without a second opinion on the errors:
    wording already charged as a distortion is not charged again as an insertion or a language error, the same wording
    is not listed twice in one section, and a contraction is not a language error. The raw answer stays in the run."""
    distorted = [q for m in ev.meaning_units if m.result == "distortion" and (q := _norm(m.student_interpretation))]
    charged = {m.meaning_unit for m in ev.meaning_units if m.result != "correct" and m.same_mistake_as is None}
    for m in ev.meaning_units:
        # Only a pointer to another MU that is itself charged counts; anything else is charged normally.
        if m.result == "correct" or m.same_mistake_as not in charged:
            m.same_mistake_as = None

    def inside_distortion(text: str) -> bool:
        t = _norm(text)
        # One or two words, or most of the distorted wording, are the same mistake. A longer piece of a long quote can be
        # a separate, added fact ("and my brother is a doctor").
        n = len(t.split())
        return bool(t) and any(f" {t} " in f" {q} " and (n <= 2 or 2 * n >= len(q.split())) for q in distorted)

    def around_distortion(text: str) -> bool:
        # The distorted wording quoted with a word or so around it ("the mahuhang mole" for "mahuhang").
        t = _norm(text)
        return any(f" {q} " in f" {t} " and 2 * len(q.split()) >= len(t.split()) for q in distorted)

    insertions, seen = [], set()
    for i in ev.insertions:
        key = _norm(i.student_text)
        if inside_distortion(i.student_text) or (key and key in seen):
            continue
        seen.add(key)
        insertions.append(i)
    language, seen_lq = [], set()
    for e in ev.language_quality:
        key = _norm(e.student_text)
        # A wrong word in a phrase that already lost its mark costs nothing more (decided 2026-12-22; the teacher may still change it).
        if inside_distortion(e.student_text) or around_distortion(e.student_text):
            continue
        if key and (key in seen or (key, e.error) in seen_lq):
            continue
        if _only_contraction(e.student_text, e.suggested_version):
            continue
        seen_lq.add((key, e.error))
        language.append(e)
    ev.insertions, ev.language_quality = insertions, language
    return ev


def mock_evaluation(request: dict) -> dict:
    """Keyless dev: an MU counts as correct when its reference rendering appears in the transcript."""
    data = json.loads(request["user"])
    t = _norm(data["candidate_transcript"])
    items = []
    for m in data["meaning_units"]:
        ref = _norm(m["reference_rendering"])
        ok = bool(ref) and ref in t
        items.append({"meaning_unit": m["meaning_unit"], "result": "correct" if ok else "omission",
                      "student_interpretation": m["reference_rendering"] if ok else "",
                      "explanation": "" if ok else f'"{m["meaning"]}" was not found in your interpretation.',
                      "suggested_version": m["reference_rendering"], "confidence": 0.8})
    return {"idioms": [], "meaning_units": items, "insertions": [], "language_quality": [], "fluency": [],
            "transcript_quality": "uncertain", "confidence": 0.8,
            "overall_feedback": "Development mode: this feedback comes from a simple text match, not the AI evaluator."}


def evaluate(segment: Segment, transcript: str, fillers: list[dict], config: LanguageScoringConfig | None,
             llm: LLMProvider | None = None) -> EvaluationOutcome:
    request = build_request(segment, transcript, fillers, config)
    llm = llm or get_llm(mock_fallback=lambda system, user, schema: mock_evaluation(request))
    schema = Evaluation.model_json_schema()
    user = request["user"]
    outcome_results: list[LLMResult] = []
    last_error = ""
    for _ in range(MAX_TRIES):
        prompt = user if not last_error else (
            user + f"\n\nYour previous answer was rejected: {last_error} Return the full corrected JSON.")
        result = llm.generate_json(request["system"], prompt, schema, "segment_evaluation")
        outcome_results.append(result)
        try:
            ev = Evaluation.model_validate(result.data)
        except ValidationError as e:
            last_error = f"It did not match the schema ({e.errors()[0]['loc']}: {e.errors()[0]['msg']})."
            continue
        problem = coverage_problem(ev, request["mu_numbers"])
        if problem:
            last_error = problem
            continue
        if scoring_config().get("charge_same_mistake_once", True):
            ev = charge_once(ev)
        else:
            for m in ev.meaning_units:
                m.same_mistake_as = None
        return EvaluationOutcome(ev, request, outcome_results, quote_problems(ev, transcript))
    err = LLMError(f"Evaluator output rejected after {MAX_TRIES} tries: {last_error}")
    err.raw = {"tries": [r.data for r in outcome_results]}
    raise err
