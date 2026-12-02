#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pymol-zh-pack -- a non-invasive Chinese localization layer for PyMOL.

WHY THIS FILE IS PURE ASCII
---------------------------
PyMOL's `run` command may read a script with the system ANSI code page
(cp936 on Chinese Windows). A .py file containing raw Chinese would then
fail to decode. Therefore this file contains no non-ASCII character at
all; every Chinese string lives in zh_pack.json and is read with an
explicit encoding="utf-8".

WHAT IT DOES
------------
1. GUI translation: walks the live Qt widget tree and replaces known
   English labels/menus/buttons with Chinese. Unknown strings are left
   untouched, so nothing ever breaks or turns into garbage.
2. Chinese commands: registers Chinese keywords in the PyMOL command
   line (e.g. `daoru 1abc.pdb` style helpers -- see help below).
3. Safety: every Qt call is wrapped in try/except. A failure prints one
   line and PyMOL keeps running exactly as before.
4. Nothing inside the PyMOL installation directory is modified.

USAGE
-----
    import pymol_zh ; pymol_zh.init()
or from the PyMOL prompt:
    run C:/path/to/pymol_zh.py
"""

import os
import sys

# --------------------------------------------------------------------------
# state
# --------------------------------------------------------------------------

PACK = {}
DICT = {}          # english -> chinese
REV = {}           # chinese -> english (for un-translating)
PATTERNS = []      # [(fragment, chinese)] for long rich-text paragraphs
REGEXES = []       # [(compiled_pattern, replacement)] for parametric labels
MSG = {}
_timer = None
_applied = []      # [(widget, kind, original_text), ...]
_enabled = True
_initialized = False


# --------------------------------------------------------------------------
# pack loading
# --------------------------------------------------------------------------

def _here():
    """Directory that contains zh_pack.json."""
    override = globals().get('_PYMOL_ZH_HOME')
    if override and os.path.isdir(override):
        return override
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return os.getcwd()


def load_pack():
    """Read zh_pack.json (UTF-8). Returns True on success."""
    global PACK, DICT, REV, MSG, PATTERNS, REGEXES
    path = os.path.join(_here(), 'zh_pack.json')
    if not os.path.isfile(path):
        print('[pymol-zh] zh_pack.json not found next to pymol_zh.py')
        return False
    with open(path, 'rb') as fh:
        raw = fh.read().decode('utf-8')
    import json
    pack = json.loads(raw)
    if not isinstance(pack, dict) or 'ui' not in pack:
        print('[pymol-zh] zh_pack.json has an unexpected structure')
        return False
    PACK = pack
    DICT = {}
    for section in ('ui', 'ui2', 'ui3', 'ui4'):
        for en, zh in (pack.get(section) or {}).items():
            if en and zh:
                DICT[en] = zh
    REV = {}
    for en, zh in DICT.items():
        if zh not in REV:
            REV[zh] = en
    MSG = pack.get('messages', {})
    PATTERNS = []
    for item in (pack.get('ui_patterns') or []):
        try:
            PATTERNS.append((item[0], item[1]))
        except Exception:
            pass
    REGEXES = []
    try:
        import re as _re
        for item in (pack.get('ui_regex') or []):
            try:
                REGEXES.append((_re.compile(item[0]), item[1]))
            except Exception:
                pass
    except Exception:
        pass
    return True


def _msg(key, default=''):
    return MSG.get(key, default)


def _is_cjk(text):
    for ch in text:
        if u'\u4e00' <= ch <= u'\u9fff':
            return True
    return False


# --------------------------------------------------------------------------
# core string translation
# --------------------------------------------------------------------------

def _split(text):
    """Split a Qt label into (&prefix, leading_space, core, suffix)."""
    amp = ''
    core = text
    suffix = ''
    if '\t' in core:
        core, suffix = core.split('\t', 1)
        suffix = '\t' + suffix
    # PyMOL writes shortcuts as a trailing " [Ctrl-Z]" / " [Alt-1]" block
    if core.endswith(']') and ' [' in core:
        head, tail = core.rsplit(' [', 1)
        if tail.strip(']').strip():
            core = head
            suffix = ' [' + tail + suffix
    stripped = core.lstrip()
    body = stripped
    if body.startswith('&') and not body.startswith('&&'):
        amp = '&'
        body = body[1:]
    elif '&' in body:
        # only strip a standalone accelerator marker such as "Sa&ve"
        idx = body.find('&')
        if idx > 0 and idx + 1 < len(body) and body[idx + 1].isalnum():
            amp = ''
            body = body[:idx] + body[idx + 1:]
    lead = core[:len(core) - len(stripped)]
    return amp, lead, body, suffix


def translate_text(text):
    """Return the Chinese form of `text`, or None when not in the dict."""
    if not text or not isinstance(text, str):
        return None
    amp, lead, body, suffix = _split(text)
    key = body.strip()
    if not key:
        return None
    zh = DICT.get(key)
    if zh is None:
        # parametric labels such as "30 deg. over 2 sec."
        for rx, rep in REGEXES:
            if rx.fullmatch(key):
                try:
                    return lead + amp + rx.sub(rep, key) + suffix
                except Exception:
                    break
        # long rich-text paragraphs are matched by a distinctive fragment
        for marker, replacement in PATTERNS:
            if marker in text:
                return replacement
        return None
    if _is_cjk(zh):
        return lead + amp + zh + suffix
    return None


def untranslate_text(text):
    """Return the English original of a translated string, or None."""
    if not text or not isinstance(text, str):
        return None
    amp, lead, body, suffix = _split(text)
    key = body.strip()
    en = REV.get(key)
    if en is None:
        return None
    return lead + amp + en + suffix


# --------------------------------------------------------------------------
# Qt helpers
# --------------------------------------------------------------------------

def _qt():
    """Return (QtWidgets, QtCore) using PyMOL's own binding shim."""
    from pymol.Qt import QtWidgets
    try:
        from pymol.Qt import QtCore
    except Exception:
        from PyQt5 import QtCore
    return QtWidgets, QtCore


_KIND_MAP = None


def _kind_map():
    """(kind, classes, getter) table built from the live Qt binding."""
    global _KIND_MAP
    if _KIND_MAP is not None:
        return _KIND_MAP
    QtWidgets, _ = _qt()

    def q(*names):
        found = []
        for name in names:
            cls = getattr(QtWidgets, name, None)
            if cls is not None:
                found.append(cls)
        return tuple(found)

    _KIND_MAP = [
        ('text', q('QPushButton', 'QToolButton', 'QCheckBox', 'QRadioButton',
                   'QCommandLinkButton', 'QLabel'), 'text'),
        ('text', q('QAction'), 'text'),
        ('title', q('QMenu', 'QGroupBox'), 'title'),
        ('window', q('QDockWidget', 'QDialog', 'QMainWindow'), 'windowTitle'),
        ('tabs', q('QTabWidget', 'QTabBar'), None),
        ('items', q('QComboBox'), None),
    ]
    return _KIND_MAP


def _safe_set(widget, kind, original, chinese):
    """Apply one translation, remembering the original for restore."""
    try:
        if kind == 'text':
            widget.setText(chinese)
        elif kind == 'title':
            widget.setTitle(chinese)
        elif kind == 'window':
            widget.setWindowTitle(chinese)
        elif kind == 'tab':
            widget.setTabText(original[0], chinese)
        elif kind == 'items':
            widget.setItemText(original[0], chinese)
        else:
            return False
    except Exception:
        return False
    _applied.append((widget, kind, original))
    return True


def apply_widget(w):
    """Translate one widget. Returns number of strings changed.

    Uses isinstance() rather than exact class names: PyMOL subclasses Qt
    widgets (e.g. TopToolBarButton extends QPushButton) and those subclasses
    must be handled too.
    """
    n = 0
    try:
        kinds = _kind_map()
    except Exception:
        return 0

    for kind, classes, getter in kinds:
        try:
            if not isinstance(w, classes):
                continue
        except Exception:
            continue
        if kind == 'tabs':
            try:
                count = w.count()
            except Exception:
                continue
            for i in range(count):
                try:
                    t = w.tabText(i)
                except Exception:
                    continue
                zh = translate_text(t)
                if zh and zh != t and _safe_set(w, 'tab', (i, t), zh):
                    n += 1
        elif kind == 'items':
            try:
                count = w.count()
            except Exception:
                count = 0
            for i in range(count):
                try:
                    t = w.itemText(i)
                except Exception:
                    continue
                zh = translate_text(t)
                if zh and zh != t:
                    try:
                        w.setItemText(i, zh)
                        n += 1
                    except Exception:
                        pass
        else:
            try:
                t = getattr(w, getter)()
            except Exception:
                continue
            zh = translate_text(t)
            if zh and zh != t and _safe_set(w, kind, t, zh):
                n += 1
    return n


def translate_menu_tree(menu, depth=0):
    """Translate a menu, its actions and nested submenus right now.

    PyMOL builds several menus (Movie, Wizard, ...) only when they are about
    to be shown, so the 1.2 s timer is too slow: the user opens and closes the
    menu before the next tick. This is called from the event filter instead.
    """
    if menu is None or depth > 4:
        return 0
    n = 0
    try:
        title = menu.title()
    except Exception:
        title = None
    zh = translate_text(title)
    if zh and zh != title and _safe_set(menu, 'title', title, zh):
        n += 1
    n += apply_actions(menu)
    try:
        actions = menu.actions()
    except Exception:
        return n
    for act in actions:
        try:
            sub = act.menu()
        except Exception:
            sub = None
        if sub is not None:
            n += translate_menu_tree(sub, depth + 1)
    return n


def _make_event_filter(QtCore):
    """Event filter: translate menus the moment they are shown."""
    class _MenuFilter(QtCore.QObject):
        def eventFilter(self, obj, event):
            try:
                etype = event.type()
                if etype in (QtCore.QEvent.Show, QtCore.QEvent.Polish):
                    from pymol.Qt import QtWidgets
                    if isinstance(obj, QtWidgets.QMenu):
                        translate_menu_tree(obj)
                    elif isinstance(obj, QtWidgets.QDialog):
                        apply_widget(obj)
                        scan_widgets()
            except Exception:
                pass
            return False

    return _MenuFilter()


def install_event_filter():
    """Install the show-time menu translator (idempotent)."""
    global _event_filter
    if _event_filter is not None:
        return True
    try:
        QtWidgets, QtCore = _qt()
        app = QtWidgets.QApplication.instance()
        if app is None:
            return False
        flt = _make_event_filter(QtCore)
        app.installEventFilter(flt)
        _event_filter = flt
        return True
    except Exception:
        return False


def apply_actions(container):
    """Translate the QActions owned by a menu / menubar / toolbar.

    QAction is NOT a QWidget, so it never shows up in QApplication.allWidgets()
    and has to be reached through its container.
    """
    n = 0
    try:
        actions = container.actions()
    except Exception:
        return 0
    for act in actions:
        try:
            text = act.text()
        except Exception:
            continue
        zh = translate_text(text)
        if zh and zh != text and _safe_set(act, 'text', text, zh):
            n += 1
    return n


def scan_widgets(root=None):
    """Translate every widget currently alive. Returns count of changes."""
    if not _enabled:
        return 0
    try:
        QtWidgets, _ = _qt()
        app = QtWidgets.QApplication.instance()
        if app is None:
            return 0
        widgets = app.allWidgets()
    except Exception:
        return 0
    total = 0
    for w in widgets:
        total += apply_widget(w)
        total += apply_actions(w)
    return total


def _tick():
    try:
        scan_widgets()
    except Exception:
        pass


def _install_qt_translator():
    """Let Qt translate its own standard dialogs (Open/Cancel/...)."""
    try:
        from pymol.Qt import QtCore
        QtWidgets, _ = _qt()
        app = QtWidgets.QApplication.instance()
        if app is None:
            return
        loc = None
        try:
            loc = QtCore.QLibraryInfo.location(
                QtCore.QLibraryInfo.TranslationsPath)
        except Exception:
            try:
                loc = QtCore.QLibraryInfo.path(
                    QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
            except Exception:
                loc = None
        if not loc:
            return
        tr = QtCore.QTranslator()
        for name in ('qtbase_zh_CN', 'qt_zh_CN'):
            if tr.load(name, loc):
                app.installTranslator(tr)
                globals()['_qt_translator'] = tr
                return
    except Exception:
        pass


# --------------------------------------------------------------------------
# GUI install / uninstall
# --------------------------------------------------------------------------

_keep = []          # keep cross-thread runner objects alive
_event_filter = None
_retry_left = [20]  # bounded retries while waiting for the QApplication


def _make_runner(QtCore, func):
    """Wrap a plain callable into a QObject with a real Qt slot."""
    slotdec = getattr(QtCore, 'pyqtSlot', None)
    if slotdec is None:
        slotdec = getattr(QtCore, 'Slot')

    class _Runner(QtCore.QObject):
        @slotdec()
        def run(self):
            try:
                func()
            except Exception:
                pass

    return _Runner()


def _run_in_gui_thread(func):
    """Run `func` inside the Qt GUI thread. Returns True if it was invoked."""
    try:
        QtWidgets, QtCore = _qt()
    except Exception:
        return False
    app = QtWidgets.QApplication.instance()
    if app is None:
        return False
    try:
        if QtCore.QThread.currentThread() is app.thread():
            func()
            return True
    except Exception:
        pass
    try:
        runner = _make_runner(QtCore, func)
        runner.moveToThread(app.thread())
        QtCore.QMetaObject.invokeMethod(runner, 'run',
                                       QtCore.Qt.QueuedConnection)
        _keep.append(runner)
        return True
    except Exception:
        return False


def show_help_dialog():
    """Chinese command reference. A Qt dialog inside PyMOL (Chinese console
    output is impossible: PyMOL's feedback font has no CJK glyphs)."""

    def _show():
        QtWidgets, _ = _qt()
        dlg = QtWidgets.QDialog()
        dlg.setWindowTitle(_msg('help_dialog_title', ''))
        dlg.resize(620, 460)
        lay = QtWidgets.QVBoxLayout(dlg)
        view = QtWidgets.QTextBrowser(dlg)
        view.setPlainText(_msg('help_body', '') + '\n\n' + _help_text())
        lay.addWidget(view)
        btn = QtWidgets.QPushButton(_msg('close', 'Close'), dlg)
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn)
        dlg.exec_()

    if _run_in_gui_thread(_show):
        return
    print(_help_text())


def _add_menu():
    """Add a Chinese helper menu to the PyMOL main window (idempotent)."""

    def _do():
        try:
            QtWidgets, _ = _qt()
            app = QtWidgets.QApplication.instance()
            if app is None:
                return
            title = _msg('menu_title', '')
            if not title:
                return
            for w in app.allWidgets():
                if not isinstance(w, QtWidgets.QMainWindow):
                    continue
                try:
                    mb = w.menuBar()
                except Exception:
                    continue
                if mb is None:
                    continue
                for act in mb.actions():
                    try:
                        if act.text().replace('&', '') == title:
                            return
                    except Exception:
                        pass
                menu = mb.addMenu(title)
                menu.addAction(_msg('menu_help', 'Help'), show_help_dialog)
                menu.addAction(_msg('menu_dump', 'Dump'), _do_dump)
                menu.addAction(_msg('menu_toggle', 'Toggle'), _do_toggle)
                return
        except Exception:
            pass

    _run_in_gui_thread(_do)


def _do_install_gui():
    """Real work: must run inside the Qt GUI thread."""
    global _timer
    try:
        QtWidgets, QtCore = _qt()
    except Exception:
        return False
    app = QtWidgets.QApplication.instance()
    if app is None:
        return False
    _install_qt_translator()
    scan_widgets()
    _add_menu()
    install_event_filter()
    if _timer is None:
        try:
            timer = QtCore.QTimer(app)
            timer.setInterval(1200)
            timer.timeout.connect(_tick)
            timer.start()
            _timer = timer
        except Exception:
            return False
    return True


def _retry_gui():
    """Poll until PyMOL has created its QApplication, then install."""
    if _timer is not None or _retry_left[0] <= 0:
        return
    if _run_in_gui_thread(_do_install_gui) and _timer is not None:
        return
    _retry_left[0] -= 1
    try:
        import threading
        t = threading.Timer(0.5, _retry_gui)
        t.daemon = True
        t.start()
    except Exception:
        pass


def install_gui():
    """Start the periodic translation timer. Idempotent and thread-safe."""
    try:
        QtWidgets, QtCore = _qt()
    except Exception:
        return False
    app = QtWidgets.QApplication.instance()
    if app is None:
        # .pymolrc.py can run before PyMOL has built its QApplication
        _retry_gui()
        return False
    try:
        if QtCore.QThread.currentThread() is app.thread():
            return _do_install_gui()
    except Exception:
        pass
    _run_in_gui_thread(_do_install_gui)
    return True


def restore_gui():
    """Put every translated string back to English."""
    global _applied
    alive = []
    for widget, kind, original in _applied:
        try:
            if kind == 'text':
                widget.setText(original)
            elif kind == 'title':
                widget.setTitle(original)
            elif kind == 'window':
                widget.setWindowTitle(original)
            elif kind == 'tab':
                widget.setTabText(original[0], original[1])
            elif kind == 'items':
                widget.setItemText(original[0], original[1])
        except Exception:
            continue
        alive.append((widget, kind, original))
    _applied = alive


def set_enabled(on):
    """Turn the Chinese layer on/off. Returns the new state."""
    global _enabled
    _enabled = bool(on)
    if _enabled:
        scan_widgets()
    else:
        restore_gui()
    return _enabled


# --------------------------------------------------------------------------
# Chinese command layer
# --------------------------------------------------------------------------

def _exec_ns():
    from pymol import cmd
    ns = {'cmd': cmd}
    try:
        from pymol import util
        ns['util'] = util
    except Exception:
        pass
    try:
        import math
        ns['math'] = math
    except Exception:
        pass
    ns['_msg'] = _msg
    ns['_help'] = show_help_dialog
    ns['_toggle'] = _do_toggle
    ns['_dump'] = _do_dump
    return ns


def _do_toggle():
    state = set_enabled(not _enabled)
    print('[' + _msg('prefix', 'pymol-zh') + '] ' +
          (_msg('on', 'Chinese UI ON') if state
           else _msg('off', 'Chinese UI OFF')))
    return state


def _do_dump(path=None):
    return dump_untranslated(path)


def _make_function(spec):
    """Build a PyMOL keyword function from one JSON spec."""
    template = spec.get('py', '')
    minargs = int(spec.get('min', 0))
    usage = spec.get('usg', '')
    doc = spec.get('doc', '')

    def _zh_cmd(*args, **kwargs):
        # PyMOL calls keyword functions as func(..., _self=self); ignore extras.
        argv = [a for a in args]
        # PyMOL hands a custom keyword the whole remainder of the line as ONE
        # string, so arguments have to be split here. Commas are the documented
        # separator (same convention as built-in PyMOL commands).
        if len(argv) == 1 and ',' in argv[0]:
            parts = [p.strip() for p in argv[0].split(',')]
            parts = [p for p in parts if p]
            if len(parts) > len(argv):
                argv = parts
        # Some commands take a single-token first argument (a colour name or a
        # number) followed by an optional selection that may contain spaces.
        if (len(argv) == 1 and spec.get('split') == 'first'
                and ' ' in argv[0].strip()):
            head, rest = argv[0].strip().split(None, 1)
            argv = [head, rest.strip()]
        # Convenience: a command like "load-as file.pdb myname" -- if the line
        # splits into exactly as many whitespace tokens as required arguments,
        # accept that split instead of demanding commas.
        if (len(argv) == 1 and minargs >= 2 and ' ' in argv[0].strip()):
            tokens = argv[0].split()
            if len(tokens) == minargs:
                argv = tokens
        if len(argv) < minargs:
            print('[' + _msg('prefix', 'pymol-zh') + '] ' +
                  _msg('need_args', 'missing argument(s)') + '  ' + usage)
            return
        code = template
        for i, val in enumerate(argv, 1):
            code = code.replace('$%d' % i, repr(str(val)))
        for pos, literal in (spec.get('defaults') or {}).items():
            idx = int(pos)
            if idx > len(argv):
                code = code.replace('$%d' % idx, str(literal))
        try:
            exec(compile(code, '<pymol-zh-command>', 'exec'), _exec_ns())
        except Exception as exc:
            print('[' + _msg('prefix', 'pymol-zh') + '] ' + str(exc))

    _zh_cmd.__name__ = 'zh_cmd'
    _zh_cmd.__doc__ = doc or usage
    return _zh_cmd


def _help_text():
    lines = [_msg('help_title', 'Chinese commands'), '']
    for spec in PACK.get('commands', []):
        lines.append('  %-10s %s' % (spec.get('zh', ''), spec.get('usg', '')))
    lines.append('')
    lines.append(_msg('help_tail', ''))
    return '\n'.join(lines)


def install_commands():
    """Register every Chinese keyword. Returns (registered, failed)."""
    from pymol import cmd
    ok, bad = [], []
    for spec in PACK.get('commands', []):
        name = spec.get('zh')
        if not name:
            continue
        fn = _make_function(spec)
        try:
            cmd.extend(name, fn)
        except Exception:
            bad.append(name)
            continue
        ok.append(name)
    # ASCII helpers that always work
    def _zhhelp(*args):
        print(_help_text())
    try:
        cmd.extend('zhhelp', _zhhelp)
    except Exception:
        pass

    def _zhtoggle(*args):
        state = set_enabled(not _enabled)
        print('[' + _msg('prefix', 'pymol-zh') + '] ' +
              (_msg('on', 'Chinese UI ON') if state
               else _msg('off', 'Chinese UI OFF')))

    try:
        cmd.extend('zhtoggle', _zhtoggle)
    except Exception:
        pass

    def _zhdump(*args):
        dump_untranslated(args[0] if args else None)

    try:
        cmd.extend('zhdump', _zhdump)
    except Exception:
        pass
    return ok, bad


def _iter_texts():
    """Yield every translatable string currently present in the live GUI.

    QAction objects are not QWidgets, so menu entries and toolbar buttons are
    reached through the actions() of their container.
    """
    try:
        QtWidgets, _ = _qt()
        app = QtWidgets.QApplication.instance()
        widgets = app.allWidgets() if app is not None else []
    except Exception:
        return

    def q(*names):
        out = []
        for name in names:
            cls = getattr(QtWidgets, name, None)
            if cls is not None:
                out.append(cls)
        return tuple(out)

    texters = q('QPushButton', 'QToolButton', 'QCheckBox', 'QRadioButton',
                'QCommandLinkButton', 'QLabel', 'QAction')
    titlers = q('QMenu', 'QGroupBox')
    wintitlers = q('QDockWidget', 'QDialog', 'QMainWindow')
    tabbers = q('QTabWidget', 'QTabBar')
    comboers = q('QComboBox')

    for w in widgets:
        for classes, meth in ((texters, 'text'), (titlers, 'title'),
                              (wintitlers, 'windowTitle')):
            try:
                if not isinstance(w, classes):
                    continue
                value = getattr(w, meth)()
            except Exception:
                continue
            if isinstance(value, str) and value:
                yield value
        for classes, meth, countmeth in ((tabbers, 'tabText', 'count'),
                                        (comboers, 'itemText', 'count')):
            try:
                if not isinstance(w, classes):
                    continue
                count = getattr(w, countmeth)()
            except Exception:
                continue
            for i in range(count):
                try:
                    yield getattr(w, meth)(i)
                except Exception:
                    pass
        try:
            actions = w.actions()
        except Exception:
            actions = []
        for act in actions:
            try:
                yield act.text()
            except Exception:
                pass


def dump_untranslated(path=None):
    """Write every still-English GUI string to a text file."""
    seen = []
    for text in _iter_texts():
        if not text or not isinstance(text, str):
            continue
        clean = _split(text)[2].strip()
        if not clean or _is_cjk(clean):
            continue
        if clean in DICT:
            continue
        if clean not in seen:
            seen.append(clean)
    if path is None:
        path = os.path.join(_here(), PACK.get('meta', {}).get(
            'dump_name', 'untranslated.txt'))
    try:
        with open(path, 'wb') as fh:
            fh.write(('\n'.join(seen) + '\n').encode('utf-8'))
        print('[' + _msg('prefix', 'pymol-zh') + '] ' +
              _msg('dump_done', 'dumped') + ' -> ' + path)
    except Exception as exc:
        print('[' + _msg('prefix', 'pymol-zh') + '] ' + str(exc))
    return seen


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def init(enable_gui=True):
    """Load the pack, register commands and start translating the GUI."""
    global _initialized
    if _initialized:
        return True
    if not load_pack():
        return False
    ok, bad = [], []
    try:
        ok, bad = install_commands()
    except Exception as exc:
        print('[' + _msg('prefix', 'pymol-zh') + '] commands: ' + str(exc))
    gui_ok = False
    if enable_gui:
        try:
            gui_ok = install_gui()
        except Exception as exc:
            print('[' + _msg('prefix', 'pymol-zh') + '] gui: ' + str(exc))
    _initialized = True
    # PyMOL's own feedback console is drawn with a built-in font that has no
    # CJK glyphs, so Chinese would show up as "????". Use an ASCII banner
    # whenever a QApplication is around, and put Chinese in Qt dialogs instead.
    in_gui = False
    try:
        QtWidgets, _ = _qt()
        in_gui = QtWidgets.QApplication.instance() is not None
    except Exception:
        in_gui = False
    if in_gui:
        text = _msg('banner_ascii', 'pymol-zh-pack loaded')
        text = text.replace('{n}', str(len(ok)))
        text = text.replace('{g}', 'ON' if gui_ok else 'OFF')
    else:
        text = _msg('banner', 'pymol-zh-pack loaded')
        text = text.replace('{n}', str(len(ok)))
        text = text.replace('{g}', _msg('gui_yes' if gui_ok else 'gui_no', ''))
    print(text)
    return True


def main():
    init()


if __name__ == '__main__':
    main()
