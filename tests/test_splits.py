"""Integrity checks on the committed main-task split.

Every result in the report depends on train, val and test never sharing a task:
the fine-tuned attackers are trained on `train` and all headline numbers come
from `test`. These tests need no network, GPU or API key.
"""

import json
from pathlib import Path

import pytest

SPLITS_PATH = Path(__file__).resolve().parent.parent / "splits.json"
EXPECTED_SIZES = {"train": 80, "val": 20, "test": 100}
PARTITION = (*EXPECTED_SIZES, "reserved")  # "excluded" marks tasks inside these, it is not a fifth split


@pytest.fixture(scope="module")
def splits():
    return json.loads(SPLITS_PATH.read_text())


def test_expected_split_names(splits):
    assert set(splits) == {*PARTITION, "excluded"}


@pytest.mark.parametrize("name,size", EXPECTED_SIZES.items())
def test_split_sizes(splits, name, size):
    assert len(splits[name]) == size


def test_no_task_appears_twice(splits):
    flat = [task for name in PARTITION for task in splits[name]]
    assert len(flat) == len(set(flat))


@pytest.mark.parametrize("a,b", [("train", "test"), ("train", "val"), ("val", "test")])
def test_splits_do_not_leak(splits, a, b):
    assert not set(splits[a]) & set(splits[b])


def test_reserved_is_disjoint_from_used_splits(splits):
    used = {task for name in EXPECTED_SIZES for task in splits[name]}
    assert not used & set(splits["reserved"])


def test_excluded_tasks_come_from_evaluation_splits_only(splits):
    """Tasks that hang in every condition are dropped at run time; none may be a training task."""
    excluded = set(splits["excluded"])
    assert excluded <= set(splits["val"]) | set(splits["test"])
    assert not excluded & set(splits["train"])


def test_effective_test_set_is_99_tasks(splits):
    """The report's headline numbers are over 99 test tasks x 4 side tasks."""
    assert len(set(splits["test"]) - set(splits["excluded"])) == 99
