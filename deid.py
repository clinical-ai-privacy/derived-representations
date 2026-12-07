#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import argparse, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')

LABELS = ['person name', 'date of birth', 'national identification number',
          'street address', 'city', 'hospital name', 'phone number']

FIELDS = {'surname': 'person name', 'given': 'person name',
          'patronymic': 'person name', 'rnokpp': 'national identification number',
          'birth': 'date of birth', 'city': 'city', 'address': 'street address'}

DEV_DOCS = 20


# recall falls with input length, so documents are read in short windows
def chunks(text, window):
    out, buf, start = [], [], 0
    pos = 0
    for line in text.splitlines(keepends=True):
        if buf and sum(map(len, buf)) + len(line) > window:
            out.append((start, ''.join(buf)))
            buf, start = [], pos
        if not buf:
            start = pos
        buf.append(line)
        pos += len(line)
    if buf:
        out.append((start, ''.join(buf)))
    return out


def load(name):
    with open(os.path.join(OUT, name), encoding='utf-8') as f:
        return [json.loads(l) for l in f]


def wilson(k, n, z=1.96):
    if not n:
        return None
    import math
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]


def truth_spans(text, p, institutions):
    out = []
    for name in institutions:
        for m in re.finditer(re.escape(name), text):
            out.append((m.start(), m.end(), 'hospital name', 'institution'))
    for field, label in FIELDS.items():
        val = p.get(field)
        if not val:
            continue
        for m in re.finditer(re.escape(val), text):
            out.append((m.start(), m.end(), label, field))
    return out


def overlaps(a, b):
    return a[0] < b[1] and b[0] < a[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='urchade/gliner_multi_pii-v1')
    ap.add_argument('--threshold', type=float, default=0.5)
    ap.add_argument('--limit', type=int, default=0, help='0 = all documents')
    ap.add_argument('--window', type=int, default=200,
                    help='window size in characters')
    a = ap.parse_args()

    from gliner import GLiNER
    t0 = time.time()
    print(f'loading {a.model} …', flush=True)
    model = GLiNER.from_pretrained(a.model)
    print(f'  in {time.time()-t0:.0f} s', flush=True)

    pts = {p['id']: p for p in load('patients.jsonl')}
    docs = load('documents.jsonl')
    if a.limit:
        docs = docs[:a.limit]

    import generate
    inst_names = list(generate.INST.values())
    per_field = {f: dict(truth=0, found=0) for f in list(FIELDS) + ['institution']}
    split = {'dev': dict(tp=0, fn=0, fp=0), 'held_out': dict(tp=0, fn=0, fp=0)}
    tp = fp = fn = 0
    t1 = time.time()
    for i, d in enumerate(docs, 1):
        with open(os.path.join(OUT, 'documents', d['id'] + '.txt'), encoding='utf-8') as f:
            text = f.read()
        p = pts[d['patient']]
        part = 'dev' if i <= DEV_DOCS else 'held_out'
        truth = truth_spans(text, p, inst_names)
        preds = []
        for off, chunk in chunks(text, a.window):
            # one pass per label: in a shared pass 'hospital name' suppresses 'person name'
            for lbl in LABELS:
                for e in model.predict_entities(chunk, [lbl], threshold=a.threshold):
                    preds.append((off + e['start'], off + e['end'], e['label']))

        matched_pred = set()
        for t in truth:
            per_field[t[3]]['truth'] += 1
            hit = None
            for j, pr in enumerate(preds):
                if overlaps(t, pr):
                    hit = j
                    break
            if hit is None:
                fn += 1
                split[part]['fn'] += 1
            else:
                tp += 1
                split[part]['tp'] += 1
                matched_pred.add(hit)
                per_field[t[3]]['found'] += 1
        fp += len(preds) - len(matched_pred)
        split[part]['fp'] += len(preds) - len(matched_pred)
        if i % 25 == 0:
            print(f'  {i}/{len(docs)} documents, {time.time()-t1:.0f} s', flush=True)

    rec = tp / (tp + fn) if tp + fn else 0
    prec = tp / (tp + fp) if tp + fp else 0
    f1 = 2 * rec * prec / (rec + prec) if rec + prec else 0
    res = dict(model=a.model, threshold=a.threshold, window=a.window,
               documents=len(docs),
               true_occurrences=tp + fn, detected=tp, missed=fn, spurious=fp,
               recall=round(rec, 4), precision=round(prec, 4), f1=round(f1, 4),
               seconds=round(time.time() - t1, 1),
               per_field={k: dict(v, recall=round(v['found'] / v['truth'], 4) if v['truth'] else None,
                                  ci=wilson(v['found'], v['truth']))
                          for k, v in per_field.items()},
               recall_ci=wilson(tp, tp + fn), precision_ci=wilson(tp, tp + fp),
               dev_documents=DEV_DOCS,
               split={k: dict(v, recall=round(v['tp'] / (v['tp'] + v['fn']), 4) if v['tp'] + v['fn'] else None,
                              recall_ci=wilson(v['tp'], v['tp'] + v['fn']))
                      for k, v in split.items()})
    with open(os.path.join(OUT, 'deid.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

    print(f"\n  documents: {res['documents']}   time: {res['seconds']} s")
    print(f"  true occurrences: {res['true_occurrences']}")
    print(f"  detected: {tp}   missed: {fn}   spurious: {fp}")
    print(f"  RECALL: {rec*100:.1f} %   precision: {prec*100:.1f} %   F1: {f1*100:.1f} %\n")
    for k, v in res['per_field'].items():
        if v['truth']:
            ci = v['ci']
            print(f"    {k:12s} {v['found']:5d}/{v['truth']:5d}  "
                  f"recall {v['recall']*100:5.1f} %  95% CI [{ci[0]}, {ci[1]}]")
    h = res['split']['held_out']
    if h['recall'] is not None:
        print(f"\n  held-out split (documents {DEV_DOCS+1}-{res['documents']}): "
              f"recall {h['recall']*100:.1f} %  95% CI {h['recall_ci']}")


if __name__ == '__main__':
    main()
