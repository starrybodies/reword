# Install Reword

Reword is a folder-based agent skill. It needs a host that can read its files,
run Python 3.10+, and use a model for writing. Its Python helpers use the standard
library; no package installation, API key or separate Reword service is needed.
Your host's model access, permissions and normal data handling still apply.

For a direct download, extract [Reword 1.0.0](https://reword.symbai.studio/downloads/reword-1.0.0.zip). Keep the reword folder intact. Preserve local changes and save personal collections separately before upgrading. The latest public build is also available [here](https://reword.symbai.studio/downloads/reword-latest.zip).

Install it by cloning this repository into your host's skills folder, and update
it with `git pull` from inside that folder. Keep personal voice stores outside
the skill folder and outside public repositories.

The [skills CLI](https://skills.sh/) can place the folder for you:

```bash
npx skills add starrybodies/reword
```

## Claude Code

```bash
git clone https://github.com/starrybodies/reword ~/.claude/skills/reword
```

Clone into `.claude/skills/reword` inside a project to install it for that
project only. Invoke it with `/reword Build my voice from these three samples`.

Personal local folders do not automatically make a skill available in Cowork or
cloud sessions. Follow the official host guidance for those environments.
Source: [Claude Code skills](https://code.claude.com/docs/en/skills).

## Codex CLI and IDE extension

```bash
git clone https://github.com/starrybodies/reword ~/.agents/skills/reword
```

Clone into `.agents/skills/reword` inside a repository to install it for that
repository only. Use `/skills` to find it or invoke
`$reword Build my voice from these three samples`.
Source: [OpenAI skill setup and discovery](https://learn.chatgpt.com/docs/build-skills).

## Hermes Agent

This pinned URL installs the skill, its Python helpers, data and guides. Hermes
scans the files before installing them. Check the scan result in the terminal.

```bash
hermes skills install https://raw.githubusercontent.com/starrybodies/reword/5b76982aa5a3b92362c247b1e147f17bd9e12bd6/SKILL.md
hermes skills list
```

Look for `reword` in the list. Start a new Hermes session and try this edit.

```text
/reword sharpen this email: We are pleased to announce that our studio will now open for repairs at 8 am every Tuesday. Repairs cost $12.
```

Hermes follows paths in `SKILL.md` when installing from a direct URL. Installing
from the whole GitHub repository also brings in development files, including
test fixtures that can trigger a scan warning or block installation.

## ChatGPT

Use a ChatGPT surface that offers standalone skills and a supported skill
installation flow. Download the
[repository ZIP](https://github.com/starrybodies/reword/archive/refs/heads/main.zip)
from GitHub. In the desktop app, open Skills and follow the import or creation
options available to your account, supplying the ZIP or its extracted folder when
the interface accepts it. Then select Reword with `@` and ask it to build your
voice. Availability and permitted uploads depend on the surface and workspace.
A ZIP attached to an ordinary chat is not proof of a persistent installation.
If your interface has no supported skill installer, use the local Codex or Claude
Code setup above. Full Reword functionality also needs Python execution and
durable private file storage in the host.
Source: [OpenAI skill support and invocation](https://learn.chatgpt.com/docs/build-skills).

## Verify and try it

From the installed `reword` folder, run:

```bash
python3 scripts/reword.py --version
python3 scripts/reword.py voice onboard
python3 scripts/reword.py prompt draft.md --destination email
```

The first command prints the installed version. `draft.md` is a plain-text or
Markdown draft you supply. `prompt` returns a request for the host model; it does
not rewrite the file itself. On Windows, use your installed Python command if it
differs. Follow [the pilot guide](references/pilot.md) for a short real-use trial.

Installation references checked 2026-11-13. Host interfaces can change.
