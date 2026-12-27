"""Things a user of the public package sees that no other test looks at."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
KEY_PAGE = "https://connect.garmin.com/app/settings/personalApiToken"


def test_every_hint_links_to_the_same_api_key_page() -> None:
    files = [*(ROOT / "src").rglob("*.py"), *ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
    links = {
        link
        for path in files
        for link in re.findall(
            r"https://connect\.garmin\.com/[\w/]*personalApiToken", path.read_text("utf-8")
        )
    }

    assert links == {KEY_PAGE}
