# comfy-preflight: how it works

Mapped at 2027-01-02 from commit e549b20 by Atlas 1.28.0.

## What this is

9 parts, mostly Python (36 files), Astro (3), TypeScript (3), CSS (2) and JavaScript (2). Work enters through 6 doors; the busiest is CI, which reaches 6 parts. It publishes to npm and PyPI. It deploys a site to GitHub Pages. People run comfy-preflight.

## What changed since 2026-12-08 (ccb2978)

- CI's pull request trigger now also names `bin/**`, `package-lock.json`, `package.json` and `site/**` and no longer names `site/astro.config.mjs`, `site/package-lock.json` and `site/package.json`.
- CI's push trigger now also names `bin/**`, `package-lock.json`, `package.json` and `site/**` and no longer names `site/astro.config.mjs`, `site/package-lock.json` and `site/package.json`.
- CI now also runs site/astro.config.mjs and site/src/.
- And 1 more change to a door.
- .github/workflows/ci.yml is now read by .github/workflows/ci.yml and tests/test_wave_g7_p2_remediation.py.
- .github/workflows/pages.yml is now read by .github/workflows/ci.yml and tests/test_wave_g7_p2_remediation.py.
- codecov.yml is now read by tests/test_wave_g7_p2_remediation.py.
- And 8 more new writers and readers of places.
- 4 files added and 26 changed content, across 6 parts.

## What comes in

1. **CI.** On a pull request touching 13 paths; on a push touching 13 paths; or by hand. Runs verify.py, site/astro.config.mjs, site/src/ and 16 more; checks bin/comfy-preflight.js and src/.
2. **Release.** When a tag matching `v*` is pushed; or by hand. Runs verify.py and tests/; builds src/comfy_preflight/cli.py; checks src/.
3. **Deploy site to GitHub Pages.** On a push to main touching 2 paths; or by hand. Runs site/astro.config.mjs and site/src/.
4. **OpenSSF Scorecard.** On a `branch_protection_rule` event; on a schedule (`7 19 * * 5`), Friday at 19:07 UTC; or by hand. Runs no file this map can see.
5. **comfy-preflight** (a command people run, from package.json). Runs bin/comfy-preflight.js.
6. **comfy-preflight** (a command people run, from pyproject.toml). Runs src/comfy_preflight/cli.py.

## What happens through CI

1. The workflow runs verify.py in the repository root, site/astro.config.mjs and site/src/ in the site, and tests/ in tests; it checks bin/comfy-preflight.js in bin and src/ in src.
2. That reaches fuzz (1 file).
3. It uploads coverage to Codecov.

## Who reads the results

CI writes nothing this map can see.

## The other doors

**Release** runs verify.py and tests/, checks src/, reaches fuzz, publishes to npm and PyPI, creates a GitHub release, and builds src/comfy_preflight/cli.py into binaries for Linux and Windows and uploads them to the release.

**Deploy site to GitHub Pages** runs site/astro.config.mjs and site/src/, and deploys the site.

**OpenSSF Scorecard** runs no file this map can see and uploads a SARIF report to code scanning.

**comfy-preflight** (a command people run, from package.json) runs bin/comfy-preflight.js.

**comfy-preflight** (a command people run, from pyproject.toml) runs src/comfy_preflight/cli.py.

## What breaks what

- **src** is imported by 1 part (fuzz), and by 1 more only from tests; it sits on the path of 3 doors.
- **tests** is run as a child process by 1 part (the repository root) and sits on the path of 2 doors.
- **fuzz** is imported only from tests, by 1 part (tests), and sits on the path of 2 doors.
- **bin** is imported by no other part and sits on the path of 2 doors.
- **the repository root** is imported by no other part and sits on the path of 2 doors.
- **the site** is imported by no other part and sits on the path of 2 doors.
- **tests/fixtures/graphs/** is written by tools and read by .github, the repository root and tools, and by 1 test; a hand edit reaches every reader.

## What tends to change together

No two source files changed together often enough to name.

Window: 180 days; a pair counts from 3 shared commits, since 0 source files reach 10 revisions; the floor rises to 10 when 25 do.

## What no test touches

- **bin** is imported by no test.
- **tools** is imported by no test.

## Written but never read

Every written place has a reader.

## Helpers that look duplicated

No two parts export a helper that looks alike.

## Generated, never hand-edited

- **tests/fixtures/MANIFEST.json** is written by tools/import_fixtures.py.
- **tests/fixtures/graphs/** is written by tools/import_fixtures.py.

## Hand-authored

People write .github/, docs/, the repository root and site/; 1 write with a path built at run time may land here.

## Where to start

src/comfy_preflight/cli.py → src/comfy_preflight/graph.py → src/comfy_preflight/errors.py

Read those in order to follow one run of comfy-preflight end to end. This path follows comfy-preflight (a command people run, from pyproject.toml) from its entry, since CI runs only tests, scripts that import no code here and checks.

Beside the path, src/comfy_preflight/cli.py also calls src/comfy_preflight/register.py, src/comfy_preflight/checks/c1_link_topology.py, src/comfy_preflight/aggregate.py and src/comfy_preflight/__init__.py.

## What this map cannot see

- 2 imports could not be resolved: `tests/test_packaging.py` imports a path built at run time, twice.
- 1 write and 3 reads use paths built at run time and are not named here.
- 4 writes and 6 reads go to a path their caller passes, not to this repository.
- Statistics confidence is low: fewer than 25 source files reach 10 revisions in the window.

Regenerate with `npx --yes @dogfood-lab/atlas map`.
