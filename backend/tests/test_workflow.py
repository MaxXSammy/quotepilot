from itertools import product

import pytest

from app.domain import workflow
from app.domain.roles import Role
from app.domain.workflow import Action, State

ALLOWED = {
    (Action.SUBMIT, State.DRAFT, Role.BUYER): State.SUBMITTED,
    (Action.WITHDRAW, State.SUBMITTED, Role.BUYER): State.DRAFT,
    (Action.APPROVE, State.SUBMITTED, Role.APPROVER): State.APPROVED,
    (Action.REJECT, State.SUBMITTED, Role.APPROVER): State.REJECTED,
    (Action.REVISE, State.REJECTED, Role.BUYER): State.DRAFT,
}


@pytest.mark.parametrize(("action", "state", "role"), list(product(Action, State, Role)))
def test_only_the_listed_steps_are_possible(action: Action, state: State, role: Role) -> None:
    def step() -> State:
        return workflow.transition(action, state, {role}, contributed=False, comment="Grund")

    expected = ALLOWED.get((action, state, role))
    if expected is None:
        with pytest.raises((workflow.WrongState, workflow.MissingRole)):
            step()
    else:
        assert step() is expected
    assert (action in workflow.available(state, {role}, contributed=False)) == (
        expected is not None
    )


def test_a_contributor_must_not_approve_but_may_reject() -> None:
    roles = {Role.BUYER, Role.APPROVER}
    with pytest.raises(workflow.FourEyes):
        workflow.transition(Action.APPROVE, State.SUBMITTED, roles, contributed=True, comment="")
    available = workflow.available(State.SUBMITTED, roles, contributed=True)
    assert Action.APPROVE not in available
    assert Action.REJECT in available


@pytest.mark.parametrize("comment", ["", "   "])
def test_a_rejection_needs_a_comment(comment: str) -> None:
    with pytest.raises(workflow.CommentRequired):
        workflow.transition(
            Action.REJECT, State.SUBMITTED, {Role.APPROVER}, contributed=False, comment=comment
        )
