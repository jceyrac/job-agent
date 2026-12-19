"""After the CV is approved the job is `ready`; Applied must be an offered move (staging feedback, spec 054)."""
from core.transitions import TRANSITIONS


def test_ready_offers_applied_with_a_date():
    ready = {t.status: t for t in TRANSITIONS["ready"] if t.offered}
    assert "applied" in ready and ready["applied"].requires_date
