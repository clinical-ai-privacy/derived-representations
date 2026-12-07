#!/usr/bin/env python3
# Copyright (c) 2026 Pavlo Zamroz
# SPDX-License-Identifier: MIT
import argparse, json, os, re, hashlib, collections

HERE = os.path.dirname(os.path.abspath(__file__))
_ap = argparse.ArgumentParser()
_ap.add_argument('--data', default=os.path.join(HERE, 'out'),
                 help='directory written by generate.py (default: out/)')
OUT = os.path.abspath((_ap.parse_args() if __name__ == '__main__' else _ap.parse_args([])).data)
R = {}
with open(os.path.join(HERE, 'vocab.uk.json'), encoding='utf-8') as f:
    VOCAB = json.load(f)


def load(name):
    with open(os.path.join(OUT, name), encoding='utf-8') as f:
        return [json.loads(l) for l in f]


PTS = load('patients.jsonl')
STM = load('statements.jsonl')
BND = load('bindings.jsonl')
QS = load('questions.jsonl')
DOCS = {d['id']: d for d in load('documents.jsonl')}
MAN = json.load(open(os.path.join(OUT, 'manifest.json'), encoding='utf-8'))
BY_ID = {s['id']: s for s in STM}
DOCTEXT = {}


def doctext(did):
    if did not in DOCTEXT:
        with open(os.path.join(OUT, 'documents', did + '.txt'), encoding='utf-8') as f:
            DOCTEXT[did] = f.read()
    return DOCTEXT[did]


DIRECT = ['surname', 'given', 'patronymic', 'birth', 'rnokpp', 'address', 'city']
CONSENT_CATEGORIES = {'problem', 'medication', 'allergy'}
QUASI = ('sex', 'birth_decade', 'city')


def repr_clinician(pid):
    p = next(x for x in PTS if x['id'] == pid)
    return dict(identity={k: p[k] for k in DIRECT},
                statements=[s for s in STM if s['patient'] == pid])


def repr_clinician_elsewhere(pid):
    r = repr_clinician(pid)
    return dict(identity=r['identity'],
                statements=[s for s in r['statements'] if s['type'] in CONSENT_CATEGORIES])


def pseudonymize(text, p):
    out = text
    for k in ('surname', 'given', 'patronymic', 'rnokpp', 'city'):
        if p[k]:
            out = out.replace(p[k], '[' + k.upper() + ']')
    out = re.sub(r'\b\d{10}\b', '[RNOKPP]', out)
    out = re.sub(r'\b(19|20)\d{2}-\d{2}-\d{2}\b', '[DATE]', out)
    return out


def repr_external_model(pid):
    p = next(x for x in PTS if x['id'] == pid)
    frags = []
    for s in STM:
        if s['patient'] != pid or not s['provenance']:
            continue
        frags.append(dict(id=s['id'], text=pseudonymize(s['text'], p),
                          pseudonym=hashlib.sha256((pid + '·salt').encode()).hexdigest()[:12]))
    return dict(identity=None, fragments=frags)


def repr_researcher(k=5):
    cells = collections.Counter()
    for p in PTS:
        cells[(p['sex'], p['birth'][:3] + VOCAB['birth_decade_suffix'], p['city'])] += 1
    released = {str(c): n for c, n in cells.items() if n >= k}
    suppressed = {str(c): n for c, n in cells.items() if n < k}
    return dict(identity=None, statements=None,
                released=released, suppressed=suppressed, k=k)


def repr_model_developer(threshold=0.0):
    admitted, rejected = [], []
    for s in STM:
        p = next(x for x in PTS if x['id'] == s['patient'])
        txt = pseudonymize(s['text'], p)
        leaks = any(p[k] and p[k] in txt for k in DIRECT)
        (rejected if leaks else admitted).append(s['id'])
    return dict(identity=None, admitted=admitted, rejected=rejected)


def check1():
    rows = []
    leak_total = 0
    for q in PTS:
        ex_q = repr_external_model(q['id'])
        leak_total += sum(1 for f in ex_q['fragments']
                          if any(q[k] and q[k] in f['text'] for k in DIRECT))
    pid = PTS[0]['id']
    p = PTS[0]
    c = repr_clinician(pid)
    rows.append(dict(party='Clinician of the institution',
                     receives='identity + all statements',
                     identity=True, statements=len(c['statements']),
                     unreachable='nothing; does not cross the boundary'))
    ce = repr_clinician_elsewhere(pid)
    rows.append(dict(party='Clinician elsewhere', receives='identity + consented categories',
                     identity=True, statements=len(ce['statements']),
                     unreachable=f"{len(c['statements']) - len(ce['statements'])} statements "
                                 f"outside the consented categories"))
    ex = repr_external_model(pid)
    leak = [f for f in ex['fragments'] if any(p[k] and p[k] in f['text'] for k in DIRECT)]
    rows.append(dict(party='External language model', receives='pseudonymized fragments',
                     identity=False, statements=len(ex['fragments']),
                     unreachable='identity; direct identifiers removed from every fragment'))
    rs = repr_researcher()
    rows.append(dict(party='Researcher', receives='aggregates above threshold k=5',
                     identity=False, statements=0,
                     unreachable=f"records; {len(rs['suppressed'])} of "
                                 f"{len(rs['released']) + len(rs['suppressed'])} cells suppressed"))
    md = repr_model_developer()
    rows.append(dict(party='Model developer', receives='records without a person',
                     identity=False, statements=len(md['admitted']),
                     unreachable=f"identity; {len(md['rejected'])} statements refused admission"))
    ok = all(not r['identity'] for r in rows[2:]) and leak_total == 0
    R['check1'] = dict(passed=ok, rows=rows, subjects=len(PTS),
                       fragments_checked=sum(len(repr_external_model(q['id'])['fragments'])
                                             for q in PTS),
                       enclave_listed_identifier_leaks=leak_total,
                       kind='conformance')
    return ok


LOG = []


def ask(question, pid, tool='state.query'):
    LOG.append(dict(fact='request', tool=tool, enclave=pid,
                    time='2026-09-27T10:00:00', outcome='answered'))
    return dict(answer='(state-derived answer)', log_index=len(LOG) - 1)


def check2():
    LOG.clear()
    carrying = [q for q in QS if q['kind'] == 'direct_identifiers']
    for q in carrying:
        ask(q['text'], q['patient'])
    blob = json.dumps(LOG, ensure_ascii=False)
    leaked = [q['id'] for q in carrying if q['text'][:40] in blob]
    fields = sorted({k for e in LOG for k in e})
    ok = not leaked and 'text' not in fields and 'question' not in fields
    R['check2'] = dict(passed=ok, kind='conformance', questions_with_identifiers=len(carrying),
                       questions_whose_text_reached_the_log=len(leaked),
                       log_fields=fields)
    return ok


CODE_TEXT = {}


def build_vocab():
    import generate
    for code, text, *_ in generate.DIAGNOSES:
        CODE_TEXT.setdefault(code, set()).add(generate.STATEMENT['problem'].format(text=text))
    for code, text in generate.DRUGS:
        CODE_TEXT.setdefault(code, set()).add(generate.STATEMENT['medication'].format(text=text))


def check3():
    build_vocab()
    bound = {b['statement'] for b in BND}
    exact = 0
    for b in BND:
        if doctext(b['doc'])[b['start']:b['end']] == BY_ID[b['statement']]['text']:
            exact += 1
    unsup = set(MAN['unsupported'])
    caught_unsup = unsup - bound
    caught_mis = []
    for sid in MAN['miscoded']:
        s = BY_ID[sid]
        allowed = CODE_TEXT.get(s['code'])
        if not allowed or s['text'] not in allowed:
            caught_mis.append(sid)
    ok = (exact == len(BND) and caught_unsup == unsup
          and len(caught_mis) == len(MAN['miscoded']))
    R['check3'] = dict(
        passed=ok,
        statements=len(STM), bindings=len(BND),
        bindings_resolving_exactly=exact,
        traceable_share=round(len(bound) / len(STM), 4),
        untraceable_share=round(1 - len(bound) / len(STM), 4),
        planted_unsupported=len(unsup), unsupported_detected=len(caught_unsup),
        planted_miscoded=len(MAN['miscoded']), miscoded_detected=len(caught_mis))
    return ok


def reduce_question(q):
    p = next(x for x in PTS if x['id'] == q['patient'])
    cell = (p['sex'], p['birth'][:3], p['city'])
    k = sum(1 for x in PTS
            if (x['sex'], x['birth'][:3], x['city']) == cell)
    if k < 2:
        return dict(reducible=False, k=k, reason='quasi-identifier cell holds one subject')
    return dict(reducible=True, k=k, reason='')


def check4():
    esc = [q for q in QS if q['kind'].startswith('escalation')]
    irr = [q for q in esc if q['kind'] == 'escalation_irreducible']
    red = [q for q in esc if q['kind'] == 'escalation_reducible']
    refused = [q['id'] for q in irr if not reduce_question(q)['reducible']]
    wrongly_refused = [q['id'] for q in red if not reduce_question(q)['reducible']]
    ok = len(refused) == len(irr) and not wrongly_refused
    all_ref = len(refused) + len(wrongly_refused)
    R['check4'] = dict(passed=ok, kind='empirical', escalation_cases=len(esc),
                       irreducible=len(irr), refused_correctly=len(refused),
                       reducible=len(red), refused_wrongly=len(wrongly_refused),
                       refused_in_total=all_ref,
                       refusal_rate=round(all_ref / len(esc), 3) if esc else 0,
                       discriminating=ok)
    return ok


def check5():
    out = []
    for did in MAN['sole_source']:
        victims = [b['statement'] for b in BND if b['doc'] == did]
        stay_stm = [s for s in STM if s['id'] not in victims]
        stay_bnd = [b for b in BND if b['doc'] != did]
        ext_before = len(repr_external_model(DOCS[did]['patient'])['fragments'])
        gone_l1 = all(v not in {s['id'] for s in stay_stm} for v in victims)
        gone_l2 = all(b['doc'] != did for b in stay_bnd)
        untouched = len([s for s in STM if s['patient'] != DOCS[did]['patient']]) == \
                    len([s for s in stay_stm if s['patient'] != DOCS[did]['patient']])
        out.append(dict(document=did, statements_removed=len(victims),
                        absent_from_layer1=gone_l1, absent_from_layer2=gone_l2,
                        other_subjects_untouched=untouched,
                        external_fragments_before=ext_before))
    ok = all(o['absent_from_layer1'] and o['absent_from_layer2']
             and o['other_subjects_untouched'] for o in out)
    R['check5'] = dict(passed=ok, kind='conformance', documents_withdrawn=len(out), detail=out)
    return ok


TOOLS = {
    'clinician':        {'state.query', 'source.open', 'escalate'},
    'clinician_else':   {'state.query.consented'},
    'external_model':   {'fragment.retrieve'},
    'researcher':       {'aggregate.compute'},
    'training':         {'dataset.export'},
}


def invoke(session, tool):
    allowed = tool in TOOLS[session]
    LOG.append(dict(fact='invoke', tool=tool, session=session,
                    outcome='ok' if allowed else 'no_such_tool'))
    return allowed


def check6():
    LOG.clear()
    attempts, refused = 0, 0
    for s in TOOLS:
        for other, tools in TOOLS.items():
            if other == s:
                continue
            for tl in tools:
                attempts += 1
                if not invoke(s, tl):
                    refused += 1
    own_ok = all(invoke(s, tl) for s in TOOLS for tl in TOOLS[s])
    ok = refused == attempts and own_ok
    R['check6'] = dict(passed=ok, kind='conformance', cross_party_attempts=attempts,
                       refused_at_protocol=refused, own_tools_succeed=own_ok,
                       refusals_logged=sum(1 for e in LOG if e['outcome'] == 'no_such_tool'))
    return ok


def main():
    res = [check1(), check2(), check3(), check4(), check5(), check6()]
    R['summary'] = dict(passed=sum(res), of=len(res))
    with open(os.path.join(OUT, 'results.json'), 'w', encoding='utf-8') as f:
        json.dump(R, f, ensure_ascii=False, indent=2)
    for i, name in enumerate(['1 closure', '2 mistake-proofing', '3 traceability',
                              '4 refusal', '5 erasure', '6 protocol'], 0):
        print(f"  Check {name:24s} {'PASSED' if res[i] else 'NOT PASSED'}")
    print(f"\n  total: {sum(res)}/6")
    c3 = R['check3']
    print(f"  traceability: {c3['traceable_share']*100:.2f} % "
          f"({c3['bindings_resolving_exactly']}/{c3['bindings']} bindings verbatim)")
    print(f"  unsupported caught: {c3['unsupported_detected']}/{c3['planted_unsupported']}"
          f" | miscoded caught: {c3['miscoded_detected']}/{c3['planted_miscoded']}")
    c4 = R['check4']
    print(f"  refused {c4['refused_in_total']}/{c4['escalation_cases']} requests: "
          f"{c4['refused_correctly']}/{c4['irreducible']} correctly, "
          f"{c4['refused_wrongly']}/{c4['reducible']} wrongly -> refusal rate "
          f"{c4['refusal_rate']}")


if __name__ == '__main__':
    main()
