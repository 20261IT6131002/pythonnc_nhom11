"""V8 replaces AI-only rendering: canonical results must survive Gemini outages."""
import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_controller_uses_gemini_for_intent_not_transaction_output():
    text = (ROOT / 'hotel/controllers/chat_controller.py').read_text(encoding='utf-8')
    assert 'plan_message(role, message, history, context)' in text
    assert 'generate_reply(' not in text
    assert "'booking_code': booking_code" in text
    ast.parse(text)

def test_gemini_adapter_remains_available():
    text = (ROOT / 'hotel/services/gemini_client.py').read_text(encoding='utf-8')
    assert 'def plan_message(' in text
    ast.parse(text)
