"""Acceptance checks for audit fixes; no cloud/model calls and no old report writes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from evaluation.validate_v5 import preservation

ROOT=Path(__file__).resolve().parents[2]

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def main():
    previous=json.loads((ROOT/'data/pre-v6-preservation.json').read_text())
    assert all(sha(ROOT/p)==value for p,value in previous.items()),'Historical report changed'
    report={'timestamp_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'preservation':preservation(),'prior_reports_preserved':len(previous),'checks':{}}
    commands={
        'backend_tests':([sys.executable,'-m','pytest','tests','-q'],ROOT/'backend'),
        'pip_check':([sys.executable,'-m','pip','check'],ROOT/'backend'),
        'compile':([sys.executable,'-m','compileall','-q','app','evaluation/runtime_v6.py','evaluation/deployment_v6.py','evaluation/validate_v6.py'],ROOT/'backend'),
        'frontend_build':(['npm','run','build'],ROOT/'frontend'),
        'compose_syntax':(['docker','compose','config','--quiet'],ROOT),
        'diff_check':(['git','diff','--check'],ROOT),
        'staged_diff_check':(['git','diff','--cached','--check'],ROOT),
    }
    for name,(command,cwd) in commands.items():
        result=subprocess.run(command,cwd=cwd,text=True,capture_output=True,timeout=120)
        report['checks'][name]={'passed':result.returncode==0,'output':(result.stdout+result.stderr)[-4000:]}
        assert result.returncode==0,report['checks'][name]
    files=[]
    for directory in ['backend/app','backend/tests','frontend/src']:
        files += [p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    files += [ROOT/p for p in ['frontend/nginx.conf','frontend/Dockerfile','frontend/webpack.config.js','frontend/package.json','frontend/package-lock.json','docker-compose.yml','backend/evaluation/runtime_v6.py','backend/evaluation/deployment_v6.py','backend/evaluation/validate_v6.py','backend/scripts/run_v6.sh']]
    report['verified_sources']={str(p.relative_to(ROOT)):sha(p) for p in files}
    tracked=subprocess.run(['git','ls-files','backend/venv'],cwd=ROOT,text=True,capture_output=True,check=True).stdout
    assert not tracked,'Legacy virtual environment still tracked'
    assert (ROOT/'backend/venv/pyvenv.cfg').exists(),'Local environment was removed'
    report['legacy_environment']={'tracked_files':0,'local_files_preserved':True}
    report['preservation']=preservation();report['status']='PASS'
    report['limitations']=['Dependency audit and real-model/nginx integration have separate reports.','No new retrieval accuracy or speed benchmark; not independent clinical validation.']
    (ROOT/'docs/verification-v6.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['checks']['backend_tests']['output'].strip());print('Preservation, environment cleanup, builds and configuration passed');print('VERDICT: PASS')

if __name__=='__main__':main()
