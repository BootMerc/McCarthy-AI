# Third-party license inventory

This is a point-in-time inventory of the locked dependency trees reviewed for the Apache-2.0
adoption. The Apache license applies to McCarthy AI's original project code and documentation; it
does not replace the separate licenses of dependencies, fonts, datasets, pretrained models or
other external assets.

## Frontend

The frontend production dependency tree was inventoried on 2026-12-31 from the installed packages
resolved by `frontend/package-lock.json`, using `@lizenz/checker`. The report contained
387 package instances:

| License expression                                                 | Instances |
| ------------------------------------------------------------------ | --------: |
| MIT                                                                |       306 |
| ISC                                                                |        36 |
| BSD-3-Clause                                                       |        23 |
| BSD-2-Clause                                                       |         6 |
| Apache-2.0                                                         |         3 |
| MPL-2.0                                                            |         2 |
| BlueOak-1.0.0                                                      |         2 |
| 0BSD                                                               |         2 |
| MIT AND ISC AND BSD-3-Clause                                       |         1 |
| MIT*                                                               |         1 |
| MIT OR Apache-2.0                                                  |         1 |
| OFL-1.1                                                            |         1 |
| Zlib                                                               |         1 |
| Unlicense                                                          |         1 |
| McCarthy frontend package metadata (`UNLICENSED`, private package) |         1 |

The private `mccarthy-frontend` package entry is the project's own package metadata, not a third-party
dependency. No GPL or AGPL license expression was reported in this frontend inventory.

The Geist variable font from `@fontsource-variable/geist` is included in the frontend assets and is
licensed under the SIL Open Font License 1.1. Its license is copied to
`frontend/public/licenses/OFL-1.1.txt`, which Vite copies into the production `dist/licenses/`
directory. `scripts/generate-frontend-third-party-notices.ps1` regenerates
`frontend/public/licenses/THIRD_PARTY_NOTICES.txt` from the locked production dependency tree,
including package identifiers, license expressions, available license texts and notice files. It
uses the pinned `@lizenz/checker@1.0.0` CLI. Its current npm tool dependency graph recommends
Node.js 24.15 or newer; Node.js 24.12 can still generate the report but prints engine compatibility
warnings. Regenerate the file after frontend dependency updates.

`lightningcss` and its platform package report MPL-2.0. They are CSS build tooling in the Docker
builder stage; the production Nginx image copies only the built static frontend assets, not the
builder's `node_modules` tree.

## Python

The local Python environment inventory contained 76 distributions, including development tools.
The dependency set is primarily MIT, BSD-family, Apache-2.0 and PSF-2.0 licensed. The review also
identified these items that should remain visible in future dependency reviews:

- `psycopg` and `psycopg-binary` are LGPL-3.0-only. They are installed as dependencies and are not
  relicensed by McCarthy AI's Apache-2.0 license.
- `scipy` is BSD-licensed and its binary distribution includes license notices for bundled
  components such as OpenBLAS and LAPACK (BSD-family) and the GCC runtime library under GPL-3.0-or-
  later with the GCC Runtime Library Exception.
- `skops` 0.16.0 ships an MIT `LICENSE` file. Its installed metadata uses a generic OSI-approved
  classifier rather than an SPDX expression; the license file was checked directly.
- The local `mccarthy-backend` and `mccarthy-ml` workspace packages now declare `Apache-2.0` in
  their project metadata, matching the root license.

Python package license files remain with their installed distributions in the Python environment.
The backend image is built from those distributions; do not remove package `dist-info` license
metadata from a future redistributable image without separately preserving required notices.

## Review limits

This inventory reflects the dependency lockfiles and installed package metadata on 2026-12-31. It
is not legal advice and does not replace reviewing the actual license files and notices for a new
dependency, a changed lockfile, a bundled model/dataset, or any asset copied into a release artifact.
Repeat the inventory and review before publishing `v0.9.0-beta` and `v1.0.0`.
