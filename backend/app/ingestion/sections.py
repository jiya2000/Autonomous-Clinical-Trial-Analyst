"""Page-traceable section/paragraph/list chunks without generated clinical text.

Whitespace is normalized; operators, units and private PDF font glyphs are not
rewritten. Layout removals are returned for audit. Lists/tables stay together up
to the hard limit; oversized blocks split at item/row or sentence boundaries.
"""
from collections import Counter
import math
import re

VERSION = 'sections-v4'


def normalize_space(text):
    return ' '.join(text.split())


def is_heading(line):
    if re.match(r'^#{1,6}\s+', line):
        return True
    if re.match(r'^(?:[•●▪*\-]|\d+[.)])\s+', line):
        return False
    title = re.sub(r'^\d+(?:\.\d+)*\.?\s+', '', line)
    if len(title.split()) > 14 or len(title) > 110 or not re.search(r'[A-Za-z]', title):
        return False
    # Clinical values are evidence, never a heading repeated onto later chunks.
    if re.search(r'[\d<>=≤≥%]', title):
        return False
    if line.endswith(':'):
        return True
    if (len(title.split()) <= 8 and title[0].isupper() and not re.search(r'[,.;!?]$', title)
            and re.search(r'\b(?:inclusion|exclusion|criteria|eligibility|objectives?|endpoints?|outcomes?|intervention|subjects|population|design|analysis|background|methods|safety)\b', title, re.I)
            and not re.search(r'\b(?:is|are|was|were|will|should|must|has|have)\b', title, re.I)):
        return True
    if re.match(r'^\d+(?:\.\d+)*\.?\s+[A-Z]', line) and not line.endswith(('.', ';', ',')):
        return True
    letters = ''.join(c for c in title if c.isalpha())
    return bool(letters) and (letters.isupper() or (len(title.split()) == 1 and title.istitle()))


def _clean_pages(pages):
    lines = [[normalize_space(line) for line in page.split('\n')] for page in pages]
    threshold = max(3, math.ceil(len(pages)*.4))
    banners, offsets = Counter(), Counter()
    for page, rows in enumerate(lines, 1):
        nonempty = [(i,s) for i,s in enumerate(rows) if s]
        edge = nonempty[:5] + nonempty[-4:]
        seen=set(); seen_offsets=set()
        for _,line in edge:
            if len(line.split()) <= 18:
                if line.isdigit():
                    seen_offsets.add(int(line)-page)
                else:
                    seen.add(re.sub(r'\d+', '#', line.casefold()))
        banners.update(seen)
        offsets.update(seen_offsets)
    cleaned, removed = [], []
    for page, rows in enumerate(lines, 1):
        nonempty = [(i,s) for i,s in enumerate(rows) if s]
        edge = {i for i,_ in nonempty[:5]+nonempty[-4:]}
        toc_count = sum(bool(re.search(r'\.{5,}\s*\d', s)) for s in rows)
        out=[]
        for i,line in enumerate(rows):
            reason=None
            if i in edge and re.fullmatch(r'(?:page\s*)?\d+\s*(?:of|/)\s*\d+',line,re.I):
                reason='printed-page-counter'
            elif i in edge and line.isdigit() and offsets[int(line)-page]>=threshold:
                reason='repeated-page-number-offset'
            elif (i in edge and line and len(line.split())<=18
                  and not re.search(r'[<>=≤≥%]|\b(?:mg|mcg|cm|mmol|years?|weeks?|days?)\b',line,re.I)
                  and banners[re.sub(r'\d+','#',line.casefold())]>=threshold):
                reason='repeated-margin-banner'
            elif toc_count>=3 and re.search(r'\.{5,}\s*\d',line):
                reason='table-of-contents-dot-leader'
            if reason:
                removed.append({'physical_page':page,'line':line,'reason':reason})
                # A removed line is a boundary, not permission to join disjoint text.
                out.append('')
            else:out.append(line)
        cleaned.append(out)
    return cleaned,removed


def _split_block(lines, hard_words, kind="paragraph"):
    """Split only when required; preserve complete lines/items before word fallback."""
    text='\n'.join(lines).strip()
    if len(text.split())<=hard_words:
        return [(text,False)] if text else []
    if kind == 'list':
        units=[]
        for line in lines:
            if re.match(r'^(?:[•●▪*\-]|\d+[.)])\s+',line) or not units:
                units.append(line)
            else:units[-1]+=' '+line
    elif kind == 'table':
        units=lines
    else:
        units=re.split(r'(?<=[.;!?])\s+',normalize_space(text))
    expanded=[]
    for unit in units:
        expanded.extend(re.split(r'(?<=[.;!?])\s+',unit) if len(unit.split())>hard_words else [unit])
    units=expanded
    chunks=[];current=[];size=0
    for unit in units:
        words=unit.split()
        if len(words)>hard_words:
            if current:chunks.append(('\n'.join(current),True));current=[];size=0
            for start in range(0,len(words),hard_words):
                chunks.append((' '.join(words[start:start+hard_words]),True))
        else:
            if current and size+len(words)>hard_words:
                chunks.append(('\n'.join(current),True));current=[];size=0
            if unit:current.append(unit);size+=len(words)
    if current:chunks.append(('\n'.join(current),True))
    return chunks


def chunk_pages(pages, *, soft_words=160, hard_words=280, refined=False):
    if not 1<=soft_words<=hard_words:
        raise ValueError('Require 1 <= soft_words <= hard_words')
    cleaned,removed=_clean_pages(pages)
    table_lines=[{normalize_space(line) for line in page.split('\n')
                  if '|' in line or len(re.findall(r' {3,}|\t{2,}',line)) >= 2} for page in pages]
    def heading_allowed(line):
        if not is_heading(line):return False
        if not refined:return True
        return (bool(re.match(r'^#{1,6}\s+|^\d+(?:\.\d+)*\.?\s+',line)) or line.endswith(':')
            or len(line.split())>=2 or bool(re.search(r'\b(?:eligibility|background|methods|objectives?|endpoints?|intervention|safety|dosing|procedures|references|appendices|summary)\b',line,re.I)))
    chunks=[];heading='';heading_page=None
    for page,rows in enumerate(cleaned,1):
        if refined and heading:
            first=next((line for line in rows if line),'')
            continuation=bool(re.match(r'^(?:[•●▪*\-]|\d+[.)]|\d+(?:\.\d+)+)\s+',first)) or bool(first and first[0].islower())
            if not continuation:heading='';heading_page=None
        groups=[];block=[];kind=None
        def flush_block():
            nonlocal block,kind
            if block:groups.append(('block',block,kind));block=[];kind=None
        for line in rows:
            if not line:
                flush_block();continue
            table=line in table_lines[page-1]
            if refined and not table and ':' in line and not line.endswith(':'):
                prefix,rest=line.split(':',1)
                if rest.strip() and prefix and prefix[0].isupper() and len(prefix.split())<=8 and is_heading(prefix+':'):
                    flush_block();groups.append(('heading',[prefix+':'],'heading'));line=rest.strip()
            if not table and heading_allowed(line):
                flush_block();groups.append(('heading',[line],'heading'));continue
            bullet=bool(re.match(r'^(?:[•●▪*\-]|\d+[.)])\s+',line))
            new_kind='list' if bullet else 'table' if table else 'paragraph'
            # Wrapped lines continue their list/table instead of being separate paragraphs.
            if block and new_kind in ['list','table'] and kind=='paragraph':flush_block()
            if kind is None:kind=new_kind
            block.append(line)
        flush_block()
        packed=[];size=0;split=False;types=[]
        def emit():
            nonlocal packed,size,split,types
            if not packed:return
            spans=[]
            if heading:spans.append({'physical_page':heading_page,'text':heading})
            spans.extend({'physical_page':page,'text':text} for text in packed)
            chunks.append({'header':heading,'text':'\n\n'.join(packed),
                'physical_page':page,'physical_pages':sorted({span['physical_page'] for span in spans}),
                'heading_physical_page':heading_page,'source_spans':spans,
                'chunking_strategy':'sections-v4b' if refined else VERSION,'boundary_split':split,'block_types':sorted(set(types))})
            packed=[];size=0;split=False;types=[]
        for event,lines,block_kind in groups:
            if event=='heading':
                emit();heading=re.sub(r'^#{1,6}\s+','',lines[0]);heading_page=page;continue
            for text,forced_split in _split_block(lines,hard_words,block_kind):
                count=len(text.split())
                if packed and (size+count>(soft_words if refined else hard_words) or size>=soft_words):emit()
                packed.append(text);size+=count;split=split or forced_split;types.append(block_kind)
        emit()
    if refined:
        merged=[]
        for chunk in chunks:
            if merged and merged[-1]['physical_page']==chunk['physical_page']:
                previous=merged[-1];left=previous['header'].split();right=chunk['header'].split();common=0
                for a,b in zip(left,right):
                    if a.casefold().rstrip(':')!=b.casefold().rstrip(':'):break
                    common+=1
                size=len(previous['text'].split())+len(chunk['text'].split())+len(left)+len(right)
                if common>=2 and previous['header']!=chunk['header'] and size<=soft_words:
                    previous['text']=previous['header']+'\n'+previous['text']+'\n\n'+chunk['header']+'\n'+chunk['text']
                    previous['header']=' '.join(left[:common]).rstrip(':')
                    previous['source_spans']+=chunk['source_spans']
                    previous['physical_pages']=sorted(set(previous['physical_pages']+chunk['physical_pages']))
                    previous['block_types']=sorted(set(previous['block_types']+chunk['block_types']))
                    previous['boundary_split']=previous['boundary_split'] or chunk['boundary_split']
                    previous['section_group_inferred']=True
                    continue
            merged.append(chunk)
        chunks=merged
    return chunks,removed


def chunk_section_markdown(markdown, **kwargs):
    parts=re.split(r'^# Page (\d+)\s*$',markdown,flags=re.M)
    if len(parts)==1:return chunk_pages([markdown],**kwargs)
    if parts[0].strip():raise ValueError('Unexpected text before first physical page marker')
    numbers=[int(parts[i]) for i in range(1,len(parts),2)]
    if numbers!=list(range(1,len(numbers)+1)):
        raise ValueError('Physical page markers must be contiguous from one')
    return chunk_pages([parts[i] for i in range(2,len(parts),2)],**kwargs)
