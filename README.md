# Discharge Summary Agent

An agentic system that reads a patient's messy source notes and produces a **structured,
clinically-safe discharge-summary DRAFT for clinician review**. Clinical safety — *never
fabricate, always flag the unknown* — is the design's first principle.

Guiding idea: **the harness (`system_prompt.md` / `agent.md` / `skills/*.md`) EXPRESSES a rule
the model could drift from; CODE ENFORCES it as a gate the model cannot violate.** Every hard
requirement is stated in the harness *and* backed by a deterministic gate.

---

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python run.py --patient patient_2 --verbose      # writes runs/<id>/{draft.md,draft.json,trace.jsonl,flags.json}
pytest tests/                                     # 30 deterministic safety/unit tests
```

Patient documents live under `data/patients/<id>/` (markdown or PDF). The provided
`patient_2_medical_record.md` is loaded from `data/patients/patient_2/`. A representative
generated draft + trace is committed under `sample_output/patient_2/`.

### LLM provider (multi-provider, auto-selected)
The agent is provider-agnostic (`llm/client.py`): it picks the first available of
**Groq → Gemini → OpenRouter** (override with `LLM_PROVIDER`). In this environment:

- ✅ **Groq** (`llama-3.3-70b-versatile`) — **active**. The agent's primary slot extraction is a real
  LLM call (see step 0 of the trace).
- ⚠️ **OpenRouter** — key valid but no credits (paid models 402, free models unavailable).
- ❌ **Gemini** — service-account authenticates but its GCP project is billing-suspended (403).

Two robustness behaviors worth noting, both real and demonstrated:
1. **Graceful degradation** — if the chosen LLM errors repeatedly, the controller falls back to a
   deterministic offline decider that plugs into the *same* loop and gates, so a draft is always
   produced. That decider is a **generic structural reader** (`core/extraction.py`) with no
   patient-specific or clinical-fact literals — it works on any patient following the source-note
   conventions, not just the demo patient.
2. **Model drives every step** — on the LLM path the model chooses ONE action per step over the full
   action space (`agent/orchestrator.py`); the controller re-plans after each. If the LLM rate-limits
   (Groq's free tier caps tokens-per-minute), the degradation in (1) still yields a complete, safe
   draft. Reconciliation, the conflict sweep, and interaction checks are also guaranteed by code
   back-stops, so safety never depends on how many LLM calls succeed.

---

## Agent loop design

A real plan → act → observe → re-plan loop (`agent/loop.py`), **one action per step** so the
trace is genuinely step-by-step and re-planning is unavoidable:

1. **The model chooses the action.** On the LLM path, `agent/orchestrator.choose_action` asks the
   model for ONE next action over the full space — `read_section` / `search_docs` /
   `propose_slot_value` / `check_conflicts` / `reconcile_medications` / `check_drug_interactions` /
   `escalate` / `finalize`. The planner is demoted to a **safety floor**: it only picks which slot to
   retrieve context for (`planner.focus`) and names the mandatory steps that must run before finalize
   (`planner.safety_floor`). So planning is genuinely model-driven, not a deterministic walk.
2. `actions.execute` runs the chosen action, wrapped in retry → fallback → structured failure.
3. Proposed field-writes are applied **only** through the hard gate (or the conflict recorder).
4. A `TraceStep` (reasoning → action → inputs → result → next decision) is appended to
   `trace.jsonl`; the run mirrors best-effort to HydraDB.
5. A hard **step cap** (`for step in range(STEP_CAP)`) plus a **no-progress breaker**
   (state-fingerprint) guarantee termination.
6. **Safety-floor veto:** a premature `finalize` is not allowed — the controller runs the missing
   mandatory step (reconcile / interactions) first. Tool calls are real model decisions (requirement
   #7), but code back-stops guarantee they happen.
7. Finalize: a proactive cross-source **conflict sweep** runs, unresolved slots stay
   MISSING/PENDING/CONFLICT, an independent no-fabrication verifier pass demotes anything untraceable,
   and the output is rendered as a DRAFT.

The model never writes a slot directly — it *proposes* a value as data; the controller is the
only thing that applies it, and only via `gate.write_slot`. When no LLM is reachable, the offline
deterministic decider drives the *same* loop and gates.

## The no-fabrication guardrail (three independent code gates)

1. **Evidence-binding gate** (`safety/gate.py`): a slot may only become FILLED/PENDING if it
   carries an `EvidenceRef` with `source_kind == "patient_doc"`. A proposed citation is
   re-validated against the real document index (`agent/actions._propose`) — a citation that
   doesn't resolve to a real section is downgraded to `model_inference`, which the gate **rejects**,
   so a fabricated citation can't fake a source. Rejected writes become NEEDS_REVIEW, never guesses.
2. **Long-term-memory firewall** (`memory/longterm.py`): seed/HydraDB reference (abbreviations,
   lab ranges, drug data) can *interpret* a document but is tagged `seed`/`hydradb` and therefore
   can never be the *source* of a patient value.
3. **Independent verifier pass** (`safety/verifier.py`): re-checks every FILLED value against its
   cited text (LLM-as-checker when available, structural otherwise) and demotes the unsupported. The
   structural check is strict: **every numeric/date token in the value must appear in the cited text**
   (no invented dose/date), plus a ≥2/3 word-overlap majority.

Plus: the summary's status is hard-wired to `DRAFT — REQUIRES CLINICIAN REVIEW`; **no code path
sets FINAL**.

## Failures, conflicts, pending/missing

- **Failures** (`safety/retry.py`): every tool/LLM call retries, then falls back, then returns
  `ToolResult(ok=False)` — which the controller treats as *no write happened*. Nothing crashes;
  a failure is never treated as success. The Gemini-billing failure above exercises this live.
- **Conflicts** (`safety/conflict.py` + `safety/claim_map.py`): detection is **proactive**, not
  reactive. A `ClaimMap` gathers every candidate value per single-fact slot from across ALL sections
  (via the generic extractor) and records a CONFLICT whenever two sources disagree — *independent of
  what the decider proposed*, so a disagreement is caught even if the model only proposed one side.
  Both candidates are kept with their sources; there is no arbitration path. On patient_2 this surfaces
  the *gastroenteritis + UTI* (discharge summary) vs *uncontrolled T2DM / pyelonephritis* (admission
  record) diagnosis conflict, and the urine culture being "awaited" in the discharge summary but
  resulted in the CT-KUB report — both detected structurally, with no patient-specific code.
- **Pending/missing**: a documented "awaited" becomes PENDING; an absent field stays MISSING. The
  serializer renders these explicitly — never a blank, never a plausible default. patient_2's
  redacted name/age stay MISSING.
- **Medication reconciliation** (`safety/med_recon.py`): a deterministic admission-vs-discharge
  diff (not the LLM) classifies ADDED/STOPPED/CHANGED and flags every change with no documented
  reason. On patient_2 it flags insulin (Lantus/Actrapid) and meropenem dropped at discharge, and
  escalates them as critical omissions.
- **Tools, and when**: the decider chooses when to check interactions / escalate; code back-stops
  guarantee surfacing — conflicts, unreasoned med changes, and any non-empty interaction result
  auto-call `escalate.flag` (→ `flags.json`). patient_2's discharge set raises an ondansetron +
  ofloxacin QT-prolongation interaction.

## Memory

| Tier | Backing | Role |
|---|---|---|
| Working (`memory/working.py`) | in-process | per-run slots, evidence index, plan, scratchpad — the hot path, no network |
| Episodic (`memory/episodic.py`) | local `trace.jsonl` (authoritative) + async HydraDB mirror | the readable trace **and** the no-progress signal |
| Long-term (`memory/longterm.py`) | seed JSON + HydraDB `full_recall` | clinical reference (interpretation-only; firewalled) |

HydraDB is **live** in this environment (the key authenticates); it's used best-effort —
`tenant_id="discharge-agent"`, `sub_tenant_id=<patient>` — and the system runs fully offline on the
in-repo seed if HydraDB is unavailable. Its `graph_context` is used to pull *related* facts
(similarity ≠ relevance), all interpretation-only.

## Part 2 (designed, dormant)

The Part-1 artifacts are the Part-2 substrate: `draft.json` (per-slot value + provenance + status)
and `trace.jsonl` are exactly what a simulated reviewer edits to produce `(draft, edited)` pairs.
The intended loop: a stand-in reviewer applies a hidden, consistent edit policy; the reward is
section-level match rate / normalized edit distance (less editing ⇒ higher reward); accumulated
corrections are injected as a structured **correction memory** via `memory/longterm.py` into future
prompts, measured with a before/after curve on a held-out set. Crucially, the learning loop only
influences *phrasing/template selection* — it can never bypass the evidence gate, so it cannot
degrade the Part-1 safety guarantees (the anti-gaming guard: lowering edit distance by getting
vaguer still has to pass the no-fabrication gate and cite real sections).

## Limitations

- The offline decider and the generic extractor read records following the `## PAGE X-Y: TITLE`
  structure with labelled fields; they are structural readers (no patient-specific literals), not a
  substitute for the LLM's general reasoning on free-form phrasing.
- Reconciliation flags *all* undocumented changes conservatively (safe but verbose); a stopped med
  with no documented dose renders an honest `—` rather than being dropped (dropping it would hide a
  critical omission such as a stopped insulin).
- The drug-interaction knowledge base is a small mock (`seed/drug_db.json`).
- Part 2 is designed but not implemented.

## What I'd do with more time

Add per-extraction confidence routing for handwritten PDFs; swap keyword retrieval for embeddings on
larger corpora; expand the drug-interaction knowledge base; implement the Part-2 reviewer +
correction-memory loop; add more patients and golden-file regression tests on the drafts.

## Layout
```
harness/   system_prompt.md · agent.md · skills/*.md   (the authored soft contract)
agent/     loop.py (controller) · orchestrator.py (model-driven action choice) · planner.py
           decider.py · retriever.py · actions.py · heuristic.py (generic offline reader)
core/      extraction.py (generic structural reader) · candidates.py · slots.py · constants.py · config.py
safety/    gate.py · conflict.py · claim_map.py (proactive conflicts) · med_recon.py · escalation.py
           verifier.py · caps.py · retry.py
schema/    discharge.py · agent_io.py                  (evidence-bound data model)
ingest/    loader.py · evidence.py                     (markdown/PDF -> EvidenceUnits)
memory/    working.py · episodic.py · longterm.py · hydra_client.py
tools/     drug_interaction.py · escalate.py · registry.py
output/    serializer.py        seed/  abbreviations · lab_ranges · drug_db
llm/       client.py (provider-agnostic) · gemini.py · openai_compat.py
```

**Architecture notes.** The controller loop is `model picks one action → execute → gate → re-plan`,
with single-responsibility seams: `agent/orchestrator.py` (assembles the per-step prompt and the
model's action choice), `agent/decider.py` (`Decider` interface — `LLMDecider` or the offline
`HeuristicDecider`), `agent/retriever.py` (selects per-step document context), `core/extraction.py`
(the one generic structural reader feeding both the offline decider and the claim map), and policy
living in exactly one place each — slot semantics in `core/slots.py`, conflict decisions in
`safety/conflict.py` + the proactive `safety/claim_map.py`, and all escalation in
`safety/escalation.py`. The deterministic planner (`agent/planner.py`) is demoted to a safety floor
(`focus` + `safety_floor`); it no longer chooses the action.
# Dscribe_agent_assignment
