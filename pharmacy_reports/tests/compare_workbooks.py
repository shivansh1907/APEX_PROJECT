"""Regression check: compare two output folders cell by cell.

    python tests/compare_workbooks.py <expected_folder> <actual_folder>

Compares every workbook's sheet names, cell values / formulas, number formats, cell styles
(font, fill, border, alignment), merged
cells, column widths and chart count, plus the Data_Check text (ignoring the run-date line).
Exit code 0 = identical.
"""
import os
import sys
from openpyxl import load_workbook


def style(c):
    f = c.font
    return (f.name, f.sz, f.b, f.i, f.u, f.color.rgb if f.color is not None else None,
            c.fill.fill_type, c.fill.fgColor.rgb, c.border.left.style, c.border.right.style,
            c.border.top.style, c.border.bottom.style, c.alignment.horizontal, c.alignment.vertical,
            c.alignment.wrap_text)


def cmp_book(a, b, out):
    wa, wb = load_workbook(a), load_workbook(b)
    if wa.sheetnames != wb.sheetnames:
        out.append(f'sheet names differ: {wa.sheetnames} vs {wb.sheetnames}')
        return
    for name in wa.sheetnames:
        sa, sb = wa[name], wb[name]
        if (sa.max_row, sa.max_column) != (sb.max_row, sb.max_column):
            out.append(f'{name}: size {sa.max_row}x{sa.max_column} vs {sb.max_row}x{sb.max_column}')
        n = ns = 0
        for ra, rb in zip(sa.iter_rows(), sb.iter_rows()):
            for ca, cb in zip(ra, rb):
                if ca.value != cb.value or ca.number_format != cb.number_format:
                    n += 1
                    if n <= 5:
                        out.append(f'{name}!{ca.coordinate}: {ca.value!r} [{ca.number_format}] vs {cb.value!r} [{cb.number_format}]')
                elif style(ca) != style(cb):
                    ns += 1
                    if ns <= 3:
                        out.append(f'{name}!{ca.coordinate}: style {style(ca)} vs {style(cb)}')
        if n > 5:
            out.append(f'{name}: {n} differing cells in total')
        if ns > 3:
            out.append(f'{name}: {ns} cells with different formatting in total')
        if sorted(map(str, sa.merged_cells.ranges)) != sorted(map(str, sb.merged_cells.ranges)):
            out.append(f'{name}: merged cells differ')
        if len(sa._charts) != len(sb._charts):
            out.append(f'{name}: chart count {len(sa._charts)} vs {len(sb._charts)}')
        wa_ = {k: v.width for k, v in sa.column_dimensions.items()}
        wb_ = {k: v.width for k, v in sb.column_dimensions.items()}
        if wa_ != wb_:
            out.append(f'{name}: column widths differ')


def main(exp, act):
    problems = []
    fa = sorted(os.listdir(exp))
    fb = sorted(os.listdir(act))
    if fa != fb:
        problems.append(f'file lists differ:\n  {fa}\n  {fb}')
    for f in sorted(set(fa) & set(fb)):
        pa, pb = os.path.join(exp, f), os.path.join(act, f)
        if f.endswith('.xlsx'):
            out = []
            cmp_book(pa, pb, out)
            print(f'{f}: {"OK" if not out else "DIFFERENT"}')
            problems += [f'{f}: {x}' for x in out]
        elif f.endswith('.txt'):
            la = [x for x in open(pa, encoding='utf-8').read().split('\n') if not x.startswith('Run date:')]
            lb = [x for x in open(pb, encoding='utf-8').read().split('\n') if not x.startswith('Run date:')]
            print(f'{f}: {"OK" if la == lb else "DIFFERENT"}')
            if la != lb:
                problems.append(f'{f}: text differs')
    for p in problems:
        print('  ' + p)
    print('IDENTICAL' if not problems else f'{len(problems)} difference(s)')
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
