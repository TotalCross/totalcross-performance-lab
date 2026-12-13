"""One authorized Android and iOS startup check per qualification ID."""
import hashlib,os,plistlib,subprocess,sys,zipfile
from pathlib import Path
import devicefarm_android as android
import devicefarm_ios as ios
from botocore.config import Config
import boto3

system=sys.argv[1]
assert system in ('android','ios')
project=os.environ['AWS_DEVICE_FARM_PROJECT_ARN']
client=boto3.client('devicefarm',region_name='us-west-2',config=Config(retries={'total_max_attempts':1}))
out=Path('evidence')
out.mkdir(exist_ok=True)
name='TC730-Published-20261213-'+system
runs=[r for r in ios.paginate(client,'list_runs','runs',arn=project) if r['name']==name]
if runs:
    print('Collecting existing run without booking again')
    arn=runs[0]['arn']
else:
    if system=='android':
        device=android.live_device(client,'pixel5-12')
        selection={'deviceSelectionConfiguration':{'maxDevices':1,'filters':[{'attribute':'ARN','operator':'EQUALS','values':[device['arn']]}]}}
        upload=android.upload
    else:
        pool=os.environ['AWS_DEVICE_FARM_DEVICE_POOL_ARN']
        if ios.verify_project_and_pool(client,project,pool)['poolSafeDeviceCount']!=1:
            raise RuntimeError('Expected exactly one iPhone')
        selection={'devicePoolArn':pool}
        upload=ios.upload
    ext='apk' if system=='android' else 'ipa'
    app=Path(f'consumer/target/install/{system}/ReleaseProbe.{ext}')
    print('Input',app.name,hashlib.sha256(app.read_bytes()).hexdigest())
    spec=Path(f'tests/devicefarm-{system}/devicefarm-test-spec.yml')
    if system=='android':
        aapt=sorted((Path(os.environ['ANDROID_HOME'])/'build-tools').glob('*/aapt'))[-1]
        package=subprocess.check_output([aapt,'dump','badging',app],text=True).split("package: name='")[1].split("'")[0]
        bundle=out/'android-tests.zip'
        with zipfile.ZipFile(bundle,'w') as z:
            z.write('tests/published/test_published.py','tests/test_published.py')
            z.writestr('requirements.txt','# Standard library only\n')
    else:
        with zipfile.ZipFile(app) as z:
            plist,=[p for p in z.namelist() if p.startswith('Payload/') and p.endswith('.app/Info.plist') and p.count('/')==2]
            package=plistlib.loads(z.read(plist))['CFBundleIdentifier']
        bundle=ios.make_package(out,Path('bundle'))
    with zipfile.ZipFile(bundle,'a') as z:z.writestr('package.txt',package)
    if os.environ.get('EXECUTE_PUBLISHED')!='yes':
        print('Validated package, selection and AWS access. No reservation.')
        sys.exit(0)
    app_arn=upload(client,project,app,system.upper()+'_APP')
    test=upload(client,project,bundle,'APPIUM_PYTHON_TEST_PACKAGE')
    spec_arn=upload(client,project,spec,'APPIUM_PYTHON_TEST_SPEC')
    arn=client.schedule_run(projectArn=project,appArn=app_arn,name=name,**selection,
        test={'type':'APPIUM_PYTHON','testPackageArn':test,'testSpecArn':spec_arn},
        executionConfiguration={'jobTimeoutMinutes':10,'videoCapture':True})['run']['arn']
print('Device Farm execution',arn,flush=True)
ios.wait_for_run(client,arn,out,{})
jobs=ios.paginate(client,'list_jobs','jobs',arn=arn)
for job in jobs:print(job['device']['name'],job['device']['os'],job['result'])
if len(jobs)!=1 or jobs[0]['result']!='PASSED' or client.get_run(arn=arn)['run']['result']!='PASSED':
    raise RuntimeError('Mobile verification incomplete')
