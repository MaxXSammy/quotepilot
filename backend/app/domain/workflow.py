"""Which person may move a decision from which state to which. Pure rules."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from app.domain.roles import Role


class State(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"


class Action(StrEnum):
    SUBMIT = "submit"
    WITHDRAW = "withdraw"
    APPROVE = "approve"
    REJECT = "reject"
    REVISE = "revise"


# While a decision is submitted or approved, nothing it was based on may change.
LOCKING = frozenset({State.SUBMITTED, State.APPROVED})


@dataclass(frozen=True)
class _Rule:
    source: State
    target: State
    role: Role


RULES = {
    Action.SUBMIT: _Rule(State.DRAFT, State.SUBMITTED, Role.BUYER),
    Action.WITHDRAW: _Rule(State.SUBMITTED, State.DRAFT, Role.BUYER),
    Action.APPROVE: _Rule(State.SUBMITTED, State.APPROVED, Role.APPROVER),
    Action.REJECT: _Rule(State.SUBMITTED, State.REJECTED, Role.APPROVER),
    Action.REVISE: _Rule(State.REJECTED, State.DRAFT, Role.BUYER),
}


class MissingRole(Exception):
    pass


class WrongState(Exception):
    pass


class FourEyes(Exception):
    pass


class CommentRequired(Exception):
    pass


def transition(
    action: Action,
    state: State,
    roles: Collection[Role],
    *,
    contributed: bool,
    comment: str,
) -> State:
    """The new state, or the reason why the step is not allowed."""
    rule = RULES[action]
    if rule.role not in roles:
        raise MissingRole
    if state != rule.source:
        raise WrongState
    # Four eyes: whoever shaped the tender or the decision must not approve it.
    if action is Action.APPROVE and contributed:
        raise FourEyes
    if action is Action.REJECT and not comment.strip():
        raise CommentRequired
    return rule.target


def available(state: State, roles: Collection[Role], *, contributed: bool) -> list[Action]:
    return [
        action
        for action, rule in RULES.items()
        if rule.source == state
        and rule.role in roles
        and not (action is Action.APPROVE and contributed)
    ]
