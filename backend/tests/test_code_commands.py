from primnox2.coding.commands import project_commands


def test_commands_and_skills_are_found(tmp_path):
    cmds = tmp_path / ".claude" / "commands"
    (cmds / "frontend").mkdir(parents=True)
    (cmds / "fix-issue.md").write_text("---\ndescription: Fix a GitHub issue\nargument-hint: [number]\n---\nFix issue $ARGUMENTS.", encoding="utf-8")
    (cmds / "frontend" / "component.md").write_text("# Make a component\nMake $0.", encoding="utf-8")
    (cmds / "empty.md").write_text("---\ndescription: x\n---\n", encoding="utf-8")
    skill = tmp_path / ".claude" / "skills" / "deploy"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: deploy\ndescription: Ship it\n---\nDeploy steps.", encoding="utf-8")
    hidden = tmp_path / ".claude" / "skills" / "internal"
    hidden.mkdir(parents=True)
    (hidden / "SKILL.md").write_text("---\nuser-invocable: false\n---\nModel only.", encoding="utf-8")
    by = {c["name"]: c for c in project_commands(tmp_path)}
    assert set(by) == {"fix-issue", "frontend:component", "deploy"}
    assert by["fix-issue"]["description"] == "Fix a GitHub issue"
    assert by["fix-issue"]["argument_hint"] == "[number]"
    assert by["fix-issue"]["body"] == "Fix issue $ARGUMENTS."
    assert by["frontend:component"]["description"] == "Make a component"
    assert by["deploy"]["kind"] == "skill" and by["deploy"]["source"] == ".claude/skills/deploy/SKILL.md"


def test_primnox_folder_wins_over_claude(tmp_path):
    for d, text in ((".primnox/commands", "Primnox version"), (".claude/commands", "Claude version")):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "go.md").write_text(text, encoding="utf-8")
    assert [c["body"] for c in project_commands(tmp_path)] == ["Primnox version"]


def test_no_folder_no_commands(tmp_path):
    assert project_commands(tmp_path) == []
