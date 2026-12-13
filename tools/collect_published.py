"""Read-only recovery of existing mobile results. Never schedules a session."""
import os, re, zipfile
from pathlib import Path
from devicefarm_ios import get_client, paginate, get_details, wait_for_run
client=get_client()
project=os.environ['AWS_DEVICE_FARM_PROJECT_ARN']
runs=paginate(client,'list_runs','runs',arn=project)
for system in ['android','ios']:
    run,=[r for r in runs if r['name']=='TC730-Published-20261213-'+system]
    out=Path('reports-local',system)
    out.mkdir(parents=True,exist_ok=True)
    wait_for_run(client,run['arn'],out,{})
    data=get_details(client,run['arn'],out)
    print('QUALIFICATION',system,data['run']['result'])
    for jobs in [data['jobs'],*data.get('tests',{}).values()]:
        for job in jobs:
            print('RESULT',job.get('name'),job.get('result'),str(job.get('message',''))[:160])
    seen=set()
    def diagnostic(b):
        for line in b.decode(errors='ignore').splitlines():
            if not re.search(r'Traceback|AssertionError|test_published.py|FileNotFoundError|WebDriverException|ValueError|CalledProcessError|KeyError|Ran [0-9]+ test|^FAIL|^ERROR|PASS: same|^OK$|FATAL EXCEPTION|Process: totalcross|ANR in totalcross|Fatal signal|Unable to start activity|^Error type |^Error:|^Status: |^Activity: |pidof|assertTrue|assertEqual|Permission Denial|App crashed|^Caused by:|No such file or directory',line):continue
            if re.search(r'https?:|secret|access.key|password|token|signature|authorization|credential',line,re.I):continue
            line=re.sub(r'[A-Fa-f0-9]{24,}','[redacted]',line)[:235]
            if line not in seen and len(seen)<65:print('DETAIL',line);seen.add(line)
    for p in out.rglob('*'):
        if not p.is_file():continue
        if p.suffix.lower() in ('.txt','.log') and p.stat().st_size<60000000:diagnostic(p.read_bytes())
        if p.suffix.lower()=='.zip' and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                for name in z.namelist():
                    if name.endswith('unittest.log'):diagnostic(z.read(name))
                    if name.endswith(('-0.png','-10.png')):print('CAPTURE',Path(name).name,len(z.read(name)))
    if system=='android':
        for j in data['jobs']:
            info=j
            print('SUMMARY',info.get('result'),info.get('resultCode'),info.get('counters'),info.get('message'))
        for rows in data.get('suites',{}).values():
            for s in rows: print('SUITE',s.get('name'),s.get('result'),s.get('message'))
        for k in ('suiteErrors','testErrors'):
            if data.get(k):print('MISSING',k)
        for p in out.rglob('*'):
            if not p.is_file() or p.suffix.lower() not in ('.log','.txt'):continue
            print('FILE',p.name[:75])
            for l in p.read_text(errors='replace').splitlines():
                if not re.search(r'(?i)(phase (?:status|complete|failed)|exit (?:status|code)|bad substitution|command failed|error while executing|command terminated|pipeline failed|test spec|failed to execute|test phase|post_test|appngqv.*(?:crash|anr|died)|crash.*appngqv|process totalcross.appngqv|instrumentation_failed|devicefarm.*(?:fail|error))',l):continue
                if re.search(r'https?:|secret|access.key|password|token|signature|authorization|credential|arn:aws',l,re.I):continue
                line=re.sub(r'[A-Fa-f0-9]{24,}','[redacted]',l)[:215]
                if line not in seen and len(seen)<95: print('PHASE',line);seen.add(line)
        for p in out.rglob('*_Test_spec_output.txt'):
            for line in p.read_text(errors='replace').splitlines()[-35:]:
                if re.search(r'https?:|secret|access.key|password|token|signature|authorization|credential|arn:aws|/home/|/tmp/',line,re.I):continue
                print('ENDSPEC',re.sub(r'[A-Fa-f0-9]{24,}','[redacted]',line)[:185])
            break
        for value in data.get('suiteErrors',{}).values():
            print('SUITE ACCESS', str(value).split('operation:')[0][:95])
