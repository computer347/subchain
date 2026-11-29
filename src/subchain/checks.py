"""Automated assertions on pipeline output (SPEC acceptance criterion 2)."""
import pandas as pd


class PointInTimeViolation(Exception):
    pass


def assert_point_in_time(events: pd.DataFrame) -> None:
    """Raise if any event used a sub-award reported in or after the event month (usable_from > event date), or a share
    count filed on/after the event date. Needs columns event_id, event_date, max_usable_from, shares_filed."""
    d = pd.to_datetime(events["event_date"])
    bad_sub = events[~(pd.to_datetime(events["max_usable_from"]) <= d)]
    bad_fil = events[~(pd.to_datetime(events["shares_filed"]) < d)]
    msgs = []
    if len(bad_sub):
        msgs.append(f"{len(bad_sub)} event(s) use a sub-award not yet public: {bad_sub.event_id.tolist()[:5]}")
    if len(bad_fil):
        msgs.append(f"{len(bad_fil)} event(s) use a filing dated on/after the event: {bad_fil.event_id.tolist()[:5]}")
    if msgs:
        raise PointInTimeViolation("; ".join(msgs))


class SealedTestSetViolation(Exception):
    pass


def assert_not_test_set(event_dates, final_run: bool = False) -> None:
    """SPEC split: events after SPLIT_VALIDATION_END (FY2024-FY2025) are the sealed test set."""
    from subchain import config

    late = pd.to_datetime(pd.Series(event_dates)) > pd.Timestamp(config.SPLIT_VALIDATION_END)
    if late.any() and not final_run:
        raise SealedTestSetViolation(f"{int(late.sum())} event date(s) fall in the sealed test set (after "
                                     f"{config.SPLIT_VALIDATION_END}); only the final run may evaluate them")
