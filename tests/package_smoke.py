"""Exercise a portable release with development DLL paths removed. GPL-3.0-or-later."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--package-dir',type=Path,required=True)
parser.add_argument('--work-dir',type=Path,required=True)
args=parser.parse_args()
package,root=args.package_dir.resolve(),args.work_dir.resolve()
root.mkdir(parents=True,exist_ok=True)
manifest=json.loads((package/'runtime-manifest.json').read_text(encoding='utf-8'))
for entry in manifest['files']:
    path=package/entry['path']
    assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['sha256'],f'Hash mismatch: {path}'
assert hashlib.sha256((package/'q3mapx-source.zip').read_bytes()).hexdigest()==manifest['source_archive_sha256'],'Source archive hash mismatch'
env=os.environ.copy()
system=Path(os.environ['SystemRoot'])
env['PATH']=os.pathsep.join(map(str,[package/'bin',system/'System32',system]))
compiler=package/'bin/q3mapx.exe'
checks=[]

def run(command,label,timeout=180,extra=None):
    result=subprocess.run(list(map(str,command)),cwd=root,env=env | (extra or {}),capture_output=True,timeout=timeout)
    (root/(label+'.log')).write_bytes(result.stdout+result.stderr)
    assert result.returncode==0,(label,result.returncode,(result.stdout+result.stderr)[-8000:])
    checks.append(label)
    print(label+' passed',flush=True)
    return result

version=run([compiler,'--version'],'version').stdout.decode('utf-8').strip()
if 'version' in manifest:
    assert version.startswith('q3mapx '+manifest['version']+' '),version
for name in ('integration','decompile','minimap','gpu','lighting','lighting_gpu',
             'game_profiles','native_fakk','native_mohaa','native_early','mesh_export','bsp_inspect','raven_compat','lightgrid_cli','portal_validation'):
    run([sys.executable,ROOT/'tests'/f'{name}.py','--compiler',compiler,'--work-dir',root/name],name)
(root/'validation.json').write_text(json.dumps({'schema_version':1,'package':str(package),'revision':manifest['revision'],
    'compiler_version':version,'restricted_path':env['PATH'],'runtime_hashes_verified':len(manifest['files']),
    'source_archive_hash_verified':True,'checks':checks,'result':'passed'},indent=2)+'\n')
print('Portable release passed without development DLL directories on PATH')
