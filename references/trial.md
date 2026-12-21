# Blind trials with writers

Use this workflow when a coordinator wants human comparisons of freeform drafts. For routine writing, skip it. The local tool prepares one offline reading room per writer and counts their choices. It generates no copy, contacts no one and sends no data. A writer needs only a browser. The coordinator needs Python 3.10 or later.

## Plan the round

- Recruit 20 writers who want to judge their own work. Give each a stable code such as `w01`. Keep the contact list separate. Ask for permission to process the selected passages, share them privately with the coordinator and retain the results. Agree on deletion and the return channel first. Voice learning is a separate choice.
- For each opponent, assign five fresh pieces to each of the 20 writers. For two opponents, give each writer ten different pieces. Balance channels and difficulty across opponents. Include pieces that should be left alone, weak openings, poorly supported claims and prose that needs more space. Use unique sources across the round. A neutral reminder such as “Library hours” should identify a piece for its writer without giving away a phrase from the drafts.
- Run a small `development` round to check usability. For a `holdout`, freeze the builds, tasks, scoring rules and comparison plan before writing. Use new material that was never used for tuning or voice enrollment. Keep the historical benchmark separate. Reusing an exposed round does not establish a fresh result.
- Generate one draft per condition in isolated sessions with the same model, evidence, preferences and budget. If an interview yielded new facts, give both editors those facts and update the source. Keep the exact first outputs, including disappointments. Record the settings, failures and retries privately. Strip identity labels from both drafts in a consistent way. Do not show writers the mapping, opponent codes or other writers’ work.

Suggested invitation, for the coordinator to send privately after approval:

> I’m testing two editors on writing you’ve chosen. Would you compare five pairs of drafts, then spend a few minutes tomorrow seeing which lines you remember? You can skip any pair. I’ll explain where your writing goes and when I’ll delete it before you send anything.

## Prepare

Run commands from Reword’s folder. Replace `PRIVATE` with a protected directory outside the installation and any public project. Put the frozen inputs in `PRIVATE/cases.json`. This tiny example illustrates the format. It is fictional and must stay in development.

```json
{
  "candidate": "reword-1.0.0",
  "split": "development",
  "cases": [{
    "id": "piece-001",
    "writer": "w01",
    "opponent": "plain-v1",
    "cue": "Studio hours",
    "brief": "Write a notice for returning potters.",
    "source": "We are pleased to announce that our pottery studio will now be open until eight on Tuesdays.",
    "reword": "On Tuesdays you can stay at the wheel until eight.",
    "other": "The pottery studio now stays open until eight on Tuesdays."
  }]
}
```

Use one case per source. The `reword` field contains the candidate and `other` contains the identified opponent’s draft. For drafting from notes, use the complete notes as `source`. Each ID, writer and opponent code starts with a letter or digit and uses up to 64 ASCII letters, numbers, dots, underscores or hyphens. Keep each cue to 90 characters and each passage to 40,000. The tool accepts up to 40 pairs per writer and 2,000 pairs or 20 MB per round.

```bash
python3 scripts/trial.py prepare PRIVATE/cases.json --out PRIVATE/round
```

Keep the new directory private. Save the printed key digest with the preregistered plan. The separate `key.json` links random codes to assignments and holds checksums for the original case set and each HTML file. Preserve it and `key.sha256` together. Distribute only each writer’s own `review-w01.html` or equivalent. The file embeds that person’s writing in plain text, so use a private channel. It has no login or encryption.

## Rate and return

1. On day one, open the assigned HTML in a browser. Read each brief, source and two drafts. Judge publishability, voice and the strength of the idea. Mark an equal preference as a tie, or choose neither if both miss. Record the editing needed and any factual change for each draft. A major error changes an important claim, qualification or commitment.
2. Confirm personal authorship of the judgments and download the ratings JSON before closing. Answers remain in memory until then. Keep the original and send a copy privately to the coordinator. Ratings include packet codes and timestamps but omit all drafts, source text and recall notes.
3. Between 20 and 48 hours later, reopen the same HTML and choose **Open your ratings file** before looking at any drafts. Type the line or idea you remember, then compare it with the anonymous pair. Mark which draft contained it, both or neither. Download and return the second JSON. Missing recall does not invalidate day one.

## Score

Place only the original ratings exports in a separate returns directory. Keep all originals. Each run needs a fresh output path.

```bash
python3 scripts/trial.py summarize PRIVATE/round --ratings PRIVATE/returns/*.json --out PRIVATE/results.json
```

The importer rejects unknown packets, missing ratings, model declarations, extra fields and out-of-window recall. It merges identical exports and matching first-day and recall files in either order. Conflicting votes stop scoring. Resolve them with the writer before preparing an explicit, documented selection of files. Never silently drop bad outcomes.

Keep the original reading rooms in the round directory for integrity checks. Read each opponent separately. An A or B preference between identical drafts counts as a tie. Use `cases_to_review` to locate losses, heavy edits and factual flags without copying the prose into a report. The preference share divides Reword publish votes by rated pairs, including ties and neither. The conservative target uses **all assigned pairs** as the denominator, counting skips and missing returns against it. A holdout reaches the preference target only with 100 or more rated sources, 20 or more participating writer codes and at least 70% of assignments favoring Reword for that opponent. All opponents must pass separately. Check the independent voice, idea, editing, recall and factual counts, especially major errors. Inspect disputed outputs against the source before any release decision.

These are self-attested human judgments. The tool cannot verify identities, device clocks, independence, blinding or whether a source was previously seen. Repeated judgments by the same writer are correlated. Recall is self-attributed after a cue and is reported separately. File checksums help identify accidental changes. They cannot authenticate a person. Meeting a threshold in this sample does not establish general superiority.
