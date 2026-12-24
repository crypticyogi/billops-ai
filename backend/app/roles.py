"""Demo roles. This is NOT authentication.

The browser sends the chosen role in a header without a password, so anyone can claim
any role. The permission checks behind it are real. A real login would only replace
this file.
"""

from typing import Annotated, Literal

from fastapi import Depends, Header, HTTPException

Role = Literal["clerk", "team_lead"]


def _optional_role(x_demo_role: Annotated[Role | None, Header()] = None) -> Role | None:
    return x_demo_role


OptionalRole = Annotated[Role | None, Depends(_optional_role)]


def _role(role: OptionalRole) -> Role:
    if role is None:
        raise HTTPException(401, "Choose a demo role first (header X-Demo-Role).")
    return role


CurrentRole = Annotated[Role, Depends(_role)]
