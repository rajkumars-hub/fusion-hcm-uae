#!/usr/bin/env python3
"""UAE HCM localization engine for FSCR.

Turns a plain-language request ("create annual leave absence setup") into a
complete, ordered, fully valued setup plan that the upstream FSCR task skills
execute through their own Data Loader / Run Book approval workflow.

The engine is local and read-only toward Fusion: it never calls Fusion,
never stores credentials, and writes only to the selected project workspace.

Commands
  list                         List policy packs.
  init-profile                 Create or update the one-time company profile.
  show-profile                 Print the company profile with derived values.
  plan "<request>"             Build the setup plan for a request.
  mark-done <pack_id>          Record a pack as loaded and verified.
  status                       Show which packs are done for the project.
  validate                     Self-check packs against this repository.

Standard library only. Python 3.10+.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path
from typing import Any

LAYER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = LAYER_DIR.parents[1]
PACK_DIR = LAYER_DIR / "policy-packs"
PROFILE_TEMPLATE = LAYER_DIR / "templates" / "ae-company-profile.template.json"
PROFILE_REL = Path("decisions") / "ae-company-profile.json"
STATE_REL = Path("state") / "ae-localization-state.json"
ARTIFACT_REL = Path("artifacts") / "localizations" / "ae"

EMIRATES = {
    "abu dhabi": "Abu Dhabi", "dubai": "Dubai", "sharjah": "Sharjah", "ajman": "Ajman",
    "umm al quwain": "Umm Al Quwain", "ras al khaimah": "Ras Al Khaimah", "fujairah": "Fujairah",
}
FUND_NAMES = {
    "GPSSA": "General Pension and Social Security Authority (GPSSA)",
    "ADRPBF": "Abu Dhabi Retirement Pensions and Benefits Fund (ADRPBF)",
    "SSSF": "Sharjah Social Security Fund (SSSF)",
}
SOURCE_LABELS = {
    "statute": "UAE law",
    "oracle_localization": "Oracle UAE localization",
    "best_practice": "Best practice",
    "company_profile": "Your company profile",
    "derived": "Derived from your profile",
}
BROAD_INTENTS = {
    "all": ["everything", "end to end", "end-to-end", "full uae", "complete uae", "full hcm", "all uae", "full setup", "complete setup"],
    "absence": ["all absence", "all leave", "absence setup", "leave setup", "absence management", "all leaves", "leave policies", "absence policies"],
    "payroll": ["payroll setup", "all payroll", "payroll localization", "payroll localisation"],
}


class UaeError(Exception):
    """A user-facing problem with a clear fix."""


# --------------------------------------------------------------------------- packs
def load_packs() -> dict[str, dict]:
    packs: dict[str, dict] = {}
    for path in sorted(PACK_DIR.rglob("*.json")):
        pack = json.loads(path.read_text(encoding="utf-8"))
        pack["_path"] = str(path.relative_to(REPO_ROOT))
        if pack["pack_id"] in packs:
            raise UaeError(f"Duplicate pack_id {pack['pack_id']} in {path}")
        packs[pack["pack_id"]] = pack
    return packs


# --------------------------------------------------------------------------- profile
def derive_fund(emirate: str, sector: str) -> str:
    e, s = emirate.lower(), sector.lower()
    if e == "abu dhabi":
        return "ADRPBF"
    if e == "sharjah" and s.startswith("gov"):
        return "SSSF"
    return "GPSSA"


def normalise_emirate(value: str) -> str:
    key = re.sub(r"[^a-z ]", " ", value.lower()).strip()
    key = re.sub(r"\s+", " ", key).replace("rak", "ras al khaimah").replace("uaq", "umm al quwain")
    if key not in EMIRATES:
        raise UaeError(f"'{value}' is not a UAE emirate. Use one of: {', '.join(EMIRATES.values())}.")
    return EMIRATES[key]


def complete_profile(profile: dict) -> dict:
    """Fill every default and derived value so no follow-up question is needed."""
    template = json.loads(PROFILE_TEMPLATE.read_text(encoding="utf-8"))
    merged = {**{k: v for k, v in template.items() if not k.startswith("_")}, **profile}
    merged.setdefault("overrides", {})
    if not merged.get("holiday_year"):
        merged["holiday_year"] = _dt.date.today().year
    merged["country_extension"] = "Payroll" if merged.get("payroll_in_scope") else merged.get("country_extension") or "Human Resources Only"
    employers = []
    for item in merged.get("legal_employers", []):
        emp = {"sector": "Private", "process_unemployment_insurance": False,
               "mohre_establishment_id": "", "trade_licence_number": "", **item}
        emp["emirate"] = normalise_emirate(emp["emirate"])
        code = derive_fund(emp["emirate"], emp["sector"])
        emp["social_insurance_fund_code"] = code
        emp["social_insurance_fund"] = FUND_NAMES[code]
        employers.append(emp)
    merged["legal_employers"] = employers
    return merged


def read_profile(project: Path | None) -> dict:
    if project is None:
        raise UaeError("Pass --project project/<project_id> so the plan uses your company profile.")
    path = project / PROFILE_REL
    if not path.exists():
        raise UaeError(
            "No UAE company profile yet. Create it once with:\n"
            f"  python3 {Path(__file__).relative_to(REPO_ROOT)} init-profile --project {project} "
            "--employer \"<Legal employer name>|<Emirate>\"")
    return complete_profile(json.loads(path.read_text(encoding="utf-8")))


def parse_scalar(raw: str) -> Any:
    low = raw.strip().lower()
    if low in {"true", "yes", "y"}:
        return True
    if low in {"false", "no", "n"}:
        return False
    try:
        return int(raw) if re.fullmatch(r"-?\d+", raw.strip()) else float(raw) if re.fullmatch(r"-?\d+\.\d+", raw.strip()) else raw
    except ValueError:
        return raw


def cmd_init_profile(args: argparse.Namespace) -> int:
    project = Path(args.project)
    path = project / PROFILE_REL
    profile = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if args.employer:
        employers = {e["name"]: e for e in profile.get("legal_employers", [])}
        for spec in args.employer:
            parts = [p.strip() for p in spec.split("|")]
            if len(parts) < 2 or not parts[0]:
                raise UaeError(f"--employer '{spec}' must look like 'Name|Emirate' or 'Name|Emirate|Government'.")
            entry = {"name": parts[0], "emirate": normalise_emirate(parts[1])}
            if len(parts) > 2 and parts[2]:
                entry["sector"] = parts[2].title()
            employers[parts[0]] = {**employers.get(parts[0], {}), **entry}
        profile["legal_employers"] = list(employers.values())
    if args.prefix:
        profile["prefix"] = args.prefix
        profile.setdefault("ldg_name", f"{args.prefix} LDG")
    if args.no_payroll:
        profile["payroll_in_scope"] = False
    for kv in args.set or []:
        key, _, value = kv.partition("=")
        if not _:
            raise UaeError(f"--set '{kv}' must be key=value.")
        target = profile
        parts = key.split(".")
        if parts[0] == "overrides" and len(parts) == 3:
            target = profile.setdefault("overrides", {}).setdefault(parts[1], {})
            parts = parts[2:]
        target[parts[-1]] = parse_scalar(value)
    if not profile.get("legal_employers"):
        raise UaeError("Add at least one legal employer: --employer \"<Name>|<Emirate>\".")
    full = complete_profile(profile)  # validates emirates
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {path}")
    print(render_profile_summary(full))
    return 0


def render_profile_summary(p: dict) -> str:
    lines = ["UAE company profile (defaults applied):",
             f"  Prefix / LDG          : {p['prefix']} / {p['ldg_name']}",
             f"  Payroll in scope      : {'Yes' if p['payroll_in_scope'] else 'No'} (country extension: {p['country_extension']})",
             f"  Setup effective date  : {p['setup_effective_date']}",
             f"  Working week          : {p['working_days']}, {p['standard_working_hours_per_day']} h/day, weekend {p['weekend_days']}",
             f"  Probation             : {p['probation_months']} months",
             "  Legal employers       :"]
    for e in p["legal_employers"]:
        lines.append(f"    - {e['name']} ({e['emirate']}, {e['sector']}) -> pension fund {e['social_insurance_fund_code']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- planning
def match_packs(request: str, packs: dict[str, dict]) -> list[str]:
    text = " " + re.sub(r"[^a-z0-9 ]", " ", request.lower()) + " "
    text = re.sub(r"\s+", " ", text)
    if any(k in text for k in BROAD_INTENTS["all"]):
        return list(packs)
    scored = []
    for pid, pack in packs.items():
        hits = [i for i in pack.get("intents", []) if f" {i} " in text]
        if hits:
            scored.append((max(len(h) for h in hits), pid))
    if scored:
        return [pid for _, pid in sorted(scored, reverse=True)]
    for category in ("absence", "payroll"):
        if any(k in text for k in BROAD_INTENTS[category]):
            return [pid for pid, p in packs.items() if p["category"] == category]
    raise UaeError(
        "I couldn't match that request to a UAE policy pack. Try wording like: "
        "'annual leave', 'sick leave', 'maternity', 'gratuity', 'WPS', 'all absences' or 'full UAE setup'.")


def truthy(expr: str | None, ctx: dict) -> bool:
    if not expr:
        return True
    scope, _, key = expr.partition(".")
    return bool(ctx.get(scope, {}).get(key))


def applies(pack: dict, profile: dict) -> bool:
    return truthy(pack.get("applies_when"), {"profile": profile})


def resolve_order(selected: list[str], packs: dict[str, dict], profile: dict) -> list[str]:
    order: list[str] = []
    visiting: set[str] = set()

    def visit(pid: str) -> None:
        if pid in order:
            return
        if pid not in packs:
            raise UaeError(f"Unknown pack dependency {pid}.")
        if pid in visiting:
            raise UaeError(f"Circular pack dependency at {pid}.")
        if not applies(packs[pid], profile):
            return
        visiting.add(pid)
        for dep in packs[pid].get("depends_on_packs", []):
            visit(dep)
        visiting.discard(pid)
        order.append(pid)

    for pid in selected:
        visit(pid)
    return order


def overrides_for(pack: dict, profile: dict) -> dict:
    chosen = profile.get("overrides", {}).get(pack["pack_id"], {})
    unknown = set(chosen) - set(pack.get("company_overrides", {}))
    if unknown:
        raise UaeError(f"{pack['title']}: unknown override(s) {sorted(unknown)}. "
                       f"Allowed: {sorted(pack.get('company_overrides', {}))}.")
    values = {}
    for key, spec in pack.get("company_overrides", {}).items():
        value = chosen.get(key, spec.get("default"))
        if "allowed" in spec and value not in spec["allowed"]:
            raise UaeError(f"{pack['title']}: '{spec['label']}' must be one of {spec['allowed']} (got {value!r}).")
        values[key] = value
    return values


def check_statute(pack: dict, overrides: dict, profile: dict) -> list[str]:
    problems = []
    for rule in pack.get("statutory_rules", []):
        chk = rule.get("check") or {}
        field = chk.get("field")
        value = overrides.get(field, profile.get(field))
        if value is None:
            continue
        bad = (
            ("min" in chk and value < chk["min"])
            or ("max" in chk and value > chk["max"])
            or ("equals" in chk and value != chk["equals"])
            or ("min_or_zero" in chk and value != 0 and value < chk["min_or_zero"])
        )
        if bad:
            problems.append(f"{rule['id']}: {rule['rule']} (configured: {value})")
    return problems


def derived_values(pack: dict, o: dict, profile: dict) -> dict:
    pid, d = pack["pack_id"], {}
    if pid == "ae.absence.annual-leave":
        d["accrual_bands"] = pack["derive"]["accrual_bands"][o["accrual_basis"]]
        d["carryover_text"] = "No limit" if not o["carryover_max_days"] else f"Up to {o['carryover_max_days']} days carried into the next plan year"
        d["carryover_expiry_text"] = "Never expires" if not o["carryover_expiry_months"] else f"Expires {o['carryover_expiry_months']} months after carryover"
        d["plan_term_text"] = {"calendar_year": "Calendar year (1 January)", "anniversary_year": "Anniversary year from hire date"}[o["plan_term"]]
        d["duration_text"] = {"working_days_excluding_public_holidays": "Work schedule days, excluding UAE public holidays",
                              "calendar_days": "Calendar days"}[o["duration_basis"]]
    elif pid == "ae.absence.sick-leave":
        unpaid = o["total_days"] - o["full_pay_days"] - o["half_pay_days"]
        if unpaid < 0:
            raise UaeError("Sick leave: full-pay plus half-pay days exceed the yearly maximum.")
        d["sick_bands"] = (f"Band 1: {o['full_pay_days']} days at 100%; Band 2: {o['half_pay_days']} days at 50%; "
                           f"Band 3: {unpaid} days at 0%")
        d["plan_term_text"] = {"anniversary_year": "Anniversary year from hire date",
                               "rolling_backward_365": "Rolling backward 365 days",
                               "calendar_year": "Calendar year"}[o["plan_term"]]
    elif pid == "ae.absence.other-leaves":
        d["study_pay_text"] = "Full pay (no payroll element needed)" if o["study_paid"] else "Unpaid (uses the Unpaid Leave element)"
        d["hajj_pay_text"] = "Full pay" if o["hajj_paid"] else "Unpaid (uses the Unpaid Leave element, so it reduces gratuity service)"
    return d


_PLACEHOLDER = re.compile(r"\{(profile|item|override|derived)\.([a-zA-Z0-9_]+)\}")


def render(text: Any, ctx: dict, missing: set[str]) -> Any:
    if not isinstance(text, str):
        return text

    def sub(m: re.Match) -> str:
        scope, key = m.group(1), m.group(2)
        value = ctx.get(scope, {}).get(key)
        if value in (None, ""):
            missing.add(f"{scope}.{key}")
            return f"<{key} - to be provided>"
        if isinstance(value, bool):
            return "Yes" if value else "No"
        return str(value)

    return _PLACEHOLDER.sub(sub, text)


def build_steps(pack: dict, profile: dict, overrides: dict) -> tuple[list[dict], list[str]]:
    base = {"profile": profile, "override": overrides, "derived": derived_values(pack, overrides, profile)}
    steps, later = [], []
    for cfg in sorted(pack["configuration"], key=lambda c: c["order"]):
        if not truthy(cfg.get("when"), base):
            continue
        items = profile.get(cfg["repeat_for"].split(".", 1)[1], []) if cfg.get("repeat_for") else [None]
        for item in items:
            ctx = {**base, "item": item or {}}
            values, missing = [], set()
            for v in cfg["values"]:
                if not truthy(v.get("when"), ctx):
                    continue
                local_missing: set[str] = set()
                rendered = render(v["value"], ctx, local_missing)
                if local_missing and v.get("optional"):
                    later.append(f"{render(cfg['name'], ctx, set())}: {v['label']}")
                    continue
                missing |= local_missing
                row = {"label": v["label"], "value": rendered,
                       "decided_by": SOURCE_LABELS.get(v["source"], v["source"])}
                if v.get("why"):
                    row["why"] = v["why"]
                if v.get("upstream_skill"):
                    row["upstream_skill"] = v["upstream_skill"]
                values.append(row)
            if not values:
                continue
            steps.append({
                "pack_id": pack["pack_id"], "step": cfg["step"],
                "upstream_skill": cfg["upstream_skill"], "object": cfg["object"],
                "name": render(cfg["name"], ctx, missing), "values": values,
                "open_inputs": sorted(missing),
            })
    return steps, later


def build_plan(request: str, profile: dict, packs: dict[str, dict], done: set[str]) -> dict:
    selected = match_packs(request, packs)
    order = resolve_order(selected, packs, profile)
    plan_packs, steps, blockers, later, verify, checks = [], [], [], [], [], []
    for pid in order:
        pack = packs[pid]
        if pid in done and pid not in selected:
            plan_packs.append({"pack_id": pid, "title": pack["title"], "status": "already loaded - skipped"})
            continue
        o = overrides_for(pack, profile)
        blockers += [f"{pack['title']}: {p}" for p in check_statute(pack, o, profile)]
        pack_steps, pack_later = build_steps(pack, profile, o)
        steps += pack_steps
        later += pack_later
        verify += [f"{pack['title']}: {v}" for v in pack.get("verify", [])]
        checks += [f"{pack['title']}: {c}" for c in pack.get("post_load_checks", [])]
        plan_packs.append({"pack_id": pid, "title": pack["title"],
                           "status": "requested" if pid in selected else "prerequisite",
                           "legal_basis": pack.get("legal_basis", [])})
    for n, s in enumerate(steps, 1):
        s["sequence"] = n
    open_inputs = sorted({i for s in steps for i in s["open_inputs"]})
    return {
        "schema": "ae-setup-plan/1",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "request": request,
        "ready": not blockers and not open_inputs,
        "statutory_blockers": blockers,
        "open_inputs": open_inputs,
        "can_be_added_later": later,
        "packs": plan_packs,
        "steps": steps,
        "verify_with_client": verify,
        "post_load_checks": checks,
        "execution_contract": (
            "Execute each step in sequence through its upstream_skill and that skill's declared workflow "
            "(core.data-loader / core.runbook preview and approval). This plan is the supplied policy for "
            "those skills: every value is named, sourced, and shown to the user before approval."),
    }


def plan_markdown(plan: dict, profile: dict) -> str:
    out = [f"# UAE setup plan: {plan['request']}", "",
           f"Generated {plan['generated_at']} for {', '.join(e['name'] for e in profile['legal_employers'])}.", ""]
    if plan["statutory_blockers"]:
        out += ["## Blocked: below UAE statutory minimum", ""] + [f"- {b}" for b in plan["statutory_blockers"]] + [""]
    if plan["open_inputs"]:
        out += ["## Still needed", ""] + [f"- `{i}`" for i in plan["open_inputs"]] + [""]
    out += ["## What will be created", "", "| # | Setup | Name | Upstream skill |", "|---|---|---|---|"]
    out += [f"| {s['sequence']} | {s['step']} | {s['name']} | `{s['upstream_skill']}` |" for s in plan["steps"]]
    out += [""]
    skipped = [p for p in plan["packs"] if p["status"].startswith("already")]
    if skipped:
        out += ["Already loaded, so skipped: " + ", ".join(p["title"] for p in skipped), ""]
    out += ["## Policy-to-configuration traceability", ""]
    for s in plan["steps"]:
        out += [f"### {s['sequence']}. {s['name']}", "", "| Setting | Value | Decided by |", "|---|---|---|"]
        out += [f"| {v['label']} | {v['value']} | {v['decided_by']} |" for v in s["values"]]
        out += [""]
    out += ["## Legal basis", ""]
    for p in plan["packs"]:
        for lb in p.get("legal_basis", []):
            out.append(f"- **{p['title']}**: {lb['instrument']}, {lb['reference']}. {lb['summary']}")
    if plan["can_be_added_later"]:
        out += ["", "## Optional details you can add later", ""] + [f"- {x}" for x in plan["can_be_added_later"]]
    if plan["verify_with_client"]:
        out += ["", "## Confirm with the client (does not block the load)", ""] + [f"- {x}" for x in plan["verify_with_client"]]
    out += ["", "## Post-load checks", ""] + [f"- [ ] {x}" for x in plan["post_load_checks"]]
    return "\n".join(out) + "\n"


def chat_summary(plan: dict) -> str:
    lines = []
    if plan["statutory_blockers"]:
        lines.append("BLOCKED: these settings are below UAE law:")
        lines += [f"  - {b}" for b in plan["statutory_blockers"]]
    if plan["open_inputs"]:
        lines.append("Needed before loading: " + ", ".join(plan["open_inputs"]))
    lines.append(f"{len(plan['steps'])} setup steps, applying UAE law, Oracle UAE localization and best practice:")
    for s in plan["steps"]:
        key = "; ".join(f"{v['label']}: {v['value']}" for v in s["values"][:4])
        lines.append(f"  {s['sequence']:>2}. {s['step']}: {s['name']}\n      {key}")
    if plan["verify_with_client"]:
        lines.append(f"{len(plan['verify_with_client'])} items to confirm with the client later (they don't block the load).")
    return "\n".join(lines)


def load_state(project: Path) -> dict:
    path = project / STATE_REL
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"done": {}}


def cmd_plan(args: argparse.Namespace) -> int:
    packs = load_packs()
    project = Path(args.project) if args.project else None
    profile = read_profile(project)
    state = load_state(project)
    plan = build_plan(args.request, profile, packs, set(state["done"]))
    slug = re.sub(r"[^a-z0-9]+", "-", args.request.lower()).strip("-")[:60] or "plan"
    out_dir = project / ARTIFACT_REL / slug / "current"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "setup-plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "policy-traceability.md").write_text(plan_markdown(plan, profile), encoding="utf-8")
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print(chat_summary(plan))
        print(f"\nFull plan: {out_dir / 'setup-plan.json'}\nTraceability: {out_dir / 'policy-traceability.md'}")
    return 0 if plan["ready"] else 2


def cmd_mark_done(args: argparse.Namespace) -> int:
    packs = load_packs()
    unknown = [p for p in args.pack_id if p not in packs]
    if unknown:
        raise UaeError(f"Unknown pack(s) {unknown}. Run 'list'.")
    project = Path(args.project)
    state = load_state(project)
    for pid in args.pack_id:
        state["done"][pid] = {"version": packs[pid]["version"],
                              "verified_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                              "evidence": args.evidence or ""}
    path = project / STATE_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"Marked as loaded and verified: {', '.join(args.pack_id)}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    packs = load_packs()
    done = load_state(Path(args.project))["done"]
    for pid, p in packs.items():
        mark = "done " if pid in done else "  -  "
        print(f"[{mark}] {pid:42} {p['title']}")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    for pid, p in load_packs().items():
        print(f"{pid:42} {p['title']}\n{'':42} asks: {', '.join(p['intents'][:5])}")
    return 0


def cmd_show_profile(args: argparse.Namespace) -> int:
    print(render_profile_summary(read_profile(Path(args.project))))
    return 0


# --------------------------------------------------------------------------- self-check
def upstream_skill_ids() -> set[str]:
    ids = set()
    for path in REPO_ROOT.rglob("SKILL.md"):
        if ".git" in path.parts:
            continue
        m = re.search(r'^skill_id:\s*"([^"]+)"', path.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m:
            ids.add(m.group(1))
    return ids


def validate_repo() -> list[str]:
    errors: list[str] = []
    packs = load_packs()
    skills = upstream_skill_ids()
    required = {"pack_id", "version", "title", "category", "summary", "intents", "depends_on_packs",
                "legal_basis", "statutory_rules", "company_overrides", "configuration", "verify", "post_load_checks"}
    for pid, p in packs.items():
        where = p["_path"]
        missing = required - set(p)
        if missing:
            errors.append(f"{where}: missing keys {sorted(missing)}")
            continue
        if not re.fullmatch(r"ae\.[a-z-]+\.[a-z-]+", pid):
            errors.append(f"{where}: pack_id must look like ae.<category>.<name>")
        if not re.fullmatch(r"\d+\.\d+\.\d+", p["version"]):
            errors.append(f"{where}: version must be semantic (x.y.z)")
        for dep in p["depends_on_packs"]:
            if dep not in packs:
                errors.append(f"{where}: depends on unknown pack {dep}")
        if not p["legal_basis"]:
            errors.append(f"{where}: needs at least one legal_basis entry")
        orders = [c["order"] for c in p["configuration"]]
        if len(orders) != len(set(orders)):
            errors.append(f"{where}: duplicate configuration order values")
        refs = {c["upstream_skill"] for c in p["configuration"]}
        refs |= {v["upstream_skill"] for c in p["configuration"] for v in c["values"] if v.get("upstream_skill")}
        for ref in refs:
            if ref not in skills:
                errors.append(f"{where}: upstream skill '{ref}' not found in this repository (renamed upstream?)")
        for c in p["configuration"]:
            for v in c["values"]:
                if v.get("source") not in SOURCE_LABELS:
                    errors.append(f"{where}: '{v.get('label')}' has unknown source {v.get('source')!r}")
        for key, spec in p["company_overrides"].items():
            if "default" not in spec or "label" not in spec:
                errors.append(f"{where}: override '{key}' needs label and default")
        try:
            o = overrides_for(p, complete_profile(json.loads((LAYER_DIR / "templates" / "ae-company-profile.example.json").read_text())))
            for prob in check_statute(p, o, {}):
                errors.append(f"{where}: defaults break the statute: {prob}")
        except UaeError as exc:
            errors.append(f"{where}: {exc}")
    for skill_md in (LAYER_DIR / "skills").rglob("SKILL.md"):
        text = skill_md.read_text(encoding="utf-8")
        for field in ("skill_id", "name", "layer", "type", "execution_mode", "owner_team", "inputs", "outputs"):
            if not re.search(rf"^{field}:", text, re.M):
                errors.append(f"{skill_md.relative_to(REPO_ROOT)}: manifest missing '{field}'")
        for block in ("depends_on", "uses_core"):
            m = re.search(rf"^{block}:\n((?:  - .*\n)+)", text, re.M)
            for ref in re.findall(r'"([^"]+)"', m.group(1)) if m else []:
                if ref not in skills:
                    errors.append(f"{skill_md.relative_to(REPO_ROOT)}: {block} '{ref}' not found upstream")
    return errors


def cmd_validate(_: argparse.Namespace) -> int:
    errors = validate_repo()
    if errors:
        print("UAE layer validation FAILED:")
        print("\n".join(f"  - {e}" for e in errors))
        return 1
    print(f"UAE layer OK: {len(load_packs())} policy packs, all upstream skill references resolve.")
    return 0


# --------------------------------------------------------------------------- cli
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="UAE HCM localization engine for FSCR")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("validate").set_defaults(fn=cmd_validate)
    p = sub.add_parser("init-profile")
    p.add_argument("--project", required=True)
    p.add_argument("--employer", action="append", help="'Name|Emirate' or 'Name|Emirate|Government'")
    p.add_argument("--prefix")
    p.add_argument("--no-payroll", action="store_true")
    p.add_argument("--set", action="append", help="key=value or overrides.<pack_id>.<key>=value")
    p.set_defaults(fn=cmd_init_profile)
    p = sub.add_parser("show-profile")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_show_profile)
    p = sub.add_parser("plan")
    p.add_argument("request")
    p.add_argument("--project", required=True)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("mark-done")
    p.add_argument("pack_id", nargs="+")
    p.add_argument("--project", required=True)
    p.add_argument("--evidence")
    p.set_defaults(fn=cmd_mark_done)
    p = sub.add_parser("status")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_status)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except UaeError as exc:
        print(f"UAE layer: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
