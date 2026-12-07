"""Literal original-PDF verification only. No retrieval, labels or semantic grading."""
import hashlib
import json
from pathlib import Path
import re
from pypdf import PdfReader


def audit(root):
    root=Path(root)
    pack=json.loads((root/'data/benchmark-v9/test-source-pack-v9.json').read_text())
    development=json.loads((root/'data/benchmark-v8/development-source-pack.json').read_text())
    sources={s['sha256']:s for s in json.loads((root/'docs/source-corpus.json').read_text())['sources']}
    qs=pack['questions'];trials={q['nct_id'] for q in qs}
    assert len(qs)==100 and len({q['id'] for q in qs})==100 and len(trials)==20
    assert not trials&{q['nct_id'] for q in development['questions']}
    assert all(sum(q['nct_id']==n for q in qs)==5 for n in trials)
    assert all(q['expected_answerable'] is None and q['status']=='UNREVIEWED' and q['author_type']=='AI-assisted' for q in qs)
    negatives=sum(q['proposed_answerability']=='hard_negative_candidate' for q in qs)
    assert negatives>=10
    readers={};checked=0
    norm=lambda s:re.sub(r'\s+',' ',s).strip()
    for q in qs:
        for e in q['reference_evidence']:
            source=sources[e['source_sha256']];assert source['nct_id']==q['nct_id'] and source['url']==e['source_url']
            if source['sha256'] not in readers:
                path=root/'data/protocols'/source['relative_path']
                assert hashlib.sha256(path.read_bytes()).hexdigest()==source['sha256']
                readers[source['sha256']]=PdfReader(path)
            reader=readers[source['sha256']];page=e['physical_page'];assert 1<=page<=len(reader.pages)
            assert norm(e['quote']) in norm(reader.pages[page-1].extract_text() or ''),(q['id'],page)
            checked+=1
    return {'questions':len(qs),'trials':len(trials),'proposed_hard_negatives':negatives,'literal_source_anchors_verified':checked,'development_overlap':0,'status':'UNREVIEWED_NOT_FROZEN','caveat':'Literal occurrence and PDF hashes only; answer sufficiency and absence require independent review.'}
