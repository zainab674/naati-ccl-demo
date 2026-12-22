"""Deduction engine: pure functions, no database, no AI. Every number comes from config/scoring.yaml.

    Accuracy & Completeness : omission / distortion x MU weight, insertion  (default -1 each)
    Language Quality        : per occurrence (default -0.5); pronunciation is review-only unless switched on
    Fluency                 : per occurrence (default -0.5); pauses and start delays come from audio analysis
    Repeats                 : per segment repeat beyond free_repeats_per_dialogue (default -1), per dialogue
An admin override replaces the computed deduction of one item. Scores are floored at 0.
"""
from dataclasses import dataclass, field

ACCURACY_KEYS = {"Omission": "omission", "Distortion": "distortion", "Insertion": "insertion", "Correct": None}
LANGUAGE_KEYS = {"Grammar": "grammar", "UnidiomaticUsage": "unidiomatic_usage", "Register": "register",
                 "SentenceStructure": "sentence_structure", "Pronunciation": "pronunciation"}
FLUENCY_KEYS = {"Pause": "pause", "StartDelay": "start_delay", "Hesitation": "hesitation",
                "SelfCorrection": "self_correction"}


@dataclass
class Item:
    criterion: str                # "accuracy" | "language" | "fluency"
    type: str                     # enum value, e.g. "Omission", "Grammar", "Pause"
    weight: float = 1.0           # Meaning Unit weight (accuracy only)
    override: float | None = None  # admin-revised deduction
    charged: bool = True          # False: the same mistake is already charged on another Meaning Unit


@dataclass
class ItemResult:
    deduction: float
    needs_review: bool = False


@dataclass
class Totals:
    accuracy: float = 0.0
    language: float = 0.0
    fluency: float = 0.0

    @property
    def total(self) -> float:
        return round(self.accuracy + self.language + self.fluency, 2)

    def add(self, other: "Totals") -> "Totals":
        return Totals(round(self.accuracy + other.accuracy, 2), round(self.language + other.language, 2),
                      round(self.fluency + other.fluency, 2))


@dataclass
class DialogueScore:
    deductions: Totals
    score: float
    maximum: float
    passing: float
    repeat_deduction: float = 0.0  # included in score, kept apart from the three criteria

    @property
    def passed(self) -> bool:
        return self.score >= self.passing


@dataclass
class MockScore:
    total: float
    maximum: float
    passed: bool
    reasons: list[str] = field(default_factory=list)


def item_deduction(item: Item, cfg: dict) -> ItemResult:
    p = cfg["penalties"]
    if item.criterion == "accuracy":
        key = ACCURACY_KEYS.get(item.type)
        if key is None or not item.charged:
            value = 0.0
        else:
            value = float(p["accuracy_completeness"][key])
            if key != "insertion" and p["accuracy_completeness"].get("use_meaning_unit_weight", True):
                value *= item.weight
        result = ItemResult(value)
    elif item.criterion == "language":
        key = LANGUAGE_KEYS[item.type]
        if key == "pronunciation" and not cfg.get("pronunciation_auto_deduct", False):
            result = ItemResult(0.0, needs_review=True)
        else:
            result = ItemResult(float(p["language_quality"][key]))
    elif item.criterion == "fluency":
        result = ItemResult(float(p["fluency"][FLUENCY_KEYS[item.type]]))
    else:
        raise ValueError(f"Unknown criterion {item.criterion}")
    if item.override is not None:
        result = ItemResult(max(0.0, float(item.override)), needs_review=False)
    result.deduction = round(result.deduction, 2)
    return result


def _invalid_deduction(item: Item, cfg: dict) -> ItemResult:
    """An invalid response (indirect speech) counts as nothing transferred: every Meaning Unit costs an omission,
    whatever the student said, and nothing else is charged on top."""
    if item.criterion == "accuracy" and item.type != "Insertion":
        return item_deduction(Item("accuracy", "Omission", item.weight, item.override), cfg)
    return ItemResult(0.0 if item.override is None else round(max(0.0, float(item.override)), 2))


def segment_totals(items: list[Item], cfg: dict, invalid: bool = False) -> tuple[Totals, list[ItemResult]]:
    results = [_invalid_deduction(i, cfg) if invalid else item_deduction(i, cfg) for i in items]
    t = Totals()
    for item, r in zip(items, results, strict=True):
        setattr(t, item.criterion, round(getattr(t, item.criterion) + r.deduction, 2))
    return t, results


def penalised_repeats(repeats: int, cfg: dict) -> int:
    """Repeats in one dialogue that cost marks: those beyond the free allowance."""
    return max(0, repeats - int(cfg.get("free_repeats_per_dialogue", 0)))


def repeat_deduction(repeats: int, cfg: dict) -> float:
    return round(penalised_repeats(repeats, cfg) * float(cfg["penalties"].get("repeat", 0)), 2)


def dialogue_score(segments: list[Totals], maximum: float, passing: float, cfg: dict,
                   meaning_units: int | None = None, repeats: int = 0) -> DialogueScore:
    total = Totals()
    for s in segments:
        total = total.add(s)
    norm = cfg.get("accuracy_normalisation") or {}
    if norm.get("enabled") and meaning_units:
        # Same accuracy budget whatever the number of Meaning Units the dialogue was split into (docs/AUDIT.md 4.4):
        # each MU error costs reference/meaning_units marks instead of 1.
        factor = float(norm["reference_meaning_units"]) / meaning_units
        total = Totals(round(total.accuracy * factor, 2), total.language, total.fluency)
    rep = repeat_deduction(repeats, cfg)
    score = maximum - total.total - rep
    if cfg.get("floor_at_zero", True):
        score = max(0.0, score)
    return DialogueScore(total, round(score, 2), maximum, passing, rep)


def mock_score(dialogues: list[DialogueScore], pass_total: float) -> MockScore:
    total = round(sum(d.score for d in dialogues), 2)
    maximum = round(sum(d.maximum for d in dialogues), 2)
    reasons = []
    if total < pass_total:
        reasons.append(f"Total {total:g} is below the pass mark of {pass_total:g}.")
    for i, d in enumerate(dialogues, start=1):
        if not d.passed:
            reasons.append(f"Dialogue {i} scored {d.score:g}, below the minimum of {d.passing:g}.")
    return MockScore(total, maximum, not reasons, reasons)
