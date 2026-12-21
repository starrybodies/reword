#!/usr/bin/env python3
"""Prepare anonymous offline writing comparisons and score declared human ballots."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import unicodedata

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "reword.writers.1"
MARKER = '<script type="application/json" id="packet">null</script>'
PREFER = ("A", "B", "tie", "neither")
SCALES = {
    "publish": PREFER, "voice": PREFER + ("unsure",), "idea": PREFER,
    "edit_A": ("none", "light", "heavy", "rewrite"),
    "edit_B": ("none", "light", "heavy", "rewrite"),
    "fact_A": ("clear", "minor", "major", "unsure"),
    "fact_B": ("clear", "minor", "major", "unsure"),
}
RECALL = ("A", "B", "both", "neither")
LIMIT = 20_000_000


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fields(obj, names, kind):
    require(isinstance(obj, dict) and set(obj) == set(names), f"Unexpected or missing {kind} fields")


def unique_pairs(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Repeated JSON property")
    return result


def read(path):
    with Path(path).open("rb") as handle:
        data = handle.read(LIMIT + 1)
    require(len(data) <= LIMIT, "File exceeds 20 MB")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_pairs)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def outside(path):
    require(not path.resolve().is_relative_to(ROOT), "Keep private files outside Reword")


def write(path, text):
    outside(path)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        handle.write(text)


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def check_cases(data):
    fields(data, ("candidate", "split", "cases"), "input")
    require(data["split"] in ("holdout", "development"), "Set split to holdout or development")
    require(isinstance(data["candidate"], str) and 0 < len(data["candidate"].strip()) <= 160,
            "Identify the frozen Reword build")
    require(type(data["cases"]) is list and 1 <= len(data["cases"]) <= 2000, "Supply 1 to 2000 cases")
    cases = defaultdict(list)
    ids, sources = set(), set()
    for i, case in enumerate(data["cases"], 1):
        fields(case, ("id", "writer", "opponent", "cue", "brief", "source", "reword", "other"), f"case {i}")
        for key, value in case.items():
            require(isinstance(value, str) and value.strip() and len(value) <= 40000,
                    f"Case {i} needs 1–40000 characters for {key}")
            if key in ("id", "writer", "opponent"):
                require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value),
                        f"Use a short code for {key} in case {i}")
        require(len(case["cue"]) <= 90, f"Keep the recall cue for case {i} under 91 characters")
        require(normalized(case["opponent"]) != normalized(data["candidate"]), "Opponent equals candidate")
        source_hash = digest(normalized(case["source"]))
        require(source_hash not in sources and normalized(case["id"]) not in ids,
                f"Case {i} repeats a source or case ID")
        sources.add(source_hash)
        ids.add(normalized(case["id"]))
        cases[case["writer"]].append(case)
    require(len({w.lower() for w in cases}) == len(cases), "Writer codes differ only by case")
    for group in cases.values():
        require(len(group) <= 40, "At most 40 assignments per writer in a round")
        require(len({normalized(c["cue"]) for c in group}) == len(group), "Give each writer distinct recall cues")
    return cases


def prepare(path, folder):
    outside(path)
    outside(folder)
    data = read(path)
    groups = check_cases(data)
    template = (ROOT / "assets" / "trial.html").read_text(encoding="utf-8")
    require(template.count(MARKER) == 1, "Missing review template marker")
    rng = secrets.SystemRandom()
    key = {"schema": SCHEMA, "candidate": data["candidate"], "split": data["split"],
           "cases_sha256": digest(encode(data)), "packets": {}}
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    for writer, group in groups.items():
        rng.shuffle(group)
        token = secrets.token_hex(16)
        packet = {"schema": SCHEMA, "packet": token, "pairs": []}
        mapping = {}
        for case in group:
            pair_id = secrets.token_hex(10)
            side = rng.choice(("A", "B"))
            pair = {"pair": pair_id, "brief": case["brief"], "cue": case["cue"], "source": case["source"],
                    side: case["reword"], "B" if side == "A" else "A": case["other"]}
            packet["pairs"].append(pair)
            mapping[pair_id] = {"id": case["id"], "opponent": case["opponent"], "side": side,
                                "source_hash": digest(normalized(case["source"])),
                                "same_draft": case["reword"].strip() == case["other"].strip()}
        payload = encode(packet).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
        html = template.replace(MARKER, MARKER.replace(">null<", ">" + payload + "<"))
        write(folder / f"review-{writer}.html", html)
        key["packets"][token] = {"writer": writer, "pairs": mapping, "html_sha256": digest(html)}
    encoded = encode(key)
    write(folder / "key.json", encoded)
    write(folder / "key.sha256", digest(encoded) + "\n")
    return {"writers": len(groups), "pairs": len(data["cases"]), "split": data["split"],
            "key_sha256": digest(encoded)}


def epoch(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value),
            "Invalid UTC timestamp")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    require((result - datetime.now(timezone.utc)).total_seconds() <= 900, "Future timestamp")
    return result


def import_ballot(obj, key):
    fields(obj, ("schema", "judge_type", "attested", "packet", "reviewed", "votes", "recall"), "ballot")
    require(obj["schema"] == SCHEMA and obj["judge_type"] == "human" and obj["attested"] is True,
            "Only self-attested human ratings from these review sheets are eligible")
    token = obj["packet"]
    require(isinstance(token, str) and token in key["packets"], "Wrong round or unknown packet")
    expected = key["packets"][token]["pairs"]
    start = epoch(obj["reviewed"])
    fields(obj["votes"], expected, "assigned pairs")
    for vote in obj["votes"].values():
        if vote == "skip":
            continue
        fields(vote, SCALES, "rating")
        for name, choices in SCALES.items():
            require(vote[name] in choices, f"Unknown response for {name}")
    if obj["recall"] is not None:
        recall = obj["recall"]
        fields(recall, ("recorded", "choices"), "recall")
        hours = (epoch(recall["recorded"]) - start).total_seconds() / 3600
        require(20 <= hours <= 48, "Recall is outside the 20–48 hour window")
        applicable = {k for k, vote in obj["votes"].items() if vote != "skip"}
        require(applicable, "No eligible recall assignments")
        fields(recall["choices"], applicable, "recall pairs")
        require(all(v in RECALL for v in recall["choices"].values()), "Unknown recall choice")
    return token


def collect(key, files):
    accepted = {}
    duplicates = 0
    for file in files:
        outside(file)
        ballot = read(file)
        token = import_ballot(ballot, key)
        if token in accepted:
            prior = accepted[token]
            require(prior["votes"] == ballot["votes"] and prior["reviewed"] == ballot["reviewed"],
                    "Conflicting day-one votes. Resolve explicitly before scoring.")
            if prior["recall"] is not None and ballot["recall"] is not None:
                require(prior["recall"] == ballot["recall"], "Conflicting recall. Resolve before scoring.")
            duplicates += 1
            if prior["recall"] is not None:
                continue
        accepted[token] = ballot
    return accepted, duplicates


def results(key, accepted):
    groups = defaultdict(list)
    for token, packet in key["packets"].items():
        for pair, assignment in packet["pairs"].items():
            groups[assignment["opponent"]].append((token, pair, assignment))
    report = {}
    for opponent, rows in sorted(groups.items()):
        writers, seen = set(), set()
        counts = {name: Counter() for name in ("publish", "voice", "idea", "edit_reword", "edit_other",
                                               "fact_reword", "fact_other", "recall")}
        skipped = missing = 0
        review = []
        for token, pair, assignment in rows:
            require(assignment["source_hash"] not in seen, "Repeated source in key")
            seen.add(assignment["source_hash"])
            if token not in accepted:
                missing += 1
                continue
            ballot = accepted[token]
            vote = ballot["votes"][pair]
            if vote == "skip":
                skipped += 1
                continue
            writers.add(key["packets"][token]["writer"])
            sides = {ab: "reword" if ab == assignment["side"] else "other" for ab in ("A", "B")}
            for metric in ("publish", "voice", "idea"):
                pick = sides.get(vote[metric], vote[metric])
                if assignment["same_draft"] and vote[metric] in sides:
                    pick = "tie"
                counts[metric][pick] += 1
            side = assignment["side"]
            concerns = []
            if vote["publish"] in ("neither", "B" if side == "A" else "A") and not assignment["same_draft"]:
                concerns.append("publish")
            if vote["edit_" + side] in ("heavy", "rewrite"):
                concerns.append("editing")
            if vote["fact_" + side] != "clear":
                concerns.append("facts-" + vote["fact_" + side])
            if concerns:
                review.append({"case": assignment["id"], "check": concerns})
            for ab, tool in sides.items():
                for metric in ("edit", "fact"):
                    counts[metric + "_" + tool][vote[metric + "_" + ab]] += 1
            if ballot["recall"] is not None:
                choice = ballot["recall"]["choices"][pair]
                counts["recall"][sides.get(choice, choice)] += 1
        published = counts["publish"]
        total = sum(published.values())
        wins = published["reword"]
        criteria = {
            "frozen_holdout": key["split"] == "holdout",
            "at_least_100_rated_sources": total >= 100,
            "at_least_20_writer_codes": len(writers) >= 20,
            "at_least_70_percent_of_all_assigned": wins * 10 >= len(rows) * 7,
        }
        report[opponent] = {
            "assigned": len(rows), "reviewed": total, "writer_codes": len(writers),
            "missing": missing, "skipped": skipped,
            "preference_including_ties_and_neither": wins / total if total else None,
            "preference_over_all_assigned": wins / len(rows),
            "recall_answered": sum(counts["recall"].values()),
            "counts": counts, "criteria": criteria, "cases_to_review": sorted(review, key=lambda row: row["case"]),
            "preference_target_met": all(criteria.values()),
            "major_reword_flags": counts["fact_reword"]["major"],
        }
    return report


def summarize(folder, files, out):
    outside(folder)
    key = read(folder / "key.json")
    checksum = digest(encode(key))
    require(checksum == (folder / "key.sha256").read_text().strip() and key["schema"] == SCHEMA,
            "The identity key changed or belongs to another format")
    for packet in key["packets"].values():
        sheet = folder / f"review-{packet['writer']}.html"
        require(digest(sheet.read_text(encoding="utf-8")) == packet["html_sha256"],
                "An original review sheet changed after assignment")
    accepted, duplicates = collect(key, files)
    scores = results(key, accepted)
    report = {
        "schema": SCHEMA, "candidate": key["candidate"], "split": key["split"],
        "key_sha256": checksum, "source_set_sha256": key["cases_sha256"],
        "returned_packets": len(accepted), "merged_reexports": duplicates,
        "per_opponent": scores,
        "preference_target_met_for_every_opponent": all(r["preference_target_met"] for r in scores.values()),
        "limits": "Human identity, timing and prior exposure are self-reported. Review factual flags separately. "
                  "A preference threshold alone does not establish safety, authenticity or superiority.",
    }
    write(out, json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    return {k: report[k] for k in ("returned_packets", "merged_reexports", "preference_target_met_for_every_opponent")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare", help="Generate one private HTML review sheet per writer and a separate key")
    create.add_argument("cases", type=Path)
    create.add_argument("--out", required=True, type=Path)
    score = sub.add_parser("summarize", help="Validate and merge private exports, then count each assignment once")
    score.add_argument("round", type=Path)
    score.add_argument("--ratings", required=True, type=Path, nargs="+")
    score.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = (prepare(args.cases, args.out) if args.command == "prepare"
                  else summarize(args.round, args.ratings, args.out))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(encode(result))


if __name__ == "__main__":
    main()
