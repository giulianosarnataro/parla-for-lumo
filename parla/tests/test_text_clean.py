import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from server.text_clean import clean_for_speech, CODE_PHRASE

def test_markdown():
    assert clean_for_speech("## Titolo\n**Grassetto** e *corsivo*.") == "Titolo Grassetto e corsivo."

def test_code_blocks():
    out = clean_for_speech("Ecco:\n```python\nprint('x')\n```\n```js\nx()\n```\nFine.")
    assert out.count(CODE_PHRASE) == 1 and "print" not in out

def test_dom_marker_and_url():
    out = clean_for_speech("Vedi [[CODE_BLOCK]] e https://www.example.com/a/b?c=1 ora.")
    assert CODE_PHRASE in out and "link a example.com" in out and "?" not in out

def test_links_lists_tables():
    assert clean_for_speech("- [Proton](https://proton.me) è svizzera") == "Proton è svizzera"
    assert clean_for_speech("1. primo") == "1: primo"
    assert "|" not in clean_for_speech("| a | b |\n|---|---|\n| 1 | 2 |")

def test_empty():
    assert clean_for_speech("***") == "" and clean_for_speech("🙂") == ""

def test_ui_labels():
    assert clean_for_speech("Conversazione crittografata Ciao, eccomi.") == "Ciao, eccomi."

def test_commands():
    from server.commands import parse_command, fix_lumo, EchoGuard
    assert parse_command(fix_lumo("Ehi lume, chi era Dante?")) == ("wake", "Chi era Dante?")
    assert parse_command("Basta, parlami di Milano")[0] == "stop"
    assert parse_command("Il lume della candela")[0] is None
    g = EchoGuard(); g.spoken("Oggi a Roma c'è il sole.")
    assert g.is_echo("a Roma c'è il sole") and not g.is_echo("stop, parlami di Milano")
