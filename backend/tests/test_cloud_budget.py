import asyncio
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from app.ingestion.cloud_budget import CloudBudgetExceeded, CloudPageBudget, single_upload_guard


def test_disabled_budget_blocks_uploads(tmp_path):
    budget = CloudPageBudget(tmp_path / 'budget.sqlite3', 0, 10)
    with pytest.raises(CloudBudgetExceeded, match='disabled'):
        budget.reserve('one', 1)
    assert budget.usage()['reserved_pages'] == 0


def test_concurrent_reservations_cannot_exceed_cap(tmp_path):
    path = tmp_path / 'budget.sqlite3'
    def reserve(i):
        try:
            CloudPageBudget(path, 20, 10).reserve(str(i), 3)
            return True
        except CloudBudgetExceeded:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(pool.map(reserve, range(20)))
    assert sum(accepted) == 6
    assert CloudPageBudget(path, 20, 10).usage()['reserved_pages'] == 18


def test_failed_attempts_are_not_refunded_or_retried(tmp_path):
    budget = CloudPageBudget(tmp_path / 'budget.sqlite3', 5, 5)
    budget.reserve('one', 5)
    budget.finish('one', None)
    restarted = CloudPageBudget(budget.path, 5, 5)
    for digest in ['one', 'two']:
        with pytest.raises(CloudBudgetExceeded):
            restarted.reserve(digest, 5)
    assert restarted.usage()['reserved_pages'] == 5


def test_completed_results_are_cached_without_another_reservation(tmp_path):
    budget = CloudPageBudget(tmp_path / 'budget.sqlite3', 5, 5)
    budget.reserve('one', 5)
    budget.finish('one', 'Parsed protocol')
    assert CloudPageBudget(budget.path, 0, 5).reserve('one', 5) == 'Parsed protocol'
    assert budget.usage()['reserved_pages'] == 5


def test_oversized_document_never_reserves_pages(tmp_path):
    budget = CloudPageBudget(tmp_path / 'budget.sqlite3', 20, 10)
    with pytest.raises(CloudBudgetExceeded, match='per-document'):
        budget.reserve('large', 11)
    assert budget.usage()['reserved_pages'] == 0


@pytest.mark.asyncio
async def test_sdk_upload_retries_are_blocked_but_polling_is_allowed():
    guard = single_upload_guard()
    await guard(httpx.Request('POST', 'https://example.test/api/parsing/upload'))
    await guard(httpx.Request('GET', 'https://example.test/result'))
    with pytest.raises(CloudBudgetExceeded, match='retry blocked'):
        await guard(httpx.Request('POST', 'https://example.test/api/parsing/upload'))
