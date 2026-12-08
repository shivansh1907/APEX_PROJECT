"""Shared Excel formatting helpers (openpyxl). Moved unchanged from pharmacy_reports.py."""
import numpy as np
import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.chart import BarChart, Reference
from openpyxl.worksheet.properties import PageSetupProperties

NAVY = '1F3864'
LIGHT = 'D9E2F3'
_thin = Side(style='thin', color='BFBFBF')
BORDER = Border(top=_thin, bottom=_thin, left=_thin, right=_thin)


class _SharedFont(Font):
    """A Font that is never changed after it is made, so its hash is worked out once.
    openpyxl hashes the font on every `cell.font = ...` to find it in the workbook's style list;
    for a normal Font that rebuilds the hash from all its fields each time, which was most of the
    time spent writing the workbooks (380,000+ cells in Report 1)."""

    def __hash__(self):
        h = self.__dict__.get('_shared_hash')
        if h is None:
            h = Font.__hash__(self)
            self.__dict__['_shared_hash'] = h
        return h


# openpyxl builds each style class's list of fields from that class's own body, so a subclass
# must take Font's lists, or its fonts are saved empty.
for _k in ('__attrs__', '__elements__', '__nested__', '__namespaced__'):
    setattr(_SharedFont, _k, getattr(Font, _k))

_FONTS = {}


def F(**k):
    """Arial font, size 10 unless given. The same look always returns the same (shared) object."""
    key = tuple(sorted(k.items()))
    f = _FONTS.get(key)
    if f is None:
        kk = dict(k)
        f = _FONTS[key] = _SharedFont(name='Arial', size=kk.pop('size', 10), **kk)
    return f


def title(ws, text, sub=None):
    ws['A1'] = text
    ws['A1'].font = F(size=16, bold=True, color=NAVY)
    if sub:
        ws['A2'] = sub
        ws['A2'].font = F(italic=True, color='595959')
    ws.sheet_view.showGridLines = False


def header(ws, row, cols, start=1, height=32):
    for i, c in enumerate(cols):
        x = ws.cell(row=row, column=start + i, value=c)
        x.font = F(bold=True, color='FFFFFF')
        x.fill = PatternFill('solid', fgColor=NAVY)
        x.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        x.border = BORDER
    ws.row_dimensions[row].height = height


def put_df(ws, df, row, fmts=None, start=1):
    fmts = fmts or {}
    for r, vals in enumerate(df.itertuples(index=False), start=row):
        for c, v in enumerate(vals, start=start):
            if hasattr(v, 'to_pydatetime'):
                v = v.to_pydatetime()
            elif isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating,)):
                v = float(v)
            if v is not None and not isinstance(v, str):
                try:
                    if pd.isna(v):
                        v = None
                except Exception:
                    pass
            x = ws.cell(row=r, column=c, value=v)
            x.font = F()
    for j, col in enumerate(df.columns):
        f = fmts.get(col)
        if f:
            for r in range(row, row + len(df)):
                ws.cell(row=r, column=start + j).number_format = f


def widths(ws, w):
    for i, x in enumerate(w, start=1):
        ws.column_dimensions[L(i)].width = x


def total_row(ws, row, label, formulas, first_col=1, fmt='#,##0'):
    ws.cell(row=row, column=first_col, value=label)
    for c, fm in formulas.items():
        ws.cell(row=row, column=c, value=fm).number_format = fmt
    for c in range(first_col, max(formulas) + 1):
        x = ws.cell(row=row, column=c)
        x.font = F(bold=True)
        x.fill = PatternFill('solid', fgColor=LIGHT)
        x.border = BORDER


def box(ws, r1, r2, c1, c2, fmt_by_col=None, bold_last=False):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            x = ws.cell(row=r, column=c)
            x.border = BORDER
            if not (bold_last and r == r2):
                x.font = F()
            if fmt_by_col and c in fmt_by_col:
                x.number_format = fmt_by_col[c]


def note_block(ws, row, lines, col=1, width=12):
    ws.cell(row=row, column=col, value='Notes and assumptions').font = F(bold=True, color=NAVY, size=11)
    for i, t in enumerate(lines, start=1):
        c = ws.cell(row=row + i, column=col, value='• ' + t)
        c.font = F(color='404040')
        c.alignment = Alignment(wrap_text=True, vertical='top')
        ws.merge_cells(start_row=row + i, start_column=col, end_row=row + i, end_column=col + width - 1)
        ws.row_dimensions[row + i].height = max(15, 15 * (len(t) // (width * 12) + 1))


def notes_sheet(wb, lines):
    ws = wb.create_sheet('Notes')
    title(ws, 'Notes, definitions and data checks')
    for i, t in enumerate(lines, start=3):
        c = ws.cell(row=i, column=1, value='• ' + t)
        c.font = F()
        c.alignment = Alignment(wrap_text=True, vertical='top')
        ws.row_dimensions[i].height = 30
    ws.column_dimensions['A'].width = 150


def finish(wb, path):
    for ws in wb.worksheets:
        ws.page_setup.orientation = 'landscape'
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    wb.save(path)


def bar_chart(ws, title_, data_col, hdr_row, first, last, cat_col, anchor, horizontal=True, fmt='#,##0'):
    ch = BarChart()
    ch.type = 'bar' if horizontal else 'col'
    ch.title = title_
    ch.add_data(Reference(ws, min_col=data_col, min_row=hdr_row, max_row=last), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=cat_col, min_row=first, max_row=last))
    ch.legend = None
    ch.roundedCorners = False
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.y_axis.numFmt = fmt
    ch.gapWidth = 60
    ch.height = 9
    ch.width = 17
    if horizontal:
        ch.x_axis.scaling.orientation = 'maxMin'
        ch.y_axis.crosses = 'max'
    ws.add_chart(ch, anchor)
