"""Every clarification the services raise gets an Urdu line."""

import ast
import pathlib

from app.modules.agents.replies import compose_reply
from app.modules.commands.urdu_messages import bilingual, has_urdu, to_urdu, urdu_line

SERVICE = pathlib.Path(__file__).resolve().parents[2] / "app/modules/commands/service.py"


def _clarification_samples() -> list[str]:
    """English text of every request_clarification(...) call, f-string parts filled with X."""
    tree = ast.parse(SERVICE.read_text(encoding="utf-8"))
    samples: list[str] = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "request_clarification"
            and len(node.args) == 2
        ):
            continue
        arg = node.args[1]
        parts: list[str] = []
        for piece in arg.values if isinstance(arg, ast.JoinedStr) else [arg]:
            if isinstance(piece, ast.Constant) and isinstance(piece.value, str):
                parts.append(piece.value)
            else:
                parts.append("X")
        text = "".join(parts)
        if text and text != "X":
            samples.append(text)
    return samples


def test_every_service_clarification_has_an_urdu_rule() -> None:
    samples = _clarification_samples()
    assert len(samples) >= 30
    missing = [s for s in samples if not has_urdu(s) and to_urdu(s) is None]
    assert missing == []


def test_bilingual_and_reply_line() -> None:
    message = "Only 5 kg are available to sell."
    text = bilingual(message)
    urdu, english = text.split("\n")
    assert urdu == "صرف 5 کلو دستیاب ہیں۔"
    assert english == message
    assert urdu_line(text) == urdu
    assert bilingual(text) == text  # already Urdu: unchanged
    assert bilingual("Something unexpected?").startswith("مزید وضاحت درکار ہے۔")
    reply = compose_reply({"status": "needs_clarification", "clarification_message": text})
    assert reply == urdu
