# -*- coding: utf-8 -*-
"""Run with Python 3 after build.py."""
from pathlib import Path
import base64
import hashlib
import re
import sys
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import ARCHIVE, DEST, VERSION, bundle


def check():
    path = ARCHIVE
    assert re.fullmatch(r'v\d+\.\d+\.\d+', VERSION)
    assert path.name == 'TopoLine_'+VERSION+'.zip'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix('.zip.sha256').read_text('ascii').split() == [digest, path.name]
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert sorted(archive.namelist()) == ['LICENSE', 'README.md', 'TopoLine_Max.ms', 'TopoLine_Maya.py']
        assert archive.read('README.md') == (DEST.parent/'README.md').read_bytes()
        assert archive.read('LICENSE') == (DEST.parent/'LICENSE').read_bytes()
        mx = archive.read('TopoLine_Max.ms')
        maya = archive.read('TopoLine_Maya.py')
        marker = ('TopoLine '+VERSION).encode('ascii')
        assert marker in mx.splitlines()[0] and marker in maya.splitlines()[1]
        assert marker in archive.read('README.md').splitlines()[0]
        assert mx == (DEST/'TopoLine_Max.ms').read_bytes()
        assert maya == (DEST/'TopoLine_Maya.py').read_bytes() == bundle('maya')
        assert mx.startswith(b'\xef\xbb\xbf') and b'\n' not in mx.replace(b'\r\n',b'')
        payload = b''.join(re.findall(rb'src \+= "([A-Za-z0-9+/=]+)"', mx))
        code = zlib.decompress(base64.b64decode(payload))
        assert code == bundle('maxhost')
        compile(code, 'Max', 'exec')
        compile(maya, 'Maya', 'exec')
    print('ZIP, SHA256, encoding, script payloads PASS')


if __name__ == '__main__':
    check()
