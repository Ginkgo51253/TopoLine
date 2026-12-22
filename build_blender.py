# -*- coding: utf-8 -*-
"""Build standalone TopoLine for Blender without touching Max/Maya code or outputs."""
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src' / 'topoline'
BLENDER_SRC = ROOT / 'blender'
DEST = ROOT / '交付物'
DEST.mkdir(exist_ok=True)

# Blender-only release version (keeps src/topoline/__init__.py untouched for Max/Maya!)
VERSION = 'v1.3.2'
VER_TUPLE = tuple(int(p) for p in VERSION.lstrip('v').split('.')[:3])

# Exact 15 pure-Python core modules reused verbatim (zero Qt / Max / Maya deps)
CORE_MODULES = [
    'geometry',
    'network',
    'history',
    'transition',
    'paving',
    'faces',
    'model',
    'brushes',
    'project',
    'sections',
    'advanced',
    'refine',
    'joins',
    'interaction',
    'labels',
]

BLENDER_MODULES = [
    'blender_creases',
    'blender_host',
    'blender_core',
    'blender_addon',
]


def make_bundle():
    lines = [
        '# -*- coding: utf-8 -*-',
        '"""TopoLine %s for Blender (standalone single-file script & add-on)."""' % VERSION,
        'bl_info = {',
        '    "name": "TopoLine · 拓扑工具",',
        '    "author": "Ginkgo 银杏",',
        '    "version": %r,' % (VER_TUPLE,),
        '    "blender": (3, 6, 0),',
        '    "location": "View3D > Sidebar (N) > TopoLine",',
        '    "description": "在单个静态多边形表面画引导线并预览四边面拓扑（复刻 Max/Maya 版核心算法与操作逻辑）",',
        '    "category": "Mesh",',
        '}',
        '',
        '',
        'def _topoline_load():',
        '    import sys, types',
        '    name = "_topoline_blender"',
        '    old = sys.modules.get(name)',
        '    if old is not None and hasattr(old, "blender_addon"):',
        '        try:',
        '            old.blender_addon.unregister()',
        '        except Exception:',
        '            pass',
        '    pkg = types.ModuleType(name)',
        '    pkg.__version__ = %r' % VERSION,
        '    pkg.__path__ = []',
        '    sys.modules[name] = pkg',
        '',
        '    def install(key, source):',
        '        mod = types.ModuleType(name + "." + key)',
        '        mod.__package__ = name',
        '        sys.modules[mod.__name__] = mod',
        '        setattr(pkg, key, mod)',
        '        exec(compile(source, "topoline_blender/" + key + ".py", "exec"), vars(mod))',
        '',
    ]
    for key in CORE_MODULES:
        text = (SRC / (key + '.py')).read_text('utf-8')
        lines.append('    install(%r, %r)' % (key, text))
    for key in BLENDER_MODULES:
        text = (BLENDER_SRC / (key + '.py')).read_text('utf-8')
        lines.append('    install(%r, %r)' % (key, text))
    lines += [
        '    return pkg',
        '',
        '',
        '_PKG = None',
        '',
        '',
        'def register():',
        '    global _PKG',
        '    _PKG = _topoline_load()',
        '    _PKG.blender_addon.register()',
        '',
        '',
        'def unregister():',
        '    global _PKG',
        '    import sys',
        '    pkg = _PKG or sys.modules.get("_topoline_blender")',
        '    if pkg is not None and hasattr(pkg, "blender_addon"):',
        '        pkg.blender_addon.unregister()',
        '    _PKG = None',
        '',
        '',
        'if __name__ == "__main__":',
        '    register()',
        '    print("[TopoLine %s] 已加载！请在 3D 视口按 N 打开右侧栏 → TopoLine 标签页。")' % VERSION,
        '',
    ]
    return '\n'.join(lines).encode('utf-8')


def make_manifest():
    ver = VERSION.lstrip('v')
    return '\n'.join([
        'schema_version = "1.0.0"',
        'id = "topoline_blender"',
        'version = "%s"' % ver,
        'name = "TopoLine · 拓扑工具"',
        'tagline = "在静态多边形表面画引导线并预览四边面拓扑"',
        'maintainer = "Ginkgo 银杏"',
        'type = "add-on"',
        'blender_version_min = "4.2.0"',
        'license = ["SPDX:MIT"]',
        'tags = ["Mesh", "Modeling"]',
        '',
    ]).encode('utf-8')


def main():
    script_bytes = make_bundle()
    out_py = DEST / 'TopoLine_Blender.py'
    out_py.write_bytes(script_bytes)

    archive = DEST / ('TopoLine_Blender_' + VERSION + '.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('topoline_blender/__init__.py', script_bytes)
        zf.writestr('topoline_blender/blender_manifest.toml', make_manifest())
        license_file = ROOT / 'LICENSE'
        if license_file.exists():
            zf.write(license_file, 'topoline_blender/LICENSE')

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(digest + '  ' + archive.name + '\n', encoding='ascii')

    print('Script :', out_py, '(%d bytes)' % len(script_bytes))
    print('Archive:', archive, '(%d bytes)' % archive.stat().st_size)
    print('SHA256 :', digest)

    # Also build the combined regular release ZIP (keeping existing Max/Maya scripts untouched!).
    combined = DEST / ('TopoLine_' + VERSION + '.zip')
    maxfile = DEST / 'TopoLine_Max.ms'
    mayafile = DEST / 'TopoLine_Maya.py'
    if maxfile.exists() and mayafile.exists():
        with zipfile.ZipFile(combined, 'w', zipfile.ZIP_DEFLATED) as zf:
            for item in (maxfile, mayafile, out_py, archive, ROOT / 'README.md', ROOT / 'LICENSE'):
                if item.exists():
                    zf.write(item, item.name)
        c_digest = hashlib.sha256(combined.read_bytes()).hexdigest()
        combined.with_suffix('.zip.sha256').write_text(c_digest + '  ' + combined.name + '\n', encoding='ascii')
        print('Combined:', combined, '(%d bytes)' % combined.stat().st_size)
        print('SHA256  :', c_digest)


if __name__ == '__main__':
    main()
