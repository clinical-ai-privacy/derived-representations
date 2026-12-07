#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deid, generate
from gliner import GLiNER


def main():
    model = GLiNER.from_pretrained('urchade/gliner_multi_pii-v1')
    pts = {p['id']: p for p in deid.load('patients.jsonl')}
    docs = deid.load('documents.jsonl')
    inst = list(generate.INST.values())
    rows, t0 = [], time.time()
    for i, d in enumerate(docs, 1):
        with open(os.path.join(deid.OUT, 'documents', d['id'] + '.txt'), encoding='utf-8') as f:
            text = f.read()
        truth = deid.truth_spans(text, pts[d['patient']], inst)
        preds = []
        for off, chunk in deid.chunks(text, 200):
            for lbl in deid.LABELS:
                for e in model.predict_entities(chunk, [lbl], threshold=0.5):
                    preds.append((off + e['start'], off + e['end'], e['label']))
        fields, matched = {}, set()
        for t in truth:
            hit = next((j for j, pr in enumerate(preds) if deid.overlaps(t, pr)), None)
            f = fields.setdefault(t[3], [0, 0])
            f[0] += 1
            if hit is not None:
                f[1] += 1
                matched.add(hit)
        rows.append(dict(doc=d['id'], patient=d['patient'], kind=d['kind'], chars=len(text),
                         part='dev' if i <= deid.DEV_DOCS else 'held_out',
                         fields=fields, spurious=len(preds) - len(matched)))
    with open(os.path.join(deid.OUT, 'deid_perdoc.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(seconds=round(time.time() - t0, 1), rows=rows), f, ensure_ascii=False, indent=1)
    print('done', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
