"""The shapes a project's schema declares for its records: the labels, fields or columns one carries, which of them it must, and whether a value fits."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from memento import Refusal


def one_line(text: str) -> str:
    """Admit a value that is not blank and carries no line break."""
    if not text.strip():
        raise ValueError("is empty")
    if text.splitlines() != [text]:
        raise ValueError("carries a line break")
    return text


def table_cell(text: str) -> str:
    """Admit a value fit for one table cell: not blank, one line, holding no '|'."""
    one_line(text)
    if "|" in text:
        raise ValueError("holds '|', which breaks a table row")
    return text


@dataclass(frozen=True)
class Shape:
    """The names a record's parts go by, in order, and the ones it must carry; noun and owner spell them in a refusal, as in "label 'x' is not a rule label"."""

    noun: str
    owner: str
    names: tuple[str, ...]
    required: tuple[str, ...]

    def missing(self, given: Mapping[str, object]) -> list[str]:
        """The required names given leaves out, in order."""
        return [name for name in self.required if name not in given]

    def admitted(self, given: Mapping[str, object], admit: Callable[[str], str]) -> dict[str, str]:
        """The given parts in the shape's order, an optional one given as null left out, refusing the first unknown, missing, non-text or unfit one."""
        for name in given:
            if name not in self.names:
                raise Refusal(f"{self.noun} '{name}' is not a {self.owner} {self.noun}; the {self.noun}s are: {', '.join(self.names)}")
        for name in self.missing(given):
            raise Refusal(f"{self.noun} '{name}' is missing")
        present = {name: given[name] for name in self.names if name in given and not (given[name] is None and name not in self.required)}
        admitted = {}
        for name, value in present.items():
            if not isinstance(value, str):
                raise Refusal(f"{self.noun} '{name}' is not text")
            try:
                admitted[name] = admit(value)
            except ValueError as unfit:
                raise Refusal(f"{self.noun} '{name}' {unfit}") from unfit
        return admitted

    def unsoundness(self, width: int | None = None) -> str | None:
        """Why the declared names cannot shape a record, or None: a repeated or blank name, a required one not declared, or one too wide for the label width."""
        if not self.names:
            return f"declares no {self.noun}s"
        if any(not isinstance(name, str) or not name.strip() for name in self.names):
            return f"declares a {self.noun} that is blank or not text"
        repeated = sorted({name for name in self.names if self.names.count(name) > 1})
        if repeated:
            return f"declares {', '.join(repeated)} twice"
        undeclared = [name for name in self.required if name not in self.names]
        if undeclared:
            return f"requires {', '.join(map(str, undeclared))}, which it does not declare"
        wide = [name for name in self.names if width is not None and len(name) >= width]
        if wide:
            return f"declares {', '.join(wide)}, which leaves no blank within the label width {width}"
        return None
