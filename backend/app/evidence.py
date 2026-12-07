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


class NumericSyntaxError(ValueError):
    """An expression is outside the supported literal grammar; never guess."""


def quantities(text):
    text = normal(re.sub(r'\[[\d,\s]+\]', '', text))
    # Alphanumeric product identifiers are not numeric clinical quantities.
    text = re.sub(r'\b([a-z][a-z0-9]*)-(\d+)\b(?!\.\d)',
        lambda m: m[1]+' '+m[2] if m[1] in {'grade','day','week','year'} else '', text)
    if re.search(r'\d,\d|\d(?:\.\d+)?e[+-]?\d|(?<![\w\d])[-−]\d',text):
        raise NumericSyntaxError('Unsupported numeric notation requires manual review')
    if any(unicodedata.category(c)=='Co' for c in text):
        raise NumericSyntaxError('Unknown private-font glyph requires manual review')
    result = []
    occupied = []
    # Consume the entire unit token, including slash suffixes, before accepting it.
    def following_unit(after):
        match = re.match(r'\s*(?:(?:weekly|daily)\s+)?('+UNITS+r')(?![a-z0-9/])',after)
        if match:
            return unit(match[1]), match.end()
        if re.match(r'\s*[a-z%]+(?:/[^\s,;.)]+)+',after):
            raise NumericSyntaxError('Unsupported compound unit requires manual review')
        return '', 0

    range_pattern = re.compile(r'(?:between\s+)?('+NUMBER+r')\s*(?:-|to|through|(?<=\s)and(?=\s))\s*('+NUMBER+r')')
    for match in range_pattern.finditer(text):
        # "18 and 75" is a range only when explicitly introduced by "between".
        if 'and' in match[0] and not match[0].startswith('between'):continue
        u, end = following_unit(text[match.end():])
        result.extend([(Decimal(match[1]),'>=',u),(Decimal(match[2]),'<=',u)])
        occupied.append((match.start(),match.end()+end))
    for match in re.finditer(NUMBER,text):
        if any(start <= match.start() < end for start,end in occupied):continue
        before = text[max(0,match.start()-80):match.start()]
        after = text[match.end():]
        u, unit_end = following_unit(after)
        preceding = re.search(r'\b(grade|day|week|year)\s*$',before)
        if not u and preceding:u=unit(preceding[1])
        patterns = [
            ('<=',r'no more than|not more than|not greater than|no greater than|not older than|<=|up to|less than or equal(?: to)?|at most|maximum(?: of)?'),
            ('>=',r'no less than|not less than|not below|not fewer than|not younger than|>=|at least|greater than or equal(?: to)?|minimum(?: of)?'),
            ('>',r'>|greater than|more than|above|older than|over'),
            ('<',r'<|less than|below|fewer than|younger than|under'),
        ]
        operator='='
        for candidate,pattern in patterns:
            found=re.search(r'(?:'+pattern+r')\s*$',before)
            if found:
                # Unhandled preceding negation must not turn into a suffix match.
                if re.search(r'\b(?:not|no)\s*$',before[:found.start()]):
                    raise NumericSyntaxError('Ambiguous numeric negation requires manual review')
                operator=candidate;break
        if operator=='=' and re.search(r'\b(?:no|not|cannot)\b[^.;:\d]{0,35}$',before):
            raise NumericSyntaxError('Unsupported numeric negation requires manual review')
        for adjacent in [before.rstrip()[-1:],after.lstrip()[:1]]:
            if adjacent and unicodedata.category(adjacent)=='Sm' and adjacent not in '=<>':
                raise NumericSyntaxError('Unsupported numeric operator requires manual review')
        suffix=after[unit_end:] if unit_end else after
        if re.match(r'\s*(?:or above|or higher|and older|or older|or more)\b',suffix):
            if operator!='=':raise NumericSyntaxError('Conflicting numeric operators')
            operator='>='
        elif re.match(r'\s*(?:or below|or lower|and younger|or younger|or less)\b',suffix):
            if operator!='=':raise NumericSyntaxError('Conflicting numeric operators')
            operator='<='
        result.append((Decimal(match[0]),operator,u))
    return result


def declared_quantities(statement):
    return [{'value':str(value),'operator':op,'unit':u} for value,op,u in quantities(statement)]


class OriginalPDFs:
    """Only manifest-pinned local PDFs can establish original-source fidelity."""
    def __init__(self, root=ROOT, manifest=None):
        from .config import settings
        self.root = Path(root)
        explicit_root = self.root != ROOT
        self.pdf_root = self.root/'data/protocols' if explicit_root else settings.original_pdf_root
        path = Path(manifest) if manifest else self.root/'docs/source-corpus.json' if explicit_root else settings.source_manifest_path
        self.sources = {s['sha256']:s for s in json.loads(path.read_text())['sources']}
        self.readers = {}

    def page_text(self, source_id, page):
        from io import BytesIO
        from pypdf import PdfReader
        meta = self.sources.get(source_id)
        if not meta:raise ValueError('Source is not in the pinned original-PDF manifest')
        base = Path(self.pdf_root).resolve()
        path = (base/meta['relative_path']).resolve()
        if not path.is_relative_to(base):raise ValueError('Invalid manifest PDF path')
        if source_id not in self.readers:
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest()!=source_id:raise ValueError('Original PDF checksum mismatch')
            self.readers[source_id] = PdfReader(BytesIO(content))
        reader = self.readers[source_id]
        if not 1 <= page <= len(reader.pages):raise ValueError('Original PDF page out of range')
        return reader.pages[page-1].extract_text() or ''


def extract_claims(answer, docs, citations, originals=None):
    """Select literal source spans for answer quantities; semantic support is separate.

    No model-generated quote, unit, scope or numeric declaration is trusted.
    Only cited passages that also occur on a pinned original page can be used.
    """
    from .citations import source_for
    originals = originals or OriginalPDFs()
    needed=set(quantities(answer))
    candidates=[]
    for citation in dict.fromkeys(citations):
        if type(citation) is not int or not 1 <= citation <= len(docs):continue
        doc=docs[citation-1];payload=doc['payload']
        body=re.sub(r'^Page\s+\d+\s*','',payload['content']).strip()
        parts=[body]+re.split(r'(?<=[.!?;])\s+(?=[A-Z•])|[\r\n]+|(?=[•●])',body)
        for page in source_for(doc,citation)['physical_pages']:
            original=normal(originals.page_text(payload.get('source_id'),page))
            for part in dict.fromkeys(parts):
                quote=part.strip()
                if not quote or len(quote)>1200 or normal(quote) not in original:continue
                try:values=set(quantities(quote))
                except NumericSyntaxError:continue
                overlap=needed & values
                lexical=len(set(re.findall(r'[a-z]{4,}',normal(answer))) & set(re.findall(r'[a-z]{4,}',normal(quote))))
                if overlap or (not needed and lexical):candidates.append((citation,page,quote,overlap,lexical))
    selected=[];remaining=set(needed)
    while candidates and len(selected)<12:
        candidates.sort(key=lambda c:(-len(c[3]&remaining),-c[4],len(c[2]),c[0]))
        citation,page,quote,covered,_=candidates.pop(0)
        covered &= remaining
        if needed and not covered:break
        # Machine statement records only matched literal quantities. It does not
        # assign a clinical population or interpretation to a numeric value.
        statement='; '.join(f'{op} {value} {u}'.strip() for value,op,u in sorted(covered)) if covered else 'Quoted protocol evidence.'
        selected.append({'field':'other','population':'Not inferred','context':f"{docs[citation-1]['payload'].get('source_id')} page {page}",
            'statement':statement,'citation':citation,'physical_page':page,'quote':quote,
            'quantities':[{'value':str(v),'operator':op,'unit':u} for v,op,u in sorted(covered)]})
        remaining-=covered
        if not remaining:break
    return selected


def check_claims(answer, raw_claims, docs, originals=None):
    from .citations import source_for
    errors = []; checked = []; conflicts = []; signatures = {}
    if not isinstance(raw_claims,list) or not 1 <= len(raw_claims) <= 12:
        return {'valid':False,'errors':['One to twelve evidence claims are required.'],'claims':[],'conflicts':[]}
    originals = originals or OriginalPDFs()
    try:answer_values = quantities(answer)
    except NumericSyntaxError as exc:
        return {'valid':False,'errors':[str(exc)],'claims':[],'conflicts':[]}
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
            # Compare like units and like bounds; a dose, a duration and a count
            # are complementary facts, not contradictory numeric definitions.
            grouped = {}
            for value,op,u in declared:
                grouped.setdefault((u,op),set()).add(value)
            for (u,op),values in grouped.items():
                key=(claim.field,normal(claim.population),normal(claim.context),u,op)
                if key in signatures and signatures[key]!=values:
                    conflicts.append({'field':claim.field,'population':claim.population,'context':claim.context,
                        'reason':'Different quoted numeric definitions for the same declared scope, unit and bound; human review required.'})
                else:signatures[key]=values
            checked.append({**claim.model_dump(),'point_id':doc['id'],'source_id':payload.get('source_id'),
                'content_sha256':hashlib.sha256(payload['content'].encode()).hexdigest(),
                'quote_sha256':hashlib.sha256(claim.quote.encode()).hexdigest()})
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(f'Claim {index}: {str(exc).splitlines()[0][:180]}')
    if any(q not in all_claim_values for q in answer_values):
        errors.append('Answer contains numeric quantities not validated by its evidence claims.')
    return {'valid':not errors and not conflicts,'errors':errors,'claims':checked,'conflicts':conflicts,
        'scope':'Literal quote/page/number fidelity only; not independent semantic or clinical validation.'}
