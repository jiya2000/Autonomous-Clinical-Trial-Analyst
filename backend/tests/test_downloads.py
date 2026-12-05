import hashlib
import json
import pytest
from app.data_get.protocols import replay_corpus


def test_replay_validates_cached_file_checksum_without_network(tmp_path):
    directory = tmp_path / 'pdfs'
    directory.mkdir()
    data = b'cached public protocol'
    (directory / 'protocol.pdf').write_bytes(data)
    entry = {'relative_path': 'protocol.pdf', 'url': 'https://cdn.clinicaltrials.gov/large-docs/00/NCT00000000/Prot.pdf',
             'sha256': hashlib.sha256(data).hexdigest()}
    manifest = tmp_path / 'sources.json'
    manifest.write_text(json.dumps({'sources': [entry]}))
    assert replay_corpus(directory, manifest)['sources'] == [entry]
    (directory / 'protocol.pdf').write_bytes(b'changed file')
    with pytest.raises(ValueError, match='Checksum mismatch'):
        replay_corpus(directory, manifest)


def test_replay_rejects_path_traversal(tmp_path):
    manifest = tmp_path / 'sources.json'
    manifest.write_text(json.dumps({'sources': [{'relative_path': '../escape.pdf',
        'url': 'https://cdn.clinicaltrials.gov/large-docs/x', 'sha256': 'invalid'}]}))
    with pytest.raises(ValueError, match='escapes corpus directory'):
        replay_corpus(tmp_path / 'pdfs', manifest)
