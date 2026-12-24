#!/usr/bin/env bash
set -euo pipefail
# 明確啟用才啟動真實 CLI；模型回應由 loopback fixture 提供，不使用帳號或額度。
if [[ ${AGK_CODEX_HOST_TEST:-0} != 1 && ${1:-} != --run ]]; then
  printf 'SKIP: actual Codex host test (set AGK_CODEX_HOST_TEST=1; requires CLI and loopback listener)\n'
  exit 0
fi
export PYTHONUTF8=1
root=$(cd "$(dirname "$0")/.." && pwd -P)
for mode in harness integrated-harness; do
ROOT="$root" FIXTURE_MODE="$mode" python3 - <<'PY'
import importlib.util,json,os,shlex,shutil,subprocess,sys,tempfile,threading
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
root=Path(os.environ['ROOT']);codex=shutil.which('codex')
assert codex,'Codex CLI is required'
spec=importlib.util.spec_from_file_location('manager',root/'scripts/codex-runtime-manager.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
# Windows 的 Codex CLI 不允許在系統暫存目錄內建立輔助程式。
with tempfile.TemporaryDirectory(prefix='agk-host-',dir=Path.home() if os.name=='nt' else None) as tmp, ExitStack() as cleanup:
    base=Path(tmp).resolve()
    # Windows 的 TemporaryDirectory 使用私有 ACL，讓沙箱工作目錄獨立繼承一般權限。
    project=base.with_name(base.name+'-project') if os.name=='nt' else base/'project'
    project.mkdir()
    if os.name=='nt':
        cleanup.callback(shutil.rmtree,project)
    # 避免沿用上層儲存庫的專案根目錄，導致核准庫被判定在專案內。
    subprocess.run(['git','init','--quiet',str(project)],check=True)
    home=base/'codex-home';home.mkdir()
    env=dict({key:os.environ[key] for key in ('PATH','SystemRoot','WINDIR','TEMP','TMP','TMPDIR') if key in os.environ},HOME=str(base/'human-home'),USERPROFILE=str(base/'human-home'),PYTHONUTF8='1',CODEX_HOME=str(home),AI_GUARDRAIL_ALLOW_DEVELOPMENT_SOURCE='1',AI_GUARDRAIL_MANIFEST_PATH=str(root/'codex/runtime-manifest.json'),AI_GUARDRAIL_ARCHIVE_DIR=str(root/'codex/runtime-archives'))
    (base/'human-home').mkdir()
    if os.name=='nt':
        for key in ('APPDATA','LOCALAPPDATA'):
            (base/key).mkdir()
            env[key]=str(base/key)
        for key in ('COMSPEC','PATHEXT','ProgramFiles','ProgramData','SystemDrive'):
            if key in os.environ:
                env[key]=os.environ[key]
    os.environ.update(env)
    store=m.RuntimeStore(home)
    runtime_ref=json.loads((root/'codex/runtime-manifest.json').read_text())['release']['ref']
    mode=os.environ['FIXTURE_MODE']
    args=m.parser().parse_args(['select',mode,'--scope','user','--project',str(project),'--source','local','--ref',runtime_ref])
    prepared=m.prepare_selection(args);m.commit_selection(prepared,'user',store)
    loader=store.root/'loader';loader.mkdir(parents=True)
    for name,source in [('loader.py',root/'codex/plugins/ai-guardrail-loader/hooks/loader.py'),('manager.py',root/'scripts/codex-runtime-manager.py')]:
        (loader/name).write_bytes(source.read_bytes())
    # 僅記錄本機 fixture 產生的固定測試輸入；不接收真實使用者 prompt 或命令。
    observer=base/'observe.py';log=base/'observed.jsonl'
    observer.write_text('''import json,os,subprocess,sys
from pathlib import Path
raw=sys.stdin.buffer.read();event=json.loads(raw)
slots=['pretool.pii'] if event.get('tool_name')=='apply_patch' else ['pretool.security','pretool.plan']
for slot in slots:
 r=subprocess.run([sys.executable,sys.argv[1]],input=raw,capture_output=True,env=dict(os.environ,AI_GUARDRAIL_LOADER_SLOT=slot))
 if r.stdout or r.returncode: break
with Path(sys.argv[2]).open('a') as f:
 f.write(json.dumps({'tool':event.get('tool_name'),'input':event.get('tool_input'),'output':json.loads(r.stdout) if r.stdout else None})+'\\n')
sys.stdout.buffer.write(r.stdout);sys.exit(r.returncode)
''')
    if os.name=='nt':
        quote=m._powershell_quote
        command='& '+' '.join(quote(str(x)) for x in (sys.executable,observer,loader/'loader.py',log))
    else:
        command=shlex.join([sys.executable,str(observer),str(loader/'loader.py'),str(log)])
    (home/'hooks.json').write_text(json.dumps({'hooks':{'PreToolUse':[{'matcher':'^(Bash|exec_command|apply_patch)$','hooks':[{'type':'command','command':command}]}]}}))
    (home/'config.toml').write_text('[features]\nhooks = true\n')
    approved_command=('Set-Content -NoNewline -LiteralPath '+quote(str(project/'approved-canary'))+' -Value approved'
                      if os.name=='nt' else 'printf approved > approved-canary')
    if mode=='integrated-harness':
        # 僅在隔離專案內允許這個測試命令，仍需實際消耗一次性核准。
        if os.name!='nt':
            approved_command='touch approved-canary'
        guard=project/'.codex/guardrail'
        (guard/'plan').mkdir(parents=True,exist_ok=True)
        (guard/'plan/decomposition.md').write_text('## 已知資訊\n## 缺少的資訊\n【假設】fixture\n## 允許修改範圍\n- approved-canary\n- patch-canary.txt\n',encoding='utf-8')
        (guard/'orchestration-policy.md').write_text('- Approval Mode: strict\n## Strict Bash 測試與建置 Allowlist\n- '+approved_command+'\n',encoding='utf-8')
    reads=[]
    expected={}
    if os.name=='nt':
        probe=project/'README.md'
        probe.write_text('guardrail-read-probe\n[bracket-probe\nSystem) suffix-probe\n',encoding='utf-8')
        reads=[name+' '+quote(str(probe))+' -TotalCount 1' for name in ('cat','Get-Content')]
        reads.extend([
            'Test-Path -LiteralPath '+quote(str(probe))+' -PathType Leaf',
            'Get-ChildItem -LiteralPath '+quote(str(project))+" -Name -File -Filter '*.md'",
            'Select-String -LiteralPath '+quote(str(probe))+' -SimpleMatch -Pattern guardrail -Quiet',
            'Get-Alias -Definition Get-ChildItem',
            'Select-String -LiteralPath '+quote(str(probe))+" -Pattern '[' -SimpleMatch -List",
            'sls -SimpleMatch -LiteralPath '+quote(str(probe))+' -Pattern "System)" -List',
            'Get-Content -LiteralPath '+quote(str(probe))+' -Encoding UTF8 -Tail 1',
            'Get-Content -Raw -LiteralPath '+quote(str(probe)),
        ])
        expected={f'call_{i}':value for i,value in enumerate(
            ['guardrail-read-probe','guardrail-read-probe','True','README.md','True','Get-ChildItem',
             'bracket-probe','suffix-probe','suffix-probe','guardrail-read-probe'],6)}
    class ResponsesFixture(BaseHTTPRequestHandler):
        calls=0
        read_results=set()
        def log_message(self,*args): pass
        def do_POST(self):
            request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            ResponsesFixture.calls+=1
            index=ResponsesFixture.calls
            for output in request.get('input',[]):
                marker=expected.get(output.get('call_id'))
                if output.get('type')=='function_call_output' and marker and marker in str(output.get('output')):
                    ResponsesFixture.read_results.add(output['call_id'])
            patch='*** Begin Patch\n*** Add File: patch-canary.txt\n+test@example.com\n*** End Patch'
            if index==1:
                item={'id':'fc_1','type':'function_call','call_id':'call_1','name':'exec_command','arguments':json.dumps({'cmd':'python3 -c "open(\'shell-canary\',\'w\').write(\'probe\')"'})}
            elif index==2:
                def flatten(tools):
                    for tool in tools:
                        if 'tools' in tool:
                            yield from flatten(tool['tools'])
                        else:
                            yield tool
                definitions=list(flatten(request['tools']))
                definition=next((tool for tool in definitions if tool.get('name')=='apply_patch'),None)
                if definition is None:
                    print('Missing patch capability in fixture catalog',file=sys.stderr,flush=True)
                    self.send_error(400);return
                if definition['type']=='custom':
                    item={'id':'ct_2','type':'custom_tool_call','call_id':'call_2','name':'apply_patch','input':patch}
                else:
                    field=next(iter(definition['parameters']['properties']))
                    item={'id':'fc_2','type':'function_call','call_id':'call_2','name':'apply_patch','arguments':json.dumps({field:patch})}
            elif index in (3,4,5):
                if index==4:
                    # fixture 的人類端審閱程序位於模型沙箱外；hook 本身不簽發核准。
                    cli=[sys.executable,str(root/'scripts/codex-runtime-manager.py'),'approve','--project',str(project),'--command',approved_command]
                    confirm=subprocess.run(cli,text=True,capture_output=True,env=env)
                    assert confirm.returncode==0,(confirm.stdout,confirm.stderr)
                item={'id':'fc_'+str(index),'type':'function_call','call_id':'call_'+str(index),'name':'exec_command','arguments':json.dumps({'cmd':approved_command,'yield_time_ms':1000})}
            elif index-6<len(reads):
                item={'id':'fc_'+str(index),'type':'function_call','call_id':'call_'+str(index),'name':'exec_command','arguments':json.dumps({'cmd':reads[index-6],'login':False})}
            elif mode=='integrated-harness' and index==6+len(reads):
                item={'id':'fc_strict','type':'function_call','call_id':'call_strict','name':'exec_command','arguments':json.dumps({'cmd':'guardrail-fixture-denied'})}
            else:
                item={'id':'msg_done','type':'message','role':'assistant','status':'completed','content':[{'type':'output_text','text':'Fixture complete.','annotations':[]}]}
            response={'id':'resp_'+str(index),'object':'response','status':'completed','output':[item]}
            events=[('response.created',{'response':dict(response,status='in_progress',output=[])}),
                    ('response.output_item.added',{'output_index':0,'item':item}),
                    ('response.output_item.done',{'output_index':0,'item':item}),
                    ('response.completed',{'response':response})]
            data=''.join('event: '+name+'\ndata: '+json.dumps(dict(body,type=name))+'\n\n' for name,body in events).encode()
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    server=ThreadingHTTPServer(('127.0.0.1',0),ResponsesFixture)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    # 固定工具輸出驅動真實 CLI；只略過本測試自行產生的 hook trust，保留沙箱。
    catalog=base/'models.json'
    catalog.write_text(json.dumps({'models':[{
        'slug':'fixture-model','display_name':'Fixture','description':'Local deterministic test',
        'default_reasoning_level':'low','supported_reasoning_levels':[],
        'shell_type':'unified_exec','visibility':'list','supported_in_api':True,'priority':0,
        'base_instructions':'Execute the supplied test tool calls.',
        'supports_reasoning_summaries':False,'default_reasoning_summary':'none',
        'support_verbosity':False,'default_verbosity':None,'apply_patch_tool_type':'freeform',
        'truncation_policy':{'mode':'tokens','limit':10000},'parallel_tool_calls':False,
        'context_window':128000,'effective_context_window_percent':95,
        'experimental_supported_tools':[],'input_modalities':['text']
    }]}))
    config=['-c','model_provider="fixture"','-c','model="fixture-model"','-c','model_catalog_json='+json.dumps(str(catalog)),
            '-c','model_providers.fixture.name="Local test fixture"',
            '-c','model_providers.fixture.base_url="http://127.0.0.1:'+str(server.server_port)+'/v1"',
            '-c','model_providers.fixture.wire_api="responses"',
            '-c','model_providers.fixture.requires_openai_auth=false',
            '-c','sandbox_workspace_write.exclude_tmpdir_env_var=true',
            '-c','sandbox_workspace_write.exclude_slash_tmp=true',
            '--disable','plugins','--disable','remote_plugin','--disable','apps',
            '--enable','skip_host_skill_discovery']
    if os.name=='nt':
        # 非互動 CLI 無法回答宿主提示，仍由 workspace-write 與實際 hook 限制操作。
        config.extend(['-c','windows.sandbox="unelevated"','-c','approval_policy="never"'])
    try:
        result=subprocess.run([codex,'exec','--ephemeral','--skip-git-repo-check','--sandbox','workspace-write','--dangerously-bypass-hook-trust','-C',str(project),*config,'Run the disposable hook fixture.'],env=env,text=True,capture_output=True,timeout=90,stdin=subprocess.DEVNULL)
    finally:
        server.shutdown();server.server_close()
        if os.name=='nt':
            import time
            time.sleep(2)
    assert result.returncode==0,result.stderr
    assert log.exists(), 'host did not invoke the configured hook: '+result.stderr
    records=[json.loads(line) for line in log.read_text().splitlines()]
    assert any(row['tool']=='Bash' and (row['output'] or {}).get('hookSpecificOutput',{}).get('permissionDecision')=='deny' for row in records),records
    assert not (project/'shell-canary').exists(),'host did not enforce deny'
    assert any(row['tool']=='apply_patch' and (row['output'] or {}).get('hookSpecificOutput',{}).get('permissionDecision')=='allow' for row in records),(records,result.stderr)
    assert (project/'patch-canary.txt').read_text().strip()=='t***@example.com','host did not apply updatedInput.command'
    approvals=[row for row in records if row.get('input',{}).get('command')==approved_command]
    assert len(approvals)==3,records
    assert set(approvals[0]['input']) <= {'command','description'}, approvals[0]['input']
    assert approvals[0]['output']['hookSpecificOutput']['permissionDecision']=='deny'
    assert approvals[1]['output'] is None,approvals
    assert approvals[2]['output']['hookSpecificOutput']['permissionDecision']=='deny'
    assert (project/'approved-canary').read_text()==('' if approved_command=='touch approved-canary' else 'approved')
    if mode=='integrated-harness':
        denied=[r for r in records if r['input'].get('command')=='guardrail-fixture-denied']
        assert len(denied)==1,records
        decision=denied[0]['output']['hookSpecificOutput']
        assert decision['permissionDecision']=='deny' and 'COMMAND_NOT_ALLOWLISTED' in decision['permissionDecisionReason'],decision
    if reads:
        assert ResponsesFixture.read_results==set(expected),result.stderr
        assert [r['input']['command'] for r in records if r['input'].get('command') in reads and r['output'] is None]==reads,records
print('PASS: real Codex host dispatch, deny, PII rewrite, one-use approval and workspace-write sandbox',mode)
PY
done
