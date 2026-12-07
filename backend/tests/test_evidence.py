import hashlib
import json
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from app.evidence import OriginalPDFs, check_claims, quantities


@pytest.fixture
def pinned(tmp_path):
    text='Eligible participants are at least 18 years and at most 75 years. HbA1c must be at least 7%.'
    directory=tmp_path/'data/protocols';directory.mkdir(parents=True)
    writer=PdfWriter();page=writer.add_blank_page(width=612,height=792)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    stream=DecodedStreamObject();stream.set_data(f'BT /F1 12 Tf 20 700 Td ({text}) Tj ET'.encode())
    page[NameObject('/Contents')]=writer._add_object(stream)
    path=directory/'protocol.pdf';writer.write(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    manifest=tmp_path/'manifest.json';manifest.write_text(json.dumps({'sources':[{'sha256':digest,'relative_path':'protocol.pdf'}]}))
    originals=OriginalPDFs(tmp_path,manifest)
    doc={'id':'point','payload':{'source_id':digest,'physical_page':1,'content':text}}
    claim={'field':'age','population':'all participants','context':'inclusion','statement':'At least 18 years and at most 75 years.',
        'citation':1,'physical_page':1,'quote':text.split(' HbA1c')[0],
        'quantities':[{'value':'18','operator':'>=','unit':'year'},{'value':'75','operator':'<=','unit':'year'}]}
    return originals,doc,claim,path


@pytest.mark.parametrize('text,expected',[
    ('18–75 years', [('18','>=','year'),('75','<=','year')]),
    ('7-10%', [('7','>=','%'),('10','<=','%')]),
    ('HbA1c ≥7% and <10%', [('7','>=','%'),('10','<','%')]),
    ('at least 3 subjects, grade 3 or above', [('3','>=','subject'),('3','>=','grade')]),
    ('NCT03624023: 5 mg [1, 2]', [('5','=','mg')]),
])
def test_numeric_grammar(text,expected):
    assert quantities(text)==[(Decimal(v),op,u) for v,op,u in expected]


def test_original_quote_and_numeric_fidelity(pinned):
    originals,doc,claim,_=pinned
    result=check_claims(claim['statement']+' [1]',[claim],[doc],originals)
    assert result['valid'] and len(result['claims'][0]['quote_sha256'])==64


@pytest.mark.parametrize('change', ['operator','unit','value','page','quote','undeclared','private_glyph'])
def test_bad_claims_fail_closed(pinned,change):
    originals,doc,claim,_=pinned
    if change=='operator':claim['quantities'][0]['operator']='>'
    if change=='unit':claim['quantities'][0]['unit']='mg'
    if change=='value':claim['quantities'][0]['value']='19'
    if change=='page':claim['physical_page']=2
    if change=='quote':claim['quote']='Invented quote.'
    if change=='undeclared':claim['quantities']=[]
    if change=='private_glyph':claim['quote']+='\uf0b3'
    result=check_claims(claim['statement'],[claim],[doc],originals)
    assert not result['valid'] and result['errors']


def test_payload_cannot_override_original_pdf(pinned):
    originals,doc,claim,_=pinned
    claim['quote']=claim['statement']='At least 19 years.'
    claim['quantities']=[{'value':'19','operator':'>=','unit':'year'}]
    doc['payload']['content']=claim['quote']
    result=check_claims(claim['statement'],[claim],[doc],originals)
    assert not result['valid'] and 'original PDF' in result['errors'][0]


def test_original_checksum_is_required(pinned):
    originals,doc,claim,path=pinned
    path.write_bytes(path.read_bytes()+b'\nchanged')
    result=check_claims(claim['statement'],[claim],[doc],originals)
    assert not result['valid'] and 'checksum' in result['errors'][0]


def test_fabricated_answer_number_fails(pinned):
    originals,doc,claim,_=pinned
    assert not check_claims('At least 99 years. [1]',[claim],[doc],originals)['valid']


def test_conflict_is_scoped_and_requires_review(pinned):
    _,doc,claim,_=pinned
    other=deepcopy(claim)
    claim['statement']=claim['quote']='At least 18 years.'
    claim['quantities']=[{'value':'18','operator':'>=','unit':'year'}]
    other['statement']=other['quote']='At least 21 years.'
    other['quantities']=[{'value':'21','operator':'>=','unit':'year'}]
    doc['payload']['content']=claim['quote']+' '+other['quote']
    class Original:
        def page_text(self,*_):return doc['payload']['content']
    result=check_claims(claim['statement'],[claim,other],[doc],Original())
    assert not result['valid'] and result['conflicts']
    other['context']='different assessment'
    assert check_claims(claim['statement'],[claim,other],[doc],Original())['valid']


@pytest.mark.asyncio
async def test_failed_fidelity_bypasses_llm_approval(monkeypatch,pinned):
    from app import agents
    from app.config import settings
    originals,doc,claim,_=pinned
    monkeypatch.setattr(settings,'evidence_verification',True)
    monkeypatch.setattr(agents,'retrieve',lambda _: [doc])
    monkeypatch.setattr(agents,'check_claims',lambda a,c,d: check_claims(a,c,d,originals))
    from app.evidence import extract_claims
    monkeypatch.setattr(agents,'extract_claims',lambda a,d,c: extract_claims(a,d,c,originals))
    claim['statement']='More than 18 years.'
    class LLM:
        calls=0
        async def ainvoke(self,*args,**kwargs):
            self.calls+=1
            assert 'claims' not in kwargs['response_format']['json_schema']['schema']['properties']
            return SimpleNamespace(content=json.dumps({'answer':claim['statement'],'citations':[1],'claims':[claim]}))
    model=LLM();monkeypatch.setattr(agents,'get_llm',lambda:model)
    state=await agents.build_workflow().compile().ainvoke({'query':'Age?'})
    assert model.calls==1 and state['verification']['review_required']
    assert not state['verification']['supported'] and claim['statement'] not in state['final_answer']

@pytest.mark.parametrize('text,expected', [
    ('Enrolled 150.', [('150','=','')]),
    ('Dose 5 mg/kg/day.', [('5','=','mg/kg/day')]),
])
def test_numeric_punctuation_and_compound_units(text,expected):
    assert quantities(text)==[(Decimal(v),op,u) for v,op,u in expected]

@pytest.mark.parametrize('text',['1,000 subjects','1e3 subjects','-5 mg'])
def test_unsupported_numeric_notation_requires_review(pinned,text):
    originals,doc,claim,_=pinned
    claim['statement']=text
    assert not check_claims(text,[claim],[doc],originals)['valid']

@pytest.mark.asyncio
async def test_valid_fidelity_still_requires_semantic_verifier(monkeypatch,pinned):
    from app import agents
    from app.config import settings
    originals,doc,claim,_=pinned
    monkeypatch.setattr(settings,'evidence_verification',True)
    monkeypatch.setattr(agents,'retrieve',lambda _: [doc])
    monkeypatch.setattr(agents,'check_claims',lambda a,c,d: check_claims(a,c,d,originals))
    from app.evidence import extract_claims
    monkeypatch.setattr(agents,'extract_claims',lambda a,d,c: extract_claims(a,d,c,originals))
    class LLM:
        calls=0
        async def ainvoke(self,*args,**kwargs):
            self.calls+=1
            return SimpleNamespace(content=json.dumps({'answer':claim['statement'],'citations':[1],'claims':[claim]}) if self.calls==1 else '{"supported":true,"reason":"Literal age range supported."}')
    model=LLM();monkeypatch.setattr(agents,'get_llm',lambda:model)
    state=await agents.build_workflow().compile().ainvoke({'query':'Age?'})
    assert model.calls==2 and state['verification']['supported']
    assert state['verification']['evidence_check']['valid']


def test_evidence_flag_preserves_baseline_context(monkeypatch):
    from app import agents
    from app.config import settings
    doc={'id':'point','payload':{'title':'Protocol','source_id':'hash','physical_page':7,'content':'Original passage.'}}
    monkeypatch.setattr(settings,'evidence_verification',False)
    assert agents.context_for([doc])=='[1] Protocol\nSource: hash\nOriginal passage.'
    assert 'claims' not in agents.analysis_response_format(1)['json_schema']['schema']['properties']
    monkeypatch.setattr(settings,'evidence_verification',True)
    assert 'Physical PDF pages: [7]' in agents.context_for([doc])

@pytest.mark.parametrize('text,op',[
    ('no more than 18 years','<='),('not more than 18 years','<='),
    ('not greater than 18 years','<='),('no greater than 18 years','<='),
    ('no less than 18 years','>='),('not less than 18 years','>='),
    ('18 years and older','>='),('18 years or younger','<='),
])
def test_negation_and_post_unit_bounds(text,op):
    assert quantities(text)==[(Decimal('18'),op,'year')]

@pytest.mark.parametrize('text',['5 mg/kg/week','5 mg/kg/day/week','not at least 18 years'])
def test_unknown_unit_suffix_or_ambiguous_negation_rejected(text):
    from app.evidence import NumericSyntaxError
    with pytest.raises(NumericSyntaxError):quantities(text)


def test_opposite_bound_cannot_pass_literal_guard():
    class Original:
        def page_text(self,*_):return 'Eligible participants are no more than 18 years old.'
    quote=Original().page_text()
    claim={'field':'age','population':'participants','context':'inclusion','statement':'Participants are more than 18 years old.',
        'citation':1,'physical_page':1,'quote':quote,'quantities':[{'value':'18','operator':'>','unit':'year'}]}
    doc={'id':'fixture','payload':{'content':quote,'physical_page':1,'source_id':'fixture'}}
    assert not check_claims(claim['statement'],[claim],[doc],Original())['valid']


@pytest.mark.asyncio
async def test_model_need_not_generate_numeric_declarations(monkeypatch,pinned):
    from app import agents
    from app.config import settings
    originals,doc,claim,_=pinned
    claim.pop('quantities')
    monkeypatch.setattr(settings,'evidence_verification',True)
    monkeypatch.setattr(agents,'retrieve',lambda _: [doc])
    monkeypatch.setattr(agents,'check_claims',lambda a,c,d: check_claims(a,c,d,originals))
    from app.evidence import extract_claims
    monkeypatch.setattr(agents,'extract_claims',lambda a,d,c: extract_claims(a,d,c,originals))
    class LLM:
        calls=0
        async def ainvoke(self,*args,**kwargs):
            self.calls+=1
            if self.calls==1:
                schema=kwargs['response_format']['json_schema']['schema']
                assert set(schema['properties'])=={'answer','citations'}
            return SimpleNamespace(content=json.dumps({'answer':claim['statement'],'citations':[1],'claims':[claim]}) if self.calls==1 else '{"supported":true,"reason":"Supported."}')
    model=LLM();monkeypatch.setattr(agents,'get_llm',lambda:model)
    state=await agents.build_workflow().compile().ainvoke({'query':'Age?'})
    assert state['verification']['supported'] and state['evidence_claims'][0]['quantities'][0]['operator']=='>='


def test_product_identifiers_and_adjectival_count_units():
    assert quantities('TWB-103 weekly up to 12 weekly applications')==[(Decimal('12'),'<=','application')]
    assert quantities('grade-3 or above')==[(Decimal('3'),'>=','grade')]


def test_complementary_bounds_and_units_are_not_conflicts(pinned):
    originals,doc,claim,_=pinned
    second=deepcopy(claim)
    claim['quote']=claim['statement']='at least 18 years'
    claim['quantities']=[{'value':'18','operator':'>=','unit':'year'}]
    second['quote']=second['statement']='at most 75 years'
    second['quantities']=[{'value':'75','operator':'<=','unit':'year'}]
    assert check_claims(claim['statement'],[claim,second],[doc],originals)['valid']
    second['quote']=second['statement']='HbA1c must be at least 7%.'
    second['quantities']=[{'value':'7','operator':'>=','unit':'%'}]
    assert check_claims(claim['statement'],[claim,second],[doc],originals)['valid']


def test_extracted_quote_cannot_validate_invented_quantity(pinned):
    from app.evidence import extract_claims
    originals,doc,_,_=pinned
    claims=extract_claims('At least 99 years. [1]',[doc],[1],originals)
    assert not check_claims('At least 99 years. [1]',claims,[doc],originals)['valid']


def test_extraction_requires_cited_original_span(pinned):
    from app.evidence import extract_claims
    originals,doc,claim,_=pinned
    assert extract_claims(claim['statement'],[doc],[],originals)==[]
    doc['payload']['content']='At least 99 years.'
    assert extract_claims('At least 99 years.',[doc],[1],originals)==[]


def test_extraction_rejects_opposite_operator(pinned):
    from app.evidence import extract_claims
    originals,doc,_,_=pinned
    claims=extract_claims('More than 18 years. [1]',[doc],[1],originals)
    assert not check_claims('More than 18 years. [1]',claims,[doc],originals)['valid']


@pytest.mark.parametrize('text',['not exceeding 18 years','cannot exceed 18 years','≈18 years'])
def test_other_unsupported_operators_fail_closed(text):
    from app.evidence import NumericSyntaxError
    with pytest.raises(NumericSyntaxError):quantities(text)

@pytest.mark.parametrize('text,op',[('under 18 years','<'),('over 18 years','>'),('not older than 18 years','<='),('not younger than 18 years','>=')])
def test_age_bound_synonyms(text,op):
    assert quantities(text)==[(Decimal('18'),op,'year')]


def test_extraction_can_isolate_bullets_from_long_joined_chunks():
    from app.evidence import extract_claims
    text=('Introductory text '*100)+' • Age 18-75 years • Other criteria.'
    class Original:
        def page_text(self,*_):return text
    doc={'id':'fixture','payload':{'content':text,'source_id':'fixture','physical_page':1}}
    answer='18-75 years [1]'
    claims=extract_claims(answer,[doc],[1],Original())
    assert claims and len(claims[0]['quote'])<100
    assert check_claims(answer,claims,[doc],Original())['valid']
