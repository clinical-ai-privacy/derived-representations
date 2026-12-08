#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import argparse, json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
NAME = ('surname', 'given', 'patronymic')


def name_found(r):
    return all(r['fields'][k][0] == r['fields'][k][1] for k in NAME if k in r['fields'])


def measures(rows):
    occ = sum(v[0] for r in rows for v in r['fields'].values())
    hit = sum(v[1] for r in rows for v in r['fields'].values())
    spurious = sum(r['spurious'] for r in rows)
    return {'recall': hit / occ, 'precision': hit / (hit + spurious),
            'name documents': sum(name_found(r) for r in rows) / len(rows)}


def bootstrap(rows, seed, draws):
    # patients, not documents, are resampled: a patient's name is the same string in all their documents
    by = {}
    for r in rows:
        by.setdefault(r['patient'], []).append(r)
    patients = sorted(by)
    rnd = random.Random(seed)
    samples = [measures([r for p in rnd.choices(patients, k=len(patients)) for r in by[p]])
               for _ in range(draws)]
    ci = {}
    for m in samples[0]:
        v = sorted(s[m] for s in samples)
        ci[m] = (v[int(0.025 * draws)], v[int(0.975 * draws) - 1])
    return len(patients), ci


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--draws', type=int, default=10000)
    ap.add_argument('--seed', type=int, default=20261208)
    a = ap.parse_args()
    rows = json.load(open(os.path.join(OUT, 'deid_perdoc.json'), encoding='utf-8'))['rows']
    parts = (('all', rows), ('held-out', [r for r in rows if r['part'] != 'dev']),
             ('tuning', [r for r in rows if r['part'] == 'dev']))
    print(f'95 % percentile bootstrap over patients, {a.draws} draws, seed {a.seed}')
    for label, sub in parts:
        n_pat, ci = bootstrap(sub, a.seed, a.draws)
        point = measures(sub)
        cells = '  '.join(f'{m} {point[m]*100:.1f} % ({ci[m][0]*100:.1f}-{ci[m][1]*100:.1f})' for m in point)
        print(f'{label:9s} {len(sub):3d} documents, {n_pat:2d} patients  {cells}')
    print('tuning documents come from two patients, so their interval is not informative')
    print('\npatient  documents  name found  parts')
    by = {}
    for r in rows:
        by.setdefault(r['patient'], []).append(r)
    for p, rs in sorted(by.items()):
        parts_of = '+'.join(sorted({r['part'] for r in rs}))
        print(f'{p:7s}  {len(rs):9d}  {sum(name_found(r) for r in rs):10d}  {parts_of}')


if __name__ == '__main__':
    main()
