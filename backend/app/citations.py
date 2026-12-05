"""Public PDF page links and unmodified retrieved excerpts."""
import re
from urllib.parse import quote


def source_for(doc, citation):
    p=doc['payload']
    page=p.get('physical_page')
    if page is None:
        match=re.fullmatch(r'Page (\d+)',p.get('section_header',''))
        page=int(match.group(1)) if match else None
    url=p.get('source_url')
    if not url and p.get('nct_id'):
        filename=str(p.get('source_file','')).replace('\\','/').rsplit('/',1)[-1]
        if re.fullmatch(r'[A-Za-z0-9_.-]+\.pdf',filename):
            nct=p['nct_id']
            url=f'https://cdn.clinicaltrials.gov/large-docs/{nct[-2:]}/{nct}/{quote(filename)}'
        else:
            url='https://clinicaltrials.gov/study/'+p['nct_id']
    if url and page:
        url=url.split('#',1)[0]+f'#page={page}'
    return {'citation':citation,'source_id':p.get('source_id'),'point_id':doc['id'],
            'title':p.get('title'),'nct_id':p.get('nct_id'),'section':p.get('section_header'),
            'physical_page':page,'physical_pages':p.get('physical_pages') or ([page] if page else []),
            'heading_physical_page':p.get('heading_physical_page'),
            'url':url,'excerpt':p['content'],
            'evidence_type':p.get('evidence_type','extracted_protocol_text')}


def citation_ids(draft):
    """Accept single or comma-grouped numeric citations; reject malformed groups."""
    ids=[]
    for value in re.findall(r'\[([^\[\]]+)\]',draft):
        if not re.match(r'^\s*\d',value):
            continue
        if not re.fullmatch(r'\s*\d+(?:\s*,\s*\d+)*\s*',value):
            raise ValueError('Malformed numeric citation group')
        ids.extend(int(part.strip()) for part in value.split(','))
    return ids
