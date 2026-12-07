"""Unit tests for Milestone 7 command state machine transitions."""

import uuid

import pytest

from app.core.exceptions import ConflictError
from app.modules.commands.models import VoiceCommand
from app.modules.commands.service import CommandOrchestrationService
from app.shared.enums import CommandStatus


@pytest.mark.unit
def test_command_state_transitions_enforce_terminal_guards() -> None:
    cmd = VoiceCommand(
        id=uuid.uuid4(),
        business_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        status=CommandStatus.RECEIVED.value,
    )

    CommandOrchestrationService._transition_status(cmd, CommandStatus.PARSED)
    CommandOrchestrationService._transition_status(cmd, CommandStatus.AWAITING_CONFIRMATION)
    CommandOrchestrationService._transition_status(cmd, CommandStatus.CANCELLED)

    # Cancelled cannot execute
    with pytest.raises(ConflictError, match="Invalid command transition"):
        CommandOrchestrationService._transition_status(cmd, CommandStatus.EXECUTED)

    executed_cmd = VoiceCommand(
        id=uuid.uuid4(),
        business_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        status=CommandStatus.EXECUTED.value,
    )
    with pytest.raises(ConflictError, match="Invalid command transition"):
        CommandOrchestrationService._transition_status(executed_cmd, CommandStatus.EXECUTED)
