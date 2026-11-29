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
