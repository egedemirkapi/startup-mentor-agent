# Startup Mentor Agent

> **A 24/7 agent that hunts for survivable, fundable, enterprise B2B wedges — and kills every idea that a frontier lab could ship in 6 months, has 2+ funded competitors, or isn't enterprise-grade.**

The AI ecosystem moves fast. New companies get funded daily. New patterns crystallize in two weeks. As a founder, the question isn't "what's happening" — that's what the [AI Intel Pipeline](https://github.com/egedemirkapi/ai-intel-pipeline) is for. The question is *what should you build*.

This agent answers that. Every day, it:

1. **Reads** a week of curated AI ecosystem signal from the AI Intel Pipeline
2. **Generates** startup hypotheses through the lens of nine of the sharpest investors and builders (Paul Graham, Sam Altman, Marc Andreessen, Alex Hormozi, YC, First Round, USV, Bessemer, Geoffrey Moore)
3. **Kills** anything where a frontier lab (OpenAI / Anthropic / Google) could ship the feature in 6 months
4. **Kills** anything where ≥2 competitors have raised Series A+
5. **Kills** anything that isn't enterprise B2B (consumer, prosumer, SMB-only → dead)
6. **Validates demand** for survivors against real web evidence (job posts, RFPs, complaints, G2 reviews)
7. **Writes** a GTM playbook for each survivor (positioning, ICP, distribution wedge, first 10 customers, pricing, 6-month milestones)
8. **Emails** you a weekly digest with a short list of *survivable, defensible, fundable* wedges

You wake up Sunday with 0–3 ideas worth obsessing over. No vapor. No frontier-lab graveyards. No undifferentiated AI wrappers.

---

## What you get

Every Sunday morning, an email like this:

```
Startup Mentor — Weekly Wedge Report
Generated 2026-05-24 09:00 UTC · 540 signals ingested · 14 ideas generated · 2 survived all gates

STATS
  14 generated  ·  6 killed by funded-competitor gate  ·  5 killed by frontier-lab gate
   1 killed by B2B gate  ·  2 survivors

─────────────────────────────────────
SURVIVORS — RECOMMENDED WEDGES
─────────────────────────────────────

▸ SOX evidence ingestion for FIS-regulated banks                        [GO_WITH_CAVEATS]
  Saturation: GREEN  ·  Funded comps: 0  ·  Demand: A  ·  Framework: Moore — beachhead

  Positioning:    For VP Compliance at US regional banks, X is the audit evidence
                  platform that auto-collects quarterly artifacts, unlike AuditBoard [C1]
                  which is a generic GRC layer.
  ICP:            VP Compliance + Director Internal Audit at $5-50B AUM US banks.
  Distribution:   Big-4 audit firm partnerships [D1].
  Pricing:        $60-120K/yr seat+platform, anchored to AuditBoard [C1].
  6-mo milestone: 10 paying design partners @ $30K each = $300K ARR by month 4.

  ...
```

Every claim in the digest is **cited**. Every citation points to a real URL surfaced by Tavily Search. If the LLM invents a competitor or fakes a funding round, the **Validation Gate** strips it before send.

---

## How it works

```
                  ┌─────────────────────────────────────────────┐
                  │  AI Intel Pipeline (already running)         │
                  │  data/items.db — 25+ AI sources              │
                  └─────────────────┬───────────────────────────┘
                                    │ read-only SQLite
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 1: INGEST + cluster into themes       │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 2: HYPOTHESIS (Claude Sonnet)         │
                  │  9-mentor prompt · 10-20 candidate ideas     │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 3: SATURATION (Tavily Search)         │
                  │  Real-URL competitors · ≥2 Series A+ → KILL  │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 4: FRONTIER-LAB DEATH TEST (Haiku)    │
                  │  OAI/Anthropic/Google in 6mo? → KILL         │
                  │  + B2B gate (consumer/SMB → KILL)            │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 5: DEMAND VALIDATION (Tavily)         │
                  │  Job posts · RFPs · complaints · reviews     │
                  │  S/A/B/C/D tier with citation URLs           │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 6: GTM STRATEGY (Claude Opus)         │
                  │  Positioning · ICP · wedge · first 10 · ACV  │
                  └─────────────────┬───────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────────────┐
                  │  STAGE 7: VALIDATION GATE + DELIVERY         │
                  │  Strip hallucinated citations · HTML + PDF   │
                  │  Email via Resend                            │
                  └─────────────────────────────────────────────┘
```

After every run, killed ideas update **pattern memory** so next week's hypothesis stage avoids known-dead spaces.

---

## Cost

| Component | Cost |
|---|---|
| **Anthropic Claude** | **FREE** with a Claude MAX plan via `claude setup-token`, or ~$10-20/mo on pay-per-token. Uses Claude's built-in `web_search` tool for saturation + demand evidence — no separate search API needed. |
| **Resend** (email) | **FREE** (well under 100/day limit) |
| **Hosting** | **FREE** on GitHub Actions cron, or **$7/month** on Render Starter for always-on |
| **Total** | **$0** on MAX + GitHub Actions, ~$10–27/mo otherwise |

The hallucination firewall is preserved: every competitor / demand URL is validated against the actual URLs Claude's web_search tool returned. Anything the model invents gets stripped before the digest is sent.

---

## Prerequisites

- Python 3.11+
- The **[AI Intel Pipeline](https://github.com/egedemirkapi/ai-intel-pipeline)** already running and producing `data/items.db`. This agent reads from it; it does not replace it.

---

## Quick start (5 minutes)

```bash
# 1. Clone
git clone https://github.com/egedemirkapi/startup-mentor-agent.git
cd startup-mentor-agent

# 2. Set up venv + install
python -m venv .venv
.venv/Scripts/Activate.ps1     # PowerShell on Windows
# source .venv/bin/activate    # macOS / Linux
pip install -e ".[dev]"
playwright install chromium

# 3. Configure
cp .env.example .env
# Open .env and fill in:
#   ANTHROPIC_API_KEY=<from `claude setup-token` or console.anthropic.com>
#   RESEND_API_KEY=<from resend.com (free)>
#   EMAIL_TO=<your email — must match Resend signup if on free tier>
#   INTEL_DB_PATH=<absolute path to ai-intel-pipeline/data/items.db>

# 4. Run a single cycle (for verification)
python -m mentor --once

# 5. Run as a scheduler (daily 6am UTC + weekly digest Sunday 9am UTC)
python -m mentor
```

That's it. **First weekly digest** lands at the next Sunday 9am UTC — or use `--once` to trigger immediately.

---

## ⚠️ Common gotchas

1. **The Intel Pipeline must be running first.** This agent reads from `ai-intel-pipeline/data/items.db`. Without that DB, ingest stage fails.
2. **OAuth tokens expire.** If you see `401 Unauthorized`, re-run `claude setup-token` and update `.env`. Permanent fix: get a real key from console.anthropic.com.
3. **MAX-plan rate limits are shared.** If you run Claude Code while this agent runs, Sonnet/Opus may 429. Default deathtest model is Haiku for this reason.
4. **Resend free tier sends only to your signup email.** Match `EMAIL_TO` to your Resend account email or verify a domain.
5. **Web search uses the model's tool calls.** Make sure your Anthropic plan supports `web_search_20250305`. All MAX plans and standard API keys do.

---

## Anti-hallucination guarantees

This is a hard requirement (and the architectural lesson from the previous startup that died). Enforced at four layers:

1. **Claude's `web_search` tool returns real URLs.** Anthropic runs the search server-side; the URLs in tool results are real pages, not LLM hallucinations.
2. **Per-search URL gate.** Right after each search, we collect the set of URLs the tool actually returned. Any URL Claude puts in its JSON output that isn't in that set is dropped on the spot — logged as a hallucination, never persisted.
3. **Citation Contract.** Every factual claim in the digest must reference a `[C##]` or `[D##]` citation that maps to a stored competitor or demand-signal row.
4. **Validation Gate before send.** A regex walker scans the strategy text and strips every bracketed citation whose ID doesn't exist in this run's result set. Hallucinated competitors literally cannot reach your inbox.
5. **"Cite or omit" instruction in every prompt.** The strategy prompt explicitly forbids inventing funding figures, customer names, or revenue numbers.

Every link in the email goes to a real source. You can verify any claim by clicking.

---

## Customizing

**Switch models:** edit `config/config.yaml`:
- `hypothesis_model` — defaults to Sonnet. Try Opus for higher quality (slower, more expensive)
- `deathtest_model` — defaults to Haiku for cost. Sonnet adds about 10% quality
- `strategy_model` — defaults to Opus. Don't downgrade unless you must

**Tune gates:** in `config/config.yaml`:
- `saturation.funded_competitor_kill_threshold: 2` — raise to 3 to be less strict
- `ingest.ai_relevance_threshold: 0.6` — lower to ingest more (noisier) signal

**Change schedule:** in `config/config.yaml`:
- `delivery.daily_cron` — when the pipeline runs (compute happens; doesn't always email)
- `delivery.weekly_cron` — when the digest goes out

**Customize frameworks:** edit `prompts/hypothesis.txt`. The 9 mentors are encoded as operative directives. Add your own or drop ones you don't trust.

---

## Deploy 24/7

Two options.

### Option A — GitHub Actions cron (FREE)

The repo ships with `.github/workflows/mentor.yml`. It:
1. Clones the `ai-intel-pipeline` repo at run time
2. Runs `python -m ai_intel --once` to refresh `items.db` (cached between runs)
3. Runs `python -m mentor --once` against the fresh DB
4. Uploads the digest PDF + mentor.db as workflow artifacts

Setup:

1. Push to GitHub
2. In **Settings → Secrets and variables → Actions**, add:
   - `ANTHROPIC_API_KEY` — from `claude setup-token` (or console.anthropic.com)
   - `RESEND_API_KEY` — from resend.com
   - `EMAIL_TO` — your email
3. The workflow already references `egedemirkapi/ai-intel-pipeline` — edit the `repository:` line if you've forked the intel pipeline under a different owner

Schedule: daily 6am UTC + weekly Sunday 9am UTC. Free tier: 2000 mins/month for private repos, unlimited for public. One run is ~5–10 min; two runs/week ≈ 40 min/month. Effectively free forever.

### Option B — Render Starter ($7/mo)

`render.yaml` is ready for one-click Render deploy:

1. Push to GitHub
2. Go to [render.com](https://render.com) → **New → Blueprint** → connect this repo
3. Set env vars in dashboard: `ANTHROPIC_API_KEY`, `RESEND_API_KEY`, `EMAIL_TO`
4. Mount the AI Intel Pipeline's `items.db` on the persistent disk at `data/items.db` (or run both services in the same deployment)
5. Deploy

Free tier sleeps and would break the scheduler — don't use it.

---

## Tests

```bash
pytest -v
```

58 tests, all mocked — no LLM calls, no Tavily calls, no email sends, no network. Runs in ~2 seconds.

---

## Architecture

```
src/mentor/
  ingest/             Read-only access to ai-intel-pipeline's items.db + clustering
  hypothesis/         Stage 2: 9-mentor idea generation
  saturation/         Stage 3: Tavily client + competitor classification + funded gate
  deathtest/          Stage 4: Frontier-lab + B2B hard gates
  demand/             Stage 5: 5-query demand evidence + tier scoring
  strategy/           Stage 6: GTM playbook generation
  delivery/           Stage 7: HTML+PDF render + Resend mailer
  memory/             Cross-run pattern memory (avoid known-dead spaces)
  db/                 SQLModel + SQLite (mentor.db, separate from items.db)
  validation.py       Citation Validation Gate (anti-hallucination)
  pipeline.py         End-to-end orchestration
  scheduler.py        APScheduler (daily run + weekly digest)
  llm.py              OAuth-aware Anthropic client (auto-detects sk-ant-oat vs sk-ant-api)
  __main__.py         Entry point: `python -m mentor` or `--once`
config/
  config.yaml         Schedules, models, gate thresholds
prompts/
  hypothesis.txt      System prompt for Stage 2 (the 9 mentors)
  deathtest.txt       System prompt for Stage 4 (frontier-lab + B2B gates)
  strategy.txt        System prompt for Stage 6 (GTM playbook)
scripts/
  smoke_intel_db.py   Verify Intel DB is readable
  smoke_render.py     Verify HTML+PDF render works
  smoke_pipeline.py   End-to-end pipeline with mocked external APIs
```

---

## What's NOT here (yet)

- **Crunchbase funding API** — costs $1000+/mo. Funding stage is parsed from snippets only.
- **Multi-agent debate** — one agent applies all 9 frameworks. Future: separate agent per mentor with synthesis layer.
- **Personalization feedback loop** — your "GO" / "HOLD" choices don't yet improve ranking.
- **Web dashboard** — email only.
- **Auto-generated landing pages** — manual experiment design for now.

PRs welcome.

---

## Why this exists

After Atlas/Meteor died (frontier-lab convergence), the lesson was: *the most important question for any founder is not "can I build it" — it's "should I build it, given who's already building, and who could build it tomorrow."* No human can answer that for 20 ideas a week. An agent can.

---

## License

MIT. Do whatever you want with it.

---

**Built with [Claude Code](https://claude.com/claude-code).**
