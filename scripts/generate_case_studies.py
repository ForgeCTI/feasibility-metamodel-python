"""Generate case_studies/*/scenario.yaml from the instance specifications of the supplementary material
(figures/case_studies/specs.py for CS1-CS5, figures/instance_layout.py for the motivating example).

Usage: python scripts/generate_case_studies.py <supplementary>/figures case_studies
Also writes case_studies/*/feasibility.yaml from <supplementary>/data/patterns.py."""
import re, runpy, sys
from pathlib import Path
FIG = Path(sys.argv[1]); OUT = Path(sys.argv[2])
CS = runpy.run_path(str(FIG / 'case_studies' / 'specs.py'))['CS']
src = (FIG / 'instance_layout.py').read_text()
ns = {}; exec(src[src.index('N = {'):src.index('PANEL=')], ns)
CS['motivating_example'] = dict(nodes={k: (t, l) for k, (_, l, t) in ns['N'].items()}, edges=ns['E'])

def clean(label):
    label = label.replace('\\ldots{}', '...').replace('$\\rightarrow$', '->')
    label = re.sub(r'\\\\(?=\.)', '', label).replace('\\\\', ' ')
    label = re.sub(r'\s*\((scope|kind): \w+\)', '', label)
    return re.sub(r'\s+', ' ', label).strip()

INFO = {
 'motivating_example': ('Motivating example: Star Blizzard credential phishing (variant A)',
   'Motivating example of the paper: spear-phishing with a malicious link, theft of the session cookie, exfiltration of inbox emails.'),
 'cs1': ('APT espionage against a regulated sector', 'Inspired by MITRE ATT&CK Campaign C0014 (Operation Wocao).'),
 'cs2': ('Ransomware intrusion with rich evidence', 'Inspired by MITRE ATT&CK Campaign C0015.'),
 'cs3': ('Cloud/SaaS exposure and data exfiltration', 'Inspired by MITRE ATT&CK Campaign C0059.'),
 'cs4': ('Attack against government data and services', 'Inspired by MITRE ATT&CK Campaign C0038.'),
 'cs5': ("Persistence in the organization's infrastructure", 'Inspired by the NOBELIUM email campaign of May 2021 (APT29, G0016).'),
}
# Attribute values stated in the paper: figure labels (ports, scopes, kinds) and the constraints of the
# formal patterns (role, family, version in the affected range). Versions are symbolic: the paper only
# states whether an instance is in the range affected by the vulnerability.
AFFECTED = 'affected version'
ATTRS = {
 'motivating_example': {'nato': {'acronym': 'NATO'}},
 'cs1': {'jbi': {'version': AFFECTED, 'role': 'web server'}, 'jv': {'affected_versions': [AFFECTED]},
         'nato': {'acronym': 'NATO'}, 'eu': {'acronym': 'EU'}, 'os': {'family': 'windows'}},
 'cs2': {'dacc': {'kind': 'domain'}},
 'cs3': {'acc': {'kind': 'cloud'}, 'dacc': {'kind': 'domain'}},
 'cs4': {'spi': {'version': AFFECTED, 'role': 'web server'}, 'cve': {'cve_id': 'CVE-2019-0604', 'affected_versions': [AFFECTED]}},
 'cs5': {'os': {'family': 'windows'}, 'dacc': {'kind': 'domain'}},
}

# Completeness set C stated in the paper (Section 3.7: the user accounts of the motivating example).
COMPLETENESS = {'motivating_example': ['Account', 'hasAccount']}


def label_attrs(typ, label):
    out = {}
    m = re.search(r'\(scope: (\w+)\)', label)
    if m: out['scope'] = m.group(1)
    m = re.search(r'\(kind: (\w+)\)', label)
    if m: out['kind'] = m.group(1)
    m = re.fullmatch(r'(\d+)/(TCP|UDP)', clean(label))
    if typ == 'Port' and m: out.update(number=int(m.group(1)), protocol=m.group(2).lower())
    return out

def scalar(v):
    if isinstance(v, list): return '[' + ', '.join(scalar(x) for x in v) + ']'
    if isinstance(v, int): return str(v)
    s = str(v)
    return '"' + s.replace('"', '\\"') + '"' if re.search(r'[:#\[\]{},>&*!|\'"%@`]|^\d|^-', s) else s

for key, spec in CS.items():
    title, desc = INFO[key]
    lines = [f'# {"Motivating example" if key == "motivating_example" else key.upper()} of the paper: instance of the metamodel,',
             '# generated from the instance figures of the supplementary material. Attribute values are those stated',
             '# in the paper (figure labels and constraints of the formal patterns).',
             'metadata:', f'  name: {scalar(title)}', f'  description: {scalar(desc)}']
    if key in COMPLETENESS:
        lines.append(f'  completeness: {scalar(COMPLETENESS[key])}')
    lines += ['', 'entities:']
    if any(r.startswith('grantsAccessTo [') for _, _, r in spec['edges']):
        lines.append('- {id: pl-user, type: PrivilegeLevel, name: User, rank: 1}')
    for i, (typ, label) in spec['nodes'].items():
        name = clean(label)
        extra = {**label_attrs(typ, label), **ATTRS[key].get(i, {})}
        if typ == 'TTP':
            extra = {'external_id': name, **extra}
        fields = [f'id: {i}', f'type: {typ}', f'name: {scalar(name)}'] + [f'{k}: {scalar(v)}' for k, v in extra.items()]
        lines.append('- {' + ', '.join(fields) + '}')
    lines += ['', 'relationships:']
    for s, t, r in spec['edges']:
        m = re.match(r'(\w+) \[(\w+)\]', r)
        lines.append(f'- {{type: {m.group(1)}, source: {s}, target: {t}, privilege_level: pl-{m.group(2)}}}' if m
                     else f'- {{type: {r}, source: {s}, target: {t}}}')
    d = OUT / key; d.mkdir(parents=True, exist_ok=True)
    (d / 'scenario.yaml').write_text('\n'.join(lines) + '\n')
    print(key, len(spec['nodes']), len(spec['edges']))


# ---------------------------------------------------------------- preconditions (feasibility.yaml)
# From <supplementary>/data/patterns.py (Table S-patterns) and the outcome tables of
# <supplementary>/sections/case_studies.tex; the motivating example follows Section S3.4.
SUPP = FIG.parent
PAT = runpy.run_path(str(SUPP / 'data' / 'patterns.py'))
OUT_NAME = {'\\cmark': 'feasible', '\\xmark': 'not feasible', '?': 'undetermined', '---': 'feasible'}


def cypher_constraint(c):
    c = c.strip()
    m = re.fullmatch(r'(\w+)\.version \\in (\w+)\.affectedVersions', c)
    if m:
        return f'{m.group(1)}.version IN {m.group(2)}.affected_versions'
    m = re.fullmatch(r'(\w+)\.(\w+) = (.+)', c)
    if m:
        var, attr, val = m.groups()
        if attr == 'family':
            val = val.lower()
        return f'{var}.{attr} = {val}' if val.isdigit() else f"{var}.{attr} = '{val}'"
    return None  # informal constraint, kept as a note


def atom(a):
    rel, args = a.split('(', 1)
    x, y = [z.strip(') ') for z in args.split(',')]
    return [rel, x, y]


def expected_outcomes(case):
    tex = (SUPP / 'sections' / 'case_studies.tex').read_text()
    block = tex[tex.index(f'subsection{{{case}:'):]
    block = block[:block.index('\\end{tabular')] if '\\end{tabular' in block else block
    out = {'scenario': {}, 'variant': {}}
    for m in re.finditer(r'^(TS\d) & .* & (\\cmark|\\xmark|\?|---) & (\\cmark|\\xmark|\?|---)\\\\', block, re.M):
        out['scenario'][m.group(1).lower()] = OUT_NAME[m.group(2)]
        out['variant'][m.group(1).lower()] = OUT_NAME[m.group(3)]
    return out


def write_patterns(key, steps, expected, header):
    lines = header + ['steps:']
    for st in steps:
        name = st.pop('id')
        lines.append(f'  {name}:')
        for k, v in st.items():
            if v in ([], None, False) and k not in ('ttp',):
                continue
            if k == 'variables':
                v = '{' + ', '.join(f'{a}: {b}' for a, b in v.items()) + '}'
            elif isinstance(v, list):
                v = '[' + ', '.join(('[' + ', '.join(x) + ']') if isinstance(x, list) else (scalar(x) if k == 'constraints' else x) for x in v) + ']'
            elif isinstance(v, str):
                v = scalar(v)
            elif v is True:
                v = 'true'
            lines.append(f'    {k}: {v}')
    lines += ['', '# Outcomes reported in the paper for the instance and for its variant.', 'expected:']
    for which in ('scenario', 'variant'):
        lines.append(f'  {which}: {{' + ', '.join(f'{s}: {o}' for s, o in expected[which].items()) + '}')
    (OUT / key / 'feasibility.yaml').write_text('\n'.join(lines) + '\n')


GENERIC_TYPES = PAT['GENERIC_TYPES']
for case in ('CS1', 'CS2', 'CS3', 'CS4', 'CS5'):
    steps = []
    for (c, ts, ttp, V, E, phi, bound, req, neg, adv) in PAT['STEPS']:
        if c != case:
            continue
        types = dict(V)
        E_P, inferred, bound = PAT['split_inferred'](V, E, bound)
        constraints = [cypher_constraint(x) for x in phi]
        notes = [x for x, y in zip(phi, constraints) if y is None]
        steps.append({'id': ts.lower(), 'ttp': ttp, 'adversary_side': adv,
                      'variables': types, 'edges': [atom(a) for a in E_P],
                      'constraints': [y for y in constraints if y], 'bound': bound,
                      'requires': [[s.lower(), x] for s, x in req], 'negatives': neg,
                      'inferred': [atom(a) for a in inferred],
                      'notes': ('informal constraint not evaluated: ' + '; '.join(n.replace('\\text{', '').replace('}', '') for n in notes)) if notes else None})
    write_patterns(case.lower(), steps, expected_outcomes(case),
                   [f'# Preconditions of the threat steps of {case} (Table S-patterns of the supplementary material),',
                    '# as typed graph patterns over the metamodel; see metamodel.feasibility.patterns for the format.'])
    print(case.lower(), 'feasibility.yaml', len(steps), 'steps')

PRIVILEGE = ("ALL(need IN [(r)-[:requiresPrivilegeLevel]->(l) | l.rank] "
             "WHERE ANY(have IN [(a)-[g:grantsAccessTo]->(r) | g.privilege_level_rank] WHERE have >= need))")
write_patterns('motivating_example', [
    {'id': 'ts1', 'ttp': 'T1566.001', 'variables': {'h': 'HumanVulnerability', 'u': 'User', 'a': 'Account'},
     'edges': [['affects', 'h', 'u'], ['hasAccount', 'u', 'a']], 'negatives': ['a', 'u'],
     'inferred': [['exploits', 's', 'h']]},
    {'id': 'ts2', 'ttp': 'T1539', 'variables': {'u': 'User', 'a': 'Account'},
     'edges': [['hasAccount', 'u', 'a']], 'requires': [['ts1', 'u']], 'negatives': ['a']},
    {'id': 'ts3', 'ttp': 'T1114.002',
     'variables': {'a': 'Account', 'r': 'Resource', 'm': 'Node', 'k': 'Connection', 'x': 'ApplicationInstance', 'p': 'Port'},
     'edges': [['grantsAccessTo', 'a', 'r'], ['hostsResource', 'm', 'r'], ['isDestination', 'm', 'k'],
               ['runsApp', 'm', 'x'], ['uses', 'x', 'p'], ['hasDestinationPort', 'k', 'p']],
     'constraints': ["k.scope = 'inbound'", PRIVILEGE], 'requires': [['ts2', 'a']],
     'negatives': ['a', 'r', 'm'], 'inferred': [['targetsResource', 's', 'r']]},
], {'scenario': {'ts1': 'feasible', 'ts2': 'feasible', 'ts3': 'feasible'},
    'variant': {'ts1': 'feasible', 'ts2': 'not feasible', 'ts3': 'not feasible'}},
    ['# Preconditions of the threat steps of the motivating example (Section 3.7 of the paper, Section S3.4',
     '# of the supplementary material), as typed graph patterns over the metamodel.'])
print('motivating_example feasibility.yaml 3 steps')