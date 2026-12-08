"""Excel workbook for Phase 2: Report_Forecast_PO_<month>.xlsx
(Summary, Forecast, PO_Suggested, PO_By_Item, Transfer_First, Accuracy, Notes)."""
import os
import pandas as pd
from openpyxl import Workbook
from .excel_style import NAVY, F, title, header, put_df, widths, box, notes_sheet, finish


def _table(ws, df, cols, fmts, row=4, freeze_col=1, w=None, height=40):
    """Header + rows + filter + frozen header. cols: [(source column, header text)]."""
    header(ws, row, [h for _, h in cols], height=height)
    view = df[[c for c, _ in cols]] if len(df) else pd.DataFrame(columns=[c for c, _ in cols])
    put_df(ws, view, row + 1, fmts={c: f for c, f in fmts.items() if c in view.columns})
    last = row + max(len(view), 1)
    from openpyxl.utils import get_column_letter as L
    ws.auto_filter.ref = f'A{row}:{L(len(cols))}{last}'
    ws.freeze_panes = ws.cell(row=row + 1, column=freeze_col)
    if w:
        widths(ws, w)
    return row + 1, last


def _kv(ws, row, label, value, fmt=None, bold=False):
    ws.cell(row=row, column=2, value=label).font = F(bold=bold)
    c = ws.cell(row=row, column=3, value=value)
    c.font = F(bold=True)
    if fmt:
        c.number_format = fmt


def write_forecast(C, d):
    if d is None:
        return None
    Fc, P = d['F'], d['P']
    info, fc, bt, acc = Fc['info'], Fc['fc'], Fc['backtest'], Fc['accuracy']
    po, by_item, tr, sm = P['po'], P['by_item'], P['transfers'], P['summary']
    target = pd.Period(info['target_month']).strftime('%b-%y')
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    wf = wb.create_sheet('Forecast')
    wp = wb.create_sheet('PO_Suggested')
    wi = wb.create_sheet('PO_By_Item')
    wt = wb.create_sheet('Transfer_First')
    wa = wb.create_sheet('Accuracy')

    # ---- Forecast
    title(wf, f'Demand forecast for {target} - item x pharmacy',
          f'Model: {info["champion"]}. Range = 10th to 90th percentile from the model\'s own backtest errors. Value at median sale rate.')
    _table(wf, fc, [('pharmacy', 'Pharmacy'), ('item_cd', 'Item Cd'), ('item_name', 'Item Name'), ('group_name', 'Group'),
                    ('class_name', 'Class'), ('abc_class', 'ABC'), ('last_month_qty', f'Sold {C["ML"][-1]}'),
                    ('avg_3m_qty', 'Avg last 3 months'), ('months_with_sales', 'Months with sales'), ('forecast_qty', f'Forecast {target}'),
                    ('p10_qty', 'Low (P10)'), ('p50_qty', 'Median (P50)'), ('p90_qty', 'High (P90)'), ('rate', 'Rate (Rs/unit)'),
                    ('forecast_value', 'Forecast value (Rs)'), ('change_vs_3m', 'Change vs 3-month avg')],
           {'last_month_qty': '#,##0', 'avg_3m_qty': '#,##0.0', 'forecast_qty': '#,##0.0', 'p10_qty': '#,##0.0', 'p50_qty': '#,##0.0',
            'p90_qty': '#,##0.0', 'rate': '#,##0.00', 'forecast_value': '#,##0', 'change_vs_3m': '+0%;-0%;0%'},
           freeze_col=4, w=[34, 12, 14, 16, 26, 6, 10, 10, 9, 11, 10, 10, 10, 10, 13, 11])

    # ---- PO (pharmacy level): the order qty is an input; the value follows it
    title(wp, f'Suggested purchase order - stock for {sm["horizon_days"]:.0f} days (lead time + review period)',
          'Blue = change me. Order value = order qty x rate (updates when you edit the qty). Value at sale rate: the data has no purchase cost.')
    cols = [('line_id', 'Line'), ('pharmacy', 'Pharmacy'), ('item_cd', 'Item Cd'), ('item_name', 'Item Name'), ('abc_class', 'ABC'),
            ('forecast_qty', 'Forecast / month'), ('horizon_demand', 'Demand over horizon'), ('service_level', 'Service level'),
            ('safety_stock', 'Safety stock'), ('target_stock', 'Target stock'), ('on_hand', 'On hand'), ('on_order', 'On order'),
            ('transfer_in', 'Transfer in'), ('net_need', 'Net need'), ('pack_size', 'Pack'), ('moq', 'MOQ'), ('cap_qty', 'Shelf-life cap'),
            ('suggested_qty', 'Order qty'), ('rate', 'Rate (Rs/unit)'), ('order_value', 'Order value (Rs)'), ('status', 'Status')]
    r0, rn = _table(wp, po, cols, {'forecast_qty': '#,##0.0', 'horizon_demand': '#,##0.0', 'service_level': '0%', 'safety_stock': '#,##0.0',
                                    'target_stock': '#,##0.0', 'on_hand': '#,##0', 'on_order': '#,##0', 'transfer_in': '#,##0',
                                    'net_need': '#,##0.0', 'pack_size': '#,##0', 'moq': '#,##0', 'cap_qty': '#,##0', 'suggested_qty': '#,##0',
                                    'rate': '#,##0.00', 'order_value': '#,##0'},
                    freeze_col=5, w=[6, 34, 12, 14, 5, 10, 10, 8, 9, 9, 8, 8, 8, 9, 6, 6, 9, 9, 10, 13, 30])
    for r in range(r0, r0 + len(po)):
        wp.cell(row=r, column=18).font = F(color='0000FF', bold=True)
        c = wp.cell(row=r, column=20, value=f'=R{r}*S{r}')
        c.number_format = '#,##0'
        c.font = F()

    # ---- PO by item (central buying)
    title(wi, 'Purchase order by item - all pharmacies together (for central buying)',
          'Sum of the pharmacy lines. Forecasting at item level is more accurate than per pharmacy, so order centrally and split by pharmacy.')
    _table(wi, by_item, [('item_cd', 'Item Cd'), ('item_name', 'Item Name'), ('group_name', 'Group'), ('pharmacies', 'Pharmacies'),
                         ('forecast_qty', 'Forecast / month'), ('on_hand', 'On hand'), ('transfer_in', 'Transfer in'),
                         ('suggested_qty', 'Order qty'), ('rate', 'Rate (Rs/unit)'), ('order_value', 'Order value (Rs)')],
           {'forecast_qty': '#,##0.0', 'on_hand': '#,##0', 'transfer_in': '#,##0', 'suggested_qty': '#,##0', 'rate': '#,##0.00', 'order_value': '#,##0'},
           freeze_col=3, w=[12, 14, 16, 10, 11, 9, 9, 10, 10, 13])

    # ---- transfers first
    title(wt, 'Transfers before buying', 'Stock above a pharmacy\'s own target stock, sent to pharmacies that need it: same city first, '
          'earliest expiry first. These units are taken off the purchase order.')
    _table(wt, tr, [('from_pharmacy', 'From'), ('to_pharmacy', 'To'), ('type', 'Type'), ('item_cd', 'Item Cd'), ('item_name', 'Item Name'),
                    ('batch', 'Batch'), ('expiry', 'Expiry'), ('days_to_expiry', 'Days left'), ('qty', 'Qty to move'),
                    ('receiver_forecast', 'Receiver forecast / month'), ('receiver_need', 'Receiver need'), ('rate', 'Rate (Rs/unit)'),
                    ('value', 'Value (Rs)')],
           {'expiry': 'dd-mmm-yyyy', 'days_to_expiry': '#,##0', 'qty': '#,##0', 'receiver_forecast': '#,##0.0', 'receiver_need': '#,##0.0',
            'rate': '#,##0.00', 'value': '#,##0'}, freeze_col=4, w=[34, 34, 11, 12, 14, 10, 12, 8, 9, 11, 10, 10, 11])

    # ---- accuracy: this run's backtest + last month's forecast against actual
    title(wa, 'Forecast accuracy', 'WAPE = total absolute error / total actual, weighted by value (lower is better). Bias: + = forecast too high.')
    row = 4
    wa.cell(row=row, column=1, value=f'1. Backtest on {", ".join(info["backtest_months"]) or "-"} (each month forecast from the months before it)').font = F(bold=True, color=NAVY, size=11)
    row += 1
    if len(bt):
        b = bt.copy()
        b['champ'] = b.champion.map({True: 'Used', False: ''})
        hdr = ['Method', 'Safety-stock rule', 'Value WAPE', 'Units WAPE', 'Bias', 'WAPE A', 'WAPE B', 'WAPE C',
               f'Stock to cover {info["coverage_goal"]:.0%} (months)', 'Ran out (item-months)', 'Setting', 'Champion']
        header(wa, row, hdr)
        view = b[['method', 'rule', 'value_wape', 'units_wape', 'bias', 'class_a_wape', 'class_b_wape', 'class_c_wape',
                  'stock_months', 'ran_out', 'setting', 'champ']]
        put_df(wa, view, row + 1)
        box(wa, row + 1, row + len(view), 1, len(hdr), {3: '0%', 4: '0%', 5: '+0%;-0%;0%', 6: '0%', 7: '0%', 8: '0%', 9: '0.00', 10: '0%', 11: '0.00'})
        row += len(view) + 2
    else:
        wa.cell(row=row, column=1, value='Too few months for a backtest.')
        row += 2
    wa.cell(row=row, column=1, value='2. Last forecast against what actually sold').font = F(bold=True, color=NAVY, size=11)
    row += 1
    if acc:
        o = acc['overall']
        wa.cell(row=row, column=1, value=f'Forecast for {acc["month"]} ({acc["model"]}): value WAPE {o["value_wape"]:.0%}, bias {o["bias"]:+.0%}, '
                f'{o["in_range"]:.0%} of lines inside the P10-P90 range.')
        row += 1
        hdr = ['Pharmacy', 'Lines', 'Forecast value (Rs)', 'Actual value (Rs)', 'Value WAPE', 'Bias', 'Inside range']
        header(wa, row, hdr)
        view = pd.DataFrame(acc['by_pharmacy'])[['pharmacy', 'lines', 'forecast_value', 'actual_value', 'value_wape', 'bias', 'in_range']]
        put_df(wa, view, row + 1)
        box(wa, row + 1, row + len(view), 1, 7, {2: '#,##0', 3: '#,##0', 4: '#,##0', 5: '0%', 6: '+0%;-0%;0%', 7: '0%'})
        row += len(view) + 2
        rows = acc['rows'].head(2000)
        wa.cell(row=row, column=1, value='Largest misses (by value), up to 2,000 lines').font = F(bold=True)
        row += 1
        _table(wa, rows, [('pharmacy', 'Pharmacy'), ('item_cd', 'Item Cd'), ('item_name', 'Item Name'), ('abc_class', 'ABC'),
                          ('forecast_qty', 'Forecast'), ('p10_qty', 'Low (P10)'), ('p90_qty', 'High (P90)'), ('actual_qty', 'Actual'),
                          ('error_qty', 'Error (units)'), ('abs_error_value', 'Error value (Rs)')],
               {'forecast_qty': '#,##0.0', 'p10_qty': '#,##0.0', 'p90_qty': '#,##0.0', 'actual_qty': '#,##0', 'error_qty': '#,##0.0',
                'abs_error_value': '#,##0'}, row=row, freeze_col=1)
        wa.freeze_panes = None
    else:
        wa.cell(row=row, column=1, value='No earlier forecast for a month in this data yet. Next month\'s upload will score this forecast.')
    widths(wa, [34, 26, 12, 12, 12, 12, 12, 12, 14, 12, 10, 10])

    # ---- Summary
    title(ws, f'Demand forecast and purchase order - {target}', f'Apex Hospital pharmacies - from sales {C["label"]}')
    r = 4
    ws.cell(row=r, column=2, value='Forecast').font = F(bold=True, color=NAVY, size=11)
    _kv(ws, r + 1, 'Month forecast', target)
    _kv(ws, r + 2, 'Model used this month (champion)', info['champion'])
    _kv(ws, r + 3, 'Safety-stock rule', info['rule'])
    _kv(ws, r + 4, 'Bias correction factor', info['bias_factor'], '0.00')
    _kv(ws, r + 5, 'Forecast value (Rs, at sale rate)', info['forecast_value'], '#,##0')
    _kv(ws, r + 6, 'Last 3 months average (Rs)', info['avg_3m_value'], '#,##0')
    _kv(ws, r + 7, 'Item x pharmacy pairs with demand', info['forecast_series'], '#,##0')
    r += 9
    ws.cell(row=r, column=2, value='Purchase order').font = F(bold=True, color=NAVY, size=11)
    n = len(po)
    _kv(ws, r + 1, 'Order lines (qty > 0)', f'=COUNTIF(PO_Suggested!R5:R{4 + max(n, 1)},">0")' if n else 0, '#,##0')
    _kv(ws, r + 2, 'Order value (Rs, at sale rate)', f'=SUM(PO_Suggested!T5:T{4 + max(n, 1)})' if n else 0, '#,##0')
    _kv(ws, r + 3, 'Items to order', sm['items'], '#,##0')
    _kv(ws, r + 4, 'Transfers before buying (lines)', sm['transfer_lines'], '#,##0')
    _kv(ws, r + 5, 'Transfers before buying (Rs)', sm['transfer_value'], '#,##0')
    _kv(ws, r + 6, 'Lines capped by shelf life', sm['capped_lines'], '#,##0')
    _kv(ws, r + 7, 'Days of stock ordered for (lead time + review)', sm['horizon_days'], '#,##0')
    _kv(ws, r + 8, 'Demand over those days (Rs)', sm['demand_value'], '#,##0')
    _kv(ws, r + 9, 'Safety stock (Rs)', sm['safety_value'], '#,##0')
    r += 11
    if acc:
        ws.cell(row=r, column=2, value='Last forecast vs actual').font = F(bold=True, color=NAVY, size=11)
        _kv(ws, r + 1, f'Value WAPE ({acc["month"]})', acc['overall']['value_wape'], '0%')
        _kv(ws, r + 2, 'Bias', acc['overall']['bias'], '+0%;-0%;0%')
        _kv(ws, r + 3, 'Lines inside the P10-P90 range', acc['overall']['in_range'], '0%')
        r += 5
    lines = info['notes'] + P['notes']
    if lines:
        ws.cell(row=r, column=2, value='Check before using').font = F(bold=True, color='C00000', size=11)
        for i, t in enumerate(lines, start=1):
            ws.cell(row=r + i, column=2, value='• ' + t).font = F(color='404040')
    widths(ws, [3, 46, 34])
    fs = info['settings']
    notes_sheet(wb, [
        'Method: every month the latest months are re-forecast from the months before them (no peeking). Random forest, XGBoost with bias '
        'correction and the 3-month moving average are each tested with two safety-stock rules; the combination that needs the least stock to '
        f'cover {info["coverage_goal"]:.0%} of demand (by value) is used. See research/FORECAST_PLAN.md.',
        'Range (P10-P90) and safety stock come from the backtest errors of the model used, grouped by forecast size (conformal intervals).',
        f'Target stock = forecast x (lead time {fs["lead_time_days"]} days + review period {fs["review_period_days"]} days) + safety stock at the '
        f'service level for the item\'s ABC class (A {fs["service_level"]["A"]:.0%}, B {fs["service_level"]["B"]:.0%}, C {fs["service_level"]["C"]:.0%}).',
        'Order = target stock - on hand - on order - transfers in, rounded up to pack size and minimum order quantity, and at most '
        f'{fs["max_share_of_shelf_life"]:.0%} of the shelf life\'s worth of sales (shelf life from GRN expiry dates, else {fs["default_shelf_life_months"]} months).',
        'Item x pharmacy pairs that never sold are forecast 0 at that pharmacy; demand for them is covered by the item-level view and transfers.',
        'Values are at sale rate (the data has no purchase cost).',
        'Optional inputs in the po_inputs folder: stock_on_hand.csv, open_orders.csv, item_terms.csv (see README).',
        'Settings: settings.json -> "forecast".',
    ] + lines)
    path = os.path.join(C['outdir'], f'Report_Forecast_PO_{info["target_month"]}.xlsx')
    finish(wb, path)
    return path
