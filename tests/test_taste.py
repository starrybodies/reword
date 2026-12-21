"""Synthetic taste curation, scoped learning and bounded application."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from reword import build_request
from voice_context import TRAIT_FIELDS, compact_voice
from voice_learning import (apply_learning_proposal, build_learning_request, collection_status,
                            compile_profile)
from voice_store import (add_sample, add_taste, create_collection, forget_evidence,
                         load_collection, rollback_profile, set_learning, validate_collection)


def example(store, **options):
    kwargs = dict(text="When the bell rang, we were still setting the table.", direction="love",
                  reason="I love the moment of recognition without a moral.", label="A synthetic clipping",
                  destination="essay/letters")
    return add_taste(store, **{**kwargs, **options})


def learn(store, destination="essay/letters", automatic=False, **traits):
    request = build_learning_request(store, destination)
    data = request["input"]
    proposal = {"traits": traits, "request_hash": data["request_hash"], "evidence_ids": data["evidence_ids"]}
    return apply_learning_proposal(store, request, proposal, automatic=automatic)


class PrivateLibrary(unittest.TestCase):
    def test_original_schema_opt_in_history_and_reversal(self):
        old = create_collection("Synthetic")
        self.assertNotIn("taste", old)
        first = example(old)
        self.assertNotIn("taste", old)
        self.assertFalse(first["learning_enabled"])
        self.assertEqual(first["samples"], [])
        self.assertEqual(first, example(first))
        changed = example(first, direction="dislike", reason="Now the ending feels rehearsed.")
        third = example(changed)
        self.assertEqual([v["direction"] for v in third["taste"]], ["love", "dislike", "love"])
        self.assertEqual(len(set(third["pending_evidence_ids"])), 3)
        self.assertEqual(third, example(third))
        self.assertEqual(validate_collection(third), third)

    def test_refuse_malformed_or_modified_taste(self):
        empty = create_collection("Synthetic")
        for values in ({"direction": "authored"}, {"reason": " "}, {"reason": "x" * 2001},
                       {"text": ""}, {"label": "x" * 201}, {"destination": "agent"},
                       {"destination": "agent/task"}, {"destination": "chat/Bad"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                example(empty, **values)
        store = example(empty)
        for values in ({"direction": "dislike"}, {"reason": "Replaced"}, {"role": "authored"},
                       {"destination": "chat"}, {"text": "Changed"}, {"label": "Replacement"}):
            changed = deepcopy(store)
            changed["taste"][0].update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_collection(changed)

    def test_scope_budget_and_provenance(self):
        store = example(create_collection("Synthetic"))
        record = store["taste"][0]
        for scope in ("general", "essay", "essay/sibling", "email"):
            excluded = build_learning_request(store, scope)
            self.assertFalse(excluded["input"]["evidence"])
            self.assertNotIn("bell rang", json.dumps(excluded))
        size = sum(len(record[key]) for key in ("text", "reason", "label"))
        small = build_learning_request(store, "essay/letters", max_evidence_chars=size - 1)
        self.assertEqual(small["input"]["coverage"]["minimum_budget_for_next_record"], size)
        self.assertNotIn("bell rang", json.dumps(small))
        data = build_learning_request(store, "essay/letters", max_evidence_chars=size)["input"]
        self.assertEqual(data["coverage"]["shown_evidence_basis"], "taste-guidance")
        self.assertEqual(data["evidence"][0]["role"], "taste-reference")
        self.assertEqual(data["evidence"][0]["direction"], "love")
        self.assertEqual(data["evidence_ids"], [record["id"]])
        self.assertEqual(data["authored_anchors"], [])
        status = collection_status(store)
        self.assertEqual(status["taste_count"], 1)
        self.assertEqual(status["authored_sample_count"], 0)
        self.assertEqual(status["pending_taste_ids"], [record["id"]])
        self.assertEqual(status["destinations"]["essay/letters"]["pending_taste_count"], 1)
        self.assertNotIn("recognition", json.dumps(status))

    def test_consent_distillation_and_forgetting(self):
        store = example(create_collection("Synthetic"))
        entry = store["taste"][0]
        with self.assertRaises(ValueError):
            learn(store, automatic=True, taste="Leave the last detail unexplained")
        store = learn(set_learning(store, True), automatic=True, taste="Leave the last detail unexplained")
        card = compile_profile(store, "essay/letters")
        self.assertEqual(card["traits"]["taste"], "Taste direction: Leave the last detail unexplained")
        self.assertNotIn("recognition", json.dumps(card))
        self.assertNotIn("bell rang", json.dumps(card))
        self.assertNotIn("traits", compile_profile(store, "essay/other"))
        self.assertNotIn("traits", compile_profile(store, "agent"))
        self.assertEqual(collection_status(store)["profiles"]["essay/letters"]["basis"], "taste-guidance")
        self.assertEqual(store["pending_evidence_ids"], [])
        self.assertEqual(store["profiles"]["essay/letters"]["evidence_ids"], [entry["id"]])
        purged = forget_evidence(store, entry["id"])
        self.assertNotIn("bell rang", json.dumps(purged))
        self.assertNotIn("unexplained", json.dumps(purged))
        with self.assertRaises(ValueError):
            rollback_profile(purged, 1)

    def test_taste_only_rejects_excerpt_as_trait_and_preserves_direction(self):
        excerpt = "Our beautiful images carry hidden names from the orchard."
        store = example(create_collection("Synthetic"), text=excerpt, direction="dislike",
                        reason="The greeting assumes we know each other.")
        with self.assertRaisesRegex(ValueError, "copying"):
            learn(store, taste=excerpt[4:])
        store = learn(store, taste="Avoid familiar greetings in first contact")
        result = build_request("We have opened a workshop.", mode="me", destination="essay/letters",
                               profile=compile_profile(store, "essay/letters"))
        self.assertIn("Avoid familiar greetings", result["input"]["voice"]["traits"]["taste"])
        self.assertNotIn("orchard", json.dumps(result))
        self.assertNotIn("assumes", json.dumps(result))
        self.assertNotIn("clipping", json.dumps(result))
        self.assertFalse(result["meta"]["traits_deferred"])

    def test_authored_anchor_does_not_turn_dislike_into_authorship(self):
        store = add_sample(create_collection("Synthetic"), "Leave the kettle on.", destination="essay/letters")
        store = learn(store, rhythm="Short sentences with a quiet finish")
        store = example(store, direction="dislike", reason="The conclusion tries to explain the joke.")
        store = learn(store, restraint="Avoid spelling out the joke")
        card = compile_profile(store, "essay/letters")["traits"]
        self.assertEqual(card["rhythm"], "Short sentences with a quiet finish")
        self.assertEqual(card["restraint"], "Taste direction: Avoid spelling out the joke")
        self.assertEqual(collection_status(store)["authored_sample_count"], 1)

    def test_extended_observations_and_bounded_selection(self):
        traits = {"worldview": "Notice the cost in ordinary details",
                  "taste": "Favor a concrete scene over the label",
                  "reasoning": "Move from consequence to cause",
                  "humor": "Let the dry aside hang",
                  "restraint": "Leave the image alone",
                  "structure": "Delay the reveal until the closing line",
                  "conviction": "Keep qualifiers close to the evidence",
                  "range": "Use a warmer register in replies"}
        store = learn(example(create_collection("Synthetic")), **traits)
        profile = compile_profile(store, "essay/letters")
        self.assertEqual(set(compact_voice(profile)["traits"]), set(traits))
        profile["preferences"] = ["Retain the original character names"]
        profile["avoid"] = ["False intimacy"]
        for mode, key in (("sharpen", "conviction"), ("deepen", "reasoning"), ("enliven", "humor"),
                          ("distill", "restraint"), ("surprise", "worldview"), ("me", "range")):
            card = compact_voice(profile, "essay/letters", mode=mode)
            self.assertEqual(len(card["traits"]), 6)
            self.assertIn(key, card["traits"])
            self.assertIn("taste", card["traits"])
            self.assertEqual(card["preferences"], profile["preferences"])
            self.assertEqual(card["avoid"], profile["avoid"])
            self.assertEqual(set(card["traits_deferred"]), set(traits) - set(card["traits"]))
        prompt = build_request("Please join us for this week's performance.", mode="enliven",
                               destination="essay/letters", profile=profile)
        self.assertLessEqual(prompt["meta"]["guidance"]["characters"], 4000)
        self.assertEqual(len(prompt["meta"]["traits_deferred"]), 2)
        self.assertIn("humor", prompt["input"]["voice"]["traits"])
        legacy = {key: "Short sentences" for key in TRAIT_FIELDS[:6]}
        self.assertEqual(compact_voice({"traits": legacy}, mode="sharpen")["traits"], legacy)


class TasteCLI(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.path = Path(private.name) / "writer.json"
        self.run_voice("create", "--name", "Synthetic writer")

    def run_voice(self, action, *args, text=None, status=0):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/reword.py"), "voice", action,
                                 str(self.path), *args], input=text, text=True, capture_output=True,
                                env={k: v for k, v in os.environ.items() if k != "REWORD_VOICE"})
        self.assertEqual(result.returncode, status, result.stderr)
        if status == 0:
            return json.loads(result.stdout)

    def test_private_cli_add_list_refine_and_erase(self):
        record = self.run_voice("taste", "-", "--dislike", "--destination", "email/updates",
                                "--reason", "The praise feels unearned.", "--label", "Launch draft",
                                text="Unparalleled advances in button design.")
        self.assertNotIn("unearned", json.dumps(record))
        self.assertNotIn("Unparalleled", json.dumps(record))
        self.assertEqual(record["refresh_destination"], "email/updates")
        self.assertFalse(load_collection(self.path)["learning_enabled"])
        self.assertIn(record["taste_id"], record["status"]["pending_taste_ids"])
        before = self.path.read_bytes()
        summary = self.run_voice("taste", "--list")["taste"][0]
        self.assertEqual(summary["label"], "Launch draft")
        self.assertNotIn("text", summary)
        self.assertNotIn("reason", summary)
        self.assertFalse(self.run_voice("taste", "--list", "--destination", "email/other")["taste"])
        detail = self.run_voice("taste", "--list", "--details")["taste"][0]
        self.assertEqual(detail["text"], "Unparalleled advances in button design.")
        self.assertEqual(detail["reason"], "The praise feels unearned.")
        request = self.run_voice("refine", "--destination", "email/updates")
        self.assertEqual(request["input"]["evidence"][0]["direction"], "dislike")
        self.assertEqual(before, self.path.read_bytes())
        self.run_voice("forget", summary["id"])
        self.assertFalse(self.run_voice("taste", "--list")["taste"])

    def test_conflicting_or_ambiguous_requests_fail_without_writing(self):
        before = self.path.read_bytes()
        for args in (("-", "--love"), ("-", "--love", "--dislike", "--reason", "Conflict"),
                     ("-", "--list"), ("--list", "--label", "X"), ("--dislike", "--reason", "No excerpt")):
            self.run_voice("taste", *args, text="Synthetic clip.", status=2)
        self.assertEqual(before, self.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
