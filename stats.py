#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import argparse, json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')


def wilson(k, n, z=1.96):
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return round((c - h) * 100, 1), round((c + h) * 100, 1)


def fisher_two_sided(a, b, c, d):
    r1, n, c1 = a + b, a + b + c + d, a + c
    p = lambda x: math.comb(c1, x) * math.comb(n - c1, r1 - x) / math.comb(n, r1)
    po = p(a)
    return sum(p(x) for x in range(max(0, r1 - (n - c1)), min(r1, c1) + 1) if p(x) <= po * (1 + 1e-7))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--perms', type=int, default=100000)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    dj = json.load(open(os.path.join(OUT, 'deid.json'), encoding='utf-8'))
    dev, held = dj['split']['dev'], dj['split']['held_out']
    for name, s in (('tuning', dev), ('held-out', held)):
        n = s['tp'] + s['fn']
        print(f"{name:9s} {s['tp']} of {n}  recall {s['tp']/n*100:.1f} %  95 % CI {wilson(s['tp'], n)}")
    p = fisher_two_sided(dev['tp'], dev['fn'], held['tp'], held['fn'])
    print(f"Fisher's exact test (occurrences, two-sided): p = {p:.4f}")

    perdoc = os.path.join(OUT, 'deid_perdoc.json')
    if not os.path.exists(perdoc):
        print('no out/deid_perdoc.json: run deid_perdoc.py for the document-level test')
        return
    rows = json.load(open(perdoc, encoding='utf-8'))['rows']
    occ = [(sum(v[0] for v in r['fields'].values()), sum(v[1] for v in r['fields'].values())) for r in rows]
    T, H = sum(t for t, _ in occ), sum(h for _, h in occ)
    k = sum(1 for r in rows if r['part'] == 'dev')

    def diff(idx):
        t = sum(occ[i][0] for i in idx); h = sum(occ[i][1] for i in idx)
        return h / t - (H - h) / (T - t)
    obs = diff(range(k))
    rnd = random.Random(a.seed)
    ge = sum(1 for _ in range(a.perms) if abs(diff(rnd.sample(range(len(occ)), k))) >= abs(obs) - 1e-12)
    print(f"permutation test over whole documents ({a.perms} draws, seed {a.seed}): "
          f"observed difference {obs*100:.1f} points, p = {(ge + 1) / (a.perms + 1):.3f}")


if __name__ == '__main__':
    main()
