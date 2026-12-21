"""Synthetic ballots test mechanics. None are evidence of writer preference."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trial


def fixture(n=2, rivals=("other-v0",), writers=20):
    rows = []
    for rival in rivals:
        for i in range(n):
            key = f"{rival}-{i}"
            rows.append({"id": key, "writer": f"w{i % writers + 1:02}", "brief": "For a synthetic reader.",
                         "opponent": rival, "cue": f"case {len(rows)+1}",
                         "source": f"PRIVATE SOURCE {len(rows)} — </script><script>leak()</script>",
                         "reword": f"Draft xyz {len(rows)}", "other": f"Draft abc {len(rows)}"})
    return {"candidate": "test-only-1", "split": "development", "cases": rows}


def stamp(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ballots(key):
    result = []
    for token, packet in key["packets"].items():
        votes = {}
        for pair, assignment in packet["pairs"].items():
            side = assignment["side"]
            n = int(assignment["id"].split("-")[-1])
            vote = {"publish": side if n < 70 else "tie", "idea": "neither", "voice": "unsure",
                    "fact_A": "clear", "fact_B": "clear", "edit_A": "light", "edit_B": "light"}
            vote["edit_" + side] = "none"
            votes[pair] = vote
        result.append({"schema": trial.SCHEMA, "judge_type": "human", "attested": True,
                       "reviewed": stamp(24), "packet": token, "votes": votes, "recall": None})
    return result


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.folder = self.d / "round"
        self.source = self.d / "pairs.json"

    def freeze(self, data=None):
        self.source.write_text(json.dumps(data or fixture()), encoding="utf-8")
        trial.prepare(self.source, self.folder)
        return trial.read(self.folder / "key.json")

    def files(self, rows):
        files = []
        for index, ballot in enumerate(rows):
            file = self.d / f"export-{index}.json"
            file.write_text(json.dumps(ballot))
            files.append(file)
        return files

    def test_privacy_and_blindness(self):
        key = self.freeze()
        self.assertEqual(len(key["packets"]), 2)
        html = (self.folder / "review-w01.html").read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE SOURCE 1", html)
        self.assertNotIn("</script><script>leak()", html)
        self.assertIn("PRIVATE SOURCE 0", html)
        for word in ("other-v0", "test-only-1", "innerHTML", "localStorage", "fetch(", "XMLHttpRequest"):
            self.assertNotIn(word, html)
        self.assertIn("connect-src 'none'", html)
        data = json.loads(re.search(r'id="packet">(.+?)</script>', html)[1])
        self.assertEqual(set(data["pairs"][0]), {"pair", "cue", "source", "brief", "A", "B"})
        with self.assertRaises(FileExistsError):
            trial.prepare(self.source, self.folder)

    def test_frozen_target_per_opponent(self):
        data = fixture(100, ("one", "two"))
        data["split"] = "holdout"
        key = self.freeze(data)
        returns = ballots(key)
        accepted, duplicates = trial.collect(key, self.files(returns))
        self.assertEqual(duplicates, 0)
        scores = trial.results(key, accepted)
        for group in scores.values():
            self.assertTrue(group["preference_target_met"])
            self.assertEqual(group["preference_including_ties_and_neither"], .7)
            self.assertEqual(group["counts"]["publish"]["tie"], 30)
            self.assertEqual(group["counts"]["edit_reword"]["none"], 100)
        one = next(accepted[token] for token, entry in key["packets"].items() if entry["writer"] == "w01")
        pair = next(pair for pair, row in key["packets"][one["packet"]]["pairs"].items()
                    if row["id"] == "one-0")
        one["votes"][pair]["publish"] = "neither"
        scores = trial.results(key, accepted)
        self.assertFalse(scores["one"]["preference_target_met"])
        self.assertTrue(scores["two"]["preference_target_met"])
        self.assertEqual(scores["one"]["preference_over_all_assigned"], .69)
        key["split"] = "development"
        self.assertFalse(trial.results(key, accepted)["two"]["preference_target_met"])

    def test_matching_drafts_and_flags(self):
        data = fixture(1)
        case = data["cases"][0]
        case["other"] = case["reword"]
        key = self.freeze(data)
        ballot = ballots(key)[0]
        pair = next(iter(ballot["votes"]))
        vote = ballot["votes"][pair]
        vote["fact_" + vote["publish"]] = "major"
        accepted, _ = trial.collect(key, self.files([ballot]))
        score = trial.results(key, accepted)["other-v0"]
        self.assertEqual(score["preference_over_all_assigned"], 0)
        self.assertEqual(score["counts"]["publish"]["tie"], 1)
        self.assertEqual(score["cases_to_review"], [{"case": "other-v0-0", "check": ["facts-major"]}])
        (self.folder / "review-w01.html").write_text("changed")
        with self.assertRaisesRegex(ValueError, "sheet changed"):
            trial.summarize(self.folder, self.files([ballot]), self.d / "bad.json")

    def test_duplicate_or_empty_sources(self):
        for field in ("id", "source"):
            obj = fixture()
            obj["cases"][1][field] = obj["cases"][0][field].upper()
            with self.assertRaisesRegex(ValueError, "repeats"):
                trial.check_cases(obj)
        obj = fixture()
        obj["cases"][0]["other"] = " "
        with self.assertRaisesRegex(ValueError, "other"):
            trial.check_cases(obj)

    def test_no_model_or_unrecognized_ballots(self):
        key = self.freeze()
        ballot = ballots(key)[0]
        pair = next(iter(ballot["votes"]))
        for patch in ({"judge_type": "model"}, {"attested": 1}, {"packet": "unrecognized"}, {"votes": {}},
                      {"reviewed": stamp(-48)}, {"recall": {"recorded": stamp(12), "choices": {pair: "both"}}}):
            with self.assertRaises(ValueError):
                trial.import_ballot({**ballot, **patch}, key)
        ballot["votes"][pair]["publish"] = "B only"
        with self.assertRaisesRegex(ValueError, "Unknown response"):
            trial.import_ballot(ballot, key)

    def test_conflicts_and_recall(self):
        key = self.freeze()
        first = ballots(key)[0]
        later = deepcopy(first)
        pair = next(iter(first["votes"]))
        later["recall"] = {"recorded": stamp(0), "choices": {pair: "both"}}
        files = self.files([later, first, later])
        out = self.d / "out.json"
        summary = trial.summarize(self.folder, files, out)
        self.assertEqual(summary["merged_reexports"], 2)
        report = trial.read(out)["per_opponent"]["other-v0"]
        self.assertEqual(report["counts"]["recall"], {"both": 1})
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["preference_over_all_assigned"], .5)
        self.assertFalse(report["preference_target_met"])
        self.assertNotIn("PRIVATE", out.read_text())
        with self.assertRaises(FileExistsError):
            trial.summarize(self.folder, files, out)
        later["votes"][pair]["publish"] = "tie"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            trial.collect(key, self.files([first, later]))
        first["votes"][pair] = "skip"
        accepted, _ = trial.collect(key, self.files([first]))
        score = trial.results(key, accepted)["other-v0"]
        self.assertEqual(score["skipped"], 1)
        self.assertIsNone(score["preference_including_ties_and_neither"])

    @unittest.skipUnless(shutil.which("node"), "Node enables the optional offline DOM test")
    def test_browser_logic_without_network(self):
        key = self.freeze()
        html = self.folder / "review-w01.html"
        output = subprocess.run(["node", "-e", DOM_TEST, str(html)], capture_output=True, text=True, timeout=10)
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertNotIn("PRIVATE", output.stdout)
        first, later = json.loads(output.stdout)
        self.assertEqual(first["votes"], later["votes"])
        self.assertEqual(list(later["recall"]["choices"].values()), ["both"])
        trial.import_ballot(first, key)
        trial.import_ballot(later, key)


# Minimal DOM exercises the actual self-contained scripts, including download and resume.
DOM_TEST = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert');
const html=fs.readFileSync(process.argv[1],"utf8"),dataset=html.match(/id="packet">(.+?)<[/]script>/)[1];
class Node{
  constructor(tag){this.tag=tag;this.children=[];this.textContent=""}
  append(n){this.children.push(n);n.parent=this}
  remove(){this.parent.children=this.parent.children.filter(n=>n!==this)}
  replaceChildren(){this.children=[]}
  click(){if(this.onclick)this.onclick()}
  all(){return [this,...this.children.flatMap(c=>c.all())]}
  focus(){} scrollIntoView(){}
}
const page=new Node("div"),nodes={page,packet:{textContent:dataset},status:new Node("p"),progress:new Node("p")};
const find=label=>page.all().find(n=>n.textContent===label);
const input=type=>page.all().find(n=>n.type===type);
const blobs=[];
const context=vm.createContext({document:{getElementById:n=>nodes[n],createElement:t=>new Node(t)},
 window:{addEventListener(){},scrollTo(){}},Blob,setTimeout:fn=>fn(),
 URL:{createObjectURL:b=>{blobs.push(b);return "blob:test"},revokeObjectURL(){}}});
vm.runInContext(html.match(/<script>([\s\S]+?)<[/]script>/)[1],context);
(async()=>{
 find("Read the first pair").click();
 const rows=page.all().filter(n=>n.className==="row");assert.equal(rows.length,7);
 for(const row of rows)row.all().find(n=>n.type==="radio").onchange();
 find("Review answers").click();find("Save my ratings").click();assert.equal(blobs.length,0);
 input("checkbox").checked=true;find("Save my ratings").click();
 const first=JSON.parse(await blobs[0].text());
 first.reviewed=new Date(Date.now()-86400000).toISOString();
 vm.runInContext("home()",context);
 const chooser=input("file");chooser.files=[{size:100,text:async()=>JSON.stringify(first)}];await chooser.onchange();
 assert(!page.all().some(n=>n.tag==="article"));
 page.all().find(n=>n.tag==="textarea").value="PRIVATE RECALL NOTES";
 find("Compare my memory").click();page.all().find(n=>n.value==="both").onchange();
 find("Continue").click();input("checkbox").checked=true;find("Save my ratings").click();
 const late=JSON.parse(await blobs[1].text());console.log(JSON.stringify([first,late]));
})().catch(err=>{console.error(err);process.exitCode=1});
"""

if __name__ == "__main__":
    unittest.main()
