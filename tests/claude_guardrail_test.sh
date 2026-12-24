#!/usr/bin/env bash
set -euo pipefail
# Windows（Git Bash）環境通常只有 python 而沒有可用的 python3，實際探測後回退
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
# Windows 預設編碼為 cp950，強制 Python 使用 UTF-8 避免中文讀寫失敗
export PYTHONUTF8=${PYTHONUTF8:-1}

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$ROOT" python3 - <<'PY'
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple, Optional

root = Path(os.environ["ROOT"])
fixtures = root / "tests/fixtures/claude"


class RunResult(NamedTuple):
    status: int
    decision: Optional[str]
    reason: Optional[str]
    stdout: str
    stderr: str


def fixture(name):
    return json.loads((fixtures / name).read_text())


def event(project, tool="Write", tool_input=None):
    return {
        "cwd": str(project),
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": tool_input or {"file_path": "src/app.py", "content": "x"},
    }


def run(hook, data, project, home=None):
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = str(project)
    if home is not None:
        env["HOME"] = str(home)
    proc = subprocess.run(
        [sys.executable, str(hook)], input=json.dumps(data), text=True,
        capture_output=True, env=env,
    )
    output = json.loads(proc.stdout) if proc.stdout.strip() else None
    specific = output["hookSpecificOutput"] if output else None
    decision = specific["permissionDecision"] if specific else None
    reason = specific["permissionDecisionReason"] if specific else None
    return RunResult(proc.returncode, decision, reason, proc.stdout, proc.stderr)


def normalize(result):
    status, decision, reason, stdout, stderr = result
    if reason is not None:
        # 開發版用相對路徑、封裝版用動態絕對路徑，兩者實際指令不同但等價；
        # 比對前抹除路徑差異，只留 approve_plan.py 呼叫本身。
        reason = re.sub(
            r'python3\s+"?[^`]*approve_plan\.py"?',
            "python3 approve_plan.py",
            reason,
        )
    return status, decision, reason, stdout, stderr


def assert_pair(legacy, packaged, data, project, home=None):
    old = run(legacy, data, project, home=home)
    new = run(packaged, data, project, home=home)
    assert normalize(old)[:3] == normalize(new)[:3], (
        legacy, packaged, old[:3], new[:3]
    )
    assert old.stderr == new.stderr, (old.stderr, new.stderr)
    return old


def assert_denied(result, reason_contains):
    """驗證 deny 決策，並要求原因含指定片段。

    只比對 deny 會讓任何無關原因造成的普遍性攔截（例如 cwd 解析失敗）
    也滿足斷言，即使受測關卡完全失效仍是綠燈；故 reason 為必填。
    """
    assert result[0] == 2 or result[1] == "deny", result
    # 攔截原因可能來自 JSON 的 permissionDecisionReason，或 exit code 2 的 stderr
    # 回饋（harness 版 plan_gate 走後者），兩處都要納入比對。
    detail = (result.reason or "") + result.stderr
    assert reason_contains in detail, (reason_contains, result)


def assert_allowed(result):
    assert result.status == 0 and result.decision != "deny", result


# Guard the test harness itself: a hook process that crashes without emitting a
# deny decision is not an allowed operation.
try:
    assert_allowed(RunResult(2, None, None, "", "hook failed"))
except AssertionError:
    pass
else:
    raise AssertionError("assert_allowed accepted a non-zero hook exit")


with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project with spaces"
    (project / ".claude/plan").mkdir(parents=True)

    legacy_dg = root / "decomposition-gate/.claude/hooks/decomposition_gate.py"
    packaged_dg = root / "claude/plugins/decomposition-gate/hooks/decomposition_gate.py"
    assert_denied(
        assert_pair(legacy_dg, packaged_dg, event(project), project),
        "找不到拆解產出物",
    )
    # PowerShell 不解析寫入意圖，一律視為寫入（fail closed）
    powershell = event(project, tool="PowerShell", tool_input={"command": "Get-ChildItem"})
    for fragment in ("找不到拆解產出物", "powershell-tool"):
        assert_denied(assert_pair(legacy_dg, packaged_dg, powershell, project), fragment)
    plan = project / ".claude/plan/decomposition.md"
    plan.write_text("## 已知資訊\n## 缺少的資訊\n")
    assert_denied(
        assert_pair(legacy_dg, packaged_dg, event(project), project),
        "拆解產出物不完整",
    )
    plan.write_text("## 已知資訊\n## 缺少的資訊\n【假設】none\n")
    assert_allowed(assert_pair(legacy_dg, packaged_dg, event(project), project))
    assert_allowed(assert_pair(legacy_dg, packaged_dg, powershell, project))
    # 拆解完成後，PowerShell 仍不得自建逃生口
    bypass = event(project, tool="PowerShell", tool_input={
        "command": "New-Item .claude/plan/.gate_disabled",
    })
    assert_denied(assert_pair(legacy_dg, packaged_dg, bypass, project), ".gate_disabled")
    # 註冊契約：DG 兩份設定與 SDG plugin 的 PreToolUse matcher 都須涵蓋 PowerShell
    for relative in (
        "decomposition-gate/.claude/settings.json",
        "claude/plugins/decomposition-gate/hooks/hooks.json",
        "claude/plugins/sensitive-data-guard/hooks/hooks.json",
    ):
        groups = json.loads((root / relative).read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        assert any("PowerShell" in group.get("matcher", "").split("|") for group in groups), relative

    # 兩種模式此時的攔截原因不同：harness 缺核准旗標，integrated-harness 另要求
    # 拆解含 `## 允許修改範圍` 標記（此處尚未加入），故分別比對各自的原因。
    plan_gate_reasons = {
        "harness": "本操作屬寫入性行為",
        "integrated-harness": "拆解文件缺少必要標記：## 允許修改範圍",
    }
    for mode in ("harness", "integrated-harness"):
        legacy = root / mode / ".claude/hooks"
        packaged = root / "claude/plugins" / mode / "hooks"
        assert_denied(assert_pair(
            legacy / "plan_gate.py", packaged / "plan_gate.py", event(project), project
        ), plan_gate_reasons[mode])
        allow = fixture("allow.json")
        allow["cwd"] = str(project)
        assert_allowed(assert_pair(
            legacy / "block_dangerous_commands.py",
            packaged / "block_dangerous_commands.py", allow, project,
        ))
        assert_allowed(assert_pair(
            legacy / "block_secrets.py", packaged / "block_secrets.py", allow, project,
        ))
        dangerous = fixture("dangerous-command.json")
        dangerous["cwd"] = str(project)
        assert_denied(assert_pair(
            legacy / "block_dangerous_commands.py",
            packaged / "block_dangerous_commands.py", dangerous, project,
        ), "危險指令攔截：")
        secret = fixture("secret-write.json")
        secret["cwd"] = str(project)
        result = assert_pair(
            legacy / "block_secrets.py", packaged / "block_secrets.py", secret, project
        )
        assert_denied(result, "憑證攔截：")
        for hook in (legacy / "block_secrets.py", packaged / "block_secrets.py"):
            raw = run(hook, secret, project)
            assert "AKIA1234567890ABCDEF" not in raw.stdout, (hook, raw.stdout)
            assert "AKIA1234567890ABCDEF" not in raw.stderr, (hook, raw.stderr)

    # harness plan_gate.py 補強：阻擋換行注入與未來時間戳 .plan_approved
    harness_gates = (root / "harness/.claude/hooks/plan_gate.py", root / "claude/plugins/harness/hooks/plan_gate.py")
    assert_denied(assert_pair(
        *harness_gates, event(project, tool="Bash", tool_input={"command": "ls .\nrm -rf x"}), project
    ), "本操作屬寫入性行為")
    harness_flag = project / ".claude/.plan_approved"
    harness_flag.write_text("approved")
    future_ts = time.time() + 3600
    os.utime(harness_flag, (future_ts, future_ts))
    assert_denied(assert_pair(*harness_gates, event(project), project), "本操作屬寫入性行為")
    harness_flag.unlink()

    integrated_legacy = root / "integrated-harness/.claude/hooks"
    integrated_packaged = root / "claude/plugins/integrated-harness/hooks"
    policy = project / ".claude/orchestration-policy.md"
    shutil.copy(root / "integrated-harness/.claude/orchestration-policy.md", policy)
    plan.write_text(
        "## 已知資訊\n## 缺少的資訊\n【假設】none\n"
        "## 允許修改範圍\n- `src/` — 應用程式\n"
    )
    strict = assert_pair(
        integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py",
        event(project), project,
    )
    assert_denied(strict, "尚未取得人類核准")
    for gate in (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py"):
        denial = run(gate, event(project), project)
        assert "--project-dir" in (denial.reason or ""), denial
        assert str(project.resolve()) in (denial.reason or ""), denial

    # 顯式的專案根目錄必須優先於人類終端的 cwd 與繼承環境變數。
    approval = project / ".claude/.plan_approved"
    elsewhere = Path(td) / "human-shell"
    elsewhere.mkdir()
    for approve in (
        integrated_legacy / "approve_plan.py",
        integrated_packaged / "approve_plan.py",
    ):
        approval.unlink(missing_ok=True)
        approve_env = os.environ.copy()
        approve_env["CLAUDE_PROJECT_DIR"] = str(elsewhere)
        proc = subprocess.run(
            [sys.executable, str(approve), "--project-dir", str(project.resolve())],
            cwd=elsewhere, env=approve_env, text=True, capture_output=True,
        )
        assert proc.returncode == 0, (approve, proc.stdout, proc.stderr)
        assert approval.is_file(), (approve, approval)

    # 保留舊用法：在專案根目錄執行時，可不傳 --project-dir。
    approval.unlink(missing_ok=True)
    fallback_env = os.environ.copy()
    fallback_env.pop("CLAUDE_PROJECT_DIR", None)
    fallback = subprocess.run(
        [sys.executable, str(integrated_legacy / "approve_plan.py")],
        cwd=project, env=fallback_env, text=True, capture_output=True,
    )
    assert fallback.returncode == 0 and approval.is_file(), (
        fallback.stdout, fallback.stderr, approval,
    )

    digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    approval.write_text(json.dumps({"approved_at": time.time(), "plan_sha256": digest}))
    assert_allowed(assert_pair(
        integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py",
        event(project), project,
    ))
    # 變動後的計畫必須仍然合法，否則會攔在「範圍格式錯誤」而驗不到 SHA-256 比對
    plan.write_text(plan.read_text() + "- `docs/`\n")
    stale = assert_pair(
        integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py",
        event(project), project,
    )
    assert_denied(stale, "拆解文件與核准版本不一致")
    policy.write_text(policy.read_text().replace("- Approval Mode: strict", "- Approval Mode: light", 1))
    assert_allowed(assert_pair(
        integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py",
        event(project), project,
    ))

    # .claude 管理目錄的 Bash 保護只比對完整路徑段：前綴相同的其他名稱
    # （Claude Security 固定使用的 .claude-security-run）不得被誤攔。
    def bash(command):
        return assert_pair(
            integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py",
            event(project, tool="Bash", tool_input={"command": command}), project,
        )

    assert_allowed(bash("mkdir -p CLAUDE-SECURITY-20261016-013818/.claude-security-run"))
    for command in (
        "mkdir .claude/x",
        "rm .claude*",
        "echo x > .claude.json",
        "touch .claude",
    ):
        assert_denied(bash(command), ".claude 管理檔")

# 個人層級政策檔 fallback：專案檔不存在時讀取 ~/.claude/orchestration-policy.md
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    (home / ".claude").mkdir(parents=True)
    plan = project / ".claude/plan/decomposition.md"
    plan.write_text(
        "## 已知資訊\n## 缺少的資訊\n【假設】none\n"
        "## 允許修改範圍\n- `src/`\n"
    )
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text()

    # 兩處皆無政策檔：改用內附範本，仍為 strict，範本 allowlist 外的一般 Bash 攔截（防退化）
    bash_event = event(project, tool="Bash", tool_input={"command": "echo hi"})
    assert_denied(
        assert_pair(*gates, bash_event, project, home=home),
        "strict 模式禁止一般 Bash",
    )

    # 僅個人層級政策檔（standard）：免核准放行範圍內寫入
    personal = home / ".claude/orchestration-policy.md"
    personal.write_text(template.replace("- Approval Mode: strict", "- Approval Mode: standard", 1))
    assert_allowed(assert_pair(*gates, event(project), project, home=home))

    # 模型修改個人政策檔：以政策檔保護理由攔截
    protect = assert_pair(
        *gates,
        event(project, tool_input={"file_path": str(personal), "content": "x"}),
        project, home=home,
    )
    assert_denied(protect, "編排政策檔只能由人類修改")

    # 專案政策檔永遠優先：專案 strict 蓋過個人 standard，仍要求人工核准
    (project / ".claude/orchestration-policy.md").write_text(template)
    assert_denied(
        assert_pair(*gates, event(project), project, home=home),
        "尚未取得人類核准",
    )

    # 範本 allowlist 於 strict 模式可用（回歸：範本必須能被解析器接受）
    digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    (project / ".claude/.plan_approved").write_text(
        json.dumps({"approved_at": time.time(), "plan_sha256": digest})
    )
    allowed_bash = event(
        project, tool="Bash",
        tool_input={"command": "bash tests/claude_guard_test.sh"},
    )
    assert_allowed(assert_pair(*gates, allowed_bash, project, home=home))

    # allowlist 未列 git 指令時，git commit 維持一般 Bash 攔截（防退化）
    assert_denied(
        assert_pair(*gates, event(project, tool="Bash", tool_input={"command": "git commit -m x"}),
                    project, home=home),
        "strict 模式禁止一般 Bash",
    )

# 隨附技能可在拆解文件建立前載入（brainstorming 等技能本來就是用來產出拆解），
# 其他技能與其他工具不得藉此繞過計畫閘門。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    home.mkdir()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    bundled_skills = sorted(
        path.name for path in (root / "shared/skills").iterdir() if path.is_dir()
    )
    assert len(bundled_skills) == 5, bundled_skills

    def skill_event(tool_input, tool="Skill"):
        return event(project, tool=tool, tool_input=tool_input)

    for name in bundled_skills:
        for skill_name in (name, f"integrated-harness:{name}"):
            assert_allowed(
                assert_pair(*gates, skill_event({"skill": skill_name}), project, home=home)
            )

    for tool_input in (
        {"skill": "some-other-skill"},
        {"skill": "superpowers:brainstorming"},
        {"skill": "integrated-harness:some-other-skill"},
        {"skill": "x:integrated-harness:brainstorming"},
        {"skill": ["brainstorming"]},
        {"args": "brainstorming"},
    ):
        assert_denied(
            assert_pair(*gates, skill_event(tool_input), project, home=home),
            "找不到拆解文件",
        )

    # 只有 Skill 工具適用此放行；其他工具帶同名欄位仍須通過計畫
    assert_denied(
        assert_pair(*gates, skill_event({"skill": "brainstorming"}, tool="Agent"),
                    project, home=home),
        "找不到拆解文件",
    )

    # 閘門內的固定名單必須與 shared/skills 一致，避免新增技能後漂移
    for gate in gates:
        listed = re.search(r"BUNDLED_SKILLS = \{(.*?)\}", gate.read_text(encoding="utf-8"), re.S)
        assert listed, gate
        assert sorted(re.findall(r'"([^"]+)"', listed.group(1))) == bundled_skills, gate

# 政策檔「計畫前可載入技能 Allowlist」：人類列入的技能可在拆解文件建立前載入。
# 只放行 Skill 工具、採完整名稱精確比對；任一項格式不合格時整份清單失效（fail closed）。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    home.mkdir()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text(encoding="utf-8")
    skill_header = "## 計畫前可載入技能 Allowlist\n"
    assert skill_header in template, "範本缺少計畫前可載入技能 Allowlist 區段"
    assert "- `claude-security:claude-security`\n" in template
    assert "- `claude:security`\n" in template
    assert "- `codex:security`\n" in template
    policy = project / ".claude/orchestration-policy.md"
    listed = {"skill": "claude-security:claude-security"}

    def skill_check(tool_input, tool="Skill"):
        return assert_pair(
            *gates, event(project, tool=tool, tool_input=tool_input), project, home=home
        )

    policy.write_text(template, encoding="utf-8")
    assert_allowed(skill_check(listed))
    assert_allowed(skill_check({"skill": "claude:security"}))
    assert_allowed(skill_check({"skill": "codex:security"}))
    assert_allowed(skill_check({"command": "rg -n 'eval|exec' ."}, tool="Bash"))
    assert_allowed(skill_check({"command": "nl -ba a.py | sed -n '1,50p'"}, tool="Bash"))
    assert_denied(skill_check({"command": "rg x | tee out"}, tool="Bash"), "strict 模式禁止一般 Bash")
    assert_denied(skill_check({"command": "sed -n '1w out' a"}, tool="Bash"), "strict 模式禁止一般 Bash")
    for tool_input in (
        {"skill": "claude-security"},
        {"skill": "claude-security:scan"},
        {"skill": "x:claude-security:claude-security"},
        {"skill": ["claude-security:claude-security"]},
        {"args": "claude-security:claude-security"},
    ):
        assert_denied(skill_check(tool_input), "找不到拆解文件")
    # 清單只解除 Skill 載入；其他工具帶同名欄位仍須通過計畫
    assert_denied(skill_check(listed, tool="Agent"), "找不到拆解文件")

    # 人類自行加入的技能同樣生效
    policy.write_text(
        template.replace(skill_header, skill_header + "- `my-plugin:my-skill`\n", 1),
        encoding="utf-8",
    )
    assert_allowed(skill_check({"skill": "my-plugin:my-skill"}))

    # 區段不存在：視為空清單（既有政策檔相容），隨附技能不受影響
    start = template.index(skill_header)
    end = template.index("\n## ", start + len(skill_header))
    policy.write_text(template[:start] + template[end + 1:], encoding="utf-8")
    assert_denied(skill_check(listed), "找不到拆解文件")
    assert_allowed(skill_check({"skill": "brainstorming"}))

    # 任一項格式不合格：整份清單失效，原本合法的項目也不放行
    for bad in ("- `*`\n", "- `a b`\n", "- `x;rm`\n", "- plain-text\n"):
        policy.write_text(template.replace(skill_header, skill_header + bad, 1), encoding="utf-8")
        assert_denied(skill_check(listed), "找不到拆解文件")

# 專案與個人層級皆無政策檔：唯讀改用 hook 上一層目錄的內附範本（仍為 strict），
# 不寫入任何檔案；個人層級檔存在時仍優先，專案檔存在但無法讀取時不 fallback。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    (home / ".claude").mkdir(parents=True)
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    policy = project / ".claude/orchestration-policy.md"
    listed = {"skill": "claude-security:claude-security"}

    def check_event(tool, tool_input):
        return assert_pair(
            *gates, event(project, tool=tool, tool_input=tool_input), project, home=home
        )

    # 範本 allowlist 生效：測試入口不再因缺 allowlist 被拒，而是進入計畫閘門
    assert_denied(check_event("Bash", {"command": "bash tests/run_all.sh"}), "找不到拆解文件")
    assert_allowed(check_event("Skill", listed))
    assert not policy.exists(), "fallback 不得在專案內建立政策檔"

    # 內附範本同樣受政策檔保護，避免模型改寫範本來放寬模式
    for gate, bundled in (
        (integrated_legacy / "plan_gate.py", root / "integrated-harness/.claude/orchestration-policy.md"),
        (integrated_packaged / "plan_gate.py", root / "claude/plugins/integrated-harness/orchestration-policy.md"),
    ):
        for tool in ("Write", "Edit"):
            denial = run(
                gate,
                event(project, tool=tool, tool_input={"file_path": str(bundled), "content": "x"}),
                project, home=home,
            )
            assert_denied(denial, "編排政策檔只能由人類修改")

    # 個人層級檔優先於內附範本：個人檔沒有技能清單時不放行
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text(encoding="utf-8")
    skill_header = "## 計畫前可載入技能 Allowlist\n"
    start = template.index(skill_header)
    end = template.index("\n## ", start + len(skill_header))
    personal = home / ".claude/orchestration-policy.md"
    personal.write_text(template[:start] + template[end + 1:], encoding="utf-8")
    assert_denied(check_event("Skill", listed), "找不到拆解文件")
    personal.unlink()

    # 專案政策檔存在但無法讀取：維持 fail closed，不改用內附範本
    policy.mkdir()
    assert_denied(
        check_event("Bash", {"command": "bash tests/run_all.sh"}),
        "無法讀取 strict Bash allowlist",
    )
    assert_denied(check_event("Skill", listed), "找不到拆解文件")

# strict 模式且人類將 git add／git commit 加入 allowlist 時，套用 git 專屬規則：
# 只放行範圍內路徑與 -m 訊息，並允許 git add 範圍內位於 .claude/ 底下的檔案。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    home.mkdir()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text()
    git_policy = template.replace("- `npm run build`\n", "- `npm run build`\n- `git add`\n- `git commit`\n", 1)
    assert git_policy != template
    (project / ".claude/orchestration-policy.md").write_text(git_policy)
    plan = project / ".claude/plan/decomposition.md"
    plan.write_text(
        "## 已知資訊\n## 缺少的資訊\n【假設】none\n"
        "## 允許修改範圍\n- `src/`\n- `pkg/.claude/skills/demo/SKILL.md`\n"
    )
    digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    (project / ".claude/.plan_approved").write_text(
        json.dumps({"approved_at": time.time(), "plan_sha256": digest})
    )

    def git(command):
        return assert_pair(
            *gates, event(project, tool="Bash", tool_input={"command": command}), project, home=home,
        )

    for command in (
        "git add src/app.py",
        "git add -- src/app.py src/lib/",
        "git add pkg/.claude/skills/demo/SKILL.md",
        "git commit -m feat",
        'git commit -m "docs: mention .claude skills" --message "second paragraph"',
        "git commit --message=fix",
    ):
        assert_allowed(git(command))

    for command in (
        "git add -A",
        "git add --all",
        "git add -u src/app.py",
        "git add -f src/app.py",
        "git add .",
        "git add pkg/",
        "git add pkg/.claude/other.md",
        "git add docs/readme.md",
        "git add :/",
        "git add /etc/passwd",
        "git add ../outside.txt",
        "git add",
        "git commit --amend -m x",
        "git commit --no-verify -m x",
        "git commit -n -m x",
        "git commit -a -m x",
        "git commit --all -m x",
        "git commit -mx",
        "git commit -m x src/app.py",
        "git commit -m",
        "git commit",
    ):
        assert_denied(git(command), "git 規則：")

    # 核准旗標保護在 git 規則之前，不得因 git 豁免而放寬
    assert_denied(git("git add .claude/.plan_approved"), "核准旗標只能由人類")

    # git 規則不取代計畫核准：計畫變動後即使指令合法也須重新核准
    plan.write_text(plan.read_text() + "- `docs/`\n")
    assert_denied(git("git add src/app.py"), "拆解文件與核准版本不一致")

    # standard 模式維持原本的 .claude 管理目錄攔截
    (project / ".claude/orchestration-policy.md").write_text(
        git_policy.replace("- Approval Mode: strict", "- Approval Mode: standard", 1)
    )
    assert_denied(git("git add pkg/.claude/skills/demo/SKILL.md"), ".claude 管理檔")

# 「允許修改範圍」段落遇到任何 Markdown 標題（含 ### 子標題）即結束：
# 子標題之前的路徑仍有效，之後的路徑不計入範圍（只會更嚴格，不會整份失效）。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    home.mkdir()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text(encoding="utf-8")
    (project / ".claude/orchestration-policy.md").write_text(
        template.replace("- Approval Mode: strict", "- Approval Mode: standard", 1), encoding="utf-8"
    )
    plan = project / ".claude/plan/decomposition.md"

    def write_check(path):
        return assert_pair(
            *gates, event(project, tool_input={"file_path": path, "content": "x"}), project, home=home
        )

    for subheading in ("### 修訂（CI 回饋後補充）", "#### 備註", "# 附錄"):
        plan.write_text(
            "## 已知資訊\n## 缺少的資訊\n【假設】none\n"
            "## 允許修改範圍\n- `src/`\n\n"
            f"{subheading}\n說明文字不是清單項目\n- `docs/`\n\n"
            "## 執行計畫\n- 不是範圍\n",
            encoding="utf-8",
        )
        assert_allowed(write_check("src/app.py"))
        assert_denied(write_check("docs/readme.md"), "目標不在計畫允許修改範圍")

    # 子標題之前沒有任何路徑：仍視為範圍為空
    plan.write_text(
        "## 已知資訊\n## 缺少的資訊\n【假設】none\n"
        "## 允許修改範圍\n### 修訂\n- `src/`\n",
        encoding="utf-8",
    )
    assert_denied(write_check("src/app.py"), "允許修改範圍至少需要一個路徑")

# 政策檔「計畫前可用唯讀 MCP 工具 Allowlist」：人類逐項列入的 MCP 工具可在拆解前呼叫。
# 只接受完整 mcp__<server>__<tool> 名稱、精確比對；任一項格式不合格時整份清單失效。
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    home = Path(td) / "home"
    home.mkdir()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    mcp_header = "## 計畫前可用唯讀 MCP 工具 Allowlist\n"
    for template_path in (
        root / "integrated-harness/.claude/orchestration-policy.md",
        root / "claude/plugins/integrated-harness/orchestration-policy.md",
    ):
        content = template_path.read_text(encoding="utf-8")
        assert mcp_header in content, template_path
        # 範本不預先放行任何第三方 MCP 工具
        start = content.index(mcp_header) + len(mcp_header)
        end = content.find("\n## ", start)
        section = content[start:] if end < 0 else content[start:end]
        assert "- `mcp__" not in section, template_path
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text(encoding="utf-8")
    policy = project / ".claude/orchestration-policy.md"
    listed = "mcp__codebase-memory-mcp__search_graph"

    def mcp_check(tool, tool_input=None):
        return assert_pair(
            *gates, event(project, tool=tool, tool_input=tool_input or {"query": "x"}), project, home=home
        )

    # 範本預設（空清單）：MCP 工具仍須通過計畫
    policy.write_text(template, encoding="utf-8")
    assert_denied(mcp_check(listed), "找不到拆解文件")

    policy.write_text(
        template.replace(
            mcp_header,
            mcp_header + f"- `{listed}`\n- `mcp__plugin_demo_server__get_item`\n",
            1,
        ),
        encoding="utf-8",
    )
    assert_allowed(mcp_check(listed))
    assert_allowed(mcp_check("mcp__plugin_demo_server__get_item"))
    for tool in (
        "mcp__codebase-memory-mcp__index_repository",
        "mcp__codebase-memory-mcp__search_graph_extra",
        "mcp__other__search_graph",
        "search_graph",
    ):
        assert_denied(mcp_check(tool), "找不到拆解文件")
    # 清單只比對工具名稱，不能藉此放行寫入工具或 Bash
    assert_denied(
        mcp_check("Write", {"file_path": "src/app.py", "content": "x"}), "找不到拆解文件"
    )
    assert_denied(mcp_check("Bash", {"command": listed}), "strict 模式禁止一般 Bash")

    # 區段不存在：視為空清單
    start = template.index(mcp_header)
    end = template.find("\n## ", start + len(mcp_header))
    stripped = template[:start] + (template[end + 1:] if end >= 0 else "")
    policy.write_text(stripped, encoding="utf-8")
    assert_denied(mcp_check(listed), "找不到拆解文件")

    # 任一項格式不合格：整份清單失效，原本合法的項目也不放行
    for bad in (
        "- `mcp__codebase-memory-mcp__*`\n",
        "- `Write`\n",
        "- `Bash`\n",
        "- `mcp__a b__c`\n",
        "- `mcp__only`\n",
        "- `mcp__x__y;rm`\n",
        "- plain-text\n",
    ):
        policy.write_text(
            template.replace(mcp_header, mcp_header + f"- `{listed}`\n" + bad, 1), encoding="utf-8"
        )
        assert_denied(mcp_check(listed), "找不到拆解文件")

    # 計畫前技能清單與 MCP 清單互不影響：技能名稱列在 MCP 區段不會放行 Skill
    policy.write_text(
        template.replace(mcp_header, mcp_header + f"- `{listed}`\n", 1), encoding="utf-8"
    )
    assert_denied(mcp_check("Skill", {"skill": listed}), "找不到拆解文件")

# 政策檔「受信任外掛流程 Allowlist」：人類開啟後，只放行 Claude Security 完整掃描的固定命令。
# 只略過 .claude 路徑段與 strict allowlist 兩項檢查，計畫、範圍與人工核准仍然有效。
with tempfile.TemporaryDirectory() as td:
    # 解析成真實路徑，避免 macOS /var 或 Windows 8.3 短檔名讓測試與閘門的路徑不一致
    base = Path(os.path.realpath(td))
    project = base / "project with spaces"
    (project / ".claude/plan").mkdir(parents=True)
    (project / "src/api").mkdir(parents=True)
    (project / "lib").mkdir()
    home = base / "home"
    marketplace = home / ".claude/plugins/cache/claude-plugins-official"
    script_names = ("write_scan_meta.py", "keep-waiting.sh", "save_result.py", "render_report.py")
    for plugin_root in (
        marketplace / "claude-security/0.13.1",
        marketplace / "claude-security/dev",
        marketplace / "other-plugin/0.13.1",
        home / ".claude/plugins/cache/other-market/claude-security/0.13.1",
        project / "claude-security/0.13.1",
    ):
        (plugin_root / "scripts").mkdir(parents=True)
        for script_name in script_names + ("triage.py", "patch_artifacts.py"):
            (plugin_root / "scripts" / script_name).write_text("", encoding="utf-8")
    scripts = (marketplace / "claude-security/0.13.1/scripts").as_posix()
    gates = (integrated_legacy / "plan_gate.py", integrated_packaged / "plan_gate.py")
    policy = project / ".claude/orchestration-policy.md"
    plan = project / ".claude/plan/decomposition.md"
    approval = project / ".claude/.plan_approved"

    workflow_header = "## 受信任外掛流程 Allowlist\n"
    workflow_item = "- `claude-security:scan`\n"
    for template_path in (
        root / "integrated-harness/.claude/orchestration-policy.md",
        root / "claude/plugins/integrated-harness/orchestration-policy.md",
    ):
        content = template_path.read_text(encoding="utf-8")
        assert workflow_header in content, template_path
        # 範本必須預設關閉，由人類自行開啟
        start = content.index(workflow_header) + len(workflow_header)
        assert not content[start:content.index("\n## ", start)].strip(), template_path
    template = (root / "integrated-harness/.claude/orchestration-policy.md").read_text(encoding="utf-8")
    template = template.replace(workflow_header, "")

    def set_policy(mode, section):
        content = template.replace("- Approval Mode: strict", f"- Approval Mode: {mode}", 1)
        policy.write_text(content + "\n" + section, encoding="utf-8")

    report_name = "CLAUDE-SECURITY-20261223-010203"
    report = f"{project.as_posix()}/{report_name}"
    run_dir = f"{report}/.claude-security-run"
    result_file = f"{base.as_posix()}/tasks/result.output"
    date_command = "date -u +%Y%m%d-%H%M%S"
    mkdir_command = f"mkdir -p {report_name}/.claude-security-run"
    meta = f'python3 "{scripts}/write_scan_meta.py"'
    meta_command = f'{meta} "{run_dir}" "{project.as_posix()}" --mode scan --effort low'
    wait_command = f'bash "{scripts}/keep-waiting.sh" 30'
    save_command = f'python3 "{scripts}/save_result.py" "{result_file}" "{run_dir}"'
    render_command = f'python3 "{scripts}/render_report.py" "{run_dir}" --products-dir "{report}"'
    script_commands = (meta_command, wait_command, save_command, render_command)

    def write_plan(scope):
        plan.write_text(
            "## 已知資訊\n## 缺少的資訊\n【假設】none\n## 允許修改範圍\n" + scope, encoding="utf-8"
        )

    def approve(age=0):
        digest = hashlib.sha256(plan.read_bytes()).hexdigest()
        approval.write_text(json.dumps({"approved_at": time.time() - age, "plan_sha256": digest}))

    def scan(command, cwd=None):
        data = event(project, tool="Bash", tool_input={"command": command})
        if cwd is not None:
            data["cwd"] = str(cwd)
        return assert_pair(*gates, data, project, home=home)

    enabled = workflow_header + "\n" + workflow_item
    good_scope = f"- `{report_name}/`\n"
    write_plan(good_scope)
    approve()

    # 未開啟、空區段或任一項不合格：與沒有此功能時相同
    for section in (
        "",
        workflow_header,
        enabled + "- `claude-security:triage`\n",
        enabled + "- `*`\n",
        enabled + "- plain-text\n",
    ):
        set_policy("strict", section)
        for command in (date_command, mkdir_command):
            assert_denied(scan(command), "strict 模式禁止一般 Bash")
        for command in script_commands:
            assert_denied(scan(command), ".claude 管理檔")
        set_policy("standard", section)
        for command in (date_command, mkdir_command):
            assert_allowed(scan(command))
        for command in script_commands:
            assert_denied(scan(command), ".claude 管理檔")

    accepted = (
        mkdir_command,
        *script_commands,
        meta_command.replace("python3 ", "python ", 1),
        meta_command.replace("--effort low", "--effort medium"),
        meta_command.replace("--effort low", "--effort high"),
        f"{meta_command} --scope src/api",
        f"{meta_command} --scope src/api,lib",
        f'{meta} {report_name}/.claude-security-run . --mode scan --effort low',
        wait_command.replace(" 30", " 1"),
        wait_command.replace(" 30", " 110"),
        f"{render_command} --stop failed",
        f"{render_command} --stop stopped",
    )
    for mode in ("strict", "standard", "light"):
        set_policy(mode, enabled)
        for command in accepted:
            assert_allowed(scan(command))

    if os.name == "nt":
        # 反斜線、大小寫與 Git Bash 的 /c/ 寫法都指向同一路徑
        drive_path = re.compile(r'"([A-Za-z]):/')
        for command in script_commands:
            assert_allowed(scan(re.sub(
                r'"[^"]*"', lambda match: match.group(0).replace("/", "\\"), command
            )))
            assert_allowed(scan(drive_path.sub(lambda match: f'"{match.group(1).lower()}:/', command)))
            assert_allowed(scan(drive_path.sub(lambda match: f'"/{match.group(1).lower()}/', command)))

    # 不符合固定格式：放行失效後回到原有的 .claude 攔截
    set_policy("standard", enabled)
    foreign_scripts = (
        scripts.replace("/0.13.1/", "/dev/"),
        scripts.replace("/claude-security/", "/other-plugin/"),
        scripts.replace("/claude-plugins-official/", "/other-market/"),
        scripts.replace("/0.13.1/", "/9.9.9/"),
        scripts + "/../scripts",
    )
    rejected = [command.replace(scripts, foreign) for foreign in foreign_scripts for command in script_commands]
    for command in script_commands:
        rejected += [
            f"{command}; id", f"{command} && id", f"{command} | cat", f"{command} > out",
            f"{command}\nid", f"{command} $(id)", f"{command} `id`", f"{command} $HOME", f"{command} &",
            f"{command} extra", f"{command} --unknown", f"X=1 {command}",
        ]
    rejected += [
        meta_command.replace("python3 ", "python3 -i ", 1),
        meta_command.replace("python3 ", "bash ", 1),
        meta_command.replace("python3 ", "/tmp/python3 ", 1),
        wait_command.replace("bash ", "sh ", 1),
        wait_command.replace("bash ", "bash -x ", 1),
        meta_command.replace("--mode scan", "--mode changes"),
        meta_command.replace("--effort low", "--effort max"),
        meta_command.replace(" --effort low", ""),
        meta_command.replace(" --mode scan", ""),
        f"{meta_command} --effort low",
        f"{meta_command} --scope",
        f"{meta_command} --scope ../outside",
        f"{meta_command} --scope src,../outside",
        f"{meta_command} --scope /etc",
        f"{meta_command} --scope :/",
        f"{meta_command} --scope -x",
        f"{meta_command} --scope src,",
        f"{meta_command} --base main",
        meta_command.replace(f'"{project.as_posix()}" --mode', f'"{base.as_posix()}" --mode'),
        meta_command.replace(report_name, "CLAUDE-SECURITY-latest"),
        meta_command.replace(run_dir, f"{base.as_posix()}/{report_name}/.claude-security-run"),
        meta_command.replace(run_dir, f"{project.as_posix()}/src/../{report_name}/.claude-security-run"),
        meta_command.replace(run_dir, report),
        wait_command.replace(" 30", " 0"),
        wait_command.replace(" 30", " 111"),
        wait_command.replace(" 30", " -1"),
        wait_command.replace(" 30", " 030"),
        wait_command.replace(" 30", ""),
        f"{wait_command} 60",
        save_command.replace(result_file, "tasks/result.output"),
        save_command.replace(result_file, f"{base.as_posix()}/x/../result.output"),
        render_command.replace(f'--products-dir "{report}"', ""),
        render_command.replace(f'--products-dir "{report}"', f'--products-dir "{project.as_posix()}"'),
        render_command.replace(f'--products-dir "{report}"', f'--products-dir "{run_dir}"'),
        f"{render_command} --stop other",
        f"{render_command} --stop failed --stop failed",
        f'python3 "{scripts}/triage.py" "{run_dir}"',
        f'python3 "{scripts}/patch_artifacts.py" "{run_dir}"',
        f'cp x "{scripts}/save_result.py"',
    ]
    for command in rejected:
        assert_denied(scan(command), ".claude 管理檔")

    # 專案內偽造的腳本路徑不含 .claude，因此以 strict 確認不會取得放行
    set_policy("strict", enabled)
    fake_scripts = f"{project.as_posix()}/claude-security/0.13.1/scripts"
    for command in (
        f'bash "{fake_scripts}/keep-waiting.sh" 30',
        mkdir_command.replace("-p ", ""),
        mkdir_command.replace("20261223", "2026122"),
        mkdir_command.replace(report_name, f"src/{report_name}"),
        f"{mkdir_command} other",
        f"{mkdir_command}; id",
        f"{date_command}; id",
        f"{date_command} -s 2020-01-01",
        "date -s 2020-01-01",
    ):
        assert_denied(scan(command), "strict 模式禁止一般 Bash")
    # 相對路徑以目前目錄解析，不在專案根目錄時不得放行
    assert_denied(scan(mkdir_command, cwd=project / "src"), "strict 模式禁止一般 Bash")

    # 開啟後仍不得直接改寫 .claude 檔案或核准旗標
    assert_denied(scan("cp x .claude/settings.json"), ".claude 管理檔")
    assert_denied(
        scan(f'{save_command} .claude/.plan_approved'), "核准旗標只能由人類"
    )

    # strict 的過期核准只剩 date 可執行
    approve(age=3601)
    assert_allowed(scan(date_command))
    for command in (mkdir_command, *script_commands):
        assert_denied(scan(command), "人類核准已超過 60 分鐘")

    # 報告目錄不在計畫範圍；keep-waiting 不寫檔，因此不受範圍影響
    write_plan("- `src/`\n")
    approve()
    for command in (mkdir_command, meta_command, save_command, render_command):
        assert_denied(scan(command), "報告目錄不在計畫允許修改範圍")
    assert_allowed(scan(wait_command))

    # 沒有計畫時只有 date 可執行
    plan.unlink()
    for mode in ("strict", "standard", "light"):
        set_policy(mode, enabled)
        assert_allowed(scan(date_command))
        for command in (mkdir_command, *script_commands):
            assert_denied(scan(command), "找不到拆解文件")

    # 報告目錄是指向專案外的連結：不得藉此寫入或刪除其他位置
    write_plan(good_scope)
    outside = base / "outside"
    (outside / ".claude-security-run").mkdir(parents=True)
    link = project / report_name
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        # Windows 未開啟開發人員模式時不能建立符號連結，改用不需權限的 junction
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
    set_policy("standard", enabled)
    for command in (meta_command, save_command, render_command):
        assert_denied(scan(command), ".claude 管理檔")

for mode in ("harness", "integrated-harness"):
    for name in ("block_dangerous_commands.py", "block_secrets.py", "plan_gate.py"):
        legacy = (root / mode / ".claude/hooks" / name).read_text()
        packaged = (root / "claude/plugins" / mode / "hooks" / name).read_text()
        assert legacy == packaged, (mode, name)

# 資安回歸：light / harness 已核准狀態下仍不得寫入 .claude/settings*.json 與 .claude/hooks/
with tempfile.TemporaryDirectory() as td:
    project = Path(td) / "project"
    (project / ".claude/plan").mkdir(parents=True)
    (project / ".claude/plan/decomposition.md").write_text("## 已知資訊\n## 缺少的資訊\n【假設】ok\n")
    (project / ".claude/orchestration-policy.md").write_text("- Approval Mode: light\n")
    (project / ".claude/.plan_approved").touch()
    for target in (".claude/settings.json", ".claude/settings.local.json", ".claude/hooks/guard.py"):
        assert_denied(
            assert_pair(
                integrated_legacy / "plan_gate.py",
                integrated_packaged / "plan_gate.py",
                event(project, tool_input={"file_path": target, "content": "{}"}),
                project,
            ),
            ".claude 設定檔與 hooks 只能由人類修改",
        )
        assert_denied(
            assert_pair(
                root / "harness/.claude/hooks/plan_gate.py",
                root / "claude/plugins/harness/hooks/plan_gate.py",
                event(project, tool_input={"file_path": target, "content": "{}"}),
                project,
            ),
            ".claude 設定檔與 hooks 只能由人類修改",
        )
    # ANSI-C quoting 解析落差同時在 plan_gate（strict）與 block_dangerous_commands 攔截
    (project / ".claude/orchestration-policy.md").write_text("- Approval Mode: strict\n")
    ansic = "ls $'\\''; rm -rf / #'"
    assert_denied(
        assert_pair(
            integrated_legacy / "plan_gate.py",
            integrated_packaged / "plan_gate.py",
            event(project, tool="Bash", tool_input={"command": ansic}),
            project,
        ),
        "strict 模式禁止一般 Bash",
    )
    assert_denied(
        assert_pair(
            integrated_legacy / "block_dangerous_commands.py",
            integrated_packaged / "block_dangerous_commands.py",
            event(project, tool="Bash", tool_input={"command": ansic}),
            project,
        ),
        "危險指令攔截",
    )

print("PASS: packaged Claude guardrails match legacy behavior")
PY
