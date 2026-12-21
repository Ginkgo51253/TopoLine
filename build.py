# -*- coding: utf-8 -*-
"""Python 3 build step only. Target scripts are self-contained, Python 2/3."""
from pathlib import Path
from base64 import b64encode
from zlib import compress
import hashlib
import zipfile
from src.topoline import __version__ as VERSION

ROOT = Path(__file__).resolve().parent
DEST = ROOT/'交付物'
ARCHIVE = DEST/('TopoLine_'+VERSION+'.zip')
DEST.mkdir(exist_ok=True)
COMMON = ['geometry', 'network', 'history', 'transition', 'paving', 'faces', 'model', 'brushes', 'project',
          'sections', 'advanced', 'refine', 'joins', 'interaction', 'qt', 'labels', 'controls', 'editing', 'rule_ui', 'panel']


def bundle(host):
    body = [
        '# -*- coding: utf-8 -*-',
        '# TopoLine '+VERSION,
        'def _topoline_open():',
        '    import sys, types',
        '    name = "_topoline_2"',
        '    existing = sys.modules.get(name)',
        '    if (existing and hasattr(existing, "%s") and' % host,
        '            getattr(existing.qt.W.QApplication.instance(), "_topoline", None) is not None):',
        '        return existing.panel.show(existing.%s.Host())' % host,
        '    pkg = types.ModuleType(name)',
        '    pkg.__version__ = %r' % VERSION,
        '    pkg.__path__ = []',
        '    sys.modules[name] = pkg',
        '    def install(key, source):',
        '        mod = types.ModuleType(name+"."+key)',
        '        mod.__package__ = name',
        '        sys.modules[mod.__name__] = mod',
        '        setattr(pkg, key, mod)',
        '        eval(compile(source.encode("utf-8"), key+".py", "exec"), vars(mod))',
    ]
    for module in COMMON+[host]:
        text = (ROOT/'src'/'topoline'/(module+'.py')).read_text('utf-8')
        body.append('    install("%s", u%s)' % (module, ascii(text)))
    body.append('    return pkg.panel.show(pkg.%s.Host())' % host)
    if host == 'maya':
        body += ['def onMayaDroppedPythonFile(*args):', '    _topoline_open()', '    return True',
                 'if __name__ == "__main__":', '    _topoline_open()']
    else:
        body.append('_topoline_open()')
    return ('\n'.join(body)+'\n').encode('utf-8')


def main():
    maya, maxfile = DEST/'TopoLine_Maya.py', DEST/'TopoLine_Max.ms'
    maya.write_bytes(bundle('maya'))
    payload = b64encode(compress(bundle('maxhost'), 9)).decode('ascii')
    lines = ['-- TopoLine '+VERSION+' · 拓扑工具 · 3ds Max', '(', '    local src = ""']
    lines += ['    src += "'+payload[i:i+900]+'"' for i in range(0, len(payload), 900)]
    lines += ['    python.execute ("import base64,zlib;eval(compile(zlib.decompress(base64.b64decode(\'" + src + "\')),\'TopoLine\',\'exec\'),{})")', ')', '']
    maxfile.write_bytes('\r\n'.join(lines).encode('utf-8-sig'))
    with zipfile.ZipFile(ARCHIVE, 'w', zipfile.ZIP_DEFLATED) as package:
        for file in (maxfile, maya, ROOT/'README.md', ROOT/'LICENSE'):
            package.write(file, file.name)
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    ARCHIVE.with_suffix('.zip.sha256').write_text(digest+'  '+ARCHIVE.name+'\n', encoding='ascii')
    print(digest)


if __name__ == '__main__':
    main()
