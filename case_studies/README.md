# Case studies

Instances of the metamodel used in the paper.

| Folder | Content |
|---|---|
| [`motivating_example/`](./motivating_example/) | Motivating example (Section 2.3): Star Blizzard credential phishing, variants A and B. |
| [`cs1/`](./cs1/) | CS1: Operation Wocao (APT20), JBoss exploitation against a financial organization. |
| [`cs2/`](./cs2/) | CS2: Conti ransomware delivered by BazarLoader, lateral movement via SMB admin shares. |
| [`cs3/`](./cs3/) | CS3: Salesforce data theft (UNC6240) through vishing and a malicious connected app. |
| [`cs4/`](./cs4/) | CS4: exploitation of SharePoint CVE-2019-0604. |
| [`cs5/`](./cs5/) | CS5: APT29 phishing with ISO files, rundll32 and Cobalt Strike. |

Synthetic scenarios written to exercise the metamodel types are in [`tutorials/`](../tutorials/).

## Files

Each folder holds:

- `scenario.yaml`: the instance of the metamodel shown in the supplementary material (Sections S3 and S4), generated
  from the specifications of its figures. Facts that the multiplicities of the metamodel make mandatory but that the
  case studies do not detail (e.g. a user type, an undisclosed country) carry generic labels. Attribute values are
  only those stated in the paper: figure labels (ports, connection scopes, account kinds) and the constraints of the
  formal patterns (`ApplicationInstance.role`, `OS.family`, versions in the affected range). Since the paper does not
  give version numbers, versions are symbolic (`affected version`, `updated version`).
- `feasibility.yaml`: the preconditions of the threat steps as typed graph patterns (Table S-patterns of the
  supplementary material; Section 3.7 of the paper for the motivating example), and the outcomes reported in the paper.
- `variant.yaml`: variant B of the motivating example, or the negative variant of Table 6 of the paper, written as a
  patch on `scenario.yaml` (`set` attribute values, `remove` entities or relationships, `add` entities or
  relationships, replace `metadata`).

Every instance and variant is valid (`metamodel validate`).

```bash
metamodel validate case_studies/cs1/scenario.yaml
metamodel inspect  case_studies/cs1/scenario.yaml --variant case_studies/cs1/variant.yaml
```

```python
from metamodel.io.variants import loadVariant
model = loadVariant("case_studies/cs1/scenario.yaml", "case_studies/cs1/variant.yaml")
```

## Variants and expected outcomes

| Case | Variant (single fact changed) | Step affected | Expected outcome |
|---|---|---|---|
| Motivating example | variant B: the type of the MFA protecting the mailbox account is phishing-resistant and counters T1539 (in both variants, `Account` and `hasAccount` are declared complete) | TS2 (T1539) | not feasible; TS3 inherits |
| CS1 | `jbi.version` set to `updated version`, outside `jv.affected_versions`; `ApplicationInstance` declared complete | TS2 (T1190) | not feasible; TS3–TS5 inherit |
| CS2 | ConfigVulnerability `cv` (admin shares exposed) removed; `ConfigVulnerability` declared complete | TS4 (T1021.002) | not feasible; TS5 inherits |
| CS3 | ConfigVulnerability `cv` (unverified connected apps) removed; `ConfigVulnerability` declared complete | TS3 (T1671) | not feasible; TS4–TS5 inherit |
| CS4 | inbound Connection `cin` removed; `Connection` is not declared complete | TS1 (T1190) | undetermined; TS2–TS4 inherit |
| CS5 | SecurityControl `appctl` protects N1, its type counters T1218.011; `Node` declared complete | TS5 (T1218.011) | not feasible; TS7 inherits |

In the original instances every step is feasible, except the adversary-side steps of CS5 (TS2 T1584.001 and
TS6 T1588.001), which are not evaluated against the instance.

## Feasibility with Neo4j

- `load_neo4j.py` loads a case study, optionally with its variant, into Neo4j, as the input of the evaluation
  (without the edges that the evaluation infers).
- `check_feasibility.py` evaluates every threat step with Cypher queries: the match of its pattern, the negative
  patterns (a control whose type counters the TTP protects an entity of the match), and the match of the pattern
  relaxed for the facts not declared complete (undetermined outcome). It prints the outcome, a match, the controls
  that block it, the facts to collect, and the queries (`--show-queries`), and compares the outcomes with the paper.

```bash
python case_studies/load_neo4j.py cs5 --variant --password secret
python case_studies/check_feasibility.py cs5 --variant --password secret --show-queries --write
python case_studies/check_feasibility.py all --load --backend falkordb     # embedded FalkorDB Lite, no server
```

See [docs/feasibility.md](../docs/feasibility.md) for the semantics and the pattern format.