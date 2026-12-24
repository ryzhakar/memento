"""What git holds at a code state: whether a sha is a commit, whether a path exists there, and the commands its CLI module declares."""

import ast
import contextlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from memento.git import git_exit_status

COMMAND_DECORATOR = "command"
COMMAND_NAME_KEYWORD = "name"
GROUP_CALLS = ("Typer", "add_typer")
CLI_SOURCE = r"Typer\(|add_typer\(|\.command\("


def declared_command_name(function: ast.FunctionDef, decorator: ast.expr) -> str | None:
    """The command name a `@<app>.command(...)` decorator gives a function, or None when the decorator is another."""
    call = decorator if isinstance(decorator, ast.Call) else None
    target = call.func if call else decorator
    if not (isinstance(target, ast.Attribute) and target.attr == COMMAND_DECORATOR):
        return None
    named = [keyword.value for keyword in call.keywords if keyword.arg == COMMAND_NAME_KEYWORD] if call else []
    given = named or (call.args[:1] if call else [])
    if given and isinstance(given[0], ast.Constant) and isinstance(given[0].value, str):
        return given[0].value
    return function.name.replace("_", "-")


def declared_commands(source: str) -> frozenset[str]:
    """Every command name a CLI module's source declares through `@<app>.command`."""
    functions = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)]
    names = (declared_command_name(function, decorator) for function in functions for decorator in function.decorator_list)
    return frozenset(name for name in names if name is not None)


def declared_groups(source: str) -> frozenset[str]:
    """Every command group a module's source names: the text `name=` of a `Typer(...)` or `add_typer(...)` call."""
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)]
    named = [call for call in calls if (call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", None)) in GROUP_CALLS]
    values = [keyword.value for call in named for keyword in call.keywords if keyword.arg == COMMAND_NAME_KEYWORD]
    return frozenset(value.value for value in values if isinstance(value, ast.Constant) and isinstance(value.value, str))


@dataclass
class CodeHistory:
    """The git history beneath one root, read once per sha."""

    root: Path
    cli_module: str
    commands: dict[str, frozenset[str]] = field(default_factory=dict)

    @property
    def cli_name(self) -> str:
        """The name the CLI module's package gives the project's commands."""
        return PurePosixPath(self.cli_module).parent.name

    def is_commit(self, sha: str) -> bool:
        """Whether git holds a commit at sha."""
        return git_exit_status(self.root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0

    def holds_path(self, sha: str, path: str) -> bool:
        """Whether the commit at sha holds a file or directory at path."""
        return git_exit_status(self.root, "cat-file", "-e", f"{sha}:{path.rstrip('/')}").returncode == 0

    def stage_commands(self, sha: str) -> frozenset[str]:
        """The commands the CLI module at sha declares, none when it holds no CLI module."""
        if sha not in self.commands:
            shown = git_exit_status(self.root, "show", f"{sha}:{self.cli_module}")
            self.commands[sha] = declared_commands(shown.stdout.decode("utf-8")) if shown.returncode == 0 else frozenset()
        return self.commands[sha]

    def package_sources(self, sha: str) -> list[str]:
        """The source at sha of each module in the CLI's package that declares a command or a group."""
        package = str(PurePosixPath(self.cli_module).parent)
        listed = git_exit_status(self.root, "grep", "-lE", CLI_SOURCE, sha, "--", f"{package}/*.py").stdout.decode("utf-8").splitlines()
        return [git_exit_status(self.root, "show", module).stdout.decode("utf-8") for module in listed]

    def declares_nested(self, sha: str, command: str) -> bool:
        """Whether the CLI's package at sha declares a command of several words: every word but the last a group's name, the last a command's."""
        groups: set[str] = set()
        commands: set[str] = set()
        for source in self.package_sources(sha):
            with contextlib.suppress(SyntaxError):
                groups |= declared_groups(source)
                commands |= declared_commands(source)
        *outer, last = command.split()
        return bool(outer) and last in commands and set(outer) <= groups - {self.cli_name}
