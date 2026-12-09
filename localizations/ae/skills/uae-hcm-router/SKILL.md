---
skill_id: "shared.localization-ae.uae-hcm-router"
name: "UAE HCM Implementation Router"
description: "Entry point for any Oracle Fusion HCM request for the United Arab Emirates. Turns a plain-language request such as 'create annual leave absence setup' into a complete setup plan from UAE law, Oracle UAE localization and best practice, then runs it through the standard FSCR task skills with one confirmation."
layer: "shared"
pillar: "HCM"
type: "orchestration"
execution_mode: "hybrid"
owner_team: "UAE HCM localization team"
version: "1.0.0"
inputs:
  - "implementation_request"
  - "project_context"
  - "ae_company_profile"
outputs:
  - "ae_setup_plan"
  - "policy_traceability"
  - "routed_task_handoffs"
  - "post_load_verification"
  - "token_usage_record"
depends_on:
  - "router.implementation-router"
  - "shared.validation.prevalidation"
uses_core:
  - "core.data-loader"
  - "core.runbook"
  - "core.project-mgmt.project-state-manager"
  - "core.project-mgmt.artifact-registry-manager"
persists_project_state: true
token_usage_tracking:
  enabled: true
  granularity: "per_skill_run"
  artifact_type: "token_usage_record"
  default_location: "project/{project_id}/artifacts/shared/token-usage/current/token-usage-log.md"
  estimation_method: "chars/4 estimate unless exact tokenizer or API accounting is available"
workspace_outputs:
  - artifact_type: "configuration_blueprint"
    default_location: "project/{project_id}/artifacts/localizations/ae/{request-slug}/current/"
    versioning_policy: "major-new-version-minor-confirm-update"
  - artifact_type: "design_decision"
    default_location: "project/{project_id}/decisions/ae-company-profile.json"
    versioning_policy: "major-new-version-minor-confirm-update"
applicability:
  industries:
    - "All"
  countries:
    - "AE"
  fusion_releases:
    - "26D and later (same baseline as FSCR)"
side_effects:
  - "Writes the company profile, setup plan and traceability artifacts into the selected project workspace."
required_privileges: []
---

# UAE HCM Implementation Router

## When to use

Use this skill first for **any** HCM request that concerns the United Arab
Emirates. Signals include UAE, U.A.E., Emirates, AE, an emirate name (Dubai,
Abu Dhabi, Sharjah, Ajman, Umm Al Quwain, Ras Al Khaimah, Fujairah), GPSSA,
ADRPBF/ADPF, WPS, gratuity/EOSB, MOHRE, or a project whose
`decisions/ae-company-profile.json` exists.

## Working style: ask little, decide well

The user is an implementation consultant who wants results, not a
questionnaire. Follow these rules:

1. **Never ask for what the policy packs or the profile already decide.**
   Every setting in a plan carries a `decided_by` source: UAE law, Oracle UAE
   localization, best practice, or the company profile. Those are decisions,
   not questions.
2. **Ask at most once per project**, and only for what cannot be derived:
   legal employer names and their emirates. Everything else defaults (see
   `templates/ae-company-profile.template.json`). Ask in a single message, for
   example: "Which legal employers are in scope, and in which emirate is each
   registered?"
3. **Infer instead of asking.** The emirate gives the pension fund (Abu Dhabi
   → ADRPBF, Sharjah government → SSSF, otherwise GPSSA). "Government" in an
   employer's name or the user's words gives the sector. "Payroll is done by a
   third party" means `payroll_in_scope=false`.
4. **One confirmation per request.** Show the plan summary (the engine prints
   it) and ask a single question: "Shall I load this into <environment>?" Any
   change the user names is applied with `init-profile --set` and the plan is
   rebuilt. Do not ask setting by setting.
5. **Client confirmations never block.** Items under `verify_with_client` go
   into the traceability file and the final summary as a to-do list. They do
   not stop the load.
6. **Statutory blockers do block.** If the engine reports a setting below UAE
   law, explain it in one sentence and offer the compliant value. Never load
   it.
7. Use business labels ("Carryover Limit"), never raw DAT attribute names,
   in conversation.

## Workflow

1. **Project.** Follow the upstream project discipline in the root `AGENTS.md`.
   Reuse the active project, or create one from `project/_template` (name it
   after the request; do not ask for a name).
2. **Profile.** If `project/{id}/decisions/ae-company-profile.json` is missing,
   collect the legal employers (the only question) and run:
   ```bash
   python3 localizations/ae/scripts/uae_hcm.py init-profile --project project/<id> \
     --employer "<Name>|<Emirate>" [--employer ...] [--prefix <SHORT>] [--no-payroll]
   ```
   The prefix defaults to `AE`. Use the client's short name if the user gave one.
3. **What already exists.** Run the upstream readiness step
   (`shared.validation.prevalidation`) as the upstream router requires. When it
   shows the LDG, legal employers, work pattern or holiday calendar already
   exist, mark those packs done instead of asking:
   ```bash
   python3 localizations/ae/scripts/uae_hcm.py mark-done ae.foundation.enterprise --project project/<id> --evidence "<prevalidation artifact path>"
   ```
4. **Plan.**
   ```bash
   python3 localizations/ae/scripts/uae_hcm.py plan "<the user's request>" --project project/<id>
   ```
   Exit code 0 means ready, 2 means blockers or open inputs, and the output
   names them. The engine writes `setup-plan.json` and
   `policy-traceability.md`. The traceability file is the durable
   policy-to-configuration artifact (AC10) that upstream absence and payroll
   skills require before approval.
5. **Confirm once** (see working style rule 4).
6. **Execute.** For each step in `setup-plan.json`, in `sequence` order, invoke
   the step's `upstream_skill` and follow that skill's own workflow
   unchanged. Pass the step's `values` as **supplied policy values**: each
   value is named, shown and confirmed, which meets the upstream rule
   "only when the policy supplies this value or the user explicitly confirms
   this named setting". Upstream LOV resolution, template refresh, DAT
   preparation, Task Hook rules, immutable preview and Data Loader / Run Book
   approval still apply. Do not bypass them and do not call REST directly.
   Group consecutive steps that share a business object into one Data Loader
   batch where the upstream skill allows it, so the user approves fewer times.
7. **Verify and record.** Run the pack's `post_load_checks` that can be
   checked read-only, through the upstream validation skills
   (`shared.validation.configuration-completeness-validator`). Then mark the
   pack done with `mark-done`, citing the evidence.
8. **Report** in a short summary: what was created, what was skipped because it
   already existed, and the client confirmation to-do list.

## Request examples

| User says | Engine selects |
| --- | --- |
| "Create annual leave absence setup" | Annual leave + prerequisites (rates, unpaid leave element, foundation if not done) |
| "Set up all UAE leave policies" | All absence packs |
| "Configure gratuity" / "EOSB" | Gratuity + elements and balances |
| "WPS" / "GPSSA" / "pension for Emiratis" | Social insurance, WPS and statutory reports |
| "Full UAE HCM setup" | Every pack, in dependency order |

## Failure handling

Follow `governance/error-handling-guidelines.md`. The engine fails closed on an
unknown emirate, unknown override, unknown pack or circular dependency, and
prints the fix. Upstream failures keep their upstream classification. Never
store credentials, bank account numbers or employee personal data in the
profile or artifacts.
