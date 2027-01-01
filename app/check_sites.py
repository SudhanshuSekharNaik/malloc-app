"""Shows which starter companies can be read right now, and why the others can't.

Run: python -m app.check_sites
"""
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.services.job_boards import _new_client, _read_board, starter_boards


def _reason(problem: Exception) -> str:
    if isinstance(problem, httpx.HTTPStatusError):
        resp = problem.response
        blocked = ", Cloudflare check" if resp.headers.get("cf-mitigated") else ""
        return f"HTTP {resp.status_code}{blocked}: {' '.join(resp.text.split())[:120]}"
    return f"{type(problem).__name__}: {problem}"[:160]


def main() -> None:
    boards = starter_boards()
    with _new_client() as client, ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda board: _read_board(client, board, ["engineer"], ["India"]), boards))
    for board, found in zip(boards, results):
        works = isinstance(found, list)
        print(f"{'OK  ' if works else 'FAIL'} {board.name:<30} {f'{len(found)} jobs' if works else _reason(found)}")
    print(f"\n{sum(isinstance(found, list) for found in results)} of {len(boards)} work")


if __name__ == "__main__":
    main()
