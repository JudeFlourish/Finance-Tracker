"""Forecasting methods for one series of monthly totals, and choosing between them (US-18).

A series is a list of monthly amounts, oldest first, with 0 for a month
without any. Every method answers one question: "what will next month be?".

Which method is best differs per person and per category: rent is the same
every month, food slowly goes up, heating is high every winter. So each
series is tested on its own past (a backtest): every method forecasts each of
the last few months from the months before it, and the one that was off by the
least wins. With too little history to test, the 3-month average is used.
"""
from dataclasses import dataclass
from typing import Callable

# below this many months there is too little to test on
MIN_MONTHS_TO_TEST = 6
# how many of the latest months every method is tested on: a whole year, so every season is in it
TEST_MONTHS = 12
SEASON = 12


def _mean(values):
    return sum(values) / len(values)


def average(series, months=3):
    """The last 3 months averaged (fewer when there are fewer). The benchmark."""
    return _mean(series[-months:])


def smoothing(alpha):
    """Simple exponential smoothing: an average where newer months count more.

    alpha near 1 follows the latest month, near 0 changes slowly.
    """
    def predict(series):
        level = series[0]
        for value in series[1:]:
            level = alpha * value + (1 - alpha) * level
        return level
    return predict


def trend(alpha, beta, damping=0.9):
    """Holt's method: a level plus a trend (how much it changes each month).

    The trend is damped, so a few rising months are not carried on forever.
    """
    def predict(series):
        if len(series) < 3:
            return None
        level, slope = series[0], series[1] - series[0]
        for value in series[1:]:
            previous = level
            level = alpha * value + (1 - alpha) * (previous + damping * slope)
            slope = beta * (level - previous) + (1 - beta) * damping * slope
        return level + damping * slope
    return predict


def same_month_last_year(series):
    """Seasonal naive: next month is what the same month was a year ago."""
    if len(series) < SEASON:
        return None
    return series[-SEASON]


def last_year_and_recent_change(series):
    """The same month a year ago, moved up or down by how much the last 3
    months differ from the same 3 months a year before."""
    if len(series) < SEASON + 3:
        return None
    change = _mean(series[-3:]) - _mean(series[-SEASON - 3:-SEASON])
    return series[-SEASON] + change


@dataclass(frozen=True)
class Method:
    name: str
    predict: Callable


# the benchmark first: when two methods are as good, the simpler one is kept
BASELINE = Method("3-month average", average)
METHODS = [
    BASELINE,
    Method("Weighted average (recent months count more)", smoothing(0.3)),
    Method("Weighted average (recent months count more)", smoothing(0.6)),
    Method("Trend", trend(0.5, 0.2)),
    Method("Trend", trend(0.8, 0.4)),
    Method("Same month last year", same_month_last_year),
    Method("Last year + recent change", last_year_and_recent_change),
]


def _forecast(method, series):
    value = method.predict(series)
    # money spent is never negative, a falling trend stops at 0
    return None if value is None else max(0.0, value)


def backtest(method, series, months=TEST_MONTHS):
    """Mean absolute error in $ over the last months, each forecast only from
    the months before it. None when the method can't forecast all of them."""
    errors = []
    for t in range(len(series) - months, len(series)):
        predicted = _forecast(method, series[:t]) if t > 0 else None
        if predicted is None:
            return None
        errors.append(abs(predicted - series[t]))
    return _mean(errors)


@dataclass(frozen=True)
class Prediction:
    value: float
    method: str
    error: float | None           # its backtest error in $, None when not tested
    baseline_error: float | None  # the 3-month average's error on the same months


def predict(series):
    """The next month of series, by the method that was best on its past."""
    if len(series) < MIN_MONTHS_TO_TEST:
        return Prediction(round(_forecast(BASELINE, series), 2), BASELINE.name, None, None)
    months = min(TEST_MONTHS, len(series) - 3)
    scored = [(error, i) for i, method in enumerate(METHODS)
              if (error := backtest(method, series, months)) is not None]
    # lowest error wins; on a tie the earlier (simpler) one
    error, best = min(scored)
    return Prediction(
        value=round(_forecast(METHODS[best], series), 2),
        method=METHODS[best].name,
        error=round(error, 2),
        baseline_error=round(backtest(BASELINE, series, months), 2),
    )
