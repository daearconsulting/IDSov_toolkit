# Windows and ArcGIS pilot support matrix

This is an evidence ledger. Existing software accepts only
the known synthetic drought fixture through its governed runner.

## Delivery routes

| Route | Current status | Evidence and limits |
|---|---|---|
| Blank forms | Available as documents/spreadsheets | No Python, ArcGIS or online service required; actual form decisions stay draft until locally reviewed. |
| Source teaching series | 13 notebooks, 00-12 | Requires a prepared Python/notebook environment; not a standalone Windows app. |
| Windows x64 wheel bundle | Implemented; assisted installation | Exact CPython 3.12.12 and a separately provisioned base interpreter; M4/M5 automated evidence below. |
| Linux x86_64 wheel bundle | Implemented; maintainer assurance route | Locked CPython 3.12.12; wheel target glibc >= 2.28. Exact-job evidence does not cover every Linux host. |
| Runtime-inclusive Windows teaching engine (W1 proof) | Packaging implemented; clean standard-user offline acceptance pending | [Packaging guide](windows_packaging.md); exact reports belong to each candidate, not a general supported-PC claim. |
| Windows desktop task interface (W2) | Planned; untested |                                                                                          
| ArcGIS Pro toolbox | Planned; untested | No adapter, tested Pro version, license arrangement or licensed-host acceptance yet. |
| Real-data governed workflow | Not enabled | Teaching controls must not be removed to adapt the demonstration. |

## Recorded engineering evidence

| Identity | Recorded result | What it does not establish |
|---|---|---|
| M4 commit `26eb8087a9e1e53b9d6537ff9476fc308f6041ef` | [CI run 50442570072](https://github.com/daearconsulting/IDSov_toolkit/actions/runs/50442570072): four jobs passed, 188 tests and 13 notebooks on each platform; Linux offline job observed loopback-only namespace. | Does not cover later M5/W0 edits, office Windows builds, a standalone app, ArcGIS, or Tribal review. |
| M4 CI hosts | `windows-2022` and `ubuntu-24.04`, selected CPython 3.12.12 | Runner labels are CI images only. |
| Local M5 working tree before W0 | Recorded 198 passing tests and two Windows symlink skips; rebuilt Windows bundle passed fresh no-index installation, scientific references, guided CLI, native imports and lesson 12. |                                                                                           

The M5 local bundle identity was
`537be54362a78ee193d7f3cf1fd64906f4e94dc25bdfea59b7e8af0043411f3a`.
Its reports were retained separately from the source repo. Do not use this hash
for a W0 rebuild, or treat a statement here as verification of a received file.
[Earlier M4 evidence](reproduction_status.md) is historical and keeps its original
hashes. New packaging must record a new identity and actual verification result.

## Populate for each candidate and pilot machine

Keep machine/user identifiers and evidence in locally approved storage. Use a
non-sensitive reference here when appropriate.

| Field | Value currently established for the Windows/Pro pilot |
|---|---|
| Candidate source commit, dirty-state record and build digest | Pending; record together before candidate distribution. |
| Candidate application/asset hashes | Pending; existing wheel hashes do not identify a future executable. |
| Supported Windows edition and exact build | Unknown; select and test actual target equipment. |
| CPU architecture | Proposed x64 target; packaged-app host verification pending. |
| RAM/free disk/temporary installation space | Not measured for the future app. |
| Download size/installed size / cold start | Not measured for the future app; M5 wheel bundle was about 128 MiB without a base runtime. |
| Account type/administrator restrictions/filesystem | Site policy unknown; standard-user path is an acceptance target, not a passed claim. |
| Endpoint protection/application control/signing trust | Unknown; never require warnings or controls to be bypassed. |
| ArcGIS product/Pro version and build | Unknown; select one actual installed Pro build for the first pilot. |
| Pro license level/type/required extensions | Unknown; IDSov pilot targets no premium-extension requirement. |
| Offline license authorization and duration | Not tested; responsible local licensing contact/process not assigned. |
| ArcGIS Python environment before and after | Not recorded; adapter must leave default packages/settings unchanged. |
| Local-only inputs/approved storage/display table destination | To be agreed for fictional exercise; no working Nation records required. |
| External offline test method and evidence | Pending for future Windows app and Pro pilot. |
| Keyboard/scaling/print/terminology needs | To be checked with intended participants; not presumed satisfied. |
| Local helper/software maintainer/decision authority | Roles to be agreed upon locally. |
| Backup/replacement-machine/staff handoff proof| Pending; no application recovery utility yet. |
| Independent scientific/governance/usability review | Pending; `independent_human_review=not_performed`. |

## Rules for updating this matrix

Record one exact tested combination and its evidence before adding support. A
successful mock, a different Pro version or an application launch without a
completed task is insufficient. Separate data-network independence from license
availability. Software supplied through BIA does not confer governance authority
or guarantee a particular license/offline setting. Confirm local arrangements.

Use [pilot acceptance](pilot_acceptance.md) for task results. W0 defines these
records; it does not complete the future Windows/ArcGIS or human-review gates.
