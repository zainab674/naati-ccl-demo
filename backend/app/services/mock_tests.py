"""Every language with enough published dialogues has a mock test, without an admin having to define one."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import ContentStatus, Dialogue, LanguagePair, MockTest
from ..settings import ccl_config


def ensure_mock_tests(db: Session, pair_ids: set[uuid.UUID]) -> None:
    """Call after publishing dialogues: adds a published Full Mock Test to each of these languages that now has enough
    published dialogues and no mock test. One an admin set to Draft or Archived counts, so hiding it sticks."""
    db.flush()
    need = ccl_config()["mock_test"]["dialogues_per_test"]
    for pair_id in pair_ids:
        published = db.scalar(select(func.count()).select_from(Dialogue).where(
            Dialogue.language_pair_id == pair_id, Dialogue.status == ContentStatus.PUBLISHED))
        if published < need or db.scalar(select(MockTest.id).where(MockTest.language_pair_id == pair_id).limit(1)):
            continue
        key = f"full-mock-{db.get(LanguagePair, pair_id).lote.code}"
        if db.scalar(select(MockTest.id).where(MockTest.key == key)):  # used by an admin for another language
            key += f"-{uuid.uuid4().hex[:6]}"
        try:
            with db.begin_nested():
                db.add(MockTest(key=key, title="Full Mock Test", language_pair_id=pair_id, status=ContentStatus.PUBLISHED))
        except IntegrityError:
            pass  # another request published at the same moment and added it
