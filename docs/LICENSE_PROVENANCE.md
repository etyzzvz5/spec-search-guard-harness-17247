# License and provenance

Origin. Every file in this package was written for this task: the
gateway modules, the seed generator, the behaviour tests, the two
solution implementations, the verification scripts, and the
documentation. The scenario is an original construction modelled on
common search platform failure modes. No third party source code,
text, or data was copied into the package.

Data. The catalog and query logs are synthetic, generated locally
from seed 417247 by `environment/seed_search_data.py`. They contain
no production rows, no personal data, and no live account material.
Mailbox addresses and phone numbers appearing in tests are invented
fixtures used to prove masking behaviour.

Dependencies. The code imports only the Python 3.12 standard
library. The container definitions pin two public base images,
`python:3.12-slim` for the solve and verifier services and
`postgres:16-alpine` for the optional database variant. The scan in
`qa_artifacts/spdx_scan.txt` inventories these components and
reports zero copyleft hits across the tree.

Licensing. The package is delivered under the MIT License, see the
`LICENSE` file at the repository root. The grant covers use in AI
model training and evaluation, including adaptation and derivative
task construction, under the MIT terms. Base images remain under
their own licenses, PSF-2.0 for Python and the PostgreSQL License
for the database image, and are referenced by name rather than
redistributed here.
