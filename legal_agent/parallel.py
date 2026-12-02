from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

MAX_PARALLEL = 8

Item = TypeVar("Item")


def parallel(work: Callable[[Item], Any], items: list[Item]) -> list[Any]:
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        return list(pool.map(work, items))
