"""Download the pinned organizer episode and extract its complete HDF5 safely."""
import hashlib
import json
from pathlib import Path
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

def main():
    info = json.loads((ROOT / '3/source.json').read_text())
    directory = ROOT / '.ecm-local/demo'
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / Path(info['path']).name
    if not archive.exists():
        partial = archive.with_suffix('.partial')
        with urllib.request.urlopen(info['url'], timeout=90) as response, partial.open('wb') as output:
            import shutil
            shutil.copyfileobj(response, output)
        with partial.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if partial.stat().st_size != info['bytes'] or digest != info['sha256']:
            raise RuntimeError('Organizer archive checksum or size mismatch')
        partial.replace(archive)
    with archive.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == info['sha256']
    target = directory / 'organizer-full-reference.hdf5'
    with tarfile.open(archive) as source:
        member, = [item for item in source.getmembers() if item.isfile() and item.name.endswith('/galbot_success.hdf5')]
        with source.extractfile(member) as stream:
            payload = stream.read()
        digest = hashlib.sha256(payload).hexdigest()
        if target.exists():
            assert hashlib.sha256(target.read_bytes()).hexdigest() == digest, 'Existing demonstration differs'
        else:
            target.write_bytes(payload)
    import h5py
    with h5py.File(target) as dataset:
        assert dataset['data/demo_0/actions'].shape == (3958, 20)
    print(target)
    print(f'SHA256 {digest}')

if __name__ == '__main__':
    main()
