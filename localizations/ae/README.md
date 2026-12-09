# UAE HCM Localization for Oracle Fusion (FSCR UAE edition)

Configure Oracle Fusion HCM for the **United Arab Emirates** by asking in plain
English. Example:

> **You:** Create annual leave absence setup
>
> **Assistant:** Here's the UAE annual leave setup for Acme Trading LLC (Dubai, GPSSA):
> 30 days a year accrued monthly, usable after 6 months, up to 30 days carried
> forward, unused leave paid on termination at the basic daily rate, and the
> leave-salary liability calculated for payroll. That's 11 steps, all from UAE
> law, Oracle UAE localization or best practice. Shall I load this into **DEV1**?
>
> **You:** Yes

That is the whole conversation. The assistant builds the plan, takes the work
through Oracle's FSCR load and approval workflow, verifies the result, and
gives you a short list of points to confirm with the client later.

## What's included

| Area | What gets configured | Basis |
| --- | --- | --- |
| Foundation | Payroll country extension, LDG (AED), legal employers / PSUs, legal entity HCM info, PSU social insurance and gratuity cards | Oracle UAE setup task list |
| Working time | Monday-Friday pattern, 8 h/day, UAE public-holiday calendar | Decree-Law 33/2021 Arts 17, 21, 28 |
| Annual leave | Accrual plan (30 days), vesting, carryover, payout on termination, liability, absence type and element | Art 29 |
| Sick leave | Qualification plan (15 full / 30 half / 45 unpaid), eligibility after probation, medical certificate, SI-correct payroll element | Art 31 + Oracle UAE SI rules |
| Maternity | 45 full + 15 half pay, unpaid illness extension, sick-child extension | Art 30 |
| Parental and bereavement | 5 working days parental; 5/3 days bereavement by relationship | Art 32 |
| Unpaid, study, Hajj | Unpaid leave that reduces gratuity service; 10 days study leave; optional Hajj | Arts 32, 51 |
| Pay elements | Basic, Housing, Transport (UAE template), daily rates, Unpaid Leave element, Leave Without Pay feeds, auto-indirect eligibility | Oracle UAE localization |
| Gratuity | Basic-only salary formula, Employer Gratuity Details, monthly accrual | Art 51 + Oracle UAE gratuity |
| Pension and WPS | GPSSA / ADRPBF / SSSF by emirate, Nafis, monthly payroll, WPS payment method, statutory reports | Oracle UAE social insurance and reports |

## Getting started (once per person)

1. Clone this repository and open it in your AI coding assistant (Claude Code,
   Codex, or similar).
2. Connect to your Fusion environment. Ask the assistant: *"Help me connect FSCR
   to my Fusion environment."* This uses Oracle's standard onboarding
   ([core/getting-started/onboarding](../../core/getting-started/onboarding/SKILL.md)).
3. Make sure the prerequisites from the main [README](../../README.md) are in
   place: Fusion 26D or later, `ORA_HRC_DL_ENABLE_FSCR = Y`, and the Run Book
   and Data Loader roles.

## Using it (each project)

Just ask. Good first requests:

- "Start a UAE HCM implementation for Acme: Acme Trading LLC in Dubai and Acme AD LLC in Abu Dhabi."
- "Create annual leave absence setup."
- "Set up all UAE leave policies."
- "Configure gratuity and WPS."
- "Full UAE HCM setup."

The assistant only asks for your **legal employers and their emirates**, once
per project. It derives the rest: pension fund from the emirate, Saturday-Sunday
weekend, monthly payroll for WPS, and a 1951-01-01 setup date so history can be
converted.

To change a default, just say so ("carry over only 15 days", "no Hajj leave",
"payroll is outsourced"). The assistant updates the profile and rebuilds the
plan. It will refuse anything below UAE law and tell you the compliant value.

## Where things are saved

Everything for a project lives in `project/<project_id>/` (git-ignored, never
committed):

| File | What it is |
| --- | --- |
| `decisions/ae-company-profile.json` | Your one-time company profile, holding only what differs from defaults |
| `artifacts/localizations/ae/<request>/current/setup-plan.json` | The exact plan that was loaded |
| `artifacts/localizations/ae/<request>/current/policy-traceability.md` | Every setting, its value and its source (law, Oracle or best practice), plus the legal basis and the client to-do list. Give this to the client as design evidence. |
| `state/ae-localization-state.json` | Which UAE packs are loaded and verified |

## Running the engine yourself (optional)

The assistant runs this for you, but you can run it too. It needs Python 3.10+
and nothing else.

```bash
python3 localizations/ae/scripts/uae_hcm.py list
python3 localizations/ae/scripts/uae_hcm.py init-profile --project project/acme --employer "Acme Trading LLC|Dubai"
python3 localizations/ae/scripts/uae_hcm.py plan "create annual leave absence setup" --project project/acme
python3 localizations/ae/scripts/uae_hcm.py status --project project/acme
```

## Safety

- The engine never connects to Fusion. All loading goes through Oracle's
  `core.data-loader` / `core.runbook` workflows, with their preview and approval.
- No credentials, bank account numbers or employee data are stored in the
  repository or the profile.
- Use it only on environments you are authorized to configure. Test in a
  non-production pod first.

## Maintaining the UAE layer

- [docs/decisions-and-gaps.md](docs/decisions-and-gaps.md): legal
  interpretations and Oracle behaviours to confirm.
- [docs/maintaining.md](docs/maintaining.md): updating policy packs when the
  law changes, and merging Oracle's upstream releases.
- Run `python3 -m unittest discover -s localizations/ae/tests` before every
  pull request. CI runs it automatically.
