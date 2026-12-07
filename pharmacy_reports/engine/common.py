"""Constants and small helpers shared by every engine module."""
import contextvars
import pandas as pd

EP = pd.Timestamp('1899-12-30')  # Excel date-serial epoch
SALES_NUM = ['Bill Dt', 'Qty', 'Sale Rate', 'Sale Val', 'Barcode', 'Expiry Dt', 'Discount', 'Tax Val', 'Discount %']
GRN_NUM = ['Qty Unit', 'Qty Bonus', 'Packing', 'Qty', 'Sale Rate', 'Sale Value', 'Exp Dt', 'PO Dt', 'Grn Dt', 'GST %']


class EngineError(Exception):
    """A problem with the input data that stops the run (shown to the user as-is)."""


# Where log lines go besides stdout. A context variable, so a pipeline running in a
# background thread (the API) can capture its own log without affecting other threads.
_log_sink = contextvars.ContextVar('log_sink', default=None)


def set_log_sink(fn):
    return _log_sink.set(fn)


def log(msg):
    print(msg, flush=True)
    sink = _log_sink.get()
    if sink is not None:
        try:
            sink(str(msg))
        except Exception:
            pass


def month_labels(months):
    return [pd.Timestamp(m + '-01').strftime('%b-%y') for m in months]


def halves(n):
    """Indices of the earlier and later halves of n months (middle month dropped if n is odd)."""
    h = n // 2
    return list(range(0, h)), list(range(n - h, n))
