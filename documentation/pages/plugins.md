---
title: Plugins
lead: Commands, agents, skills, hooks and servers in one folder you can install.
---
`/plugins` installs one from a git address or a folder on your computer. Plugins made for Claude Code work as they are.
From a repository that holds several, give the link to the folder of the one you want.

A plugin is installed **turned off**. You see what it brings, its hooks and servers above all, because those run programs. Then you turn it on, for every Code session. If an update changes its hooks or servers, or any file they could run, it is turned off again until you have looked. Links that lead out of the plugin's folder are left behind.

## Make one

```text
my-plugin/
  .primnox-plugin/plugin.json   (or .claude-plugin/plugin.json)
  commands/deploy.md            /my-plugin:deploy
  agents/reviewer.md            my-plugin:reviewer
  skills/release/SKILL.md       /my-plugin:release
  hooks/hooks.json
  .mcp.json
```

```json title="plugin.json"
{ "name": "my-plugin", "version": "1.0.0", "description": "How our team ships" }
```

In a hook or a server's command, `${PRIMNOX_PLUGIN_ROOT}` is the plugin's own folder.
