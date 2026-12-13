---
type: guide
status: current
date: "2026-10-06"
title: "Delegation quickstart"
topics: [omniclaude, plugin, quickstart, delegation]
refs: []
summary: "The beta path. Install the onex tool, point it at a model you run or a provider on your own key, and delegate a task from your own computer; each run writes the answer and a receipt naming the model, and onex metering shows tokens and cost. No OmniNode account or service is needed."
---

<!-- Migrated from omniclaude:QUICKSTART.md on 2026-09-01 -->

# Delegation quickstart

This guide sets up **delegation** on your own computer: you hand a task to a model you choose,
and you get back the answer plus a receipt saying which model answered it. The model is either
one you run yourself or a provider account you pay for (or use for free) on your own key. The
call goes from your machine to that model directly, never through OmniNode.

It takes about 15 minutes. Every step below says what you should see when it worked.

There are two ways to use it, and both use the same `onex` command-line tool:

- **In a terminal**: `onex delegate "<your task>"`. Steps 1 to 5 set this up and prove it works.
- **Inside Claude Code**: the `onex@omninode-tools` plugin adds `/onex:delegate`, which runs the
  same command for you. Step 7 adds it. (Step 8 is an optional path for people with gateway access.) The plugin ships one skill, `/onex:delegate`, and one prompt
  hook. While the plugin is enabled and a model is set up, the hook answers your prompts with
  your model instead of Claude; `onex delegation off` stops that (see step 7). It ships no agents.

---

## Before you start

| You need | How to get it |
|----------|---------------|
| A supported computer | Apple Silicon Mac or Linux (x86_64, arm64) installs from prebuilt wheels. **Intel Mac: supported by building from source**, which needs a few extra steps; read [Supported platforms](supported-platforms.md) before step 1. |
| A terminal | macOS: the **Terminal** app (Applications → Utilities). Linux: any shell. |
| `curl`, `ca-certificates` and `git` | A clean Ubuntu or Debian install has none of them, and the `uv` install line below fails with `curl: command not found`. Install them first: `sudo apt-get update && sudo apt-get install -y curl ca-certificates git` (as root, for example in a container, leave out `sudo`). macOS already has `curl`; `git` comes with Apple's developer tools. |
| `uv` (it can install Python 3.12) | macOS and Linux: run `curl -LsSf https://astral.sh/uv/install.sh \| sh` (see [uv's install page](https://docs.astral.sh/uv/getting-started/installation/) for other systems). If you already use Homebrew, `brew install uv` also works, but on an older macOS it can try to build `uv` from source and stop on outdated Apple command line tools, so the curl installer is the safer first choice. |
| A model to send work to | **Either** an account with a model provider and an API key from it (OpenRouter is the simplest: [openrouter.ai](https://openrouter.ai), and it has free models), **or** a model server you run yourself that speaks the OpenAI chat-completions API (llama.cpp, vLLM, or similar). |
| Claude Code (only for step 7) | The [Claude Code CLI](https://claude.com/claude-code), signed in. Steps 1 to 6 do not need it. |

You do not need to install Python yourself. The Python that ships with macOS is too old
(3.9), but that does not matter: the install command in step 1 asks `uv` for Python 3.12, and
`uv` downloads it for itself if you don't have it. Keep `--python 3.12` in that command: without
it `uv` picks the newest Python it can find, and on a clean machine the install then fails
because one of the packages has no prebuilt build for that version yet.

The `uv` installer puts `uv` in `~/.local/bin`, which may not be on your PATH yet. If `uv --version`
answers `command not found`, run this once, then **close the terminal window and open a new one**:

```bash
uv tool update-shell
```

(If that command is not found either, run `export PATH="$HOME/.local/bin:$PATH"` for this window
and add the same line to your `~/.zshrc` or `~/.bashrc`.)

Check that `uv` is ready: `uv --version` prints a version number.

---

## Step 1 — Install the `onex` tool

> **Intel Mac?** Run `uname -m`. If it prints `x86_64`, use the [Intel macOS from-source
> install](supported-platforms.md#intel-macos-build-from-source) instead of the command below:
> three Homebrew packages, one environment variable, and the same install line without
> `--no-build`, because `cryptography` is compiled from source there. Without that setup the
> install fails while compiling `cryptography`.

```bash
uv tool install --python 3.12 --no-build omninode-onex
```

This downloads about 185 packages and takes about a minute (52 seconds on a clean Linux
machine in our test on 2026-12-04). It ends with `Installed 1 executable: onex`.

**If the output ends with a warning that `~/.local/bin` is not on your PATH** (on a new
machine it usually does), run this once, then **close the terminal window and open a new one**:

```bash
uv tool update-shell
```

Check it worked, in the new window:

```bash
onex --version
```

It prints `onex version` and the version you installed, for example `onex version 0.0.3`. The
first `onex` command can take longer while
Python prepares itself; later ones start faster.

What was installed: the `omninode-onex` package. It gives you the one `onex` command and keeps
everything it needs in its own environment. There is no source checkout to clone and no
workspace variable to set.

To update later, run `onex update`. It shows which packages change, asks before it changes
anything (`--yes` skips the question), and keeps your settings and login. `onex update --check`
shows the change and stops. The command came with 0.0.2, so an older install does not have it.

Do not use `uv run onex ...`: `uv run` uses the environment of whatever project folder you are
in, so it only works by coincidence. Call the plain `onex` command.

---

## Step 2 — Give this machine its identity (once)

```bash
onex local init
```

You should see `local deployment tenant identity (minted)` and a `tenant_id`. Every
delegation from this machine is recorded against that identity, which is stored under
`~/.omninode/`. Running it again is safe: it prints `(already present)` and the same id.

---

## Step 3 — Tell `onex` which model to use

`onex` does not guess a model, and it has no endpoint of ours built in. Choose **one** of the
two options below. If you do not run a model server of your own, use option B; it needs only
an account with a provider.

<a id="declare-your-model"></a>

### Option A — a model server you run

Create the file `~/.omninode/delegation/bifrost_overrides.yaml` with exactly this shape,
pointing both entries at your server's chat-completions address. The address must be the
*complete* path, including `/v1/chat/completions`, not just the host:

```yaml
# ~/.omninode/delegation/bifrost_overrides.yaml
backends:
  - backend_id: local-coder
    endpoint_url: "http://127.0.0.1:8000/v1/chat/completions"
    model_name: "<the model id your server reports, e.g. from GET /v1/models>"
  - backend_id: local-heavy-reasoning
    endpoint_url: "http://127.0.0.1:8000/v1/chat/completions"
    model_name: "<the model id your server reports, e.g. from GET /v1/models>"
```

Both entries can point at the same server and the same model; that is the common case.
`endpoint_url` and `model_name` are the only two keys you need: they override just those two
fields of OmniNode's own defaults for the two local rungs `onex delegate` tries first. If you
also register a provider key (option B), your own model is tried first and your provider is
used when the local answer does not clear the quality bar.

### Option B — your own provider key (OpenRouter or GLM)

OmniNode's built-in routing already knows how to reach OpenRouter and GLM; you only supply
your key, once, on this machine.

1. Sign in at [openrouter.ai](https://openrouter.ai), open **Settings → Keys**, create a key,
   and copy it. An OpenRouter key starts with `sk-or-v1-`.
2. Pick the OpenRouter model you want your key to run and copy its id from OpenRouter's model
   page (for example a model whose id ends in `:free`, if you want one that costs nothing).
   OmniNode does not pick one for you.
3. Run this command. It asks you to paste the key, then to paste it again to confirm, then asks
   which model your key should run; paste the model id. The key is never typed on the command
   line or read from an environment variable:

   ```bash
   onex secret set llm.openrouter.api_key
   ```

   **Nothing appears on screen when you paste. That is on purpose, so the key never shows.**
   The command refuses an empty entry, two entries that differ, and an OpenRouter key that
   does not start with `sk-or-v1-`, and it never prints what you pasted. It checks the model
   you named against your key's model list and refuses one the list does not name. To register
   a key from a script, pipe it in and name the model, because a script cannot be asked:
   `printf '%s' "$KEY" | onex secret set llm.openrouter.api_key --model <model id>`.

You should see `Stored llm.openrouter.api_key in ...` and
`Registered it as your openrouter route key: ...`, with a `Model:` line naming the model you
chose. For GLM, use `llm.glm.api_key` in the same command. GLM has more than one plan, so the
command sends your key to GLM's own endpoints in a one-token request to find out which plan it
belongs to (name it with `--plan general_api` to skip that). A GLM Coding Plan key is refused and
never stored, because that plan's terms bar its use from other tools. `onex secret list` shows the names of the keys this machine holds, never the keys. It lists
two entries for one key: the name you set, and a second one that looks like
`cred_localinstall_openrouter_<hex>`. The second is the route reference OmniNode derives from
your key so delegation can use it; it is expected, and you do not need to set or manage it.

A provider key alone is enough: with no model server declared, `onex delegate` goes straight
to your provider on your key, on the model you chose. Free OpenRouter models cost nothing, but
OpenRouter limits how often you can call them. The key is kept in
a file under `~/.omninode/` that only your user account can read. It is not encrypted, so treat
that folder like any other file holding a password.

Setting `OPENROUTER_API_KEY` or `LLM_<PROVIDER>_API_KEY` in your environment does **not**
register a key for local delegation. Use `onex secret set`. The public resolver and its
environment-present refusal tests are linked in the [public proof index](../reference/public-proof-index.md#credentials-and-receipt-limits).

### If you skip this step

The first delegation refuses before it reaches any model, and says what to do. It prints one
line, `No model answered: no model is set up. Add one with: onex models add <provider>.`, and
exits with code 1. With `--verbose` it also prints the cause, shortened; the run's
`receipt.json` (step 5) keeps the whole of it:

```
[ONEX_CORE_041_INVALID_CONFIGURATION] No local model is declared on this computer: no local
rung (local-coder, local-heavy-reasoning) has an endpoint. Declare yours in
/home/you/.omninode/delegation/bifrost_overrides.yaml, e.g. 'backends: [{backend_id:
local-coder, endpoint_url: http://127.0.0.1:8000/v1/chat/completions, model_name: <served
model id>}]', or register your own provider key on this computer, then retry.
```

---

## Step 4 — Run your first delegation

The results are written under `~/.onex_state` in your home folder, whichever folder you run
it from (see step 5):

```bash
onex delegate "say hello in one word"
```

It takes from a few seconds to a minute. On a terminal you see a line that counts the seconds
(`waiting for a model, 7s`) while it waits; it disappears when the answer arrives. Then the
model's answer prints as plain text, and last comes one summary line, for example
`onex delegate: model <model>, 6.2 s, cost $0.00, saved $0.00002`. It names the model, the
time, the cost and the saving. A saving that could not be measured is left out of the line.
**It worked if the answer printed and the command exited 0.** This is what `omninode-onex` 0.0.3
prints. If the run fails, nothing is printed as an answer; you see one plain line saying what
failed and what to do, for example
`No model answered: no model is set up. Add one with: onex models add <provider>.`, and the
command exits non-zero. When the output goes to a file or a pipe instead of a terminal, standard
output carries only the answer and the summary line goes to standard error. The default output
shows no run id and no file paths: the run's files are in the folder step 5 names. To see the run
id, the full receipt path and what the run did while it worked, add `--verbose` (it is listed
under `onex delegate --help-all`); to see the full receipt as JSON, pass `--json`. See
[Troubleshooting](#troubleshooting).

A receipt records the system's reported route and outcome; it does not guarantee the answer
is correct. A configured quality gate checks its declared criteria. Review generated work
and run task-specific tests. See [credentials and receipt limits](../reference/public-proof-index.md#credentials-and-receipt-limits).

---

## Step 5 — Find the answer and the receipt

Each run writes its own folder, `~/.onex_state/runs/<run id>/`, in your home folder, whichever
folder you ran the command from. The newest folder there is your last run. (With `--verbose`, a
last line starting `delegate artifacts:` names the first three files.) The folder holds:

| File | What it holds |
|------|---------------|
| `result.txt` | The model's answer. |
| `receipt.json` | The proof of who answered: `backend_id` and `endpoint` name the provider or server, and `model` names the model. `status` is `success` or `failed`. |
| `run.json` | What you asked for: the prompt and the settings the run used. |
| `workflow_result.json` | The full result of the run as JSON. The `delegate artifacts:` line that `--verbose` prints does not list this file. |
| `diagnostics.log` | What the run printed while it worked, kept here instead of on your screen. A default run writes it; a `--verbose` run prints that text and does not write the file. |

`.onex_state` is a hidden folder. `open ~/.onex_state/runs`
shows it in Finder on macOS (in Finder, Cmd+Shift+. shows hidden folders anywhere). To read the
newest answer in the terminal:

```bash
cat "$(ls -td ~/.onex_state/runs/*/ | head -1)result.txt"
```

### See what your delegations cost and saved

Every run is also recorded on this machine, in the same file that holds your key. The command
`onex metering` reads those records and prints, for all time by default, how many runs
there were, the tokens sent and received, what you spent, what the same calls would have cost on
a baseline model, and the difference, broken out by model:

```bash
onex metering
```

Use `--window today` for today only, `--day YYYY-MM-DD` for one specific day, and `--json` for
output a script can read. A run whose tokens were not measured is counted as unknown, never as
zero, and the savings line always names the baseline model and prices it was worked out from.

---

## Step 6 — See your runs on the dashboard

`onex metering` prints the totals. The dashboard shows the runs themselves: what you asked,
which model answered, and the receipt behind each one. It runs on your own machine and reads the
same records, so nothing leaves it.

```bash
onex dashboard
```

The command stays in the foreground and prints one line, for example

``onex dashboard: http://127.0.0.1:54321/ is serving and needs this start's token; to open the dashboard, press Enter in the TUI, use the Open button, or run `onex dashboard open`.``

The port is chosen at each start. That address carries no token. A browser pointed at it shows
only a short page telling you to run `onex dashboard open --local`, and any other request to it
is refused with `401` and `token_required`. Leave the command running and, in a second terminal,
run `onex dashboard open --local`: it opens the page in your browser with a one-time code for
this start. After each new start, run it again. (`onex dashboard open` without `--local`, the
form the printed line names, opens the hosted dashboard instead.) With `omninode-onex` 0.0.3,
the release this was checked on, `onex dashboard open --local` first asks you to be signed in and
otherwise stops with ``You are not signed in. Run `onex login` first.``, so on a machine with no
OmniNode account the page cannot be opened from the command in this release. In a later release an
API key stored by `onex login --api-key-stdin` (see step 8) counts as that sign-in, with no browser. The dashboard
server itself runs without an account. Press Ctrl+C in the first terminal to stop the dashboard.
To run it in the background instead, `onex dashboard start` prints `Dashboard running.` and
returns, and `onex dashboard stop` prints `Dashboard stopped.`.

The first run takes a few seconds longer than later ones: it downloads the dashboard's pages
once and checks them against a checksum this release pins, then keeps them for next time. You
need no Node and no copy of any OmniNode repository — the `onex` tool from step 1 is enough. If
the download is damaged or has been altered, the command says so and serves nothing rather than
serving pages it cannot vouch for.

To choose the address yourself, write an overlay file and pass it. Only a loopback address is
accepted, because this page is for you and not for your network:

```yaml
# ~/.omninode/delegation/dashboard.yaml
dashboard:
  bind: "127.0.0.1:8765"
```

```bash
onex dashboard --overlay ~/.omninode/delegation/dashboard.yaml
```

The page is empty until something has run. If you have not done step 4 yet, do that first and
reload.

---

## Step 7 — Use it inside Claude Code (optional)

Open a **new** terminal window first, so Claude Code can find the `onex` command from step 1.

```bash
# 1. Register the marketplace (one-time; reads directly from GitHub, no local clone needed)
claude plugin marketplace add OmniNode-ai/omniclaude

# 2. Install the plugin
claude plugin install onex@omninode-tools
```

Each command ends with a `✔ Successfully ...` line. Check with `claude plugin list`: it shows
`onex@omninode-tools` with status `enabled`. Then start Claude Code (`claude`), or restart it if
it was already open, and type:

```
/onex:delegate explain what a calendar app needs
```

Claude asks for permission to run the `onex delegate` command; allow it. It then shows the
answer as it came back, with no summary added. The model that answered, the cost and the
receipt are in the result files, written exactly as in step 5 under `~/.onex_state`, whichever
folder Claude Code was started from, and `onex metering` and `onex dashboard` show them.

The plugin also carries a prompt hook, and it is on as soon as the plugin is enabled. With a
model set up, it sends every prompt to your model instead of Claude and shows the answer with the
model and the run id. An empty prompt, a slash command, a prompt that starts with `@claude`, and
a prompt onex marks as sensitive go to Claude unchanged, and with no model set up the hook
changes nothing. `onex delegation status` says whether it is on. `onex delegation off` turns it
off by disabling the plugin in Claude Code, so `/onex:delegate` goes too. `onex delegation on`
turns it back on, and `onex delegation on --no-prompts` keeps `/onex:delegate` and stops the
automatic answers. `onex delegation on` refuses with `No model can run tasks yet` until a model
is added with `onex models add <provider>` (for a model server you run,
`onex models add local --url <address> --model <model id>`); a model declared only in
`bifrost_overrides.yaml` is not enough for that command, though the hook still uses it. The hook
needs `omninode-onex` 0.0.3; if `onex --version` prints an older number, run `onex update` first.

---

## Step 8 — Delegate through the OmniNode gateway (optional, by invitation)

Steps 1 to 7 are the beta and need no account, apart from opening the dashboard page in step 6.
This step is a second path for someone the
OmniNode team has given access to the hosted gateway; the hosted service is not yet open to
outside users and its sign-up is a waitlist. The same `onex` tool you installed in step 1
reaches it with `onex cloud`, so there is nothing more to install. [Connecting to the OmniNode
Cloud](connecting-to-the-cloud.md) has the full reference and says which of its steps work today.

You need three things from the OmniNode team, and `onex cloud login` needs all three:

| You need | What it is and where it comes from |
|----------|------------------------------------|
| The gateway address | The origin of the gateway you were given, for example `https://dev.api.omninode.ai` for the Dev gateway. The tool has no built-in default, so it never sends your key to a host you did not name. |
| Your tenant slug | The short name of your tenant (for example `acme`). The OmniNode team gives it to you with your account, and it is the tenant your key belongs to. `onex cloud login` stores it with the key as you give it and contacts nothing. |
| An API key | A long string starting `onxk_`, issued for that tenant by the dashboard or by the OmniNode team. |

Sign in with the key alone. No browser is opened or needed: an API key is a complete sign-in, over
ssh, in a container and in CI. The key is read from standard input, never from an argument, so it
does not land in your shell history; nothing shows while you paste it:

```bash
read -rs ONXK && printf '%s' "$ONXK" | onex login --api-key-stdin
onex cloud status
```

`onex login --api-key-stdin` signs in to the environment `onex settings` shows (Dev by default),
asks its gateway which tenant the key belongs to, and stores the key by reference only once the
gateway has answered. On a server you can set `ONEX_API_KEY` instead and run `onex login`. This
needs a release of `omninode-onex` after 0.0.4; with 0.0.4 `onex cloud login --api-key-stdin`
stops with `Sign in first: run onex login.`, so run `onex update` first.

To name the gateway and the tenant yourself, store them once with `onex cloud login`:

```bash
read -rs ONXK && printf '%s' "$ONXK" | \
  onex cloud login --base-url https://dev.api.omninode.ai \
    --tenant-slug <your tenant slug> --api-key-stdin
onex cloud status
```

`onex cloud login` without `--tenant-slug` stops with `Missing option '--tenant-slug'`.
`onex cloud status` prints the gateway address, your tenant slug and `api_key: stored by reference (not shown)`.

`onex cloud delegate` then needs two settings, both of which `onex cloud login` has just
stored: the gateway address (`--base-url`) and the key. It also needs the task class, which you
pass on the command:

```bash
onex cloud delegate "say hello in one word" --task-type reasoning
```

It submits the task, waits for it to finish, prints the answer, and writes the receipt and result under
`onex-delegations/<workflow id>/` in the folder you ran it from. To use another gateway or a key
kept in a `0600` file (for a script), pass `--base-url <address>` or `--api-key-file <path>`.
If the gateway answers `503`, it was unavailable and refused rather than guess; nothing ran.
Retry in a minute.

### The cloud smoke check

OmniNode also publishes a smoke check, the node `node_cloud_smoke_check_effect` in the
`omnimarket` package, that runs one delegation through a gateway and reads back the receipt
for the model that answered. It takes the gateway address from `ONEX_API_BASE_URL` and the key
from the file named by `ONEX_API_KEY_FILE`, and has no default for either. **No published `omnimarket` release carries it yet.** When this was written the node was on a
branch of the `omnimarket` repository and not on its main branch, whose version was 0.4.329. It
is carried by the first `omnimarket` release published after that branch merges, so a release
newer than 0.4.329 that lists `node_cloud_smoke_check_effect`; until then, the `onex cloud
delegate` command above is the check.

---

## Not part of the beta: the hosted service

The gateway path in step 8 is by invitation. Its sign-up is a waitlist: signing up registers interest, and accounts are granted by the OmniNode team. Its production API does not yet list the delegation routes.

Whichever way you run it, OmniNode does not sell inference. Your work goes to a model you run or
to a provider on your own key, and you pay that provider directly.

---

## Tier 1 (a model you run) / Tier 2 (a provider on your own key)

The overlay file in step 3 (`~/.omninode/delegation/bifrost_overrides.yaml`) is the composable
mechanism: it adds or overrides backend entries on top of OmniNode's committed routing
contract, so the same `onex delegate` command reaches a self-hosted model (Tier 1) or, by
registering your own provider key with `onex secret set`, a cloud model you pay for directly
(Tier 2). See [step 3](#step-3--tell-onex-which-model-to-use) for both.

---

## Troubleshooting

| What you see | What it means and what to do |
|--------------|------------------------------|
| `curl: command not found` (or an error about certificates) when installing `uv` | A clean Ubuntu or Debian has no `curl` or `ca-certificates`. Run `sudo apt-get update && sudo apt-get install -y curl ca-certificates git`, then run the `uv` install line again. |
| `command not found: uv` | Install it with `curl -LsSf https://astral.sh/uv/install.sh \| sh`, then run `uv tool update-shell` and open a new terminal window. |
| `command not found: onex` | The install folder is not on your PATH yet. Run `uv tool update-shell`, close the terminal window and open a new one. If that does not fix it, re-run the step 1 install command. |
| The command in step 3 seems to hang | It is waiting for you to paste the key. Nothing shows while you paste; paste once and press Return. |
| `error_message` contains `credential_rejected` and `Missing Authentication header` or `User not found` | The provider refused the key. The text you pasted was not a whole, current key (an OpenRouter key starts with `sk-or-v1-`). Copy it again from the provider's Keys page and re-run the step 3 command with `--force` added (`onex secret set llm.openrouter.api_key --force`); without `--force` it refuses to replace a key already stored. |
| `error_message` mentions `429` or a rate limit | The provider is limiting how often you can call it (free models are limited). Wait a minute and try again, or add credit to your provider account. |
| `No model answered: no model is set up` (with `--verbose`: `No local model is declared on this computer`) | You have neither registered a provider key nor declared a model server. Do step 3. |
| `this install has never minted a tenant identity` | Run `onex local init` once (step 2). |
| `Error: No such command 'delegate'. Did you mean 'gate'?` | onex was installed with an older install line that left out delegation. Re-run the step 1 install command exactly as written. |
| `Error: Unknown node 'node_delegate_skill_orchestrator'` | onex was installed with an older install line that left out delegation. Re-run the step 1 install command exactly as written. |
| `claude plugin install` can't find `onex@omninode-tools` | The marketplace is not registered. Re-run `claude plugin marketplace add OmniNode-ai/omniclaude`; `claude plugin marketplace list` should show `omninode-tools`. |
| A window asks to install "command line developer tools" | macOS needs Apple's developer tools for `git`, which step 7 uses. Click Install, wait for it to finish, and re-run the command. |

`onex delegate --help` answering is not proof that a delegation works: it answers before
anything is checked. Step 4 is the real test.

---

## Next Steps

- [What OmniNode is, and where it stands](what-is-omninode.md) — the one-page overview: what ships today, what is in beta, and what is not yet open
- [Delegation dispatch](../architecture/delegation-dispatch.md) — how a delegation request travels from the command to a model and back
- [Delegation routing contract](../architecture/delegation-routing-contract.md) — how the model for a run is chosen, and how the overlay file in step 3 changes that choice
- [Supported platforms](supported-platforms.md) — where the `onex` tool installs, and how on each platform
- [Doctrine](../doctrine/README.md) — the principles the platform is built on
- [Building on the ONEX runtime](getting-started-local.md) — for writing your own nodes on the runtime that delegation is built on
