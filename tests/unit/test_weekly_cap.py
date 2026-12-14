from releasi.scheduler.runner import weekly_budget_remaining


def test_no_cap():
    assert weekly_budget_remaining(None, 500) is None
    assert weekly_budget_remaining(0, 10) is None


def test_remaining_and_floor():
    assert weekly_budget_remaining(170, 0) == 170
    assert weekly_budget_remaining(170, 132) == 38
    assert weekly_budget_remaining(170, 170) == 0
    assert weekly_budget_remaining(170, 266) == 0
