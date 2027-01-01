"""Which company uses which job board. Data by the career-ops contributors, see app/data/job_boards.tsv."""
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

REGISTRY = Path(__file__).parent.parent / "data" / "job_boards.tsv"


class Board(BaseModel):
    ats: str
    board: str  # for Workday: tenant/server/site
    name: str


@lru_cache(maxsize=1)
def registry() -> dict[tuple[str, str], Board]:
    rows = (line.split("\t") for line in REGISTRY.read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
    return {(ats, board.lower()): Board(ats=ats, board=board, name=name) for ats, board, name in rows}


def known_board(ats: str, board: str) -> Board:
    return registry().get((ats, board.lower())) or Board(ats=ats, board=board, name=board.split("/")[0])
