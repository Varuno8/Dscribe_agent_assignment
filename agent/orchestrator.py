"""Model-driven action selection — the heart of the real agent loop.

Each call asks the model for ONE next action over the full action space (read a section, search,
propose values, sweep conflicts, reconcile meds, check interactions, escalate, or finalize),
given the current case state, the competing-claims digest, and the retrieved document context.
Returning one action per step is what makes re-planning genuine and the trace step-by-step —
the model decides what to do next, not a hardcoded pipeline. Every proposed value is still
applied only through the evidence gate downstream, so model freedom never weakens the guardrail.
"""
from __future__ import annotations

from core.config import Config
from harness import loader as harness
from memory.longterm import LongTermMemory
from memory.working import WorkingMemory
from safety.claim_map import ClaimMap
from schema.agent_io import AgentAction

_ACTION_MENU = """## NEXT STEP — choose EXACTLY ONE action (not the whole plan)
- `read_section` {section_title | page_range}: read one document section in full.
- `search_docs` {query}: find the sections relevant to a question.
- `propose_slot_value` {writes:[{slot,value,status_hint,evidence}], admission_meds, discharge_meds}:
  propose one or more slot values you can cite RIGHT NOW. Each write needs patient-document
  evidence (doc, page_range, section_title, snippet). If two sources give DIFFERENT values for
  the same slot, propose BOTH — the system records a conflict; never pick one. Mark awaited
  results status_hint=PENDING. Also fill admission_meds / discharge_meds ("DRUG | dose") so
  medications can be reconciled.
- `check_conflicts`: run the cross-source conflict sweep over the documents.
- `reconcile_medications` {admission_meds, discharge_meds}: diff admission vs discharge meds.
- `check_drug_interactions` {drugs}: screen the discharge set for interactions / high-risk drugs.
- `escalate` {reason, severity, target_slot}: flag a safety concern for the clinician.
- `finalize`: ONLY once every slot is FILLED/PENDING/CONFLICT or unsourceable, medications are
  reconciled, and interactions are checked.

Do NOT propose a value you cannot cite — leave it out (it stays MISSING). Never invent a value
or a citation."""


def choose_action(client, cfg: Config, wm: WorkingMemory, focus, longterm: LongTermMemory,
                  retriever) -> AgentAction:
    compact = getattr(client, "compact", False)
    system = (harness.load_system_prompt() + "\n\n" + harness.select_skill(focus.skill)
              if compact else harness.assemble_system_prompt(focus.skill))
    context = retriever.context_for(focus, wm, compact=compact)
    advisory = longterm.recall_for(focus.description, [])
    claim_digest = ClaimMap(wm.candidates).digest()

    content = "\n\n".join(filter(None, [
        wm.render_state(),
        ("## COMPETING CLAIMS already found across sources (propose BOTH values — never pick one):\n"
         + claim_digest) if claim_digest else "",
        advisory,
        "## SOURCE CONTEXT — the ONLY valid sources. Cite page_range + section_title exactly:\n" + context,
        _ACTION_MENU,
    ]))
    return client.generate_structured(system, content, AgentAction)
