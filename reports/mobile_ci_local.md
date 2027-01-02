# Mobile CI Evidence (Local Reproduction)

Date (UTC): 2027-01-02  
Commit: `c1ce143`  
Branch: `main`

## Scope

The GitHub Actions workflow `.github/workflows/mobile-checks.yml` runs on push/pull_request when `mobile/**` or the workflow file changes. It is path-filtered, so it did not run on the recent backend/report-only commits. The current GitHub token lacks workflow scope, so no on-demand dispatch was added.

The mobile tree has no diff since `a02e115`, the last commit with a green GitHub Actions mobile run (`#53258897220`):

```text
git diff --name-only a02e115..HEAD -- mobile/
(no output)
```

## Local checks (same commands as the workflow)

Run from `mobile/`:

```text
npm install
npm audit --audit-level=low
npx expo install --check
npx expo-doctor
npx tsc --noEmit
```

Results:

- `npm install`: up to date, 479 packages audited.
- `npm audit --audit-level=low`: found 0 vulnerabilities.
- `npx expo install --check`: dependencies are up to date.
- `npx expo-doctor`: 20/20 checks passed, no issues detected.
- `npx tsc --noEmit`: exit 0 with no output.

## Interpretation

All mobile checks pass locally on the current `HEAD`. The mobile code is unchanged since the last green Actions mobile run, so that run covers the current mobile code. The remaining gap is a single cross-project CI run on `HEAD`, not a mobile failure: the mobile workflow is path-filtered and the token cannot dispatch it. Closing that would require a `mobile/**` touch (even a no-op comment) or an admin with workflow scope. No mobile feature was added for this evidence.
