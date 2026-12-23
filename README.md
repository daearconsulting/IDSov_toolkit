# Tribal Data Sovereignty Toolkit

**Author:** Lilly Jones, PhD

**Version:** 2.0.0rc1 (development release candidate)

**Frameworks:** OCAP® | CARE | FAIR | IEEE 2890-2025

**License:** GNU Affero GPL 3.0

> [![DOI](https://zenodo.org/badge/1282454716.svg)](https://doi.org/10.5281/zenodo.21405018)

The toolkit supports Nation-defined governance decisions in Earth data science
through forms, a teaching series and a governed local-computing demonstration.
Each Nation determines its own authority, applicable frameworks and procedures.
                                                                                                                                     

## Start here

| Your task | Start here |
|---|---|
| Program staff: forms or an assisted synthetic demonstration | [Staff guide](docs/operator_start.md), also available as a [local printable page](docs/operator_start.html) |
| Local helper: prepare the current demonstration | [Assisted installation](docs/offline_install.md) and [readiness commands](docs/operator_readiness.md) |
| Facilitator: 13 teaching notebooks, 00-12 | [Teaching guide](docs/teaching_guide.md) and [notebooks](Notebooks/) |
| Maintainer: source setup, builds, tests and CI | [Maintainer delivery](docs/maintainer_delivery.md) |
| Windows delivery or ArcGIS Pro pilot planning | [Support matrix](docs/pilot_support_matrix.md) and [acceptance criteria](docs/pilot_acceptance.md) |
| Nation-directed adaptation of documents and configuration | [Adaptation guide](docs/adaptation_guide.md) |

Forms require no Python, ArcGIS or online service. The source/wheel
exercise requires helper-prepared Python and runs only the known synthetic
fixture with fictional policies and approvals. A Windows desktop task interface and
ArcGIS Pro toolbox are **planned, not implemented or field-validated**. Existing
Esri provision does not assign governance authority or establish offline licensing.

W1 adds a [runtime-inclusive teaching packaging proof](docs/windows_packaging.md)
for maintainer testing. It is separate from the planned W2 desktop interface;
clean standard-user offline acceptance remains pending.

## What is available

- Blank [forms](Forms/) for project questions, framework applicability, collection,
  evidence, agreements and handoff, with optional catalog/provenance spreadsheets.
- Thirteen independent teaching notebooks. Lessons 00-06 cover the core workflow,
  07-11 are applied framework labs, and 12 demonstrates local execution/export.
- Local drought analysis, lineage, recorded execution/release decisions, exact
  simulated export, tamper rejection, expiry and revocation checks. The source
  technical walkthrough is in [local demonstration](docs/local_demo.md);
  [steward review](docs/steward_review.md) and [export](docs/authorized_export.md)
  describe its authority boundaries.
- Platform-specific hash-locked wheel bundles for assisted Windows/Linux
  installation require a separate CPython 3.12.12 base interpreter; they
  are not standalone applications. Bundles contain lesson 12.
  New builds include the staff guide and blank forms; older bundles are unchanged.

Do not place restricted, confidential, culturally sensitive or other non-public
Tribal data in Git, public notebooks or example outputs without Tribal approval. 
Use Nation-approved storage and transfer. Ignored files and access classifications do not enforce
storage permissions.                                                                                 

## Where things live

| Location | Purpose |
|---|---|
| `Forms/` | Blank draft documents and optional spreadsheets |
| `docs/operator_start.md` / `.html` | Staff tasks, expected outcomes, evidence and help |
| `docs/maintainer_delivery.md` | Technical preparation and maintenance |
| `docs/pilot_support_matrix.md`, `docs/pilot_acceptance.md` | Exact evidence, unknowns and future pilot gates |
| `Notebooks/00_orientation.ipynb` through lesson 12 | Source teaching series |
| `toolkit/` | Analysis, governance, lifecycle, CLI and teaching modules |
| `config/` | Explicit fictional examples and a separate blank working template |
| `examples/`, `locks/`, `scripts/` | Synthetic assets, reviewed dependencies and maintainer tools |

For contracts and implementation boundaries see [architecture](docs/architecture.md)
and [schemas](docs/schemas.md). For independent scientific comparison and the
blank human review record see [reproducibility](docs/reproducibility.md).
[Historical evidence](docs/reproduction_status.md) applies to its recorded build.

## Governance frameworks and teaching safeguards

A Nation selects applicable frameworks and may use its own policies. OCAP® was
developed for First Nations in Canada and must not be presumed applicable to
every Nation. See OCAP® guidelines for more information. 
 CARE addresses collective benefit, authority, responsibility and
ethics; FAIR includes controlled access. IEEE-informed review contains prompts and the
local provenance schema.
See [framework references](docs/frameworks_reference.md).

Teaching records remain drafts or explicitly fictional for this public-facing toolkit. 
Analysis permission and release permission are separate. PUBLIC classification never substitutes for
Tribal approval. Unsupported conditions require review rather than automatic permission.

Working configuration adaptation follows the Nation's own process. The blank
`config/nation_template.yaml` intentionally fails validation until completed;
configuration validation is not substantive approval and does not enable real
inputs in the governed demonstration. See [adaptation](docs/adaptation_guide.md)
for loader precedence and separation of teaching and working outputs.

## Citation and license

Jones, L. (2026). Tribal Data Sovereignty Toolkit. Daear Consulting, LLC.
https://github.com/daearconsulting/IDSov_toolkit

Machine-readable metadata is in [citation.cff](citation.cff). See the
[GNU Affero General Public License v3.0](LICENSE). Referenced frameworks remain
governed by their respective organizations. Software maintenance, optional consulting 
help and governance authority are separate responsibilities; see [Daear Consulting, LLC](https://daearconsulting.github.io)
for information on these services. 
