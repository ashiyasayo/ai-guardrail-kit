#!/usr/bin/env bash
set -euo pipefail
export PYTHONUTF8=${PYTHONUTF8:-1}
root=$(cd "$(dirname "$0")/.." && pwd -P)
ROOT="$root" python3 - <<'PY'
import hashlib, importlib.util, io, json, os, shlex, shutil, sys, tarfile, tempfile, time
from pathlib import Path
import os
root = Path(os.environ['ROOT'])
spec=importlib.util.spec_from_file_location('manager', root/'scripts/codex-runtime-manager.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

# 提示必須區分安裝與啟用，且含空白及單引號的路徑仍可直接複製執行。
import contextlib
for mode, slots in m.MODE_SLOTS.items():
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        m.print_coverage({'mode':mode,'entrypoints':dict.fromkeys(slots)})
    report = output.getvalue()
    assert mode in report and '直接 MCP 呼叫' in report and 'Not covered' in report
    assert 'UNVERIFIED' in report and '外部服務' in report
    assert ('Plan gate' in report) == ('pretool.plan' in slots)
    assert ('Secret checks' in report) == ('pretool.security' in slots)
    assert ('Prompt PII' in report) == ('prompt.pii' in slots)
    assert ('Session instructions' in report) == ('session.start' in slots)
    assert ('Decomposition gate' in report) == ('pretool.decomposition' in slots)
    assert ('Patch PII' in report) == ('pretool.pii' in slots)

with tempfile.TemporaryDirectory(prefix="guardrail hints '") as hint_dir:
    old_home = os.environ.get('CODEX_HOME')
    os.environ['CODEX_HOME'] = hint_dir
    try:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            m.print_setup_next_steps()
        message = output.getvalue()
        assert 'no user default mode configured' in message
        assert '尚未設定' in message and '尚未確認' in message
        assert 'replace <40-hex-commit>' in message
        assert '--scope' in message and 'user' in message
        assert '/hooks' in message and 'UNVERIFIED' in message
        store = m.RuntimeStore(Path(hint_dir))
        selector = store.selector_path('user', Path.cwd())
        selector.parent.mkdir(parents=True, exist_ok=True)
        selector.write_text('{}')
        original_resolve = m.resolve_runtime
        m.resolve_runtime = lambda event, store: (None, None, Path.cwd())
        original_identity = m._selector_identity
        m._selector_identity = lambda *args: ({'mode': 'harness'}, None)
        try:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                m.print_setup_next_steps()
            assert 'configured mode=harness, scope=user' in output.getvalue()
            assert 'overridden or unregistered' in output.getvalue()
            selected = {'identity': {'mode': 'harness', 'ref': 'v1.2.3', 'commit': 'b'*40,
                                     'archive_sha256': 'a'*64}, 'cache_hit': False}
            def selection_message():
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    m.print_setup_next_steps(selection=selected)
                return output.getvalue()
            message = selection_message()
            assert '已儲存' in message and '未套用任何模式' in message
            assert 'Saved' in message and 'No mode applies' in message
            assert '--diagnose' in message and 'cache_hit' not in message
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                m.print_setup_next_steps(no_managed_mode=True)
            assert 'no selector remains' in output.getvalue()
            assert 'TEMPLATE:' not in output.getvalue()
            assert 'NEXT: open' not in output.getvalue()
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                m.print_setup_next_steps(diagnosed=True)
            assert '--diagnose' not in output.getvalue()
            original_load = m._load_selector
            m._load_selector = lambda *args: {'identity': {'archive_sha256': 'a' * 64}}
            m.resolve_runtime = lambda event, store: ({'mode': 'harness'}, None, Path.cwd())
            try:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    m.print_setup_next_steps(diagnosed=True)
                assert 'EFFECTIVE: mode=harness, scope=user' in output.getvalue()
                m.resolve_runtime = lambda event, store: (selected['identity'], None, Path.cwd())
                message = selection_message()
                assert message.count('harness') == 1 and '使用者預設' in message
                assert '尚未確認' in message and '/hooks' in message and '未使用快取' in message
                assert 'Hook trust and execution are unverified' in message and 'Cache miss' in message
                assert 'This project uses the saved setting' in message and message.count('--diagnose') == 1
                assert 'b'*40 in message and 'a'*12 in message and 'v1.2.3' in message
                assert m.setup_command('verify','--scope','user','--project',str(Path.cwd()),'--diagnose') in message
                selected['cache_hit'] = True
                m.resolve_runtime = lambda event, store: ({'mode':'integrated-harness'}, None, Path.cwd())
                message = selection_message()
                assert '本次設定未套用' in message and 'integrated-harness' in message and '沿用快取' in message
                assert 'Effective mode' in message and 'Cache hit' in message
                m.resolve_runtime = lambda event, store: ({'mode': 'harness'}, None, Path.cwd())
                assert '--diagnose' not in output.getvalue()
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    m.print_setup_next_steps()
                assert '--diagnose' in output.getvalue()
            finally:
                m._load_selector = original_load
            error_output = io.StringIO()
            with contextlib.redirect_stderr(error_output):
                m.print_verify_recovery(m.parser().parse_args(['verify', '--scope', 'user']),
                                        m._error('E_SELECTOR_INACTIVE', 'shadowed'))
            assert 'precedence' in error_output.getvalue()
            assert '--diagnose' in error_output.getvalue()
            assert 'COMMAND SHELL:' in error_output.getvalue()
            assert '優先順序' in error_output.getvalue()
            for code, hint in [('E_LOADER_MISSING','安裝'),('E_HOOK_WIRING','接線'),
                               ('E_RUNTIME_MISSING','發布'),('E_CACHE_CORRUPT','快取')]:
                error_output = io.StringIO()
                with contextlib.redirect_stderr(error_output):
                    m.print_verify_recovery(m.parser().parse_args(['verify','--scope','user']),m._error(code,'test'))
                assert hint in error_output.getvalue() and '--diagnose' in error_output.getvalue()
        finally:
            m._selector_identity = original_identity
            m.resolve_runtime = original_resolve
    finally:
        if old_home is None:
            os.environ.pop('CODEX_HOME', None)
        else:
            os.environ['CODEX_HOME'] = old_home

# Windows PATH 若先解析到 WSL launcher，執行 extensionless fake Codex 會直接失敗；
# 管理器應利用 Git 可執行檔位置回退到同一套 Git for Windows Bash。
resolved_bash = m.script_bash(
    platform='nt',
    which=lambda name: {
        'bash': r'C:\Windows\System32\bash.exe',
        'git': r'C:\Program Files\Git\cmd\git.exe',
    }.get(name),
    is_file=lambda path: str(path).lower() == r'c:\program files\git\bin\bash.exe',
    windows_dir=r'C:\Windows',
)
assert str(resolved_bash).lower() == r'c:\program files\git\bin\bash.exe'

# 外部 codex 指令失敗時，錯誤訊息必須帶出結束碼與去敏後的 stderr；否則 E_HOOK_FAILED
# 無法分辨是找不到 Codex、執行失敗，還是被真的 Codex 拒絕。
# 敏感樣本一律以相鄰字串片段拼接，避免本 repo 的 guardrail 擋寫入或遮罩測試資料。
import subprocess as _subprocess

def capture_codex_failure(call, run):
    original_which, original_run = m.shutil.which, m.subprocess.run
    m.shutil.which = lambda name: 'codex.exe'
    m.subprocess.run = run
    try:
        call()
    except m.ManagerError as error:
        assert error.code == 'E_HOOK_FAILED', error.code
        return str(error)
    finally:
        m.shutil.which, m.subprocess.run = original_which, original_run
    raise AssertionError('expected ManagerError')

def failing_run(returncode, stderr):
    def _run(command, **kwargs):
        return _subprocess.CompletedProcess(command, returncode, stdout=b'', stderr=stderr)
    return _run

def raising_run(error):
    def _run(command, **kwargs):
        raise error
    return _run

plugin_call = lambda: m._run_codex_plugin('add')
marketplace_call = lambda: m._remove_codex_marketplace()

for call, summary in ((plugin_call, 'Codex plugin operation failed'),
                      (marketplace_call, 'Codex marketplace operation failed')):
    message = capture_codex_failure(call, failing_run(42, b'fake codex: forced add failure\n'))
    assert message.startswith(summary), message
    assert 'exit 42' in message and 'forced add failure' in message, message
    # 空 stderr 時只保留結束碼，不留下多餘的冒號
    assert capture_codex_failure(call, failing_run(3, b'')) == summary + ' (exit 3)'

sensitive_stderr = (
    'cannot open ' '/home/' 'alice-example' '/.codex/config.toml; '
    'also ' 'C:\\Users\\' 'bob-example' '\\AppData\\codex.toml; '
    'remote ' 'https://' 'deploy' ':' 'hunter2-example' '@example.invalid/r.git; '
    'TOKEN=' 'abc123example; '
    'Authorization: Bearer ' 'abcdefgh12345678; '
    'key ' 'ghp_' 'abcdefghijklmnopqrstuvwxyz0123456789; '
    'home ' '/srv/' 'carol-example' '/state'
)
saved_home = {name: os.environ.get(name) for name in ('HOME', 'USERPROFILE')}
os.environ['HOME'] = os.environ['USERPROFILE'] = '/srv/' 'carol-example'
try:
    message = capture_codex_failure(plugin_call, failing_run(1, sensitive_stderr.encode('utf-8')))
finally:
    for name, value in saved_home.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
for leaked in ('alice-example', 'bob-example', 'hunter2-example', 'abc123example',
               'abcdefgh12345678', 'abcdefghijklmnopqrstuvwxyz0123456789', 'carol-example'):
    assert leaked not in message, (leaked, message)
# 去敏不得把一般診斷文字一併吃掉
assert 'cannot open' in message and 'config.toml' in message, message

noisy = b'\x1b[31m' + b'line one\nline two\r\n' + b'x' * 5000
message = capture_codex_failure(plugin_call, failing_run(1, noisy))
assert '\x1b' not in message and '\n' not in message and '\r' not in message, repr(message)
assert 'line one' in message and len(message) < 500, len(message)

# stderr 不是 UTF-8（例如 Windows cp950 主控台）時不得讓診斷本身拋例外
message = capture_codex_failure(plugin_call, failing_run(1, b'\xff\xfe bad bytes'))
assert 'bad bytes' in message, message

message = capture_codex_failure(plugin_call, raising_run(_subprocess.TimeoutExpired('codex', 30)))
assert 'timed out after 30s' in message, message
message = capture_codex_failure(
    plugin_call, raising_run(OSError(2, 'No such file ' '/home/' 'alice-example' '/bin/codex')))
# OSError(2, ...) 會被 Python 建成 FileNotFoundError；訊息應報出實際的例外類別
assert 'FileNotFoundError' in message and 'alice-example' not in message, message
assert '/home/<user>/' in message, message

# uninstall 最後一步（移除 marketplace）失敗時，loader 與 selector 已經移除，錯誤會被重新包裝；
# 重新包裝後仍須保留內層去敏過的診斷，否則使用者只看到固定字串。
original_install_loader = m.install_loader
saved_codex_home = os.environ.get('CODEX_HOME')
with tempfile.TemporaryDirectory() as isolated_home:
    # 空的 CODEX_HOME 沒有 selector，uninstall 只會走到 marketplace 移除
    os.environ['CODEX_HOME'] = isolated_home
    m.install_loader = lambda *args, **kwargs: None
    try:
        message = capture_codex_failure(
            lambda: m.uninstall_guardrail(True, False),
            failing_run(42, ('marketplace gone ' '/home/' 'dave-example' '/state').encode('utf-8')))
    finally:
        m.install_loader = original_install_loader
        if saved_codex_home is None:
            os.environ.pop('CODEX_HOME', None)
        else:
            os.environ['CODEX_HOME'] = saved_codex_home
assert message.startswith('guardrail removed but marketplace removal failed'), message
assert 'exit 42' in message and 'marketplace gone' in message, message
assert 'dave-example' not in message, message

def bundle(member='hooks/dispatch.py', kind='regular', data=b'print("ok")\n'):
    out=io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as t:
        if kind == 'symlink':
            info=tarfile.TarInfo(member); info.type=tarfile.SYMTYPE; info.linkname='outside'; t.addfile(info)
        elif kind == 'hardlink':
            info=tarfile.TarInfo('hooks/base.py'); info.size=1; t.addfile(info, io.BytesIO(b'x'))
            info=tarfile.TarInfo(member); info.type=tarfile.LNKTYPE; info.linkname='hooks/base.py'; t.addfile(info)
        else:
            info=tarfile.TarInfo(member); info.size=len(data); t.addfile(info, io.BytesIO(data))
    return out.getvalue()

for kind in ('symlink','hardlink'):
    try: m.extract_verified_archive(bundle(kind=kind), Path(tempfile.mkdtemp())/'payload', {'x':'hooks/dispatch.py'})
    except m.ManagerError as e: assert e.code == 'E_ARCHIVE_UNSAFE'
    else: raise AssertionError(kind + ' accepted')

archive=bundle(); digest=hashlib.sha256(archive).hexdigest()
identity={'schema_version':1,'mode':'harness','source':'test','ref':'test','commit':'1'*40,'runtime_version':'test+1','archive_url':'https://github.com/ashiyasayo/ai-guardrail-kit/releases/download/test/x.tar.gz','archive_sha256':digest,'archive_size':len(archive),'entrypoints':{'pretool.plan':'hooks/dispatch.py','pretool.security':'hooks/dispatch.py','pretool.pii':'hooks/dispatch.py','prompt.pii':'hooks/dispatch.py'}}

# AGK-003: manifest 不得自報自身 commit 或完整 URL；正式 URL 必須由 manifest
# 外部的 trusted commit 與受驗證相對路徑組成。
_commit_a = 'a' * 40
_commit_b = 'b' * 40


def _manifest_bytes(archive_path=None, source='https://github.com/ashiyasayo/ai-guardrail-kit'):
    payload = {
        'schema_version': 2,
        'release': {
            'source': source,
            'ref': 'v0.8.0', 'runtime_version': 'test+manifest-v2',
        },
        'modes': {
            mode: {
                'archive_path': archive_path or (
                    'codex/runtime-archives/codex-runtime-' + mode + '.tar.gz'),
                'archive_sha256': digest, 'archive_size': len(archive),
                'entrypoints': {
                    'decomposition-gate': {'pretool.decomposition': 'hooks/dispatch.py'},
                    'sensitive-data-guard': {'pretool.security': 'hooks/dispatch.py', 'pretool.pii': 'hooks/dispatch.py', 'prompt.pii': 'hooks/dispatch.py'},
                    'harness': {'pretool.plan': 'hooks/dispatch.py', 'pretool.security': 'hooks/dispatch.py', 'pretool.pii': 'hooks/dispatch.py', 'prompt.pii': 'hooks/dispatch.py'},
                    'integrated-harness': {'pretool.plan': 'hooks/dispatch.py', 'pretool.security': 'hooks/dispatch.py', 'pretool.pii': 'hooks/dispatch.py', 'prompt.pii': 'hooks/dispatch.py', 'session.start': 'hooks/dispatch.py'},
                }[mode],
            }
            for mode in m.MODES
        },
    }
    return json.dumps(payload).encode()


m.validate_manifest(_manifest_bytes(), expected_ref=_commit_a, require_trusted_source=True)
trusted_identity = m.identity_from_manifest(
    m.validate_manifest(_manifest_bytes(), expected_ref=_commit_a, require_trusted_source=True),
    'harness', 'github', _commit_a)
assert trusted_identity['commit'] == _commit_a
assert trusted_identity['archive_url'] == (
    'https://raw.githubusercontent.com/ashiyasayo/ai-guardrail-kit/' + _commit_a
    + '/codex/runtime-archives/codex-runtime-harness.tar.gz')

# schema v2 development refresh 若 payload 未變，必須沿用舊 v1 identity；cache 以 digest
# 共用，任意替換 metadata 會讓仍引用舊 identity 的其他 selector 全部失效。
v2_development_identity = dict(trusted_identity)
v2_development_identity.update(source='development', ref='test')
assert m.preserve_compatible_development_identity(identity, v2_development_identity) == identity
changed_development_identity = dict(v2_development_identity)
changed_development_identity['archive_sha256'] = 'f' * 64
assert m.preserve_compatible_development_identity(identity, changed_development_identity) == changed_development_identity

for forbidden_field, forbidden_value in (
    ('commit', _commit_b),
    ('archive_url', 'https://raw.githubusercontent.com/attacker/repo/main/x.tar.gz'),
):
    payload = json.loads(_manifest_bytes())
    target = payload['release'] if forbidden_field == 'commit' else payload['modes']['harness']
    target[forbidden_field] = forbidden_value
    try:
        m.validate_manifest(json.dumps(payload).encode(), expected_ref=_commit_a,
                            require_trusted_source=True)
    except m.ManagerError as e:
        assert e.code == 'E_MANIFEST_INVALID'
    else:
        raise AssertionError('forbidden manifest field was accepted: ' + forbidden_field)

# 發布 manifest 的 release.ref 保留人類可讀 tag；遠端信任錨是另外提供的 commit。
real_manifest = (root / 'codex/runtime-manifest.json').read_bytes()
real_release = json.loads(real_manifest)['release']
m.validate_manifest(real_manifest, expected_ref=_commit_a, require_trusted_source=True)

try:
    m.validate_manifest(_manifest_bytes('codex/runtime-archives/../runtime-archives/codex-runtime-harness.tar.gz'),
                        expected_ref=_commit_a, require_trusted_source=True)
except m.ManagerError as e:
    assert e.code == 'E_ARCHIVE_UNSAFE'
else:
    raise AssertionError('non-canonical archive path was accepted')

try:
    m.validate_manifest(_manifest_bytes('codex/runtime-archives/codex-runtime-other.tar.gz'), expected_ref=_commit_a,
                        require_trusted_source=True)
except m.ManagerError as e:
    assert e.code == 'E_MANIFEST_INVALID'
else:
    raise AssertionError('archive path for another mode was accepted')

for description, payload in (
    ('cross-repository source', _manifest_bytes(
        source='https://github.com/attacker/ai-guardrail-kit')),
):
    try:
        m.validate_manifest(payload, expected_ref=_commit_a, require_trusted_source=True)
    except m.ManagerError as e:
        assert e.code == 'E_SOURCE_DENIED'
    else:
        raise AssertionError(description + ' was accepted')

# 既有 cache/index 也必須套用 repository 綁定；官方舊 tag cache 可離線沿用，
# 但先前可能接受的跨 repository identity 不得繼續 dispatch。
cached_github_identity = dict(identity)
cached_github_identity.update({
    'source': 'github', 'ref': 'v0.8.0', 'commit': _commit_a,
    'archive_url': ('https://raw.githubusercontent.com/ashiyasayo/ai-guardrail-kit/'
                    + _commit_a + '/codex/runtime-archives/codex-runtime-harness.tar.gz'),
})
assert m.validate_identity(cached_github_identity) == cached_github_identity
untrusted_cached_identity = dict(cached_github_identity)
untrusted_cached_identity['archive_url'] = (
    'https://raw.githubusercontent.com/attacker/ai-guardrail-kit/' + _commit_a
    + '/codex/runtime-archives/codex-runtime-harness.tar.gz')
try:
    m.validate_identity(untrusted_cached_identity)
except m.ManagerError as e:
    assert e.code == 'E_CACHE_CORRUPT'
else:
    raise AssertionError('cross-repository cached github identity was accepted')

with tempfile.TemporaryDirectory() as td:
    manifest_path = Path(td) / 'manifest.json'
    manifest_path.write_bytes(_manifest_bytes())
    old_codex_home = os.environ.get('CODEX_HOME')
    os.environ['CODEX_HOME'] = str(Path(td) / '.codex-home')
    os.environ.pop('AI_GUARDRAIL_ALLOW_DEVELOPMENT_SOURCE', None)
    os.environ.pop('AI_GUARDRAIL_MANIFEST_PATH', None)
    os.environ.pop('AI_GUARDRAIL_ARCHIVE_DIR', None)
    os.environ.pop('AI_GUARDRAIL_ALLOW_MUTABLE_REF', None)
    try:
        import argparse
        args = argparse.Namespace(project=td, scope='project', mode='harness', ref=None,
                                   source=None, update=False, offline=False, owner=None)
        try:
            m.prepare_selection(args)
        except m.ManagerError as e:
            assert e.code == 'E_USAGE'
        else:
            raise AssertionError('fresh github install without --ref silently trusted the mutable main branch')

        for mutable_ref in ('main', 'v0.8.0'):
            args.ref = mutable_ref
            try:
                m.prepare_selection(args)
            except m.ManagerError as e:
                assert e.code == 'E_USAGE'
            else:
                raise AssertionError('mutable github ref was accepted: ' + mutable_ref)

        os.environ['AI_GUARDRAIL_ALLOW_MUTABLE_REF'] = '1'
        args.ref = 'main'
        try:
            m.prepare_selection(args)
        except m.ManagerError as e:
            assert e.code == 'E_USAGE'
        else:
            raise AssertionError('legacy mutable-ref environment override was accepted')
    finally:
        if old_codex_home is None:
            os.environ.pop('CODEX_HOME', None)
        else:
            os.environ['CODEX_HOME'] = old_codex_home

loader=Path('C:/guardrail/loader/loader.py')
assert m._loader_hook_command('C:/Program Files/Python/python.exe', loader, 'session.start', True) == (
    "$env:AI_GUARDRAIL_LOADER_SLOT = 'session.start'; $env:AI_GUARDRAIL_LOADER = '1'; "
    "& 'C:/Program Files/Python/python.exe' -- '" + str(loader) + "'")
assert m._is_loader_command(
    "$env:AI_GUARDRAIL_LOADER_SLOT = 'session.start'; $env:AI_GUARDRAIL_LOADER = '1'; "
    "& 'C:/Program Files/Python/python.exe' -- '" + str(loader) + "'")
unix_loader = Path('/guardrail/loader/loader.py')
assert m._loader_hook_command('/usr/bin/python3', unix_loader, 'session.start', False) == (
    'AI_GUARDRAIL_LOADER_SLOT=session.start AI_GUARDRAIL_LOADER=1 '
    '/usr/bin/python3 -- ' + shlex.quote(str(unix_loader)))

with tempfile.TemporaryDirectory() as td:
    store=m.RuntimeStore(Path(td)/'.codex'); store.install(identity, archive)
    payload=store.cache_path(digest)/'payload'; (payload/'hooks/dispatch.py').write_bytes(b'tampered')
    try: store.verify_cache(identity)
    except m.ManagerError as e: assert e.code == 'E_CACHE_CORRUPT'
    else: raise AssertionError('tampered payload accepted')
    store.install(identity, archive)
    assert (payload/'hooks/dispatch.py').read_bytes() == b'print("ok")\n'

    # 執行 hook 時 CPython 匯入同目錄模組會在 payload 留下 __pycache__/*.pyc；
    # 這是執行期自然產生的衍生檔，verify_cache 不應把它當成竄改而拒絕。
    pycache_dir = payload / 'hooks' / '__pycache__'
    pycache_dir.mkdir(parents=True)
    (pycache_dir / 'dispatch.cpython-313.pyc').write_bytes(b'not-a-real-pyc')
    (payload / 'hooks' / 'dispatch.cpython-313.pyo').write_bytes(b'not-a-real-pyo')
    assert store.verify_cache(identity) == payload, \
        'stray __pycache__/.pyc/.pyo must not fail runtime cache verification'
    shutil.rmtree(pycache_dir)
    (payload / 'hooks' / 'dispatch.cpython-313.pyo').unlink()

    archive2=bundle(data=b'print("unreferenced")\n'); digest2=hashlib.sha256(archive2).hexdigest()
    identity2=dict(identity); identity2.update({'archive_sha256':digest2, 'archive_size':len(archive2), 'commit':'2'*40, 'runtime_version':'test+2'})
    store.install(identity2, archive2)
    project=Path(td)/'project'; selector=project/'.codex/guardrail/runtime.json'; selector.parent.mkdir(parents=True)
    m._atomic_write(selector, m._json_bytes({'schema_version':1, 'scope':'project', 'mode':'harness', 'identity':identity}))
    m.register_selector(store, selector, 'project', identity)
    old=time.time()-90*86400
    os.utime(store.cache_path(digest2), (old, old))
    preview=m.prune_cache(store, 30, dry_run=True)
    assert digest2 in preview and store.cache_path(digest2).exists()
    removed=m.prune_cache(store, 30, dry_run=False)
    assert digest2 in removed and not store.cache_path(digest2).exists()
    assert store.cache_path(digest).exists()

    captured={}
    class RecordingProcess(m.HookProcess):
        def run(self, python, entrypoint, event, environment):
            captured.update({'python':python, 'entrypoint':entrypoint, 'event':event, 'environment':environment})
            return 0, b'', b''
    old_slot=os.environ.get('AI_GUARDRAIL_LOADER_SLOT')
    os.environ['AI_GUARDRAIL_LOADER_SLOT']='pretool.security'
    os.environ['AI_GUARDRAIL_PYTHON']='should-not-be-used'
    os.environ['AI_GUARDRAIL_MANIFEST_PATH']='should-not-leak'
    os.environ['SHOULD_NOT_LEAK_TOKEN']='secret'
    try:
        assert m.dispatch(json.dumps({'cwd':str(project), 'hook_event_name':'PreToolUse'}).encode(), store, RecordingProcess()) == 0
    finally:
        if old_slot is None: os.environ.pop('AI_GUARDRAIL_LOADER_SLOT', None)
        else: os.environ['AI_GUARDRAIL_LOADER_SLOT']=old_slot
        os.environ.pop('AI_GUARDRAIL_PYTHON', None)
        os.environ.pop('AI_GUARDRAIL_MANIFEST_PATH', None)
        os.environ.pop('SHOULD_NOT_LEAK_TOKEN', None)
    assert captured['python'] == sys.executable
    assert captured['environment']['PYTHONDONTWRITEBYTECODE'] == '1'
    assert captured['environment']['AI_GUARDRAIL_MODE'] == 'harness'
    assert 'AI_GUARDRAIL_MANIFEST_PATH' not in captured['environment']
    assert 'SHOULD_NOT_LEAK_TOKEN' not in captured['environment']

    # 子程序（實際 hook entrypoint）非 0 結束時，dispatch() 的 fail-closed 輸出
    # 必須附上觸發的 slot 名稱，方便使用者判斷是哪一類 hook 出問題，而不是只有
    # 泛用的 "AI Guardrail unavailable (E_HOOK_FAILED)"。
    class FailingProcess(m.HookProcess):
        def run(self, python, entrypoint, event, environment):
            return 1, b'', b'boom'
    old_slot = os.environ.get('AI_GUARDRAIL_LOADER_SLOT')
    os.environ['AI_GUARDRAIL_LOADER_SLOT'] = 'pretool.security'
    captured_stdout = io.BytesIO()
    old_stdout = sys.stdout
    sys.stdout = type('X', (), {'buffer': captured_stdout})()
    try:
        assert m.dispatch(json.dumps({'cwd': str(project), 'hook_event_name': 'PreToolUse'}).encode(), store, FailingProcess()) == 0
    finally:
        sys.stdout = old_stdout
        if old_slot is None: os.environ.pop('AI_GUARDRAIL_LOADER_SLOT', None)
        else: os.environ['AI_GUARDRAIL_LOADER_SLOT'] = old_slot
    failure_output = json.loads(captured_stdout.getvalue())
    failure_reason = failure_output['hookSpecificOutput']['permissionDecisionReason']
    assert 'E_HOOK_FAILED' in failure_reason and 'pretool.security' in failure_reason, failure_reason

# AGK-004: 未登錄於受保護 registry 的 project/local selector，即使指向已快取
# 且完整合法的 runtime，也不得被 resolve_runtime 採用（避免未受信任專案降級
# 使用者原本期待的防護模式）。
with tempfile.TemporaryDirectory() as td:
    store = m.RuntimeStore(Path(td) / '.codex')
    store.install(identity, archive)
    project = Path(td) / 'project'
    selector = project / '.codex/guardrail/runtime.json'
    selector.parent.mkdir(parents=True)
    event = {'cwd': str(project)}

    # 未登錄：直接寫入 selector 檔案，不呼叫 register_selector（模擬攻擊者
    # 提交版本控制的 project selector）。
    m._atomic_write(selector, m._json_bytes(
        {'schema_version': 1, 'scope': 'project', 'mode': 'harness', 'identity': identity}))
    resolved_identity, resolved_payload, _ = m.resolve_runtime(event, store)
    assert resolved_identity is None and resolved_payload is None, \
        'unregistered project selector must not be trusted'

    # 登錄後，同一份 selector 才應被信任並解析成功。
    m.register_selector(store, selector, 'project', identity)
    resolved_identity, resolved_payload, _ = m.resolve_runtime(event, store)
    assert resolved_identity == identity and resolved_payload is not None, \
        'registered project selector must resolve normally'

# fail-closed 輸出形狀必須與觸發它的事件相符：UserPromptSubmit 用
# {"continue": false, "stopReason", "systemMessage"}，不能沿用 PreToolUse 專用
# 的 hookSpecificOutput.permissionDecision（否則 Codex 會回報 "hook returned
# invalid user prompt submit JSON output"，掩蓋原本的 E_CACHE_CORRUPT 根因）。
for event_name, checker in (
    ('SessionStart', lambda o: o['hookSpecificOutput']['hookEventName'] == 'SessionStart' and 'additionalContext' in o['hookSpecificOutput']),
    ('UserPromptSubmit', lambda o: o.get('continue') is False and isinstance(o.get('stopReason'), str) and isinstance(o.get('systemMessage'), str)),
    ('PreToolUse', lambda o: o['hookSpecificOutput']['hookEventName'] == 'PreToolUse' and o['hookSpecificOutput']['permissionDecision'] == 'deny'),
):
    output = json.loads(m._failure_output(event_name, 'E_CACHE_CORRUPT'))
    assert checker(output), (event_name, output)

# loader.py 的更早期 fail-closed 路徑（manager.py 尚無法載入時）必須遵循同樣的
# 事件對應輸出形狀；loader.py 沒有獨立的 scripts/ 副本，不受逐位元組同步測試
# 約束，需要單獨載入驗證。
loader_spec = importlib.util.spec_from_file_location(
    'ai_guardrail_loader', Path(os.environ['ROOT']) / 'codex/plugins/ai-guardrail-loader/hooks/loader.py')
loader_module = importlib.util.module_from_spec(loader_spec)
loader_spec.loader.exec_module(loader_module)


def _run_fail_closed(event_name):
    captured = io.BytesIO()
    old_stdout = sys.stdout
    sys.stdout = type('X', (), {'buffer': captured})()
    try:
        loader_module._fail_closed(json.dumps({'hook_event_name': event_name}).encode())
    finally:
        sys.stdout = old_stdout
    return json.loads(captured.getvalue())


assert _run_fail_closed('SessionStart')['hookSpecificOutput']['additionalContext']
prompt_output = _run_fail_closed('UserPromptSubmit')
assert prompt_output.get('continue') is False and isinstance(prompt_output.get('stopReason'), str) and isinstance(prompt_output.get('systemMessage'), str)
pretool_output = _run_fail_closed('PreToolUse')
assert pretool_output['hookSpecificOutput']['permissionDecision'] == 'deny'
print('PASS: Codex runtime manager archive and payload integrity')
PY
