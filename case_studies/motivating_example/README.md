# Motivating example

The motivating example of the paper (Section 2.3): Star Blizzard credential phishing against a UK defence
organization, with threat steps TS1 (T1566.001), TS2 (T1539), and TS3 (T1114.002).

* `scenario.yaml` is the instance of the supplementary material (Section S3), variant A: the mailbox account is
  protected by OTP-based MFA, and every step is feasible.
* `variant.yaml` is variant B: the control type is phishing-resistant MFA, which counters T1539, so TS2 is not
  feasible and TS3 inherits the outcome (Section 3.7 of the paper).
* `main.py` loads both variants, validates them, and exports variant B to JSON, YAML, GraphML, Cypher, and CSV.

```bash
pip install -e ".[yaml,networkx]"
python case_studies/motivating_example/main.py
metamodel validate case_studies/motivating_example/scenario.yaml
metamodel inspect case_studies/motivating_example/scenario.yaml --variant case_studies/motivating_example/variant.yaml
```
