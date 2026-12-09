# Maintaining the UAE edition

## Repository layout

Everything UAE-specific lives in `localizations/ae/`. Outside it, only these
files are changed, each inside `UAE-LOCALIZATION:BEGIN/END` markers:

- `AGENTS.md`: routes UAE requests to the UAE router.
- `README.md`: UAE banner.
- `CLAUDE.md`: new; imports `AGENTS.md` so Claude Code follows the same rules as Codex.
- `.gitignore`: keeps project workspaces and secrets out of git (upstream's
  AGENTS.md expects this file, but the public release doesn't ship it).
- `.github/workflows/uae-layer.yml`: CI for the UAE layer.

Keeping the layer separate means Oracle's updates merge cleanly.

## Pulling Oracle's latest release

```bash
git fetch upstream
git checkout -b sync/upstream-$(date +%Y%m%d)
git merge upstream/main
python3 localizations/ae/scripts/uae_hcm.py validate
python3 -m unittest discover -s localizations/ae/tests
```

`validate` checks that every upstream skill the UAE packs hand off to still
exists. If Oracle renames one, it names the pack and the missing skill ID.
Update `upstream_skill` in that pack and open a pull request.

If `upstream` isn't configured in your clone:

```bash
git remote add upstream https://github.com/oracle/fusion-setup-configuration-registry.git
```

## Changing a policy pack

Policy packs are JSON files in `policy-packs/`. Each value carries a `source`:

| source | Meaning |
| --- | --- |
| `statute` | Required or directly implied by UAE law. Cite it in `legal_basis`. |
| `oracle_localization` | Defined by Oracle's UAE localization guides |
| `best_practice` | Our recommended default where law and Oracle are silent |
| `company_profile` / `derived` | Comes from the project's company profile |

Rules:

1. When the law changes, update `legal_basis`, the value, any `statutory_rules`
   check, and bump `version` (minor for a value change, major for a structural
   change).
2. Every company-adjustable setting goes in `company_overrides` with a
   compliant `default`. Add a `statutory_rules` check for its legal minimum or
   maximum so a non-compliant override is blocked.
3. Put anything uncertain in `verify`, with a short explanation. Never make a
   value up.
4. Run validate and the tests, then open a pull request for review by a
   functional lead.

## Adding a new pack

Copy an existing pack, give it a new `pack_id` (`ae.<category>.<name>`),
write the `intents` people will actually type, set `depends_on_packs`, and add
a test in `tests/test_uae_hcm.py` for its key statutory rule.
