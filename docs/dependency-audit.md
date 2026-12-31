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

## Not covered

- Container images are not scanned, so the operating system packages in the two Dockerfiles are unchecked.
- The audit runs on a push or pull request, and weekly on the default branch. An advisory is not seen before the next run.
- `pip-audit` sends package names and versions to a public advisory service. A client may require an approved or offline source.
- Only known, published advisories are found.
