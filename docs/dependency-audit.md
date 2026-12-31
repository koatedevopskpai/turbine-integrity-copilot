# Dependency audit

CI audits the locked Python dependencies, including development and benchmark extras, with `pip-audit` and uploads a CycloneDX software bill of materials as the `sbom` artifact of each run. An advisory fails the build unless it is listed below.

## Accepted exceptions

| Advisory | Package | Why it is accepted | Review |
|---|---|---|---|
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), found 2026-12-31 | Pillow 13.0.0 | The crash needs `ImageMath` divide or modulo on a TIFF image. The code does not use `ImageMath` (`tests/test_dependency_exceptions.py`) and tries only the JPEG decoder on user images. No fixed release existed on 2026-12-31 | When Pillow releases a fix, upgrade and remove the exception |

## Acceptance of GHSA-rr9w-vmjp-9cg9

- **Accepted by:** the project owner, in the sponsor role, on 2026-12-31.
- **Checked then:** Pillow 13.0.0 was the latest release, so there was no fix to take.
- **Review by:** 2027-01-31, or sooner if Pillow releases a fix.
- **Removal:** upgrade Pillow, then delete the `--ignore-vuln` line in CI, its test and this section.
- **Limit of the guard:** the tests search the text of this repository's code. A library that used `ImageMath` on our behalf would not be found.

## Container image scan

CI builds both images and scans them with Grype 0.124.0, downloaded from its GitHub release and checked against a pinned SHA-256. It runs when a Dockerfile or the lock file changes, and weekly.

**Rule, set by the project owner in the sponsor role on 2026-12-31:** the build fails on a high or critical finding that has a fix available. Every finding is printed in the job log and kept as an artifact.

First run, 2026-12-31. Both images gave the same counts and passed:

| Severity | Findings per image | With a fix available |
|---|---|---|
| Critical | 2 | 0 |
| High | 65 | 0 |
| Medium | 106 | 14 |
| Low, negligible, unknown | 72 | 6 |

- The counts are findings per package, so one flaw in several packages is counted several times.
- The two critical findings are in `perl-base`, part of the Debian base image. No fix was listed. The application code does not call Perl; whether the flaws can be reached has not been analysed.
- Findings with a fix include ones in the Python interpreter whose fix is only in a newer Python line.
- Passing means nothing high or critical can be fixed by updating today. It does not mean the images have no serious flaws.

## Pinned inputs

Base and dashboard images are pinned by digest, CI actions by commit, `uv` by version, and each telemetry file by SHA-256 (`tests/test_pins.py`). Pinned images do not update themselves: moving to a newer one is a manual change, prompted by the scan. The telemetry checksums come from the first copies downloaded, so they show a later change, not that those copies were right.

## Not covered

- The bill of materials lists Python dependencies, not the operating system packages in the images.
- The dashboard image is pinned but not scanned.
- The audit runs on a push or pull request, and weekly on the default branch. An advisory is not seen before the next run.
- `pip-audit` sends package names and versions to a public advisory service. A client may require an approved or offline source.
- Only known, published advisories are found.
