"""Deterministic source fidelity checks, not an independent clinical judgment."""
from __future__ import annotations
import hashlib
import json
from decimal import Decimal
from pathlib import Path
import re
import unicodedata
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[2]


class Quantity(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: str = Field(pattern=r'^\d+(?:\.\d+)?$', max_length=30)
    operator: Literal['=', '<', '<=', '>', '>=']
    unit: str = Field(max_length=40)


class EvidenceClaim(BaseModel):
    model_config = ConfigDict(extra='forbid')
    field: Literal['age', 'dose', 'threshold', 'duration', 'enrollment', 'endpoint', 'other']
    population: str = Field(min_length=1, max_length=100)
    context: str = Field(min_length=1, max_length=100)
    statement: str = Field(min_length=1, max_length=1200)
    citation: int = Field(strict=True, ge=1)
    physical_page: int = Field(strict=True, ge=1)
    quote: str = Field(min_length=1, max_length=1800)
    quantities: list[Quantity] = Field(max_length=16)


def normal(text):
    text = unicodedata.normalize('NFKC', text).replace('\u00ad', '')
    for old,new in [('≥','>='),('≤','<='),('–','-'),('—','-'),('‐','-'),('µ','u'),('μ','u')]:
        text = text.replace(old,new)
    return ' '.join(text.split()).casefold()


ALIASES = {
    'years':'year','yr':'year','yrs':'year','weeks':'week','weekly':'week','days':'day',
    'hours':'hour','minutes':'minute','subjects':'subject','participants':'participant','patients':'patient',
    'applications':'application','percent':'%','micrograms per decilitre':'ug/dl','micrograms per deciliter':'ug/dl',
    'mcg/dl':'ug/dl','ug/dl':'ug/dl',
}
UNITS = r'mg/kg/day|mg/kg|mg/m2|mg/day|ug/kg|ml/min/1.73m2|ml/min|micrograms per decilit(?:re|er)|ug/dl|mcg/dl|mg/dl|mmol/l|ml|mg|mcg|cm|mm|kg|g|%|percent|years?|yrs?|weeks?|days?|hours?|minutes?|subjects?|participants?|patients?|applications?|grade'
NUMBER = r'(?<![\w.])\d+(?:\.\d+)?(?!\w|\.\d)'


def unit(text):
    value = normal(text).replace(' ', '')
    return ALIASES.get(normal(text), ALIASES.get(value, value))


def quantities(text):
    """Recognize literal numeric quantities in a deliberately bounded grammar.

    No unit conversions, medical inference, or unknown private-font operators.
    Unsupported expressions are sent for review rather than guessed.
    """
    text = normal(re.sub(r'\[[\d,\s]+\]', '', text))
    result = []; occupied = []
    range_pattern = re.compile(r'('+NUMBER+r')\s*(?:-|to|through)\s*('+NUMBER+r')\s*('+UNITS+r')?(?![a-z])')
    for match in range_pattern.finditer(text):
        u = unit(match[3] or '')
        result.extend([(Decimal(match[1]),'>=',u),(Decimal(match[2]),'<=',u)])
        occupied.append(match.span())
    for match in re.finditer(NUMBER, text):
        if any(start <= match.start() < end for start,end in occupied):continue
        before = text[max(0,match.start()-65):match.start()]
        after = text[match.end():match.end()+65]
        operator = '='
        if re.search(r'(?:>=|at least|greater than or equal(?: to)?|minimum(?: of)?)\s*$',before):operator='>='
        elif re.search(r'(?:<=|up to|less than or equal(?: to)?|at most|maximum(?: of)?)\s*$',before):operator='<='
        elif re.search(r'(?:>|greater than|more than|above)\s*$',before):operator='>'
        elif re.search(r'(?:<|less than|below)\s*$',before):operator='<'
        elif re.match(r'\s*(?:or above|or higher|and older)',after):operator='>='
        following = re.match(r'\s*('+UNITS+r')(?![a-z])',after)
        preceding = re.search(r'\b(grade|day|week|year)\s*$',before)
        u = unit(following[1]) if following else unit(preceding[1]) if preceding else ''
        result.append((Decimal(match[0]),operator,u))
    return result


class OriginalPDFs:
    """Only manifest-pinned local PDFs can establish original-source fidelity."""
    def __init__(self, root=ROOT, manifest=None):
        self.root = Path(root)
        path = Path(manifest) if manifest else self.root/'docs/source-corpus.json'
        self.sources = {s['sha256']:s for s in json.loads(path.read_text())['sources']}
        self.readers = {}

    def page_text(self, source_id, page):
        from io import BytesIO
        from pypdf import PdfReader
        meta = self.sources.get(source_id)
        if not meta:raise ValueError('Source is not in the pinned original-PDF manifest')
        base = (self.root/'data/protocols').resolve()
        path = (base/meta['relative_path']).resolve()
        if not path.is_relative_to(base):raise ValueError('Invalid manifest PDF path')
        if source_id not in self.readers:
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest()!=source_id:raise ValueError('Original PDF checksum mismatch')
            self.readers[source_id] = PdfReader(BytesIO(content))
        reader = self.readers[source_id]
        if not 1 <= page <= len(reader.pages):raise ValueError('Original PDF page out of range')
        return reader.pages[page-1].extract_text() or ''


def check_claims(answer, raw_claims, docs, originals=None):
    from .citations import source_for
    errors = []; checked = []; conflicts = []; signatures = {}
    if not isinstance(raw_claims,list) or not 1 <= len(raw_claims) <= 12:
        return {'valid':False,'errors':['One to twelve evidence claims are required.'],'claims':[],'conflicts':[]}
    originals = originals or OriginalPDFs()
    answer_values = quantities(answer)
    all_claim_values = []
    for index,raw in enumerate(raw_claims,1):
        try:
            claim = EvidenceClaim.model_validate(raw)
            if claim.citation > len(docs):raise ValueError('Citation out of range')
            doc = docs[claim.citation-1];payload = doc['payload']
            if any(unicodedata.category(c)=='Co' for c in claim.quote+claim.statement):
                raise ValueError('Unknown private-font glyph requires manual review')
            quote = normal(claim.quote)
            if quote not in normal(payload['content']):raise ValueError('Quote is not in the cited retrieved passage')
            pages = source_for(doc,claim.citation)['physical_pages']
            if claim.physical_page not in pages:raise ValueError('Claim page does not match the cited passage')
            if quote not in normal(originals.page_text(payload.get('source_id'),claim.physical_page)):
                raise ValueError('Quote is not on the cited original PDF page')
            for text in [claim.quote,claim.statement,answer]:
                if re.search(r'\d,\d|\d(?:\.\d+)?[eE][+-]?\d|(?<![\w\d])[-−]\d',text):
                    raise ValueError('Unsupported numeric notation requires manual review')
            source_values = quantities(claim.quote)
            declared = [(Decimal(q.value),q.operator,unit(q.unit)) for q in claim.quantities]
            statement_values = quantities(claim.statement)
            if any(q not in source_values for q in declared):raise ValueError('Numeric value, operator or unit differs from the quote')
            if any(q not in declared for q in statement_values):raise ValueError('Statement has an undeclared or mismatched numeric quantity')
            if any(q not in statement_values for q in declared):raise ValueError('Declared quantity is not stated in the claim')
            all_claim_values.extend(declared)
            key = (claim.field,normal(claim.population),normal(claim.context))
            signature = tuple(sorted((str(value),op,u) for value,op,u in declared))
            if declared and key in signatures and signatures[key]!=signature:
                conflicts.append({'field':claim.field,'population':claim.population,'context':claim.context,
                    'reason':'Different quoted numeric definitions for the same declared scope; human review required.'})
            elif declared:signatures[key]=signature
            checked.append({**claim.model_dump(),'point_id':doc['id'],'source_id':payload.get('source_id'),
                'content_sha256':hashlib.sha256(payload['content'].encode()).hexdigest(),
                'quote_sha256':hashlib.sha256(claim.quote.encode()).hexdigest()})
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(f'Claim {index}: {str(exc).splitlines()[0][:180]}')
    if any(q not in all_claim_values for q in answer_values):
        errors.append('Answer contains numeric quantities not validated by its evidence claims.')
    return {'valid':not errors and not conflicts,'errors':errors,'claims':checked,'conflicts':conflicts,
        'scope':'Literal quote/page/number fidelity only; not independent semantic or clinical validation.'}
