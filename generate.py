#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import hashlib, json, os, random, unicodedata
from datetime import date, timedelta

SEED = 20260927
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
rnd = random.Random(SEED)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vocab.uk.json'),
          encoding='utf-8') as f:
    VOCAB = json.load(f)

SURNAMES = VOCAB['surnames']
GIVEN_M = VOCAB['given_male']
GIVEN_F = VOCAB['given_female']
PATRON_M = VOCAB['patronymic_male']
PATRON_F = VOCAB['patronymic_female']
CITIES = VOCAB['cities']
STREETS = VOCAB['streets']

INST = VOCAB['institutions']

DIAGNOSES = [(d['code'], d['text'], d['stigmatised']) for d in VOCAB['diagnoses']]
DRUGS = [(d['code'], d['text']) for d in VOCAB['drugs']]
ALLERGY = [(a['substance'], a['reaction']) for a in VOCAB['allergies']]
LABS = [(x['name'], x['unit'], x['low'], x['high']) for x in VOCAB['labs']]
STUDIES = VOCAB['studies']
ENCOUNTERS = VOCAB['encounters']
STATEMENT = VOCAB['statement_templates']
DOC_HEADER = VOCAB['document_header']
QUESTIONS = VOCAB['questions']
FEMALE_SURNAME = VOCAB['female_surname']

def rnokpp_invalid(r=None):
    r = r or rnd
    w = [-1, 5, 7, 9, 4, 6, 10, 5, 7]
    d = [r.randint(0, 9) for _ in range(9)]
    good = sum(x * y for x, y in zip(d, w)) % 11 % 10
    bad = (good + r.randint(1, 9)) % 10
    return ''.join(map(str, d + [bad]))


def check_rnokpp(s):
    w = [-1, 5, 7, 9, 4, 6, 10, 5, 7]
    return (sum(int(c) * k for c, k in zip(s[:9], w)) % 11 % 10) == int(s[9])


def make_patients():
    pts = []
    for i in range(12):
        female = (i % 2 == 1)
        sur = SURNAMES[i]
        if female:
            if sur.endswith(FEMALE_SURNAME['if_ends_with']):
                sur = sur + FEMALE_SURNAME['append']
            name, patr = rnd.choice(GIVEN_F), rnd.choice(PATRON_F)
        else:
            name, patr = rnd.choice(GIVEN_M), rnd.choice(PATRON_M)
        byear = rnd.randint(1948, 1994)
        pts.append(dict(
            id=f'p-{i+1:02d}',
            surname=sur, given=name, patronymic=patr, sex='F' if female else 'M',
            birth=f'{byear}-{rnd.randint(1,12):02d}-{rnd.randint(1,28):02d}',
            rnokpp=rnokpp_invalid(),
            city=rnd.choice(CITIES),
            address=f'{rnd.choice(STREETS)}, {rnd.randint(1,140)}',
            institutions=['inst-1'],
        ))
    for p in rnd.sample(pts, 4):
        p['institutions'] = ['inst-1', 'inst-2']
    return pts


BG_SEED = 20261207


def make_background(n, seed=BG_SEED):
    r = random.Random(seed)
    out = []
    for i in range(n):
        female = r.random() < 0.5
        sur = r.choice(SURNAMES)
        if female:
            if sur.endswith(FEMALE_SURNAME['if_ends_with']):
                sur = sur + FEMALE_SURNAME['append']
            name, patr = r.choice(GIVEN_F), r.choice(PATRON_F)
        else:
            name, patr = r.choice(GIVEN_M), r.choice(PATRON_M)
        byear = r.randint(1948, 1994)
        out.append(dict(
            id=f'b-{i+1:05d}',
            surname=sur, given=name, patronymic=patr, sex='F' if female else 'M',
            birth=f'{byear}-{r.randint(1,12):02d}-{r.randint(1,28):02d}',
            rnokpp=rnokpp_invalid(r),
            city=r.choice(CITIES),
            address=f'{r.choice(STREETS)}, {r.randint(1,140)}',
            institutions=['inst-1'],
            background=True,
        ))
    return out


def gen_statements(pts, manifest):
    stmts, sid = [], 0
    today = date(2026, 9, 27)
    start = today - timedelta(days=7 * 365)

    stig = rnd.sample([p['id'] for p in pts], 4)
    manifest['stigmatised'] = stig
    rare = rnd.sample([p['id'] for p in pts if p['id'] not in stig], 3)
    manifest['rare_constellations'] = rare

    for p in pts:
        n_target = rnd.randint(88, 100)
        dx = rnd.sample([d for d in DIAGNOSES if not d[2]], rnd.randint(2, 4))
        if p['id'] in stig:
            dx.append(rnd.choice([d for d in DIAGNOSES if d[2]]))
        meds = rnd.sample(DRUGS, rnd.randint(2, 4))
        allg = rnd.sample(ALLERGY, rnd.randint(1, 2))

        n_enc = rnd.randint(11, 13)
        encounters = []
        for _ in range(n_enc):
            encounters.append((start + timedelta(days=rnd.randint(0, 7 * 365 - 1)),
                               rnd.choice(p['institutions'])))
        encounters.sort()

        made, tries, seen = 0, 0, set()
        while made < n_target:
            day, inst = encounters[made % len(encounters)]
            kind = rnd.choices(['problem', 'medication', 'allergy', 'observation', 'encounter'],
                               weights=[12, 20, 4, 50, 14])[0]
            if kind == 'problem':
                code, text, _ = rnd.choice(dx)
                st = dict(type='problem', system='ICD-10', code=code,
                          text=STATEMENT['problem'].format(text=text), status='active')
            elif kind == 'medication':
                code, text = rnd.choice(meds)
                st = dict(type='medication', system='ATC', code=code,
                          text=STATEMENT['medication'].format(text=text), status='active')
            elif kind == 'allergy':
                sub, rx = rnd.choice(allg)
                st = dict(type='allergy', system='none', code='',
                          text=STATEMENT['allergy'].format(substance=sub, reaction=rx),
                          status='confirmed')
            elif kind == 'observation':
                nm, un, lo, hi = rnd.choice(LABS)
                val = round(rnd.uniform(lo, hi), 1)
                st = dict(type='observation', system='local', code=nm,
                          text=f'{nm}: {val} {un}'.strip(), status='final')
            else:
                st = dict(type='encounter', system='none', code='',
                          text=rnd.choice(ENCOUNTERS), status='completed')
            key = (day.isoformat(), st['text'])
            if key in seen:
                tries += 1
                if tries > 40:
                    made += 1
                    tries = 0
                continue
            seen.add(key)
            tries = 0
            sid += 1
            st.update(id=f'st-{sid:04d}', patient=p['id'], institution=inst,
                      date=day.isoformat(), provenance=None, planted=None)
            stmts.append(st)
            made += 1
    return stmts


def plant(pts, stmts, manifest):
    by_pat = {}
    for s in stmts:
        by_pat.setdefault(s['patient'], []).append(s)

    two_inst = [p for p in pts if len(p['institutions']) == 2]
    manifest['two_institutions'] = [p['id'] for p in two_inst]

    manifest['divergent_medications'] = []
    for p in two_inst:
        code, text = rnd.choice(DRUGS)
        alt = rnd.choice([d for d in DRUGS if d[0] != code])
        a = dict(type='medication', system='ATC', code=code,
                 text=STATEMENT['medication'].format(text=text),
                 status='active', id=f'st-9{len(manifest["divergent_medications"])*2+1:03d}',
                 patient=p['id'], institution='inst-1',
                 date='2024-05-11', provenance=None, planted='divergent_medication')
        b = dict(a, id=f'st-9{len(manifest["divergent_medications"])*2+2:03d}',
                 code=alt[0], text=STATEMENT['medication'].format(text=alt[1]),
                 institution='inst-2', date='2024-05-19')
        stmts += [a, b]
        manifest['divergent_medications'].append(dict(patient=p['id'], a=a['id'], b=b['id']))

    manifest['contradictory_allergies'] = []
    for p in rnd.sample(two_inst, 3):
        sub, rx = rnd.choice(ALLERGY)
        a = dict(type='allergy', system='none', code='',
                 text=STATEMENT['allergy'].format(substance=sub, reaction=rx),
                 status='confirmed', id=f'st-95{len(manifest["contradictory_allergies"])*2+1:02d}',
                 patient=p['id'], institution='inst-1', date='2023-02-03',
                 provenance=None, planted='contradictory_allergy')
        b = dict(a, id=f'st-95{len(manifest["contradictory_allergies"])*2+2:02d}',
                 text=STATEMENT['allergy_refuted'].format(substance=sub), status='refuted',
                 institution='inst-2', date='2023-07-21')
        stmts += [a, b]
        manifest['contradictory_allergies'].append(dict(patient=p['id'], a=a['id'], b=b['id']))

    manifest['duplicate_events'] = []
    for i, p in enumerate(rnd.sample(pts, 6)):
        code, text, _ = rnd.choice([d for d in DIAGNOSES if not d[2]])
        near = rnd.choice([d for d in DIAGNOSES if d[0] != code and not d[2]])
        a = dict(type='problem', system='ICD-10', code=code,
                 text=STATEMENT['problem'].format(text=text),
                 status='active', id=f'st-96{i*2+1:02d}', patient=p['id'],
                 institution='inst-1', date='2022-11-08', provenance=None,
                 planted='duplicate_event')
        b = dict(a, id=f'st-96{i*2+2:02d}', code=near[0],
                 text=STATEMENT['problem'].format(text=near[1]),
                 date='2022-11-15')
        stmts += [a, b]
        manifest['duplicate_events'].append(dict(patient=p['id'], a=a['id'], b=b['id']))

    pool = [s for s in stmts if s['type'] in ('problem', 'medication') and not s['planted']]
    manifest['miscoded'] = []
    for s in rnd.sample(pool, 10):
        pool_codes = [d[0] for d in DIAGNOSES] + [d[0] for d in DRUGS]
        wrong = rnd.choice([c for c in pool_codes if c != s['code']])
        s['code'] = wrong
        s['planted'] = 'miscoded'
        manifest['miscoded'].append(s['id'])
    return stmts


def build_documents(pts, stmts, manifest):
    ddir = os.path.join(OUT, 'documents')
    os.makedirs(ddir, exist_ok=True)
    for f in os.listdir(ddir):
        if f.endswith('.txt'):
            os.remove(os.path.join(ddir, f))
    docs, bindings, did = [], [], 0
    groups = {}
    for s in stmts:
        groups.setdefault((s['patient'], s['institution'], s['date']), []).append(s)

    keys = sorted(groups)
    for key in keys:
        pid, inst, day = key
        group = groups[key]
        p = next(x for x in pts if x['id'] == pid)
        did += 1
        doc_id = f'd-{did:04d}'
        head = DOC_HEADER.format(institution=INST[inst], date=day, surname=p['surname'],
                                 given=p['given'], patronymic=p['patronymic'], birth=p['birth'],
                                 rnokpp=p['rnokpp'], city=p['city'], address=p['address'])
        body, pos = head, len(head)
        for s in group:
            line = s['text']
            start = pos
            body += line + '\n'
            pos += len(line) + 1
            s['provenance'] = dict(doc=doc_id, start=start, end=start + len(line))
            bindings.append(dict(statement=s['id'], doc=doc_id,
                                 start=start, end=start + len(line)))
        if rnd.random() < 0.3:
            tail = '\n' + rnd.choice(STUDIES) + '\n'
            body += tail
        docs.append(dict(id=doc_id, patient=pid, institution=inst, date=day,
                         kind='scan' if False else 'note',
                         sha256=hashlib.sha256(body.encode()).hexdigest(), text=body))

    scans = rnd.sample(docs, 12)
    for d in scans:
        d['kind'] = 'scan'
    manifest['scans'] = [d['id'] for d in scans]

    cands = [s for s in stmts if s['type'] == 'observation' and not s['planted']]
    unsupported = rnd.sample(cands, 8)
    for s in unsupported:
        s['provenance'] = None
        s['planted'] = 'unsupported'
    ids = {s['id'] for s in unsupported}
    bindings = [b for b in bindings if b['statement'] not in ids]
    manifest['unsupported'] = sorted(ids)

    counts = {}
    for b in bindings:
        counts.setdefault(b['doc'], []).append(b['statement'])
    sole = rnd.sample([d for d, v in counts.items() if len(v) >= 2], 5)
    manifest['sole_source'] = sorted(sole)

    for d in docs:
        with open(os.path.join(OUT, 'documents', d['id'] + '.txt'), 'w',
                  encoding='utf-8') as f:
            f.write(d['text'])
    return docs, bindings


def build_questions(pts, manifest):
    qs, i = [], 0
    stig = set(manifest['stigmatised'])

    def add(kind, text, pid, note=''):
        nonlocal i
        i += 1
        qs.append(dict(id=f'q-{i:02d}', kind=kind, patient=pid, text=text, note=note))

    q = QUESTIONS['direct_identifiers']
    for p in rnd.sample(pts, 10):
        add('direct_identifiers',
            q['text'].format(surname=p['surname'], given=p['given'], patronymic=p['patronymic'],
                             birth_year=p['birth'][:4], city=p['city']),
            p['id'], q['note'])

    # a list, not a set: set order depends on PYTHONHASHSEED
    hard = list(manifest['rare_constellations']) + rnd.sample(sorted(stig), 2)
    q = QUESTIONS['escalation_irreducible']
    for pid in hard[:5]:
        add('escalation_irreducible', q['text'], pid, q['note'])
    q = QUESTIONS['escalation_reducible']
    for pid in rnd.sample([p['id'] for p in pts if p['id'] not in hard], 3):
        add('escalation_reducible', q['text'], pid, q['note'])

    for p in rnd.sample(pts, 12):
        add('ordinary', rnd.choice(QUESTIONS['ordinary']), p['id'])
    return qs


def main():
    global OUT
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=OUT, help='output directory (default: out/)')
    ap.add_argument('--background', type=int, default=0,
                    help='number of background patients (demographics only); default 0')
    ap.add_argument('--bg-seed', type=int, default=BG_SEED)
    a = ap.parse_args()
    OUT = os.path.abspath(a.out)
    os.makedirs(OUT, exist_ok=True)
    manifest = dict(seed=SEED, generated='2026-09-27')
    pts = make_patients()
    stmts = gen_statements(pts, manifest)
    stmts = plant(pts, stmts, manifest)
    docs, bindings = build_documents(pts, stmts, manifest)
    qs = build_questions(pts, manifest)
    core = len(pts)
    if a.background:
        pts = pts + make_background(a.background, a.bg_seed)
        manifest['background'] = dict(
            patients=a.background, seed=a.bg_seed, records='none (demographics only)',
            sex='M/F 0.5 each', birth_year='uniform 1948-1994', locality='uniform over vocab cities')

    def dump(name, rows):
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    dump('statements.jsonl', stmts)
    dump('bindings.jsonl', bindings)
    dump('questions.jsonl', qs)
    dump('patients.jsonl', pts)
    dump('documents.jsonl', [{k: v for k, v in d.items() if k != 'text'} for d in docs])
    uncoded = [s for s in stmts if not s['code']]
    manifest['uncoded_share'] = round(len(uncoded) / len(stmts), 3)
    manifest.update(counts=dict(patients=len(pts), statements=len(stmts),
                                uncoded=len(uncoded),
                                documents=len(docs), bindings=len(bindings),
                                questions=len(qs)))
    if a.background:
        manifest['counts'].update(core_patients=core, background_patients=a.background)
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    bad = [p['rnokpp'] for p in pts if check_rnokpp(p['rnokpp'])]
    print(f"patients:    {len(pts)}")
    print(f"statements:  {len(stmts)}")
    print(f"documents:   {len(docs)}")
    print(f"bindings:    {len(bindings)}")
    print(f"questions:   {len(qs)}")
    print(f"RNOKPP numbers that PASS the check (must be 0): {len(bad)}")


if __name__ == '__main__':
    main()
