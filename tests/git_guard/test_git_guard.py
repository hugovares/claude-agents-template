"""git-guard.sh, called as Claude Code calls it: JSON on stdin, exit 2 blocks."""
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / ".claude" / "hooks" / "git-guard.sh"
INSTALL = REPO_ROOT / "scripts" / "install.sh"
GUARD_COMMAND = '"$CLAUDE_PROJECT_DIR"/.claude/hooks/git-guard.sh'


def make_repo(path: Path, branch: str) -> Path:
    """A repo on an unborn `branch` — no commit, checkout or switch needed."""
    subprocess.run(["git", "init", "-q", "-b", branch, str(path)], check=True)
    return path


def detach(repo: Path) -> None:
    (repo / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n")


def guard(command: str, cwd: Path, tool: str = "Bash", agent_id: str | None = None) -> subprocess.CompletedProcess:
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd)}
    if agent_id:
        payload["agent_id"] = agent_id  # Claude Code adds it only inside a subagent
    return subprocess.run([str(HOOK)], input=json.dumps(payload), capture_output=True, text=True)


def assert_allowed(result):
    assert (result.returncode, result.stderr) == (0, "")


def assert_blocked(result, *fragments):
    assert result.returncode == 2
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr


@pytest.fixture
def agent_repo(tmp_path):
    return make_repo(tmp_path / "agent", "agent/x")


@pytest.fixture
def main_repo(tmp_path):
    return make_repo(tmp_path / "main", "main")


# ---------- allowed ----------

def test_allowed_simple_commit_on_agent_branch(agent_repo):
    assert_allowed(guard('git commit -m "checkpoint"', agent_repo))


def test_red_checkpoint_and_test_change_trailer_are_allowed_on_agent_branch(agent_repo):
    assert_allowed(guard('git commit -m "test(CAT-002): failing tests for AC-1..AC-5"', agent_repo))
    trailer = ('git commit -m "fix(CAT-002): correct the test" -m "Test-change: tests/cart.test.ts '
               '\u2014 asserted the wrong total \u2014 approved by product-qa-reviewer"')
    assert_allowed(guard(trailer, agent_repo))
    assert_blocked(guard('git commit -m "test(CAT-002): failing tests for AC-1..AC-5"', agent_repo.parent / "nope"),
                   "not inside a git repository")


def test_message_that_looks_like_a_flag_is_not_a_flag(agent_repo):
    assert_allowed(guard('git commit -m "-n"', agent_repo))
    assert_allowed(guard('git commit -m "use --amend later"', agent_repo))


# ---------- blocked by branch ----------

@pytest.mark.parametrize("branch", ["main", "feature/x"])
def test_blocked_outside_agent_branches(tmp_path, branch):
    repo = make_repo(tmp_path / "r", branch)
    assert_blocked(guard('git commit -m "wip"', repo),
                   f"current branch is '{branch}'", "only commit on agent/*")


def test_blocked_with_detached_head(agent_repo):
    detach(agent_repo)
    assert_blocked(guard('git commit -m "wip"', agent_repo), "HEAD is detached", "agent/*")


def test_blocked_outside_a_git_repository(tmp_path):
    assert_blocked(guard('git commit -m "wip"', tmp_path), "not inside a git repository")


# ---------- blocked on every branch, including agent/* ----------

@pytest.mark.parametrize("command,fragment", [
    ("git commit --amend", "--amend is blocked"),
    ("git commit --amen", "--amend is blocked"),
    ('git commit --no-verify -m "wip"', "--no-verify/-n is blocked"),
    ('git commit -n -m "wip"', "--no-verify/-n is blocked"),
    ('git commit -anm "wip"', "--no-verify/-n is blocked"),
    ('git -c core.hooksPath=/dev/null commit -m "wip"', "core.hooksPath"),
])
def test_blocked_on_agent_branch(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), fragment)


# ---------- detected in other forms ----------

@pytest.mark.parametrize("command", [
    'git -c user.name=x commit -m "wip"',
    'git -C . commit -m "wip"',
    'git add -A && git commit -m "wip"',
    'git add -A; git commit -m "wip"',
    'git status || git commit -m "wip"',
    'true | git commit -m "wip"',
    'git add -A\ngit commit -m "wip"',
    '/usr/bin/git commit -m "wip"',
    'GIT_AUTHOR_NAME=x git commit -m "wip"',
    'bash -c "git commit -m wip"',
    'echo "$(git commit -m wip)"',
])
def test_detected_forms_are_blocked_on_main(main_repo, command):
    assert_blocked(guard(command, main_repo), "current branch is 'main'")


@pytest.mark.parametrize("command", [
    'git add -A && git commit -m "wip"',
    'git -c user.name=x commit -m "wip"',
    'git -C . commit -m "wip"',
])
def test_detected_forms_are_allowed_on_agent_branch(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


def test_branch_is_read_from_the_repo_git_runs_in(agent_repo, main_repo):
    assert_blocked(guard(f'git -C {main_repo} commit -m "wip"', agent_repo), "'main'")
    assert_blocked(guard(f'cd {main_repo} && git commit -m "wip"', agent_repo), "'main'")
    assert_allowed(guard(f'git -C {agent_repo} commit -m "wip"', main_repo))


def test_unresolvable_repo_is_blocked(agent_repo):
    assert_blocked(guard('git --git-dir=/elsewhere/.git commit -m "wip"', agent_repo), "--git-dir")
    assert_blocked(guard('GIT_DIR=/elsewhere/.git git commit -m "wip"', agent_repo), "GIT_DIR")


def test_unparseable_command_mentioning_git_commit_is_blocked(agent_repo):
    assert_blocked(guard('git commit -m "unbalanced', agent_repo), "could not parse")


# ---------- human-only commands: blocked on every branch, in every form ----------

@pytest.mark.parametrize("command,fragment", [
    ("git push", "git push is blocked"),
    ("git -C . push", "git push is blocked"),
    ("git -C . push origin HEAD", "git push is blocked"),
    ("git -c push.default=current push", "git push is blocked"),
    ("git --no-pager push", "git push is blocked"),
    ("/usr/bin/git push", "git push is blocked"),
    ("cd .. && git push", "git push is blocked"),
    ('bash -c "git push"', "git push is blocked"),
    ("eval git push", "git push is blocked"),
    ("echo $(git push)", "git push is blocked"),
    ("GIT_TRACE=1 git push", "git push is blocked"),
    ("git -C . checkout main", "git checkout is blocked"),
    ("git -C . switch main", "git switch is blocked"),
    ("git -C . merge feature", "git merge is blocked"),
    ("git -C . rebase main", "git rebase is blocked"),
    ("gh pr create --fill", "gh pr create is blocked"),
    ("gh pr -R o/r merge 1", "gh pr merge is blocked"),
    ("/opt/homebrew/bin/gh release create v1", "gh release create is blocked"),
    ('git commit -m "wip" && git push', "git push is blocked"),
    ('git push "unbalanced', "could not parse"),
])
def test_human_only_commands_are_blocked_on_agent_branch(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), fragment)


def test_push_is_blocked_even_outside_a_git_repository(tmp_path):
    assert_blocked(guard("git -C . push", tmp_path), "git push is blocked")


# ---------- git push: only the card's own branch, from the main session ----------

@pytest.mark.parametrize("command", [
    "git push origin agent/x",
    "git push -u origin agent/x",
    "git push --set-upstream origin agent/x",
    "git push origin agent/x -u",
    "git -C . push -u origin agent/x",
    "/usr/bin/git push -u origin agent/x",
    'bash -c "git push -u origin agent/x"',
    'git commit -m "feat(X): y" && git push -u origin agent/x',
])
def test_push_of_the_current_agent_branch_to_origin_is_allowed(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


def test_push_allowed_from_a_card_branch_with_a_longer_name(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    assert_allowed(guard("git push -u origin agent/CAT-002", repo))


@pytest.mark.parametrize("command,fragment", [
    ("git push", "names no remote and branch"),
    ("git push origin", "names origin"),
    ("git push -u origin", "names origin"),
    ("git push upstream agent/x", "names upstream agent/x"),
    ("git push origin agent/y", "names origin agent/y"),
    ("git push origin main", "names origin main"),
    ("git push origin HEAD", "names origin HEAD"),
    ("git push origin agent/x:main", "names origin agent/x:main"),
    ("git push origin agent/x:agent/x", "names origin agent/x:agent/x"),
    ("git push origin +agent/x", "names origin +agent/x"),
    ("git push origin agent/x main", "names origin agent/x main"),
    ("git push --force origin agent/x", "with --force"),
    ("git push -f origin agent/x", "with -f"),
    ("git push -uf origin agent/x", "with -uf"),
    ("git push --force-with-lease origin agent/x", "with --force-with-lease"),
    ("git push --force-with-lease=agent/x origin agent/x", "with --force-with-lease=agent/x"),
    ("git push --force-if-includes origin agent/x", "with --force-if-includes"),
    ("git push --delete origin agent/x", "with --delete"),
    ("git push -d origin agent/x", "with -d"),
    ("git push --all origin", "with --all"),
    ("git push --mirror origin", "with --mirror"),
    ("git push --tags origin agent/x", "with --tags"),
    ("git push --follow-tags origin agent/x", "with --follow-tags"),
    ("git push --no-verify origin agent/x", "with --no-verify"),
    ("git push -u --no-verify origin agent/x", "with --no-verify"),
    ("git push --receive-pack=x origin agent/x", "with --receive-pack=x"),
    ("git push -o ci.skip origin agent/x", "with -o"),
    ("git push --set-upstream=origin origin agent/x", "with --set-upstream=origin"),
    ("git push origin agent/x -- main", "with --"),
    ("git -c core.hooksPath=/dev/null push -u origin agent/x", "with git -c/--config-env (core.hookspath)"),
    ("git -c push.default=current push", "with git -c/--config-env"),
    ("git --config-env=core.hooksPath=X push -u origin agent/x", "with git -c/--config-env"),
    ("GIT_DIR=.git git push -u origin agent/x", "GIT_DIR/GIT_WORK_TREE is set"),
    ("git --git-dir=.git push -u origin agent/x", "--git-dir is set"),
])
def test_every_other_push_form_is_blocked_on_an_agent_branch(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), "git push is blocked", fragment)


@pytest.mark.parametrize("branch", ["main", "feature/x", "agent-x", "agents/x"])
def test_push_is_blocked_from_a_branch_that_is_not_agent(tmp_path, branch):
    repo = make_repo(tmp_path / "r", branch)
    assert_blocked(guard(f"git push -u origin {branch}", repo),
                   "git push is blocked", f"current branch is '{branch}'")


def test_push_is_blocked_with_a_detached_head(agent_repo):
    detach(agent_repo)
    assert_blocked(guard("git push -u origin agent/x", agent_repo), "git push is blocked", "HEAD is detached")


def test_push_is_read_against_the_repo_git_runs_in(agent_repo, main_repo):
    assert_blocked(guard(f"git -C {main_repo} push -u origin agent/x", agent_repo),
                   "current branch is 'main'")
    assert_allowed(guard(f"cd {agent_repo} && git push -u origin agent/x", main_repo))


def test_push_is_blocked_in_a_subagent_even_in_the_allowed_form(agent_repo):
    assert_blocked(guard("git push -u origin agent/x", agent_repo, agent_id="a1b2"),
                   "git push is blocked in a subagent", "only the main session")


def test_stash_push_is_not_a_push(main_repo):
    assert_allowed(guard("git stash push -m wip", main_repo))


@pytest.mark.parametrize("command", [
    "git merge-base HEAD main",
    "git branch --merged",
    "git config pull.rebase false",
    "git stash push -m wip",
    "gh pr view 1",
    "gh pr list",
    "gh release list",
    "echo 'git push later'",
])
def test_similar_commands_are_not_affected(main_repo, command):
    assert_allowed(guard(command, main_repo))


# ---------- not affected ----------

@pytest.mark.parametrize("command", [
    "git status",
    "git diff",
    "git log --oneline -5",
    "git log --grep=commit",
    'echo "remember to commit this later"',
    "echo git commit",
    "echo 'run `git commit` later'",  # single quotes: the shell doesn't substitute
])
def test_not_affected_on_main(main_repo, command):
    assert_allowed(guard(command, main_repo))


def test_other_tools_are_not_affected(main_repo):
    assert_allowed(guard("git commit -m wip", main_repo, tool="Write"))


# ---------- install.sh merges the hook once ----------

def test_install_twice_keeps_project_hook_and_registers_guard_once(tmp_path):
    (tmp_path / ".claude").mkdir()
    own_hook = {"matcher": "Write", "hooks": [{"type": "command", "command": "./format.sh"}]}
    (tmp_path / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [own_hook]}}), encoding="utf-8")
    for _ in range(2):
        subprocess.run(["bash", str(INSTALL), str(tmp_path)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
    settings = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))
    commands = [h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]
    assert commands.count("./format.sh") == 1
    assert commands.count(GUARD_COMMAND) == 1
    assert own_hook in settings["hooks"]["PreToolUse"]
    assert "Bash(git commit *)" not in settings["permissions"]["deny"]  # template no longer adds it
    assert (tmp_path / ".claude" / "hooks" / "git-guard.sh").stat().st_mode & 0o111


# ---------- commands that used to slip past the hook ----------

@pytest.mark.parametrize("command,fragment", [
    ("git pull", "git pull is blocked"),
    ("git reset --hard HEAD~1", "git reset --hard/--soft/--keep/--merge blocked"),
    ("git branch -D main", "git branch -f/-d/-D/-m/-M/-c/-C is blocked"),
    ("git worktree add ../x main", "git worktree add is blocked"),
    ("gh api -X DELETE repos/o/r", "gh api with method DELETE is blocked"),
])
def test_previously_missed_commands_are_blocked_on_main(main_repo, command, fragment):
    assert_blocked(guard(command, main_repo), fragment)


@pytest.mark.parametrize("command,fragment", [
    ("git -C . pull --rebase", "git pull is blocked"),
    ("git commit-tree HEAD^{tree} -m x", "git commit-tree is blocked"),
    ("git update-ref refs/heads/main HEAD", "git update-ref is blocked"),
    ("git symbolic-ref HEAD refs/heads/main", "git symbolic-ref (write) is blocked"),
    ("git symbolic-ref -m why HEAD refs/heads/main", "git symbolic-ref (write) is blocked"),
    ("git symbolic-ref -d HEAD", "git symbolic-ref (write) is blocked"),
    ("git branch -f main HEAD", "git branch -f/-d"),
    ("git branch --delete old", "git branch -f/-d"),
    ("git branch -m old new", "git branch -f/-d"),
    ("git branch -C a b", "git branch -f/-d"),
    ("git branch -vD old", "git branch -f/-d"),
    ("gh repo sync", "gh repo sync is blocked"),
    ("gh api -f x=y repos/o/r", "gh api with method POST is blocked"),
    ("gh api --input body.json repos/o/r", "gh api with method POST is blocked"),
    ("gh api --method=patch repos/o/r", "gh api with method PATCH is blocked"),
    ("gh api -XPUT repos/o/r", "gh api with method PUT is blocked"),
    ("git add x\ngh pr create --fill", "gh pr create is blocked"),
])
def test_new_human_only_commands_are_blocked_on_agent_branch(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), fragment)


@pytest.mark.parametrize("command", [
    "git cherry-pick abc123",
    "git revert --no-edit HEAD",
    "git am 0001-fix.patch",
    "git reset --soft HEAD~1",
])
def test_agent_branch_only_commands_are_blocked_on_main(main_repo, command):
    assert_blocked(guard(command, main_repo), "current branch is 'main'", "agent/*")


@pytest.mark.parametrize("command", [
    "git reset --hard HEAD~1",
    "git reset --keep HEAD~1",
    "git cherry-pick abc123",
    "git revert --no-edit HEAD",
    "git am 0001-fix.patch",
])
def test_agent_branch_only_commands_are_allowed_on_agent_branch(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


@pytest.mark.parametrize("command", [
    "git reset",
    "git reset -- src/app.py",
    "git reset HEAD src/app.py",
    "git branch",
    "git branch -a --list",
    "git branch new-feature",
    "git branch --show-current",
    "git worktree list",
    "git symbolic-ref --short -q HEAD",
    "gh api repos/o/r",
    "gh api -X GET -f x=y repos/o/r",
    "gh api --paginate -H 'Accept: application/json' repos/o/r/pulls",
    "echo 'the amount is high, though'",
    "curl -s https://github.com/o/r",
])
def test_reading_forms_are_allowed_on_main(main_repo, command):
    assert_allowed(guard(command, main_repo))


# ---------- heredocs ----------

def test_heredoc_body_written_with_cat_is_data(main_repo):
    command = "cat > notes.md <<'EOF'\nDon't run git push here.\nEOF"
    assert_allowed(guard(command, main_repo))


@pytest.mark.parametrize("command", [
    "cat <<EOF > notes.md\ngit commit -m wip\nEOF",
    "cat > notes.md <<-\"EOF\"\n\tgit push\n\tEOF",
    'git commit -m "$(cat <<\'EOF\'\nfeat: don\'t push yet\nEOF\n)"',
])
def test_heredoc_variants_are_data(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


@pytest.mark.parametrize("command", [
    "bash <<EOF\ngit push\nEOF",
    "sh -s <<'EOF'\ngit -C . push\nEOF",
])
def test_heredoc_fed_to_a_shell_is_parsed(agent_repo, command):
    assert_blocked(guard(command, agent_repo), "git push is blocked")


def test_command_after_heredoc_is_still_parsed(agent_repo):
    assert_blocked(guard("cat > n.md <<'EOF'\ntext\nEOF\ngit push", agent_repo), "git push is blocked")


# ---------- install.sh replaces the old commit-guard registration ----------

def test_install_twice_replaces_commit_guard_with_git_guard(tmp_path):
    hooks_dir = tmp_path / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "commit-guard.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    own_hook = {"matcher": "Write", "hooks": [{"type": "command", "command": "./format.sh"}]}
    old_guard = {"matcher": "Bash", "hooks": [
        {"type": "command", "command": '"$CLAUDE_PROJECT_DIR"/.claude/hooks/commit-guard.sh'}]}
    (tmp_path / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [own_hook, old_guard]}}), encoding="utf-8")
    for _ in range(2):
        subprocess.run(["bash", str(INSTALL), str(tmp_path)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
    text = (tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8")
    commands = [h["command"] for g in json.loads(text)["hooks"]["PreToolUse"] for h in g["hooks"]]
    assert commands == ["./format.sh", GUARD_COMMAND,
                        '"$CLAUDE_PROJECT_DIR"/.claude/hooks/delegation-guard.sh']
    assert "commit-guard" not in text
    assert not (hooks_dir / "commit-guard.sh").exists()


# ---------- terraform / tofu ----------

TF_TOOLS = ["terraform", "tofu"]

TF_HUMAN_ONLY = [
    ("apply", "apply"),
    ("destroy", "destroy"),
    ("import aws_instance.web i-123", "import"),
    ("refresh", "refresh"),
    ("taint aws_instance.web", "taint"),
    ("untaint aws_instance.web", "untaint"),
    ("force-unlock 1234", "force-unlock"),
    ("test", "test"),
    ("state rm aws_instance.web", "state rm"),
    ("state mv a.b a.c", "state mv"),
    ("state push terraform.tfstate", "state push"),
    ("state replace-provider a b", "state replace-provider"),
    ("workspace new staging", "workspace new"),
    ("workspace delete staging", "workspace delete"),
    ("workspace select staging", "workspace select"),
    ("init -migrate-state", "init -migrate-state"),
    ("init -force-copy", "init -force-copy"),
]


@pytest.mark.parametrize("tool", TF_TOOLS)
@pytest.mark.parametrize("args,blocked", TF_HUMAN_ONLY)
def test_tf_human_only_commands_are_blocked(tmp_path, tool, args, blocked):
    assert_blocked(guard(f"{tool} {args}", tmp_path),
                   f"{tool} {blocked} is blocked", "changes real infrastructure or state",
                   "after they review the plan")


TF_SECRET_READS = [
    ("state pull", "state pull"),
    ("output -json", "output -json"),
    ("output -raw db_url", "output -raw"),
    ("show -json", "show -json"),
]


@pytest.mark.parametrize("tool", TF_TOOLS)
@pytest.mark.parametrize("args,blocked", TF_SECRET_READS)
def test_tf_reads_that_print_secrets_are_blocked(tmp_path, tool, args, blocked):
    assert_blocked(guard(f"{tool} {args}", tmp_path),
                   f"{tool} {blocked} is blocked", "expose secrets from the state",
                   "without -json/-raw")


@pytest.mark.parametrize("command,fragment", [
    ("terraform -chdir=infra apply", "terraform apply is blocked"),
    ("tofu --chdir=infra destroy -auto-approve", "tofu destroy is blocked"),
    ('bash -c "terraform destroy"', "terraform destroy is blocked"),
    ("cd infra && terraform apply -auto-approve", "terraform apply is blocked"),
    ("/opt/homebrew/bin/tofu apply", "tofu apply is blocked"),
    ("terraform plan -out=p && terraform apply p", "terraform apply is blocked"),
    ("terraform init --migrate-state", "terraform init -migrate-state is blocked"),
    ("terraform -chdir=infra state rm a.b", "terraform state rm is blocked"),
    ("terraform output -json=true", "terraform output -json is blocked"),
    ('terraform apply "unbalanced', "could not parse"),
])
def test_tf_detected_forms_are_blocked(tmp_path, command, fragment):
    assert_blocked(guard(command, tmp_path), fragment)


TF_ALLOWED = [
    "init", "init -upgrade -reconfigure", "plan", "plan -destroy", "plan -out=tfplan",
    "validate", "fmt -recursive", "show", "show tfplan", "output", "output db_url", "graph",
    "providers", "version", "-version", "console", "state list", "state show aws_instance.web",
    "workspace list", "workspace show", "-chdir=infra plan",
]


@pytest.mark.parametrize("tool", TF_TOOLS)
@pytest.mark.parametrize("args", TF_ALLOWED)
def test_tf_reading_commands_are_allowed(tmp_path, tool, args):
    assert_allowed(guard(f"{tool} {args}", tmp_path))


@pytest.mark.parametrize("command", [
    'echo "terraform apply"',
    "echo 'run tofu destroy after review'",
    "grep -r 'terraform apply' docs",
    "cat terraforming.md",
])
def test_tf_text_is_not_a_command(tmp_path, command):
    assert_allowed(guard(command, tmp_path))


# ---------- gh pr: a draft into main from the card's branch; ready/merge/approve stay human ----------

@pytest.mark.parametrize("command", [
    'gh pr create --draft --base main --title "feat(X): y" --body "z"',
    'gh pr create -d -B main -t "feat(X): y" -b "z"',
    "gh pr create --draft --base=main --fill",
    "gh pr create -dB main --fill",
    "gh pr create -B=main -d --fill",
    "gh pr create --base main --fill --draft",
    "gh pr create --draft --base main --head agent/x --fill",
    "gh pr create --draft --base main --body-file pr.md --title t",
    'gh pr create --draft --base main --title "-w --web" --body "--draft=false"',
    'gh pr create --draft --base main --title t --body "$(cat <<\'EOF\'\n## Summary\nEOF\n)"',
    "cd . && /opt/homebrew/bin/gh pr create --draft --base main --fill",
    "gh pr view 1",
    "gh pr list",
    "gh pr review 1 --comment -b looks-ok",
    "gh pr review 1 --request-changes -b fix-it",
])
def test_draft_pr_into_main_from_the_agent_branch_is_allowed(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


@pytest.mark.parametrize("command,fragment", [
    ("gh pr create --fill", "without --draft"),
    ("gh pr create --base main --fill", "without --draft"),
    ("gh pr create --draft=false --base main --fill", "without --draft"),
    ("gh pr create -d=false -B main --fill", "without --draft"),
    ("gh pr create --draft --base main --draft=false --fill", "without --draft"),
    ('gh pr create --title "--draft" --base main', "without --draft"),
    ("gh pr create --draft --fill", "none given"),
    ("gh pr create --draft --base develop --fill", "got develop"),
    ("gh pr create --draft -B release --fill", "got release"),
    ("gh pr create --draft --base main --web", "with --web"),
    ("gh pr create -dw -B main", "with --web"),
    ("gh pr create --draft --base main --head agent/y --fill", "with --head agent/y"),
    ("gh pr create --draft --base main -H main --fill", "with --head main"),
    ("gh pr create --draft --base main -R other/repo --fill", "-R/--repo"),
    ("gh -R other/repo pr create --draft --base main --fill", "-R/--repo"),
    ("gh pr --repo=other/repo create --draft --base main --fill", "-R/--repo"),
    ("gh --hostname ghe.example.com pr create --draft --base main --fill", "-R/--repo"),
])
def test_other_pr_create_forms_are_blocked(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), "gh pr create is blocked", fragment)


@pytest.mark.parametrize("branch", ["main", "feature/x"])
def test_draft_pr_is_blocked_outside_an_agent_branch(tmp_path, branch):
    repo = make_repo(tmp_path / "r", branch)
    assert_blocked(guard("gh pr create --draft --base main --fill", repo),
                   f"current branch is '{branch}'", "open a pull request on agent/*")


def test_draft_pr_is_blocked_in_a_subagent(agent_repo):
    assert_blocked(guard("gh pr create --draft --base main --fill", agent_repo, agent_id="a1b2"),
                   "gh pr create is blocked in a subagent")


@pytest.mark.parametrize("command,fragment", [
    ("gh pr ready 12", "gh pr ready is blocked"),
    ("gh pr ready", "gh pr ready is blocked"),
    ("gh pr merge 12 --squash", "gh pr merge is blocked"),
    ("gh pr review 12 --approve", "gh pr review --approve is blocked"),
    ("gh pr review 12 -a", "gh pr review --approve is blocked"),
    ('gh pr review -ab "lgtm" 12', "gh pr review --approve is blocked"),
    ('bash -c "gh pr ready 12"', "gh pr ready is blocked"),
])
def test_ready_merge_and_approve_stay_human_only(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), fragment)


def test_template_denies_ready_and_no_longer_denies_pr_create_literally():
    deny = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())["permissions"]["deny"]
    assert "Bash(gh pr create *)" not in deny
    assert {"Bash(gh pr ready *)", "Bash(gh pr merge *)"} <= set(deny)


# ---------- the skill's own publish commands pass the guard ----------

DELIVERY = REPO_ROOT / ".claude" / "skills" / "orchestrate" / "reference" / "delivery.md"


def delivery_pr_command() -> str:
    """The `gh pr create` example in delivery.md §Push and draft PR, as the session would run it."""
    text = DELIVERY.read_text()
    block = text.split("````bash\n", 1)[1].split("````", 1)[0]
    return "\n".join(line[3:] if line.startswith("   ") else line for line in block.splitlines())


def test_the_skills_push_and_draft_pr_commands_are_allowed(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    assert "git push -u origin <current branch>" in DELIVERY.read_text()
    assert_allowed(guard("git push -u origin agent/CAT-002", repo))
    command = delivery_pr_command()
    assert command.startswith("gh pr create --draft --base main")
    assert_allowed(guard(command, repo))
    assert_blocked(guard(command.replace("--draft ", ""), repo), "without --draft")


# ---------- in-place editors: sed -i, perl -i ----------

INPLACE_BLOCKED = [
    "sed -i 's/a/b/' f",
    "sed -i.bak 's/a/b/' f",
    "sed -i '' 's/a/b/' f",
    "sed -ni 's/a/b/p' f",
    "sed -Ei 's/a+/b/' f",
    "sed -E -i 's/a+/b/' f",
    "sed -e 's/a/b/' -i f",
    "sed 's/a/b/' -i f",
    "sed -s -n -i p f",
    "sed --in-place 's/a/b/' f",
    "sed --in-place=.bak 's/a/b/' f",
    "sed --i 's/a/b/' f",
    "sed --in-pl 's/a/b/' f",
    "gsed -i 's/a/b/' f",
    "/usr/bin/sed -i 's/a/b/' f",
    "perl -i -pe 's/a/b/' f",
    "perl -pi -e 's/a/b/' f",
    "perl -pi.bak -e 's/a/b/' f",
    "perl -0777 -pi -e 's/a/b/' f",
    "perl -i.orig -ne 'print' f",
    "perl -e 'print 1' -i f",
    "/usr/bin/perl -pi -e 's/a/b/' f",
    "FOO=1 sed -i 's/a/b/' f",
    "sudo sed -i 's/a/b/' f",
    "cat f | sed -i 's/a/b/' g",
    "echo hi && sed -i 's/a/b/' f",
]


@pytest.mark.parametrize("command", INPLACE_BLOCKED)
def test_in_place_edits_are_blocked(main_repo, command):
    assert_blocked(guard(command, main_repo), "in-place", "Edit tool")


@pytest.mark.parametrize("command", [
    "cd /tmp && sed -i 's/a/b/' f",
    "git -C . status; sed -i 's/a/b/' f",
    'bash -c "sed -i \'s/a/b/\' f"',
    "sh -c 'perl -pi -e s/a/b/ f'",
    "eval \"sed -i 's/a/b/' f\"",
    "echo $(sed -i 's/a/b/' f)",
    "echo `perl -pi -e 's/a/b/' f`",
    "(cd x && sed -i 's/a/b/' f)",
    "{ sed -i 's/a/b/' f; }",
    "bash <<'EOF'\nsed -i 's/a/b/' f\nEOF",
    "sed -i 's/a/b/' \\\n  f",
])
def test_in_place_edits_are_blocked_in_every_form_the_parser_reads(main_repo, command):
    assert_blocked(guard(command, main_repo), "in-place")


def test_in_place_edits_are_blocked_for_subagents_too(agent_repo):
    assert_blocked(guard("sed -i 's/a/b/' f", agent_repo, agent_id="sub-1"), "in-place")


def test_in_place_edit_with_unbalanced_quotes_is_blocked(main_repo):
    assert_blocked(guard("sed -i 's/a/b f", main_repo), "in-place")


@pytest.mark.parametrize("command", [
    "sed 's/a/b/' f",
    "sed -n -e 's/a/b/p' f > g",
    "sed -E 's/a+/b/' f",
    "sed -s p f g",
    "sed -n '/-i/p' f",
    "sed -e '-i' f",
    "sed --expression='s/i/j/' f",
    "sed --regexp-extended 's/i+/j/' f",
    "sed -- 's/a/b/' f",
    "date '+%Y-%m-%d %H:%M %z' | sed -E 's/([0-9]{2})$/:\\1/'",
    "gsed 's/a/b/' f",
    "perl -pe 's/a/b/' f",
    "perl -ne 'print if /-i/' f",
    "perl -Mstrict -e 'print 1'",
    "perl -we 'print qq(i)'",
    "perl script.pl -i",
    "grep -i foo f",
    "sort -i f",
    "echo 'sed -i is blocked'",
    "cat <<'EOF'\nsed -i 's/a/b/' f\nEOF",
    "sedan -i f",
    "echo sed -i",
])
def test_plain_sed_perl_and_mentions_of_sed_i_are_allowed(main_repo, command):
    assert_allowed(guard(command, main_repo))


def test_a_commit_message_that_mentions_sed_i_is_allowed(agent_repo):
    assert_allowed(guard('git commit -m "docs: sed -i is blocked, perl -pi too"', agent_repo))
