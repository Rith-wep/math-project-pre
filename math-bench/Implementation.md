# Phase 2 implementation and acceptance report

20 December 2026 • offline Windows x64 • Node v25.7.0

**The regression infrastructure passed.** Two full runs of 539 cases produced zero non-timing transitions. The 105 registered cases with a known failure, unsupported path or independent secondary issue remain visible. This is a preservation gate, not release certification. No mathematical remediation was performed.

[Commands, contracts and CI plan](README.md) · [human report](examples/baseline.md) · [raw run and all breakdowns](examples/baseline.json) · [actual comparison](examples/comparison.json) · [synthetic sign-error comparison](examples/synthetic.json) · [expected failures](baselines/known.json)

## Evidence and ownership

Root Math-production-prep c8eaedb owns math-bench because the backend 79dc936 and frontend 103d02c are separate Git repositories on main. Neither nested package can independently represent both sides. The existing root gitlinks do not guarantee these working revisions. Both installed trees are required. No nested ownership change, submodule edits or dependency installation.

The audit input included the two Phase 0 Markdown files and all 20 Phase 1 artifacts. All archive members matched their working files byte for byte. Before import, a temporary copy of the measurement and cache harnesses used absolute application imports and redirected writes to a temporary Phase1 directory. The original Python scorer ran there. All 13 generated artifacts matched when excluding elapsed time fields. No original script or output was overwritten. The old JS writers expect backend working directory and sibling paths, and the Python script expects root paths, fixed IDs and manual decisions. These were reproducible on this machine but unsafe as routine in-place writers. The permanent package uses JSON fixtures and independent JS checks. The optional evidence command rechecked all 23 input hashes and 509 records.

## Original versus reproduced

|Population|Phase 1|Replay|
|---|---:|---:|
|Answerable + policy|434 + 14|434 + 14|
|Complete|396/434|396/434|
|Partial, wrong, unanswered under original rubric|6, 11, 21|6, 11, 21|
|Structured complete|364/368|364/368|
|Challenge complete|32/66|32/66|
|Policy abstentions|10/14|10/14|
|Verifier true accept, true reject, false accept, false reject, no flag|8, 9, 4, 0, 9|8, 9, 4, 0, 9|
|Graph pass, incorrect, unsupported|8, 6, 6|8, 6, 6|
|Synthetic cache observations|11|11 matched|
|Reviewed steps and domains|16/23 and 4/14|16/23 and 4/14 unchanged historical reviews|
|Application checks|228|228|

The 91.24%, 98.91% and 48.48% complete rates reproduce. These are designed test populations. The verifier false-positive rate on the deliberately bad proposals is 4/18, and the false-discovery proportion among positive decisions is 4/12. The nine missing flags are subdivided into six inconclusive and three unsupported using source-based assumptions.

**Scoring differences are explicit.** The independent primary rubric still finds 396 complete, 21 unanswered and 17 other answerable results. It places T280 in formatting failures, and T415, T416, T425 and T426 in domain failures. T431 remains incomplete. This yields one CORRECT_INCOMPLETE and 16 strict wrong outcomes (six format, eight domain, two extra-root). These do not replace the historical labels. The benchmark detects 12 incorrect negative-base discriminant steps including one already reviewed, giving 16/34 passes on the expanded targeted step checks. No general step-validity estimate. The 14 reviewed domain cases remain 4/14. Fresh outputs that differ from historical review hashes cannot inherit a manual pass.

Review before changing references: T411 assumes real solutions even though the student string omits a domain. T280 has ambiguous juxtaposition. T440, T442 and T446 encode clarification policies. Matrix questions assume determinant per the BAC convention. T387 uses an approximate radian reference. K18 explicitly treats e as a multiplier. These are retained assumptions, not official classroom standards. Require independent adjudication and a new dataset version before changing them.

## Additions

- 19 development inputs (17 answerable and two ambiguity policies) produced ten complete results, two incorrect, five unsupported and one safe abstention. K1–K4 all returned x=3. K5 left សមីការ in normalized text and the local path missed. K6 returned 7. Native Khmer wording and degree/radian teaching conventions need teacher review. No curricular alignment claim.
- Four additional verification proposals produced two correct accepts, one correct rejection and one false acceptance of a missing root. Seven extra compatibility comparisons produced two correct scope decisions and five incorrect ones. The isolated negative eligibility probe is separately reported. A failed eligibility diagnostic can coexist with a correct compatibility answer. C7 expects mathematical equivalence for 2x and 2*x, so rejecting reuse is a conservative missed hit, not an unsafe cross-hit.
- The original 448, 30, 20 and 11 plus 19, 4 and 7 total 539. The 434 cases without registered issues include multiple suites and must not be mistaken for the 434 historical answerable questions. Unsupported cases are never relabeled correct. Holdout and real-world categories intentionally contain no data.

## Finding disposition

All IDs below refer to Phase 1 MATH findings. The registry pins the exact failure modes. It is a review list, not a count of independent mathematical defects.

|IDs|Disposition and evidence|
|---|---|
|001, 002, 016|Reproduced V3, V10, W1, V14 and V27. Satisfaction, finite sample agreement and tolerance can all be insufficient.|
|003, 011|Reproduced compatibility and eligibility C1–C11 and D probes. The persistence ordering portion of 011 remains static. No live writes.|
|004, 005, 006, 007|Reproduced T409, T414, T416, T427 and T422.|
|008, 009, 010|Reproduced confidence tags, T095/218/280/342/394 formatting and twelve discriminant checks.|
|012, 025|Static execution and resource risks. The harness bounds the worker, without testing malicious inputs or changing production evaluation.|
|013, 014|Reproduced graph residual and gap data G2, G16, G3, G10, G12. Browser line appearance requires additional evidence.|
|015, 017, 018, 019|Reproduced T444, K19, T425–426, K17–18 and T418 plus other notation gaps.|
|020|Static response-shape risk. Actual AI behavior is external-service dependent.|
|021|Reproduced absent flags V4–5 and V16–17. Visual treatment is static only.|
|022|Reproduced the structured/challenge gap. Generalization to classroom traffic requires additional evidence.|
|023, 024|Reproduced T431, T395, T411 and T428 under the explicit assumptions.|
|026|External-service dependent. No live OCR or handwriting dataset used.|

## Validation and implementation footprint

The only added repository directory is math-bench. It contains package.json, cli.js, .gitignore and this documentation, schemas/cases.js, datasets and baselines, adapters/offline.js, runners/{isolated,gate,evidence}.js, evaluators/{math,classify,graph}.js, reporters/{metrics,report}.js, tests/bench.test.js and examples. Generated local runs are ignored. No existing project file modified. Existing root edits, deletions, project-docs and Phase 0/1 artifacts remain. Backend retained 19 status entries including study-plan changes and local inputs. Frontend retained five modified files and untracked study graphs. No commit, push, deployment, production configuration, data or prompt change.

- npm.cmd run gate -- --out baseline passed 19 infrastructure tests and all regression expectations. No timeouts, escaped errors, unexpected failures, new passes or unreviewed drift. npm.cmd run bench -- --out repeat and npm.cmd run compare -- runs/baseline.json runs/repeat.json produced zero transitions. A synthetic sign reversal on T001 in memory produced CORRECT_COMPLETE → INCORRECT and the HIGH_CONFIDENCE tag. The gate rejected the modified run. Invalid metrics and malformed records are also tested.
- npm.cmd test in backend passed 199 in 21 suites, zero failures/skips. Frontend passed 29. npm.ps1 was blocked by Windows execution policy, so npm.cmd was used without changing policy. Direct CLI validation, case, domain, verification, cache and graph selectors also ran successfully.
- First full measured run, 448 local solver calls: median 0.566 ms, nearest-rank p95 17.196 ms, max 57.522 ms. Second run: 0.486, 17.269 and 44.441 ms. Worker startup 1,455 and 1,737 ms. First T001 10.093 and 17.452 ms. Warm T001 median 0.138 and 0.124 ms over 21 repeats each. Single-machine descriptive results only. Adapter timings for graphs include lazy mathjs loading. No performance threshold or live latency claim.
- The child has no inherited provider credentials, configuration import is replaced and network and filesystem writes are denied. The mocked orchestration route has no live service access. Local files are readable. Permission controls do not establish production security. No billed operation, student data, live cache or real database was used.
- No repository CI convention was found. A tested local gate and proposed CI sequence are in README. Actual hosted CI, external AI, independent unseen holds, teacher assessment, real OCR and browser chart validation remain outside this phase. Typed math equivalence is intentionally bounded. Unproved relationships can remain inconclusive. The code does not implement a second mathematics engine.

## Proposed Phase 3 order

1. Address false verification, explicit uncertainty and complete solution sets before trusting a positive flag.
2. Preserve operators, assumptions, proof status and versions through cache lookup and persistence.
3. Review restricted expression execution and the typed input contract, then fix domain, singularity and limit errors.
4. Protect multiplication signs, discriminants, steps and graph branches. Verify rendered results separately.
5. Expand independently adjudicated Khmer cases and family-separated evaluation before comparing alternate engines.

These are recommendations only. Phase 2 stops at measurement.
