# -*- coding: utf-8 -*-
"""Offline self-test for pymol-zh-pack (no PyMOL / no Qt required)."""
import ast
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, 'pymol_zh.py')
JSON_PATH = os.path.join(HERE, 'zh_pack.json')

fails = []


def check(cond, label):
    if cond:
        print('  ok   ' + label)
    else:
        print('  FAIL ' + label)
        fails.append(label)


print('[1] pymol_zh.py syntax + ascii purity')
raw = open(PY, 'rb').read()
check(True, 'file readable (%d bytes)' % len(raw))
try:
    ast.parse(raw.decode('ascii'))
    check(True, 'pure ASCII and valid python syntax')
except UnicodeDecodeError:
    check(False, 'pymol_zh.py contains non-ASCII characters')
except SyntaxError as e:
    check(False, 'syntax error: %s' % e)

print('[2] zh_pack.json structure')
pack = json.loads(open(JSON_PATH, 'rb').read().decode('utf-8'))
check(isinstance(pack.get('ui'), dict) and len(pack['ui']) > 50,
      'ui dict with %d entries' % len(pack.get('ui', {})))
check(isinstance(pack.get('commands'), list) and len(pack['commands']) > 10,
      'commands list with %d entries' % len(pack.get('commands', [])))
dups = [k for k in pack['commands'] if list(x.get('zh') for x in pack['commands']).count(k.get('zh')) > 1]
check(not dups, 'no duplicate command names')
missing = [c.get('zh') for c in pack['commands'] if not c.get('py')]
check(not missing, 'every command has a py template')

print('[3] import the real module')
sys.path.insert(0, HERE)
import pymol_zh  # noqa: E402

check(pymol_zh.load_pack(), 'load_pack() succeeded')
expected = len(pack['ui']) + len(pack.get('ui2', {}))
check(len(pymol_zh.DICT) >= len(pack['ui']),
      'dictionary loaded fully (%d entries)' % len(pymol_zh.DICT))

print('[4] string translation')
cases = [
    ('File', '文件'),
    ('&File', '&文件'),
    ('Open...', '打开…'),
    ('Cartoon', '卡通'),
    ('Sa&ve', '保存'),
    ('Selection Mode', '选择模式'),
    ('Advanced Settings', '高级设置'),
]
for src, want in cases:
    got = pymol_zh.translate_text(src)
    check(got == want, '%-20s -> %r' % (src, got))
check(pymol_zh.translate_text('Some Random Text') is None, 'unknown string returns None')
check(pymol_zh.translate_text('文件') is None, 'already-chinese string returns None')
check(pymol_zh.untranslate_text('文件') == 'File', 'reverse lookup works')

print('[5] widget dispatch (real Qt, offscreen)')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
QT = None
try:
    from pymol.Qt import QtWidgets as QT
except Exception:
    try:
        from PyQt5 import QtWidgets as QT
    except Exception:
        try:
            from PySide6 import QtWidgets as QT
        except Exception:
            QT = None

if QT is None:
    print('  skip  Qt not available, widget test skipped')
else:
    app = QT.QApplication.instance() or QT.QApplication([])
    win = QT.QMainWindow()
    mb = win.menuBar()
    menu = mb.addMenu('&Display')
    sub = menu.addAction('Cartoon')
    w1 = QT.QPushButton('Cancel', win)
    w2 = QT.QLabel('Options', win)
    w3 = menu
    w4 = QT.QGroupBox('Something Unknown', win)
    combo = QT.QComboBox(win)
    combo.addItems(['3-Button Viewing', 'Unknown Mode'])
    n = sum(pymol_zh.apply_widget(w) for w in (w1, w2, w3, w4, combo))
    n += pymol_zh.apply_actions(menu)
    check(w1.text() == '取消', 'QPushButton translated: ' + w1.text())
    check(w2.text() == '选项', 'QLabel translated: ' + w2.text())
    check(w3.title() == '&显示', 'QMenu translated: ' + w3.title())
    check(w4.title() == 'Something Unknown', 'unknown text left untouched')
    check(combo.itemText(0) == '三键视图', 'QComboBox item translated')
    check(combo.itemText(1) == 'Unknown Mode', 'unknown combo item untouched')
    check(sub.text() == '卡通', 'QAction inside menu translated')
    check(n == 5, 'exactly 5 changes counted (got %d)' % n)
    pymol_zh.restore_gui()
    check(w1.text() == 'Cancel', 'restore_gui() put QPushButton back')

print('[6] command templates (fake pymol.cmd)')

calls = []


class FakeCmd(object):
    def __getattr__(self, name):
        def _rec(*a, **kw):
            calls.append((name, a, kw))
            return None
        return _rec


fake = types.ModuleType('pymol')
fake.cmd = FakeCmd()
fake.util = types.SimpleNamespace(cbc=lambda *a: calls.append(('cbc', a, {})),
                                  cbac=lambda *a: calls.append(('cbac', a, {})))
sys.modules['pymol'] = fake

# reload so _exec_ns picks up the stub
import importlib  # noqa: E402
importlib.reload(pymol_zh)
pymol_zh.load_pack()

specs = {c['zh']: c for c in pack['commands']}
fn_cartoon = pymol_zh._make_function(specs['卡通'])
fn_cartoon()
check(calls and calls[-1] == ('show', ('cartoon', 'all'), {}),
      '卡通 (no arg) -> show(cartoon, all): %r' % (calls[-1] if calls else None,))

fn_load = pymol_zh._make_function(specs['载入'])
fn_load('1abc.pdb')
check(calls[-1] == ('load', ('1abc.pdb',), {}), '载入 -> load("1abc.pdb")')

fn_color = pymol_zh._make_function(specs['上色'])
fn_color('red')
check(calls[-1] == ('color', ('red', 'all'), {}), '上色 red -> color("red","all")')

fn_dist = pymol_zh._make_function(specs['测距'])
fn_dist('resi 1', 'resi 10')
check(calls[-1] == ('distance', ('auto', 'resi 1', 'resi 10'), {}),
      '测距 uses auto name')

before = len(calls)
fn_load()
check(len(calls) == before, '载入 without args does not call cmd')

print('[7] optional-arg default expansion')
fn_zoom = pymol_zh._make_function(specs['透明'])
fn_zoom('0.5')
check(calls[-1] == ('set', ('transparency', '0.5', 'all'), {}),
      '透明 0.5 -> set("transparency","0.5","all")')

print('[8] every command template calls the right pymol API')
import re  # noqa: E402
checked = 0
for spec in pack['commands']:
    tmpl = spec.get('py', '')
    match = re.search(r'\b(cmd|util)\.([A-Za-z_]\w*)', tmpl)
    if not match:
        continue
    api = match.group(2)
    idxs = [int(t) for t in re.findall(r'\$(\d)', tmpl)] or [0]
    argv = ['X%d' % i for i in range(1, max(idxs) + 1)] or ['X1']
    fn = pymol_zh._make_function(spec)
    del calls[:]
    fn(*argv)
    hit = [c for c in calls if c[0] == api]
    check(bool(hit), '%-8s -> %s()' % (spec['zh'], api))
    checked += 1
print('  (共验证 %d 条模板)' % checked)

print('')
if fails:
    print('FAILED %d check(s):' % len(fails))
    for f in fails:
        print('   - ' + f)
    sys.exit(1)
print('ALL CHECKS PASSED')
