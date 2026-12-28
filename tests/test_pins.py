"""One release of memento installs the same packages on any day: whatever stands beneath it is pinned."""

from importlib.metadata import requires

from packaging.requirements import Requirement


def required(name: str) -> list[Requirement]:
    here = (Requirement(line) for line in requires(name) or [])
    return [one for one in here if one.marker is None or one.marker.evaluate({"extra": ""})]


def test_every_package_beneath_memento_is_pinned_by_memento() -> None:
    own = required("memento")
    beneath, ahead = set(), [one.name for one in own]
    while ahead:
        name = ahead.pop().lower().replace("_", "-")
        if name not in beneath:
            beneath.add(name)
            ahead += [one.name for one in required(name)]
    pinned = {one.name for one in own if [mark.operator for mark in one.specifier] == ["=="]}
    assert beneath == pinned
