import re
from pathlib import Path
from uuid import UUID

from deploy.demo_install import render

IDS = [UUID(int=n) for n in (1, 2, 3)]


def test_console_installer_keeps_the_reviewed_sql():
    text = render(*IDS)
    assert not re.search(r"^\\|:'", text, re.MULTILINE)
    assert text.count("\nBEGIN;\n") == text.count("\nCOMMIT;") == 1
    for value in IDS:
        assert text.count(f"'{value}'") == 1
    guard = Path("deploy/demo_retention_guard.sql").read_text().strip()
    assert guard in text
    assert text.index("SET LOCAL ROLE migrator") < text.index("CREATE TABLE")
    assert text.index(guard[-20:]) < text.index("REVOKE SET OPTION FOR migrator")
