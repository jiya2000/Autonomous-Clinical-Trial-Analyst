import pytest
from app.ingestion.sections import chunk_pages, chunk_section_markdown, normalize_space
from app.ingestion.clinical_ingest import index_protocol_markdown
from qdrant_client import QdrantClient


def test_lists_keep_eligibility_values_with_heading_and_page():
    text='# Eligibility\n• Age 50–70 years\n• HbA1c >8.5% excludes a patient\n• BMI <40\n\n# Outcomes\nChange at 12 weeks.'
    chunks,_=chunk_pages([text])
    eligibility=next(c for c in chunks if c['header']=='Eligibility')
    assert '50–70' in eligibility['text'] and '>8.5%' in eligibility['text'] and '<40' in eligibility['text']
    assert eligibility['physical_page']==1 and eligibility['heading_physical_page']==1
    assert eligibility['block_types']==['list']


def test_stopping_statement_does_not_split_at_soft_limit():
    statement='The study stops when ≥3 treated subjects develop grade 3 or above AEs, independent of attribution.'
    text='# Safety\n'+' '.join(['Background']*150)+'.\n\n'+statement
    chunks,_=chunk_pages([text])
    assert any(statement in c['text'] for c in chunks)
    assert all(len(c['text'].split())<=280 for c in chunks)
    assert all(c['header']=='Safety' for c in chunks)


def test_table_stays_atomic_and_numeric_rows_are_preserved():
    text='# Dosing\nDrug    Dose    Visit\nActive    0.05 mg    Day 1\nPlacebo    0 mg    Day 2'
    chunks,_=chunk_pages([text],soft_words=5,hard_words=40)
    assert len(chunks)==1 and chunks[0]['block_types']==['table']
    assert '0.05 mg' in chunks[0]['text'] and 'Day 2' in chunks[0]['text']


def test_heading_continuation_traces_original_page():
    chunks,_=chunk_pages(['# Eligibility\n• Adults aged ≥18 years','• Adrenal neoplasm <5 cm'])
    continuation=chunks[-1]
    assert continuation['physical_page']==2 and continuation['heading_physical_page']==1
    assert continuation['physical_pages']==[1,2]
    assert continuation['source_spans'][0]=={'physical_page':1,'text':'Eligibility'}


def test_layout_removal_preserves_repeated_clinical_values():
    pages=[f'Confidential\nProtocol v1\nAge ≥18 years\n\n# Safety\nDose 5 mg daily.\nPage {i} of 3' for i in range(1,4)]
    chunks,audit=chunk_pages(pages)
    assert any(r['line']=='Confidential' for r in audit)
    assert not any('≥18' in r['line'] or '5 mg' in r['line'] for r in audit)
    assert all('Confidential' not in c['text'] for c in chunks)
    assert any('Age ≥18 years' in c['text'] for c in chunks)


def test_oversize_list_splits_between_complete_items_without_overlap():
    items=['• '+' '.join([f'item{i}']*10) for i in range(8)]
    chunks,_=chunk_pages(['# Criteria\n'+'\n'.join(items)],soft_words=20,hard_words=25)
    for item in items:
        assert sum(item in c['text'] for c in chunks)==1
    assert all(len(c['text'].split())<=25 for c in chunks)
    assert any(c['boundary_split'] for c in chunks)


def test_carriage_returns_inside_words_do_not_create_false_lines():
    chunks,_=chunk_pages(['# Eligibility\nAge\t\r 50-70\t\r years\n• HbA1c>8.5 %'])
    assert 'Age 50-70 years' in chunks[0]['text']


def test_every_span_is_unmodified_normalized_original_text():
    pages=['# Eligibility\n• Age ≥18 years\n• BMI <40\n\n# Safety\nStop when ≥3 have grade 3+ AEs.', 'Continue follow-up for 24 weeks.']
    chunks,_=chunk_pages(pages)
    for chunk in chunks:
        for span in chunk['source_spans']:
            assert normalize_space(span['text']) in normalize_space(pages[span['physical_page']-1])


def test_bad_page_sequence_fails_closed():
    with pytest.raises(ValueError,match='contiguous'):
        chunk_section_markdown('# Page 1\nFirst\n# Page 3\nThird')


def test_strategy_has_new_ids_and_canonical_source_identity(monkeypatch):
    from app.ingestion import clinical_ingest
    monkeypatch.setattr(clinical_ingest,'embed_texts',lambda texts:[[1.]+[0.]*383 for _ in texts])
    client=QdrantClient(':memory:')
    try:
        old=index_protocol_markdown('# Page 1\n# Eligibility\nAdults ≥18.',client=client,source_id='pdf')
        new=index_protocol_markdown('# Page 1\n# Eligibility\nAdults ≥18.',client=client,source_id='pdf',chunking_strategy='sections-v4')
        assert set(old['point_ids']).isdisjoint(new['point_ids'])
        points=client.retrieve('clinical_protocols_v2',new['point_ids'])
        assert points[0].payload['source_id']=='pdf' and points[0].payload['physical_page']==1
        assert client.count('clinical_protocols_v2').count==len(points)
    finally:client.close()


def test_bare_section_heading_and_pdf_carriage_returns():
    chunks,_=chunk_pages(['Inclusion\t\r criteria\t\r patients:\n• Age 50–70 years\n\nExclusion criteria patients\n• HbA1c >8.5%'])
    assert chunks[0]['header']=='Inclusion criteria patients:'
    assert chunks[1]['header']=='Exclusion criteria patients'
    assert '>8.5%' in chunks[1]['text']


def test_citation_opens_body_page_and_keeps_heading_page_provenance():
    from app.citations import source_for
    citation=source_for({'id':'new','payload':{'source_id':'pdf','content':'Eligibility\nAdults ≥18.',
        'physical_page':2,'physical_pages':[1,2],'heading_physical_page':1,
        'section_header':'Eligibility','nct_id':'NCT00000001','source_file':'Prot_000.pdf'}},1)
    assert citation['url'].endswith('#page=2') and citation['physical_pages']==[1,2]
    assert citation['heading_physical_page']==1


def test_refined_context_does_not_treat_names_or_status_as_sections():
    chunks,_=chunk_pages(['Pereira\nProtocol Title: Screening trial\n\nAPPROVED\n11/04/2017 AMENDMENT 5 FORM'],refined=True)
    assert not any(c['header'] in ['Pereira','APPROVED'] for c in chunks)


def test_refined_inline_heading_resets_stale_section():
    chunks,_=chunk_pages(['# Exclusion criteria\n• HbA1c >8.5%', 'PET data analysis: Kinetics of tracer.\n\nPatient data: Collected before treatment.'],refined=True)
    assert chunks[-1]['header']=='Patient data:'
    assert all(c['header']!='Exclusion criteria' for c in chunks if c['physical_page']==2)


def test_refined_sibling_sections_merge_without_duplicating_clinical_values():
    chunks,_=chunk_pages(['Inclusion criteria patients:\n• Age 50–70 years\n\nInclusion criteria healthy controls:\n• Age 50–70 years'],refined=True)
    assert len(chunks)==1 and chunks[0]['section_group_inferred']
    assert chunks[0]['text'].count('Age 50–70 years')==2
    assert len([s for s in chunks[0]['source_spans'] if 'Age' in s['text']])==2


def test_refined_soft_target_does_not_split_atomic_statement():
    statement='The study stops when ≥3 subjects have grade 3 or above AEs.'
    pages=['# Safety\n'+' '.join(['background']*150)+'.\n\n'+statement]
    chunks,_=chunk_pages(pages,refined=True)
    assert len(chunks)==2 and chunks[1]['text']==statement


@pytest.mark.parametrize('revision',['v4','v4b'])
def test_versioned_development_labels_preserve_frozen_questions(revision):
    import json
    from pathlib import Path
    from evaluation.judgments import validate_clinical_dataset
    directory=Path(__file__).resolve().parents[1]/'evaluation/datasets'
    dataset=json.loads((directory/f'clinical-trial-passages-{revision}-development.json').read_text())
    original=json.loads((directory/'clinical-trial-passages-v3-development.json').read_text())
    validate_clinical_dataset(dataset)
    for before,after in zip(original['examples'],dataset['examples']):
        assert before['split']==after['split']=='development'
        for field in ['id','nct_id','query','reference_answer','reference_evidence','expected_answerable']:
            assert before.get(field)==after.get(field)
