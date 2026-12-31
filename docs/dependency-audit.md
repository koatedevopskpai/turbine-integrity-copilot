# Dependency audit

CI audits the locked Python dependencies, including development and benchmark extras, with `pip-audit` and uploads a CycloneDX software bill of materials as the `sbom` artifact of each run. An advisory fails the build unless it is listed below.

## Accepted exceptions

| Advisory | Package | Why it is accepted | Review |
|---|---|---|---|
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), found 2026-12-31 | Pillow 13.0.0 | The crash needs `ImageMath` divide or modulo on a TIFF image. The code does not use `ImageMath` (`tests/test_dependency_exceptions.py`) and tries only the JPEG decoder on user images. No fixed release existed on 2026-12-31 | When Pillow releases a fix, upgrade and remove the exception |

## Not covered

- Container images are not scanned, so the operating system packages in the two Dockerfiles are unchecked.
- The audit runs on a push or pull request. An advisory published between pushes is not seen until the next one.
- Only known, published advisories are found.
