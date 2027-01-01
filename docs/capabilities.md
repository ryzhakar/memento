# Capabilities

- The command `memento` writes and checks a project's records by the schema that the project declares in `.claude/memento.yaml`; `memento help` lists every verb.
- The plugin in `plugin/` holds the skills that say when a record is due and why. Tool and plugin carry one version and are released together; where a skill and the tool disagree, the tool changes.
- The launcher `plugin/bin/memento` installs the tool at the plugin's own version, once for each version, under `~/.cache/memento/`; a later call needs no network.
- The hook at a session's start prints what `memento patdown` finds, in a project that has `CLAUDE.md` and the schema.
- The skills work without the tool: each states its rule in plain words, and names the verb as the recommended way where `uv` is available.
- `memento init` and the plugin's `config/default.yaml` come from one source, `memento/scaffold/memento.yaml`, and a test compares them.
- The tool holds no migration command: a schema of an older shape is moved by hand, by the guide in `README.md`.
