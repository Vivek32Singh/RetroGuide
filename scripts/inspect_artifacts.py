"""Read a published artifact without loading the whole molecular matrix."""
import argparse
import json
from pathlib import Path
from retroguide.ingestion.reader import open_fingerprints, iter_metadata

p=argparse.ArgumentParser()
p.add_argument('directory',type=Path)
args=p.parse_args()
manifest=json.loads((args.directory/'manifest.json').read_text())
fp=open_fingerprints(args.directory,verify_checksum=True)
print('Counts:',manifest['counts'])
print('Matrix:',fp.shape,fp.dtype)
print('Version:',manifest['dataset_version'])
print('Elapsed seconds:',manifest['elapsed_seconds'])
print('Memory:',manifest['memory'])
for batch in iter_metadata(args.directory,batch_size=5,columns=['row_id','original_smiles','collection','availability_status']):
    print(batch.to_pylist())
    break
