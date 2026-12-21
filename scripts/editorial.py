"""Select a bounded editing brief. The host judges meaning, writes and compares.

Only fixed directives from this module reach the instruction channel. Cue matches
are hints, never evidence. The source, conversation and writer's answer stay data.
"""
from __future__ import annotations

import re

MODES = {
    "auto": "Choose the smallest intervention that makes the piece work. Rethink the angle if a clean sentence still says little.",
    "sharpen": "Put the decision, action or contested point where the reader can see it. Give the verb an owner. Cut only hedges that add no uncertainty.",
    "deepen": "Develop a relationship already in the material. What changes when two details meet? Give the reader room to see the implication and keep its limits visible.",
    "enliven": "Find the telling action, sound, aside or comic beat already here. Let it set the pace. Keep the author's temperature. Resist decorative imagery.",
    "distill": "Find the sentence the reader needs to carry away. Retain its necessary support and qualifications. Spend no words restating it.",
    "challenge": "Read as a skeptical intended reader. Test the premise, evidence, stakes and implied promises. Distinguish a gap in the text from a factual error.",
    "surprise": "Test a different entry point. Try the consequence first, put two supplied facts together, or let the reader try the thing. Reject a trick that obscures the point.",
    "me": "Prioritize what this writer notices, how they arrive at a thought and what they leave unsaid. Fit this occasion. Avoid imitating surface quirks.",
    "light": "Fix friction with the fewest necessary edits. Keep the structure.",
    "rewrite": "Improve sentences and paragraph flow. Retain useful structure.",
    "deep": "Reorganize as needed for the reader. Preserve every supported claim.",
}

# English cues supplement the model's judgment. They never determine that a
# question is required, and never require a rewrite of an effective passage.
_INVITE = re.compile(r"\b(?:join us|you['’]re invited|register (?:for|now)|book (?:a|your)|live ?stream|rsvp|invitation)\b", re.I)
_PITCH = re.compile(
    r"\b(?:introduc(?:e|ing)|announce(?:ment|d|s)?|launch(?:es|ing|ed)?|revolutionary|"
    r"game[ -]chang(?:er|ing)|powerful new|transformative|seamless(?:ly)?|"
    r"empower(?:s|ing)?|unlock(?:s|ing)?|our (?:solution|mission|commitment)|"
    r"we (?:make it (?:easy|simple)|built this|help)|more accessible|spend (?:less|more) time)\b", re.I)
_PROOF = re.compile(r"\b(?:because|proof|caused|led to|demonstrates?|confirms?|guarantees?|proves?|according to)\b", re.I)

_LENSES = {
    "invitation": "Let the occasion earn the invitation. Say what people can do and when. Avoid invented familiarity, pressure or a contrived hook.",
    "demonstration": "Set the announcement aside. What could a reader do, see or tell a friend? Try that first, then restore the name and scope where needed.",
    "evidence": "Separate observation from interpretation. Put the limit of the evidence close to the conclusion.",
    "exchange": "Answer the actual question. Keep the gesture that matters between these people. Omit shared background.",
    "story": "Find where the thought turns. A detail can carry a feeling without an explanation after it.",
    "technical": "Keep the exact sequence, failure conditions and reproducible details. Write for the person using them.",
    "application": "Use the work itself to show fit. Preserve the writer's exact contribution and the role sought.",
    "general": "Look for the detail that earns the reader's attention. Keep routine writing easy to use.",
    "agent": "Keep the desired outcome and every operational constraint.",
}


def lens_for(visible: str, channel: str, genre: str) -> str:
    if channel == "agent":
        return "agent"
    if genre == "technical":
        return "technical"
    if channel == "cover-letter":
        return "application"
    if channel in {"chat", "text-message"}:
        return "exchange"
    if channel == "essay" or genre == "creative":
        return "story"
    if _INVITE.search(visible):
        return "invitation"
    if _PITCH.search(visible):
        return "demonstration"
    if _PROOF.search(visible):
        return "evidence"
    if channel == "email":
        return "exchange"
    return "general"


def editing_plan(visible: str, *, channel: str, genre: str, mode: str, personalized: bool,
                 no_questions: bool, answered: bool) -> tuple[dict, str]:
    """Return host metadata and a short direction; never expose source in it."""
    lens = lens_for(visible, channel, genre)
    agent = channel == "agent"
    if mode == "challenge":
        return ({"mode": mode, "lens": lens, "output": "critique", "interview": False},
                MODES[mode] + (" Check permissions, scope and the test for completion." if agent else "") +
                " Return a critique only. Quote the shortest relevant phrase, explain its effect, and give a concrete repair. "
                "Prioritize up to three issues. Identify what to keep. If it works, say why. No rewrite or follow-up questions.")
    if agent:
        # An operational brief must remain executable even if asked to surprise.
        return ({"mode": mode, "lens": lens, "output": "copy", "interview": False},
                MODES[mode] if mode in {"light", "deep", "rewrite", "distill", "sharpen"} else _LENSES[lens])
    can_ask = not (answered or no_questions)
    allow_interview = can_ask and (
        mode in {"deepen", "enliven", "surprise", "deep", "me"} or
        (mode == "auto" and lens not in {"exchange", "technical", "application"}))
    direction = MODES[mode]
    if mode not in {"light", "rewrite"}:
        direction += " " + _LENSES[lens]
    if mode == "me" and not personalized:
        if answered:
            raise ValueError("Supply voice evidence through --voice or --profile. Use --answer only for factual additions.")
        if allow_interview:
            return ({"mode": mode, "lens": lens, "output": "sample-request", "interview": True},
                    "No voice supplied. Ask one question inviting a short sample the writer chose. "
                    "Return the question alone. Use a sample only for style. Never save it automatically.")
        direction += " No saved voice supplied. Work from the draft's own habits."
    if answered:
        direction += " Treat the author's answer as additional source facts. Weave them into the copy."
    if allow_interview:
        direction += (" If all you have is an interchangeable benefit without a demonstration, or a useful edit depends "
                      "on a missing fact, return one specific question alone. Ask about the actual change, observed moment "
                      "or consequence. Skip the question if the material already suffices.")
    else:
        direction += " Ask no follow-up questions. State only what the source supports."
    direction += " Otherwise return only finished copy." if allow_interview else " Return only finished copy."
    return ({"mode": mode, "lens": lens, "output": "copy-or-question" if allow_interview else "copy",
             "interview": allow_interview}, direction)
