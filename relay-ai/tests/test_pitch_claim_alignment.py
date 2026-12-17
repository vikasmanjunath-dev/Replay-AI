"""Guard the finalized pitch deck against claims that diverge from the build."""

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
DECK = ROOT / "deliverables" / "RELAY_AI_Hackathon_Pitch_Deck_Aligned_v3.pptx"


def _presentation_text():
    with ZipFile(DECK) as archive:
        parts = (
            name
            for name in archive.namelist()
            if name.startswith(("ppt/slides/slide", "ppt/notesSlides/notesSlide"))
            and name.endswith(".xml")
        )
        return "\n".join(
            " ".join(
                element.text or ""
                for element in ElementTree.fromstring(archive.read(name)).iter()
                if element.tag.endswith("}t")
            )
            for name in parts
        )


def _slide_text(slide_number: int) -> str:
    with ZipFile(DECK) as archive:
        path = f"ppt/slides/slide{slide_number}.xml"
        root = ElementTree.fromstring(archive.read(path))
        return " ".join(
            element.text or ""
            for element in root.iter()
            if element.tag.endswith("}t")
        )


def test_pitch_deck_describes_the_real_three_stage_pipeline():
    text = _presentation_text()
    assert "Three model stages" in text
    assert "Stage A · model" in text
    assert "Stage B · model" in text
    assert "Stage C · model" in text
    assert "Deterministic runner" in text
    assert "Human approval" in text
    assert "GitHub" in text


def test_pitch_deck_uses_real_lifecycle_and_protected_action_claims():
    text = _presentation_text()
    assert "AWAITING_HUMAN_APPROVAL" in text
    assert "COMMITTED" in text
    assert "REJECTED" in text and "FAILED" in text and "CANCELLED" in text
    assert "PR_CREATED and RESOLVED are not pipeline statuses" in text
    assert "published branch" in text
    assert "Relay does not push, merge, or deploy" in text
    assert "APPROVED > PR_CREATED > RESOLVED" not in text
    assert "Five specialists" not in text
    assert "pull request after approval" not in text.lower()


def test_closing_slide_headline_fits_without_wrapping_into_subtitle():
    text = _presentation_text()
    assert "One tested change out." in text
    assert "Agents do the work. Humans hold the decision." in text


def test_high_risk_capability_claims_keep_their_real_boundaries():
    architecture = _slide_text(7)
    assert "Optional Switch notifier outbound status only" in architecture
    assert "Needs: Gemini key + Docker; optional Switch API key + room." in architecture
    assert "Allow-listed local Git target apply and commit after approval" in architecture

    switch = _slide_text(8)
    assert "When configured" in switch
    assert "no PR is created" in switch
    assert "Live room delivery requires an owner-provisioned agent key" in switch

    demo = _slide_text(9)
    assert "ILLUSTRATIVE SCENARIO" in demo
    assert "Human approval awaiting" in demo
    assert "Not a screenshot of a finished product" in demo

    security = _slide_text(10)
    assert "No network, resource limits, no host fallback in production" in security
    assert "Merge and deployment stay manual and are out of MVP scope" in security

    comparison = _slide_text(12)
    assert "Illustrative comparison of design goals, not a benchmark." in comparison
