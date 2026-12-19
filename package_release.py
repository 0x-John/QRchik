"""Build from an explicit source snapshot. Run from a clean checkout on Windows."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from keylock import __version__ as version

ROOT = Path(__file__).resolve().parent
NAME = f"QRchik-{version}"


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_files():
    names = (ROOT / 'source-files.txt').read_text(encoding="utf-8").splitlines()
    if names != sorted(set(names)) or "source-files.txt" not in names:
        raise ValueError("Invalid source manifest")
    for name in names:
        path = ROOT / name
        if (not path.is_file() or path.resolve().relative_to(ROOT).as_posix() != name
                or any(p.lower() in ('data', '.git', '__pycache__') for p in Path(name).parts)
                or 'kvault' in name.lower() or path.suffix.lower() in ('.bak', '.ui', '.lock', '.exe')):
            raise ValueError("Unexpected source file")
        yield name, path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iscc", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--test-setup", action="store_true")
    args = parser.parse_args()
    work, out = args.work.resolve(), args.output.resolve()
    iscc = args.iscc.resolve(strict=True)
    if work.exists() or out.exists() or work.is_relative_to(out) or out.is_relative_to(work):
        parser.error("Choose two separate new directories")
    files = list(source_files())
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    payload = work / 'payload'
    snapshot = payload / 'source'
    archive = out / f'{NAME}-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, path in files:
            dest = snapshot / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            z.write(dest, f'{NAME}/{name}')
    with zipfile.ZipFile(archive) as z:
        for name, path in files:
            if z.read(f'{NAME}/{name}') != path.read_bytes():
                raise RuntimeError(f"Source mismatch in {name}")
    subprocess.run([sys.executable, '-X', 'utf8', str(snapshot / 'build.py'),
                    '--dist', str(work / 'dist'), '--work', str(work / 'build')], check=True,
                   env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    binary = work / 'dist' / 'Keylock'
    shutil.copy2(binary / 'Keylock.exe', payload / 'Keylock.exe')
    # pip can write local wheel URLs (including user names) into dist-info.
    # Exclude those build-machine details from the public package.
    runtime = payload / '_internal'
    shutil.copytree(binary / '_internal', runtime, ignore=shutil.ignore_patterns('direct_url.json'))
    for record in runtime.glob('*.dist-info/RECORD'):
        lines = record.read_bytes().splitlines(keepends=True)
        record.write_bytes(b''.join(line for line in lines if b'/direct_url.json,' not in line))
    shutil.copy2(snapshot / 'assets/keylock.ico', payload / 'QRchik.ico')
    for folder in (payload, out):
        shutil.copy2(snapshot / 'README.md', folder / 'README.md')
    (payload / 'installed.marker').write_text('Keylock installed storage mode 1\n', encoding='utf-8')
    manifest = {}
    for path in sorted(payload.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(payload).as_posix()
        if ('kvault' in rel.lower() or path.suffix.lower() in ('.bak','.ui','.lock')
                or rel.startswith('data/')):
            raise ValueError("Profile data is forbidden")
        manifest[rel] = {'bytes': path.stat().st_size, 'sha256': digest(path)}
    if {k[7:] for k in manifest if k.startswith('source/')} != {k for k, _ in files}:
        raise RuntimeError("Unexpected changes to source snapshot")
    (out / 'PAYLOAD_MANIFEST.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    for isolated in ([False, True] if args.test_setup else [False]):
        target = work / 'test-setup' if isolated else out
        target.mkdir(exist_ok=True)
        flags = ['/DIsolatedTest'] if isolated else []
        subprocess.run([str(iscc), *flags, f'/DPayloadDir={payload}', f'/DReleaseDir={target}',
                        str(snapshot / 'installer/Keylock.iss')], check=True)
        if not (target / f'{NAME}-Setup-x64.exe').is_file():
            raise RuntimeError('Unexpected installer version')
    sums = ''.join(f"{digest(p)}  {p.name}\n" for p in sorted(out.iterdir()) if p.is_file())
    (out / 'SHA256SUMS.txt').write_text(sums, encoding='ascii')
    print(f'{len(files)} source files, {len(manifest)} installed files, {out}')


if __name__ == "__main__":
    main()

