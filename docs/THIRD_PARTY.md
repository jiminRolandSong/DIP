# Third-party licenses

DIP's own code and documentation use the [Apache License 2.0](../LICENSE).
Dependencies keep their own licenses. This inventory was read from
package metadata in `uv.lock`, `web/package-lock.json` and
`worker/package-lock.json` on 2027-01-03. Recheck it when a dependency changes.

## Runtime dependencies

| Component | License | Where it ships |
| --- | --- | --- |
| psycopg, psycopg-binary | LGPL-3.0-only | Server images and Agent |
| cryptography | Apache-2.0 OR BSD-3-Clause | Server images and Agent |
| opentelemetry-api | Apache-2.0 | Server images and Agent |
| alembic, annotated-doc, annotated-types, anyio, argon2-cffi, argon2-cffi-bindings, FastAPI, h11, Mako, pydantic, pydantic-core, PyMySQL, SQLAlchemy, typing-inspection | MIT | Server images and Agent |
| cffi | MIT-0 | Server images and Agent |
| click, idna, MarkupSafe, pycparser, Starlette, uvicorn | BSD-3-Clause | Server images and Agent |
| typing-extensions | PSF-2.0 | Server images and Agent |
| tzdata | Apache-2.0 | Windows Agent |
| CPython and its bundled libraries | PSF-2.0 and the notices in its `LICENSE.txt` | Windows Agent |
| Go standard library and runtime | BSD-3-Clause | Windows setup program |
| React, React DOM, scheduler | MIT | Browser bundles |

psycopg-binary also carries compiled libraries, including libpq and
OpenSSL, under their own licenses. Development tools are not redistributed.
Some optional image packages used by the Worker tooling are LGPL-3.0-or-later.

No dependency found here prevents DIP's own code from using Apache-2.0.
psycopg is imported as a separate, unmodified and replaceable package.

The benchmark reads the Iris dataset under CC BY 4.0 without copying it
into this repository. See [attribution](M21_BENCHMARKS.md).

## Before distributing the installer

The unsigned candidate inspected on 2027-01-03 includes the CPython license
and license files from the Python packages. These items are still missing and
must be added before distribution:

- DIP's `LICENSE` and `NOTICE`.
- The Go BSD-3-Clause notice.
- A prominent psycopg notice and the GPL-3.0 text that accompanies LGPL-3.0.
  The psycopg packages include only the LGPL text.
- A reviewed list of notices for the libraries inside psycopg-binary.

Choosing a license does not approve signing, a release or distribution.
