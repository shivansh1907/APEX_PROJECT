"""Excel writers for the four workbooks. Each write_* takes the context C and the dict
returned by the matching compute_* function. Layout, formulas and charts are unchanged
from the original single-file tool."""
import os
import pandas as pd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter as L
from openpyxl.chart import LineChart, Reference
from .common import halves
from .excel_style import (NAVY, BORDER, F, title, header, put_df, widths, total_row, box,
                          note_block, notes_sheet, finish, bar_chart)


# ------------------------------------------------------------------ REPORT 2 + 3
def write_nm(C, d):
    if d is None:
        return None
    cfg, months, ML, AS, order = C['cfg'], C['months'], C['ML'], C['asof'], C['order']
    j, plan, COVER = d['j'], d['plan'], d['COVER']
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    dt = wb.create_sheet('NM_Detail')
    tp = wb.create_sheet('Transfer_Plan')
    ne = wb.create_sheet('Near_Expiry')
    cols = ['Pharmacy', 'City', 'Item Cd', 'Item Name', 'Group', 'Generic Name (salt code)', 'Form', 'Class', 'Batch', 'Barcode', 'Expiry',
            'Days to expiry', 'Expiry bucket', 'On-hand qty', 'Rate (Rs/unit)', 'Rate source', 'Est. value (Rs)', 'Last GRN', 'Ageing',
            'Also on previous non-moving list', f'Sold at own pharmacy in {ML[-1]}', 'Same-city demand / month', 'Same-city top pharmacy',
            'Other-city demand / month', 'Other-city top pharmacy', 'Transfer option']
    title(dt, f'Non-moving stock detail - {C["nm_label"]}', 'One row per batch per pharmacy. Value at sale rate (no purchase cost in the data).')
    HR = 4
    header(dt, HR, cols, height=45)
    R0 = HR + 1
    view = pd.DataFrame({'Pharmacy': j.Pharmacy, 'City': j.City, 'Item Cd': j['Item Cd'], 'Item Name': j['Item Name'], 'Group': j['Group Name'],
                         'Gen': j['Generic Name'], 'Form': j['Form Name'], 'Class': j['Class Name'], 'Batch': j['Batch No'],
                         'Barcode': j.Barcode.astype('Int64'), 'Expiry': j.Expiry.dt.normalize(), 'D': None, 'B': None, 'Qty': j['OnHand Qty'],
                         'Rate': j.Rate.round(2), 'Src': j.RateSrc, 'V': None, 'LastGRN': j.LastGRN.dt.normalize(), 'Ageing': j.Ageing,
                         'Also': j.Also, 'Moved': j.Moved, 'SCD': j.SCD.round(1), 'SCP': j.SCP, 'OCD': j.OCD.round(1), 'OCP': j.OCP, 'Opt': j.Option})
    put_df(dt, view, R0, fmts={'Expiry': 'dd-mmm-yyyy', 'LastGRN': 'dd-mmm-yyyy', 'Qty': '#,##0', 'Rate': '#,##0.00', 'SCD': '#,##0.0', 'OCD': '#,##0.0'})
    RN = R0 + max(len(view), 1) - 1
    for r in range(R0, RN + 1):
        dt.cell(row=r, column=12, value=f'=IF(K{r}="","",K{r}-Summary!$C$5)').number_format = '#,##0'
        dt.cell(row=r, column=13, value=f'=IF(L{r}="","No expiry",IF(L{r}<0,"1 Expired",IF(L{r}<=90,"2 Within 90 days",IF(L{r}<=180,"3 91-180 days",IF(L{r}<=365,"4 181-365 days","5 Over 365 days")))))')
        dt.cell(row=r, column=17, value=f'=IF(O{r}="","",N{r}*O{r})').number_format = '#,##0'
        for c in (12, 13, 17):
            dt.cell(row=r, column=c).font = F()
    widths(dt, [34, 22, 12, 12, 16, 14, 14, 22, 10, 10, 12, 9, 16, 9, 10, 13, 12, 12, 16, 11, 11, 11, 30, 11, 30, 18])
    dt.freeze_panes = dt.cell(row=R0, column=5)
    dt.auto_filter.ref = f'A{HR}:Z{RN}'
    rng = lambda col: f'NM_Detail!${col}${R0}:${col}${RN}'
    title(ws, 'Non-Moving Stock, Inter-Unit Transfer and Near-Expiry', f'Apex Hospital pharmacies - {C["label"]} - non-moving list: {C["nm_label"]}')
    ws['B4'] = 'Inputs (blue = change me)'
    ws['B4'].font = F(bold=True, color=NAVY)
    ws['B5'] = 'Report as-of date (for days to expiry)'
    ws['C5'] = AS.to_pydatetime()
    ws['C5'].number_format = 'dd-mmm-yyyy'
    ws['C5'].font = F(color='0000FF', bold=True)
    ws['B6'] = 'Near-expiry threshold (days)'
    ws['C6'] = cfg['near_expiry_days']
    ws['C6'].font = F(color='0000FF', bold=True)
    for a in ('B5', 'B6'):
        ws[a].font = F()
    hd = ['Pharmacy', 'Non-moving lines', 'Units', 'Est. value (Rs)', 'Lines with same-city demand', 'Value same-city (Rs)', 'Lines with other-city demand only',
          'Value other-city (Rs)', 'Value already moved in latest month (Rs)', 'Value no demand elsewhere (Rs)', 'Value expiring within threshold (Rs)',
          'Lines also on previous list', 'Value already expired (Rs)']
    header(ws, 8, hd, start=2, height=58)
    r = 9
    for ph in order:
        ws.cell(row=r, column=2, value=ph)
        q = f'{rng("A")},$B{r}'
        ws.cell(row=r, column=3, value=f'=COUNTIFS({q})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({rng("N")},{q})')
        ws.cell(row=r, column=5, value=f'=SUMIFS({rng("Q")},{q})')
        ws.cell(row=r, column=6, value=f'=COUNTIFS({q},{rng("Z")},"Same city")')
        ws.cell(row=r, column=7, value=f'=SUMIFS({rng("Q")},{q},{rng("Z")},"Same city")')
        ws.cell(row=r, column=8, value=f'=COUNTIFS({q},{rng("Z")},"Other city")')
        ws.cell(row=r, column=9, value=f'=SUMIFS({rng("Q")},{q},{rng("Z")},"Other city")')
        ws.cell(row=r, column=10, value=f'=SUMIFS({rng("Q")},{q},{rng("Z")},"Already moved in latest month")')
        ws.cell(row=r, column=11, value=f'=SUMIFS({rng("Q")},{q},{rng("Z")},"No demand elsewhere")')
        ws.cell(row=r, column=12, value=f'=SUMIFS({rng("Q")},{q},{rng("L")},"<="&$C$6)')
        ws.cell(row=r, column=13, value=f'=COUNTIFS({q},{rng("T")},"Yes")')
        ws.cell(row=r, column=14, value=f'=SUMIFS({rng("Q")},{q},{rng("Z")},"Expired")')
        r += 1
    last = r - 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}9:{L(c)}{last})' for c in range(3, 15)}, first_col=2)
    box(ws, 9, r, 2, 14, {c: '#,##0' for c in range(3, 15)}, bold_last=True)
    TOT = r
    r += 3
    ws.cell(row=r, column=2, value='By city').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['City', 'Lines', 'Est. value (Rs)', 'Value same-city option (Rs)', 'Value other-city option (Rs)'], start=2, height=40)
    r += 1
    c0 = r
    for city in C['cities']:
        ws.cell(row=r, column=2, value=city)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({rng("B")},$B{r})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({rng("Q")},{rng("B")},$B{r})')
        ws.cell(row=r, column=5, value=f'=SUMIFS({rng("Q")},{rng("B")},$B{r},{rng("Z")},"Same city")')
        ws.cell(row=r, column=6, value=f'=SUMIFS({rng("Q")},{rng("B")},$B{r},{rng("Z")},"Other city")')
        r += 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{c0}:{L(c)}{r-1})' for c in range(3, 7)}, first_col=2)
    box(ws, c0, r, 2, 6, {c: '#,##0' for c in range(3, 7)}, bold_last=True)
    r += 3
    ws.cell(row=r, column=2, value='Near-expiry view (all non-moving stock, as of the date above)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Days to expiry', 'Lines', 'Units', 'Est. value (Rs)', 'Share of value'], start=2, height=30)
    r += 1
    e0 = r
    for b in ['1 Expired', '2 Within 90 days', '3 91-180 days', '4 181-365 days', '5 Over 365 days']:
        ws.cell(row=r, column=2, value=b)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({rng("M")},$B{r})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({rng("N")},{rng("M")},$B{r})')
        ws.cell(row=r, column=5, value=f'=SUMIFS({rng("Q")},{rng("M")},$B{r})')
        ws.cell(row=r, column=6, value=f'=IF($E${e0+5}=0,0,E{r}/$E${e0+5})')
        r += 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{e0}:{L(c)}{r-1})' for c in range(3, 7)}, first_col=2)
    box(ws, e0, r, 2, 6, {3: '#,##0', 4: '#,##0', 5: '#,##0', 6: '0.0%'}, bold_last=True)
    note_block(ws, r + 3, [
        'Non-moving list = the pharmacy system\'s own non-moving export (batches with no sale and no receipt in its window). It is the source of truth for what is idle.',
        'Value = on-hand qty x median sale rate for the item (sales in the period, else GRN). There is no purchase cost in the data, so all values are at selling price. Lines marked "No rate found" count as 0.',
        f'Transfer option uses sales over the data period ({ML[0]} to {ML[-1]}): "Same city" = another pharmacy in the same city sold the item; "Other city" = only pharmacies in other cities sold it; "Already moved in latest month" = it sold at its own pharmacy in {ML[-1]}; "Expired" = expiry before the as-of date (checked first).',
        'Transfer_Plan leaves out expired batches and batches with ' + str(cfg['transfer_min_days_to_expiry']) + ' days or less left. Receiving pharmacy stock is not known (only non-moving stock was supplied), so a receiver may already hold stock. Check before moving.',
        'Near-expiry covers non-moving stock only. Expiry on moving stock needs a stock-on-hand export.'], col=2, width=10)
    widths(ws, [2, 44, 16, 14, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16])
    bar_chart(ws, 'Est. non-moving value by pharmacy (Rs)', 5, 8, 9, TOT - 1, 2, 'P8')
    # transfer plan
    title(tp, 'Suggested transfer plan', f'Moves idle stock to pharmacies that sold the item. Same-city receivers first, earliest-expiry batches first, up to {COVER} months of the receiver\'s average monthly demand.')
    tc = ['From pharmacy', 'To pharmacy', 'Type', 'Item Cd', 'Item Name', 'Group', 'Class', 'Batch', 'Expiry', 'Qty available at source', 'Receiver avg monthly demand',
          'Suggested transfer qty', 'Rate (Rs/unit)', 'Value of transfer (Rs)', 'Rate source']
    header(tp, 4, tc, height=45)
    tv = pd.DataFrame({'a': plan.From, 'b': plan.To, 'c': plan.Type, 'd': plan.Item, 'e': plan.Name, 'f': plan.Group, 'g': plan.Class, 'h': plan.Batch,
                       'i': plan.Expiry.dt.normalize() if len(plan) else plan.Expiry, 'j': plan.Avail, 'k': plan.RecvDem, 'l': plan.Qty, 'm': plan.Rate.round(2) if len(plan) else plan.Rate, 'n': None, 'o': plan.Src})
    put_df(tp, tv, 5, fmts={'i': 'dd-mmm-yyyy', 'j': '#,##0', 'k': '#,##0.0', 'l': '#,##0', 'm': '#,##0.00'})
    TN = 4 + max(len(tv), 1)
    for r in range(5, TN + 1):
        tp.cell(row=r, column=14, value=f'=IF(M{r}="","",L{r}*M{r})').number_format = '#,##0'
        tp.cell(row=r, column=14).font = F()
    tp.cell(row=TN + 2, column=11, value='Total').font = F(bold=True)
    tp.cell(row=TN + 2, column=12, value=f'=SUM(L5:L{TN})').number_format = '#,##0'
    tp.cell(row=TN + 2, column=14, value=f'=SUM(N5:N{TN})').number_format = '#,##0'
    for c in (12, 14):
        tp.cell(row=TN + 2, column=c).font = F(bold=True)
    tp.cell(row=TN + 3, column=11, value='Same-city value').font = F()
    tp.cell(row=TN + 3, column=14, value=f'=SUMIFS(N5:N{TN},C5:C{TN},"Same city")').number_format = '#,##0'
    tp.cell(row=TN + 4, column=11, value='Inter-city value').font = F()
    tp.cell(row=TN + 4, column=14, value=f'=SUMIFS(N5:N{TN},C5:C{TN},"Inter-city")').number_format = '#,##0'
    for r in (TN + 3, TN + 4):
        tp.cell(row=r, column=14).font = F()
    widths(tp, [40, 40, 11, 12, 12, 16, 22, 10, 12, 12, 12, 12, 10, 13, 13])
    tp.freeze_panes = 'E5'
    tp.auto_filter.ref = f'A4:O{TN}'
    # near expiry
    days_left = (j.Expiry - AS).dt.days
    nx = j[days_left <= cfg['near_expiry_days']].sort_values('Expiry').copy()
    title(ne, 'Near-expiry non-moving stock', f'Lines expiring within {cfg["near_expiry_days"]} days of the as-of date, or already expired. Earliest expiry first. (Fixed at the settings value; filter NM_Detail for other cut-offs.)')
    header(ne, 4, ['Pharmacy', 'Item Cd', 'Item Name', 'Group', 'Class', 'Batch', 'Expiry', 'Days to expiry', 'Qty', 'Rate (Rs/unit)', 'Est. value (Rs)',
                   'Suggested action', 'Best same-city pharmacy', 'Best other-city pharmacy'], height=40)

    def act(r):
        if pd.notna(r.Expiry) and (r.Expiry - AS).days < 0:
            return 'Expired - quarantine / write off'
        if r.Option == 'Same city':
            return 'Transfer within city'
        if r.Option == 'Other city':
            return 'Transfer to other city'
        if r.Option.startswith('Already moved'):
            return f'Check - sold at own pharmacy in {ML[-1]}'
        return 'Return to vendor / consume'
    nv = pd.DataFrame({'a': nx.Pharmacy, 'b': nx['Item Cd'], 'c': nx['Item Name'], 'd': nx['Group Name'], 'e': nx['Class Name'], 'f': nx['Batch No'],
                       'g': nx.Expiry.dt.normalize(), 'h': None, 'i': nx['OnHand Qty'], 'j': nx.Rate.round(2), 'k': None,
                       'l': nx.apply(act, axis=1) if len(nx) else [], 'm': nx.SCP, 'n': nx.OCP})
    put_df(ne, nv, 5, fmts={'g': 'dd-mmm-yyyy', 'i': '#,##0', 'j': '#,##0.00'})
    NN = 4 + max(len(nv), 1)
    for r in range(5, NN + 1):
        ne.cell(row=r, column=8, value=f'=IF(G{r}="","",G{r}-Summary!$C$5)').number_format = '#,##0'
        ne.cell(row=r, column=11, value=f'=IF(J{r}="","",I{r}*J{r})').number_format = '#,##0'
        for c in (8, 11):
            ne.cell(row=r, column=c).font = F()
    ne.cell(row=NN + 2, column=10, value='Total').font = F(bold=True)
    ne.cell(row=NN + 2, column=11, value=f'=SUM(K5:K{NN})').number_format = '#,##0'
    ne.cell(row=NN + 2, column=11).font = F(bold=True)
    widths(ne, [34, 12, 12, 16, 22, 10, 12, 9, 9, 10, 12, 34, 30, 30])
    ne.freeze_panes = 'D5'
    ne.auto_filter.ref = f'A4:N{NN}'
    notes_sheet(wb, [
        f'Sales data period: {C["label"]} ({len(months)} month(s)). Non-moving list: {C["nm_label"]}.',
        'Sales net quantity = sales minus returns (returns are negative). Sales values are before discount.',
        'Demand for transfers = average monthly net units sold at each other pharmacy over the data period.',
        f'Transfer quantity is capped at {COVER} months of the receiver\'s monthly demand, and receiver demand is shared across donors so the same need is not counted twice.',
        'Rates: median positive sale rate per item in the period sales; if the item did not sell, median GRN sale rate. GRN sale rate is a selling price, not cost.',
        'Return-to-vendor options cannot be priced or assigned to a vendor: the data has no vendor or purchase cost.',
        'Duplicate barcodes within a pharmacy export are kept as supplied.'])
    path = os.path.join(C['outdir'], f'Report_2_3_NonMoving_InterUnit_NearExpiry_{C["tag"]}.xlsx')
    finish(wb, path)
    return path


# ------------------------------------------------------------------ REPORT 1
def write_fastslow(C, d):
    """Report 1: ABC class (by value) and movement class (by frequency of selling days)."""
    cfg, months, ML, order = C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    ip, ov, pm, dec = d['ip'], d['ov'], d['pm'], d['dec']
    PDAYS, FASTT, MEDT = d['PDAYS'], d['FASTT'], d['MEDT']
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    ipw = wb.create_sheet('Item_by_Pharmacy')
    iow = wb.create_sheet('Item_Overall')
    dw = wb.create_sheet('Declining_Items')
    spm_ws = wb.create_sheet('Sales_PharmacyMonth')
    m0 = 7
    mc = [m0 + i for i in range(n)]
    cT, cAvg, cMon, cVal, cE, cLt, cTr, cFl, cAbc, cDay, cShr, cDu, cMv, cRun, cCs = [m0 + n + i for i in range(15)]
    mS = 15            # Summary: first month column
    BASEC = mS + n     # Summary column holding each pharmacy's positive-value base
    NP = len(order)
    PD = 'Summary!$G$5'   # days in period
    FT, MT = 'Summary!$C$6', 'Summary!$C$7'   # Fast / Medium thresholds (share of days with sales)
    thr = 'Summary!$C$5'
    mfirst, mlast = L(mc[0]), L(mc[-1])
    earS = f'{L(mc[ear[0]])}{{r}}:{L(mc[ear[-1]])}{{r}}' if h else None
    latS = f'{L(mc[lat[0]])}{{r}}:{L(mc[lat[-1]])}{{r}}' if h else None
    title(ipw, f'ABC and movement - item by pharmacy ({C["label"]})', "Net quantity = sales minus returns. ABC class (by value): A = items making up the first 80% of the pharmacy's sale value, B = next 15%, C = last 5% (and items with no net sales). Movement class (by frequency): Fast / Medium / Slow by the share of days with a sale; Non-moving = no net sales.")
    cols = ['Pharmacy', 'City', 'Item Cd', 'Item Name', 'Group', 'Class (item type)'] + [f'{m} qty' for m in ML] + \
           ['Total qty', 'Avg monthly qty', 'Months with sales', 'Total sale value (Rs)', 'Earlier months qty', 'Later months qty', 'Trend (later vs earlier)', 'Trend flag', 'ABC class (by value)',
            'Days with sales', 'Share of days with sales', 'Avg daily units', 'Movement class (by frequency)',
            'Running positive value in pharmacy (Rs)', 'Cumulative share of pharmacy value']
    HR, R0 = 4, 5
    header(ipw, HR, cols, height=45)
    view = pd.DataFrame({'a': ip.Pharmacy, 'b': ip.City, 'c': ip['Item Cd'], 'd': ip.Name, 'e': ip.Group, 'f': ip.Cls, **{f'm{i}': ip[m] for i, m in enumerate(months)}})
    put_df(ipw, view, R0, fmts={f'm{i}': '#,##0;-#,##0;-' for i in range(n)})
    RN = R0 + max(len(ip), 1) - 1
    for k, r in enumerate(range(R0, RN + 1)):
        ipw.cell(row=r, column=cT, value=f'=SUM({mfirst}{r}:{mlast}{r})')
        ipw.cell(row=r, column=cAvg, value=f'={L(cT)}{r}/{n}')
        ipw.cell(row=r, column=cMon, value=f'=COUNTIF({mfirst}{r}:{mlast}{r},">0")')
        ipw.cell(row=r, column=cVal, value=float(round(ip.Val.iloc[k], 2)) if len(ip) else 0)
        if h:
            ipw.cell(row=r, column=cE, value=f'=SUM({earS.format(r=r)})')
            ipw.cell(row=r, column=cLt, value=f'=SUM({latS.format(r=r)})')
            ipw.cell(row=r, column=cTr, value=f'=IF({L(cE)}{r}>0,{L(cLt)}{r}/{L(cE)}{r}-1,"")')
            E_, A_, T_ = f'{L(cE)}{r}', f'{L(cLt)}{r}', f'{L(cTr)}{r}'
            ipw.cell(row=r, column=cFl, value=f'=IF(AND({E_}<=0,{A_}<=0),"-",IF({E_}<=0,"New",IF({A_}<=0,"Stopped",IF({T_}<=-{thr},"Declining",IF({T_}>={thr},"Rising","Stable")))))')
        else:
            ipw.cell(row=r, column=cE, value=0)
            ipw.cell(row=r, column=cLt, value=0)
            ipw.cell(row=r, column=cTr, value='')
            ipw.cell(row=r, column=cFl, value='n/a (1 month)')
        ipw.cell(row=r, column=cRun, value=(f'=IF($A{r}=$A{r-1},{L(cRun)}{r-1},0)+MAX({L(cVal)}{r},0)' if r > R0 else f'=MAX({L(cVal)}{r},0)'))
        ipw.cell(row=r, column=cCs, value=f'={L(cRun)}{r}/MAX(1,INDEX(Summary!${L(BASEC)}$9:${L(BASEC)}${8+NP},MATCH($A{r},Summary!$B$9:$B${8+NP},0)))')
        ipw.cell(row=r, column=cAbc, value=f'=IF({L(cVal)}{r}<=0,"C",IF({L(cCs)}{r}<=0.8,"A",IF({L(cCs)}{r}<=0.95,"B","C")))')
        ipw.cell(row=r, column=cDay, value=int(ip.Days.iloc[k]) if len(ip) else 0)
        ipw.cell(row=r, column=cShr, value=f'=IF({PD}=0,0,{L(cDay)}{r}/{PD})')
        ipw.cell(row=r, column=cDu, value=f'=IF({PD}=0,0,{L(cT)}{r}/{PD})')
        ipw.cell(row=r, column=cMv, value=f'=IF(OR({L(cT)}{r}<=0,{L(cDay)}{r}=0),"Non-moving",IF({L(cShr)}{r}>={FT},"Fast",IF({L(cShr)}{r}>={MT},"Medium","Slow")))')
        for c in range(cT, cCs + 1):
            ipw.cell(row=r, column=c).font = F()
        for c, f in ((cT, '#,##0;-#,##0;-'), (cAvg, '#,##0.0'), (cVal, '#,##0'), (cE, '#,##0;-#,##0;-'), (cLt, '#,##0;-#,##0;-'), (cTr, '0%'),
                     (cRun, '#,##0'), (cCs, '0.0%'), (cDay, '#,##0'), (cShr, '0.0%'), (cDu, '#,##0.00')):
            ipw.cell(row=r, column=c).number_format = f
    widths(ipw, [36, 22, 12, 12, 16, 22] + [9] * n + [10, 10, 9, 14, 10, 10, 12, 11, 11, 10, 11, 11, 13, 15, 13])
    ipw.freeze_panes = 'E5'
    ipw.auto_filter.ref = f'A{HR}:{L(cCs)}{RN}'
    rg = lambda c: f'Item_by_Pharmacy!${L(c)}${R0}:${L(c)}${RN}'
    # sale value by pharmacy and month (long format; Summary reads it with SUMIFS)
    title(spm_ws, f'Sale value by pharmacy and month ({C["label"]})', 'Net sale value (returns netted) straight from the sales files. Used by the monthly columns on Summary.')
    header(spm_ws, 4, ['Pharmacy', 'Month', 'Sale value (Rs)'], height=30)
    spm = pd.DataFrame([(ph, m, float(round(pm.loc[ph, m], 2))) for ph in order for m in months], columns=['p', 'm', 'v'])
    put_df(spm_ws, spm, 5, fmts={'v': '#,##0'})
    SN = 5 + max(len(spm), 1) - 1
    rsm = lambda c: f'Sales_PharmacyMonth!${c}$5:${c}${SN}'
    widths(spm_ws, [40, 10, 20])
    spm_ws.freeze_panes = 'A5'
    # overall
    title(iow, 'ABC and movement - item totals across all pharmacies', 'Sorted by sale value. ABC class on overall value: A = first 80%, B = next 15%, C = last 5%. Movement class: share of days with a sale in any pharmacy (Fast / Medium / Slow; Non-moving = no net sales).')
    oc = ['Rank', 'Item Cd', 'Item Name', 'Group', 'Class (item type)', 'Pharmacies selling'] + [f'{m} qty' for m in ML] + \
         ['Total qty', 'Total sale value (Rs)', 'Share of value', 'Cumulative share', 'ABC class (by value)', 'Days with sales', 'Share of days with sales', 'Avg daily units', 'Movement class (by frequency)', 'Trend (later vs earlier)', 'Trend flag']
    header(iow, HR, oc, height=45)
    ov2 = pd.DataFrame({'r': range(1, len(ov) + 1), 'i': ov['Item Cd'], 'n': ov.Name, 'g': ov.Group, 'c': ov.Cls, 'p': ov.Pharm, **{f'm{i}': ov[m] for i, m in enumerate(months)}})
    put_df(iow, ov2, R0, fmts={f'm{i}': '#,##0;-#,##0;-' for i in range(n)})
    ON = R0 + max(len(ov), 1) - 1
    oT, oV, oS, oC, oK, oD, oSh, oDu, oM, oTr, oF = [m0 + n + i for i in range(11)]
    for k, r in enumerate(range(R0, ON + 1)):
        iow.cell(row=r, column=oT, value=f'=SUM({mfirst}{r}:{mlast}{r})')
        iow.cell(row=r, column=oV, value=float(round(ov.Val.iloc[k], 2)) if len(ov) else 0)
        iow.cell(row=r, column=oS, value=f'=IF(${L(oV)}${ON+2}=0,0,{L(oV)}{r}/${L(oV)}${ON+2})')
        iow.cell(row=r, column=oC, value=f'={L(oS)}{r}' if r == R0 else f'={L(oC)}{r-1}+{L(oS)}{r}')
        iow.cell(row=r, column=oK, value=f'=IF({L(oC)}{r}<=0.8,"A",IF({L(oC)}{r}<=0.95,"B","C"))')
        iow.cell(row=r, column=oD, value=int(ov.Days.iloc[k]) if len(ov) else 0)
        iow.cell(row=r, column=oSh, value=f'=IF({PD}=0,0,{L(oD)}{r}/{PD})')
        iow.cell(row=r, column=oDu, value=f'=IF({PD}=0,0,{L(oT)}{r}/{PD})')
        iow.cell(row=r, column=oM, value=f'=IF(OR({L(oT)}{r}<=0,{L(oD)}{r}=0),"Non-moving",IF({L(oSh)}{r}>={FT},"Fast",IF({L(oSh)}{r}>={MT},"Medium","Slow")))')
        if h:
            Es, As = f'SUM({earS.format(r=r)})', f'SUM({latS.format(r=r)})'
            iow.cell(row=r, column=oTr, value=f'=IF({Es}>0,{As}/{Es}-1,"")')
            T_ = f'{L(oTr)}{r}'
            iow.cell(row=r, column=oF, value=f'=IF(AND({Es}<=0,{As}<=0),"-",IF({Es}<=0,"New",IF({As}<=0,"Stopped",IF({T_}<=-{thr},"Declining",IF({T_}>={thr},"Rising","Stable")))))')
        else:
            iow.cell(row=r, column=oTr, value='')
            iow.cell(row=r, column=oF, value='n/a (1 month)')
        for c in range(oT, oF + 1):
            iow.cell(row=r, column=c).font = F()
        for c, f in ((oT, '#,##0;-#,##0;-'), (oV, '#,##0'), (oS, '0.00%'), (oC, '0.0%'), (oTr, '0%'), (oD, '#,##0'), (oSh, '0.0%'), (oDu, '#,##0.00')):
            iow.cell(row=r, column=c).number_format = f
    iow.cell(row=ON + 2, column=oT - 1, value='Total').font = F(bold=True)
    for c in (oT, oV):
        iow.cell(row=ON + 2, column=c, value=f'=SUM({L(c)}{R0}:{L(c)}{ON})').number_format = '#,##0'
        iow.cell(row=ON + 2, column=c).font = F(bold=True)
    widths(iow, [7, 12, 12, 16, 22, 10] + [9] * n + [11, 15, 9, 11, 11, 10, 11, 11, 13, 12, 11])
    iow.freeze_panes = 'D5'
    iow.auto_filter.ref = f'A{HR}:{L(oF)}{ON}'
    ro = lambda c: f'Item_Overall!${L(c)}${R0}:${L(c)}${ON}'
    # declining
    title(dw, f'Declining items (value of Rs {cfg["declining_min_value"]:,.0f} or more, down {cfg["declining_min_drop"]*100:.0f}% or more)', 'Later months vs earlier months, all pharmacies. Static list at the settings thresholds; Item_Overall follows the live threshold on Summary.')
    dc = ['Item Cd', 'Item Name', 'Group', 'Class (item type)'] + [f'{m} qty' for m in ML] + ['Earlier months qty', 'Later months qty', 'Change', 'Total sale value (Rs)']
    header(dw, 4, dc, height=40)
    if len(dec):
        dv = pd.DataFrame({'a': dec['Item Cd'], 'b': dec.Name, 'c': dec.Group, 'd': dec.Cls, **{f'm{i}': dec[m] for i, m in enumerate(months)}, 'f': None, 'l': None, 't': None, 'v': dec.Val.round(0)})
        put_df(dw, dv, 5, fmts={f'm{i}': '#,##0;-#,##0;-' for i in range(n)} | {'v': '#,##0'})
        DN = 4 + len(dv)
        fc = 5 + n
        for r in range(5, DN + 1):
            dw.cell(row=r, column=fc, value=f'=SUM({L(5+ear[0])}{r}:{L(5+ear[-1])}{r})').number_format = '#,##0'
            dw.cell(row=r, column=fc + 1, value=f'=SUM({L(5+lat[0])}{r}:{L(5+lat[-1])}{r})').number_format = '#,##0'
            dw.cell(row=r, column=fc + 2, value=f'=IF({L(fc)}{r}>0,{L(fc+1)}{r}/{L(fc)}{r}-1,"")').number_format = '0%'
            for c in (fc, fc + 1, fc + 2):
                dw.cell(row=r, column=c).font = F()
        dw.freeze_panes = 'C5'
    widths(dw, [12, 12, 16, 22] + [9] * n + [11, 11, 9, 16])
    # summary
    title(ws, 'ABC and Fast / Slow Moving Analysis', f'Apex Hospital pharmacies - net sales {C["label"]} (returns netted)')
    ws['B4'] = 'Inputs (blue = change me)'
    ws['B4'].font = F(bold=True, color=NAVY)
    for rr, lab, val, fmt in ((5, 'Trend threshold for Declining / Rising', cfg['trend_threshold'], '0%'),
                              (6, 'Fast: sold on at least this share of days', FASTT, '0%'),
                              (7, 'Medium: sold on at least this share of days (below = Slow)', MEDT, '0%')):
        ws.cell(row=rr, column=2, value=lab).font = F()
        c_ = ws.cell(row=rr, column=3, value=val)
        c_.number_format = fmt
        c_.font = F(color='0000FF', bold=True)
    ws['E5'] = 'Days in period'
    ws['E5'].font = F()
    ws['G5'] = PDAYS
    ws['G5'].font = F(color='0000FF', bold=True)
    ws['E6'] = '(calendar days of the months used)'
    ws['E6'].font = F(italic=True, color='595959')
    hd = ['Pharmacy', 'Items sold', 'Net sale value (Rs)', 'A items', 'B items', 'C items', 'Fast items', 'Medium items', 'Slow items', 'Non-moving items',
          'Declining items', 'Rising items', 'Stopped items'] + [f'{m} sale value (Rs)' for m in ML]
    header(ws, 8, hd, start=2, height=48)
    for i, ph in enumerate(order):
        r = 9 + i
        q_ = f'{rg(1)},$B{r}'
        ws.cell(row=r, column=2, value=ph)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({q_},{rg(cT)},"<>0")')
        ws.cell(row=r, column=4, value=f'=SUMIFS({rg(cVal)},{q_})')
        for c, lab in ((5, 'A'), (6, 'B'), (7, 'C')):
            ws.cell(row=r, column=c, value=f'=COUNTIFS({q_},{rg(cAbc)},"{lab}")')
        for c, lab in ((8, 'Fast'), (9, 'Medium'), (10, 'Slow'), (11, 'Non-moving')):
            ws.cell(row=r, column=c, value=f'=COUNTIFS({q_},{rg(cMv)},"{lab}")')
        for c, lab in ((12, 'Declining'), (13, 'Rising'), (14, 'Stopped')):
            ws.cell(row=r, column=c, value=f'=COUNTIFS({q_},{rg(cFl)},"{lab}")')
        for k, m in enumerate(months):
            ws.cell(row=r, column=mS + k, value=f'=SUMIFS({rsm("C")},{rsm("A")},$B{r},{rsm("B")},"{m}")')
        ws.cell(row=r, column=BASEC, value=f'=SUMIFS({rg(cVal)},{q_},{rg(cVal)},">0")')
    last = 9 + NP - 1
    T = last + 1
    lastc = mS - 1 + n
    total_row(ws, T, 'Total', {c: f'=SUM({L(c)}9:{L(c)}{last})' for c in range(3, lastc + 1)}, first_col=2)
    box(ws, 9, T, 2, lastc, {c: '#,##0' for c in range(3, lastc + 1)}, bold_last=True)
    header(ws, 8, ['Positive value base for ABC class (Rs)'], start=BASEC, height=48)
    for r_ in range(9, last + 1):
        ws.cell(row=r_, column=BASEC).number_format = '#,##0'
        ws.cell(row=r_, column=BASEC).font = F()
    ws.cell(row=T + 1, column=2, value='Monthly values are SUMIFS on Sales_PharmacyMonth; the other columns are live counts and sums from Item_by_Pharmacy.').font = F(italic=True, color='595959')
    ws.cell(row=T + 2, column=2, value='Check: monthly total minus net sale value (should be 0)').font = F(italic=True, color='595959')
    ws.cell(row=T + 2, column=4, value=f'=ROUND(SUM({L(mS)}{T}:{L(lastc)}{T})-D{T},0)').number_format = '#,##0'
    ws.cell(row=T + 4, column=2, value='Check: Item_Overall total value minus net sale value (should be 0)').font = F(italic=True, color='595959')
    ws.cell(row=T + 4, column=4, value=f'=ROUND(Item_Overall!{L(oV)}{ON+2}-D{T},0)').number_format = '#,##0'
    ws.cell(row=T + 3, column=mS - 1, value='Chart labels').font = F(color='808080', italic=True)
    for i, m in enumerate(ML):
        ws.cell(row=T + 3, column=mS + i, value=m).font = F(color='808080', italic=True)
    r = T + 6
    ws.cell(row=r, column=2, value='Overall ABC class by value (all pharmacies combined)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Class', 'Items', 'Sale value (Rs)', 'Share of value'], start=2, height=30)
    r += 1
    c0 = r
    for lab in ['A', 'B', 'C']:
        ws.cell(row=r, column=2, value=lab)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({ro(oK)},$B{r})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({ro(oV)},{ro(oK)},$B{r})')
        ws.cell(row=r, column=5, value=f'=IF($D${c0+3}=0,0,D{r}/$D${c0+3})')
        r += 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{c0}:{L(c)}{r-1})' for c in range(3, 6)}, first_col=2)
    box(ws, c0, r, 2, 5, {3: '#,##0', 4: '#,##0', 5: '0.0%'}, bold_last=True)
    r += 3
    ws.cell(row=r, column=2, value='Overall movement class by frequency (all pharmacies combined)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Class', 'Items', 'Sale value (Rs)', 'Share of value'], start=2, height=30)
    r += 1
    m0r = r
    for lab in ['Fast', 'Medium', 'Slow', 'Non-moving']:
        ws.cell(row=r, column=2, value=lab)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({ro(oM)},$B{r})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({ro(oV)},{ro(oM)},$B{r})')
        ws.cell(row=r, column=5, value=f'=IF($D${m0r+4}=0,0,D{r}/$D${m0r+4})')
        r += 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{m0r}:{L(c)}{r-1})' for c in range(3, 6)}, first_col=2)
    box(ws, m0r, r, 2, 5, {3: '#,##0', 4: '#,##0', 5: '0.0%'}, bold_last=True)
    r += 3
    for ttl, kind in (('ABC class against movement class: number of items', 'n'), ('ABC class against movement class: sale value (Rs)', 'v')):
        ws.cell(row=r, column=2, value=ttl).font = F(bold=True, color=NAVY, size=11)
        r += 1
        header(ws, r, ['ABC \\ Movement', 'Fast', 'Medium', 'Slow', 'Non-moving', 'Total'], start=2, height=28)
        r += 1
        x0 = r
        for ab in ['A', 'B', 'C']:
            ws.cell(row=r, column=2, value=ab)
            for j, mv in enumerate(['Fast', 'Medium', 'Slow', 'Non-moving']):
                col = L(3 + j)
                if kind == 'n':
                    ws.cell(row=r, column=3 + j, value=f'=COUNTIFS({ro(oK)},$B{r},{ro(oM)},{col}${x0-1})')
                else:
                    ws.cell(row=r, column=3 + j, value=f'=SUMIFS({ro(oV)},{ro(oK)},$B{r},{ro(oM)},{col}${x0-1})')
            ws.cell(row=r, column=7, value=f'=SUM(C{r}:F{r})')
            r += 1
        total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{x0}:{L(c)}{r-1})' for c in range(3, 8)}, first_col=2)
        box(ws, x0, r, 2, 7, {c: '#,##0' for c in range(3, 8)}, bold_last=True)
        r += 3
    ws.cell(row=r, column=2, value='Trend flag (all pharmacies combined, items)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Flag', 'Items', 'Sale value (Rs)'], start=2, height=26)
    r += 1
    t0 = r
    for lab in (['Declining', 'Rising', 'Stable', 'New', 'Stopped', '-'] if h else ['n/a (1 month)']):
        ws.cell(row=r, column=2, value=lab)
        ws.cell(row=r, column=3, value=f'=COUNTIFS({ro(oF)},$B{r})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({ro(oV)},{ro(oF)},$B{r})')
        r += 1
    total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{t0}:{L(c)}{r-1})' for c in range(3, 5)}, first_col=2)
    box(ws, t0, r, 2, 4, {3: '#,##0', 4: '#,##0'}, bold_last=True)
    note_block(ws, r + 3, [
        'Net quantity and value = sales minus returns (returns are negative in the source files). Value is the gross sale value before discount.',
        'ABC class is by sale value at selling price (usage value): A = items that make up the first 80% of sale value, B = the next 15%, C = the last 5% and any item with no net sales. Pharmacy classes are within each pharmacy. It is not by stock value, which needs a stock-on-hand file.',
        'Movement class is by frequency: share of days in the period with at least one sale (returns never add a selling day). Fast = at or above the Fast input, Medium = at or above the Medium input, otherwise Slow. Non-moving = no net sales over the period (dead stock with no sales at all is Report 2). Days in period is the calendar days of the months used; a pharmacy that opened or closed inside the period will look slower.',
        'Movement is measured by how often an item sells, not by stock turnover. Turnover and days of stock need stock on hand, which is not in the data.',
        'Trend compares the later months with the earlier months of the data period (equal numbers of months; the middle month is ignored if the count is odd). With one month of data there is no trend. Stopped = sales in the earlier half but none in the later half.',
        'Quantities are summed in the units the system records (mostly NOS). A few items are sold per pack, vial or bottle.'], col=2, width=14)
    widths(ws, [2, 44, 12, 16, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11] + [15] * n + [16])
    if n >= 2:
        ln = LineChart()
        ln.title = 'Net sale value by month, all pharmacies (Rs)'
        ln.add_data(Reference(ws, min_col=mS, max_col=lastc, min_row=T), from_rows=True, titles_from_data=False)
        ln.set_categories(Reference(ws, min_col=mS, max_col=lastc, min_row=T + 3))
        ln.legend = None
        ln.series[0].smooth = False
        ln.roundedCorners = False
        ln.x_axis.delete = False
        ln.y_axis.delete = False
        ln.y_axis.numFmt = '#,##0'
        ln.height = 8
        ln.width = 16
        ws.add_chart(ln, f'I{T+6}')
    notes_sheet(wb, [f'Source: sales files, {C["label"]}. Lines dated outside the months used are excluded.',
                     'Pharmacy comes from the Stock Point value and the pharmacy_master.csv mapping.',
                     'Duplicate lines are kept (they could be genuine repeat entries).',
                     'Value is at sale rate before discount. Purchase cost is not in the data, so margin cannot be shown.',
                     f'Days with sales = distinct calendar dates with at least one sale line (Qty > 0). Days in period = {PDAYS}. Settings: movement_fast_min_day_share = {FASTT:g}, movement_medium_min_day_share = {MEDT:g}.'])
    path = os.path.join(C['outdir'], f'Report_1_ABC_Fast_Slow_Moving_{C["tag"]}.xlsx')
    finish(wb, path)
    return path


# ------------------------------------------------------------------ REPORT 6 + 14
def write_ab_gb(C, d):
    cfg, months, ML, order = C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    s, AB, GMAP = d['s'], d['AB'], d['GMAP']
    abd, tot, admt, top, gbd, pw = d['abd'], d['tot'], d['admt'], d['top'], d['gbd'], d['pw']
    wb = Workbook()
    ws = wb.active
    ws.title = 'Antibiotic_Summary'
    adw = wb.create_sheet('AB_Data')
    tw = wb.create_sheet('AB_TopItems')
    gs = wb.create_sheet('Generic_Branded_Summary')
    gd = wb.create_sheet('GB_Data')
    sw = wb.create_sheet('GB_Savings')
    td = wb.create_sheet('Totals_Data')
    title(adw, f'Anti-infective sales data ({C["label"]})', 'Net qty and sale value by pharmacy, month, IP/OP and class. Feeds Antibiotic_Summary.')
    header(adw, 4, ['Pharmacy', 'City', 'Month', 'IP / OP', 'Type', 'Class Name', 'Net qty', 'Sale value (Rs)'])
    put_df(adw, abd, 5, fmts={'Qty': '#,##0', 'Val': '#,##0'})
    AN = 4 + max(len(abd), 1)
    widths(adw, [40, 24, 10, 8, 20, 32, 12, 15])
    adw.freeze_panes = 'A5'
    adw.auto_filter.ref = f'A4:H{AN}'
    title(td, 'Total sale value by pharmacy, month and IP/OP', 'All items. Used to work out antibiotic share of sales.')
    header(td, 4, ['Pharmacy', 'Month', 'IP / OP', 'Sale value (Rs)'])
    put_df(td, tot, 5, fmts={'Val': '#,##0'})
    TN = 4 + len(tot)
    widths(td, [40, 10, 8, 16])
    ra = lambda c: f'AB_Data!${c}$5:${c}${AN}'
    rt = lambda c: f'Totals_Data!${c}$5:${c}${TN}'
    title(ws, 'Antibiotic Usage Analysis', f'Net sales of antibiotics by pharmacy, {C["label"]} (returns netted). Sale value before discount.')
    ws['B4'] = 'Antibiotic = Class Name ' + ', '.join(sorted(AB)) + '. Other anti-infectives are shown separately below.'
    ws['B4'].font = F(italic=True, color='595959')
    mcol0 = 9
    trc = mcol0 + n
    hd = ['Pharmacy', 'Antibiotic net qty', 'Antibiotic value (Rs)', 'Share of pharmacy sale value', 'IP value (Rs)', 'OP value (Rs)', 'IP share of antibiotic value'] + [f'{m} value (Rs)' for m in ML] + ['Later vs earlier months']
    header(ws, 6, hd, start=2, height=50)
    for i, ph in enumerate(order):
        r = 7 + i
        q = f'{ra("A")},$B{r},{ra("E")},"Antibiotic"'
        ws.cell(row=r, column=2, value=ph)
        ws.cell(row=r, column=3, value=f'=SUMIFS({ra("G")},{q})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({ra("H")},{q})')
        ws.cell(row=r, column=5, value=f'=IF(SUMIFS({rt("D")},{rt("A")},$B{r})=0,0,D{r}/SUMIFS({rt("D")},{rt("A")},$B{r}))')
        ws.cell(row=r, column=6, value=f'=SUMIFS({ra("H")},{q},{ra("D")},"IP")')
        ws.cell(row=r, column=7, value=f'=SUMIFS({ra("H")},{q},{ra("D")},"OP")')
        ws.cell(row=r, column=8, value=f'=IF(D{r}=0,0,F{r}/D{r})')
        for k, m in enumerate(months):
            ws.cell(row=r, column=mcol0 + k, value=f'=SUMIFS({ra("H")},{q},{ra("C")},"{m}")')
        if h:
            Es = f'SUM({L(mcol0+ear[0])}{r}:{L(mcol0+ear[-1])}{r})'
            As = f'SUM({L(mcol0+lat[0])}{r}:{L(mcol0+lat[-1])}{r})'
            ws.cell(row=r, column=trc, value=f'=IF({Es}=0,"",{As}/{Es}-1)')
    last = 7 + len(order) - 1
    T = last + 1
    fm = {c: f'=SUM({L(c)}7:{L(c)}{last})' for c in [3, 4, 6, 7] + [mcol0 + k for k in range(n)]}
    total_row(ws, T, 'Total', fm, first_col=2)
    ws.cell(row=T, column=5, value=f'=IF(SUM({rt("D")})=0,0,D{T}/SUM({rt("D")}))')
    ws.cell(row=T, column=8, value=f'=IF(D{T}=0,0,F{T}/D{T})')
    if h:
        Es = f'SUM({L(mcol0+ear[0])}{T}:{L(mcol0+ear[-1])}{T})'
        As = f'SUM({L(mcol0+lat[0])}{T}:{L(mcol0+lat[-1])}{T})'
        ws.cell(row=T, column=trc, value=f'=IF({Es}=0,"",{As}/{Es}-1)')
    box(ws, 7, T, 2, trc, {**{c: '#,##0' for c in range(3, trc)}, 5: '0.0%', 8: '0.0%', trc: '0.0%'}, bold_last=True)
    r = T + 3
    ws.cell(row=r, column=2, value='Other anti-infectives (not counted above)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Pharmacy', 'Net qty', 'Value (Rs)'], start=2, height=26)
    r += 1
    o0 = r
    for ph in order:
        ws.cell(row=r, column=2, value=ph)
        q = f'{ra("A")},$B{r},{ra("E")},"Other anti-infective"'
        ws.cell(row=r, column=3, value=f'=SUMIFS({ra("G")},{q})')
        ws.cell(row=r, column=4, value=f'=SUMIFS({ra("H")},{q})')
        r += 1
    total_row(ws, r, 'Total', {3: f'=SUM(C{o0}:C{r-1})', 4: f'=SUM(D{o0}:D{r-1})'}, first_col=2)
    box(ws, o0, r, 2, 4, {3: '#,##0', 4: '#,##0'}, bold_last=True)
    r += 3
    ws.cell(row=r, column=2, value='Antibiotic use per inpatient admission').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ws, r, ['Pharmacy', 'IP admissions billed', 'Admissions with antibiotic', '% with antibiotic', 'Antibiotic units per admission', 'Antibiotic value per admission (Rs)'], start=2, height=48)
    r += 1
    a0 = r
    for _, row in admt.iterrows():
        ws.cell(row=r, column=2, value=row.Pharmacy)
        ws.cell(row=r, column=3, value=float(row.AdmAll))
        ws.cell(row=r, column=4, value=float(row.AdmAB))
        ws.cell(row=r, column=5, value=f'=IF(C{r}=0,"",D{r}/C{r})')
        ws.cell(row=r, column=6, value=f'=IF(D{r}=0,"",{float(row.Q)}/D{r})')
        ws.cell(row=r, column=7, value=f'=IF(D{r}=0,"",{float(round(row.V, 2))}/D{r})')
        r += 1
    box(ws, a0, r - 1, 2, 7, {3: '#,##0', 4: '#,##0', 5: '0.0%', 6: '#,##0.0', 7: '#,##0'})
    note_block(ws, r + 2, [
        'Admissions come from the Admn# on IP bills at each pharmacy; the same admission can appear at more than one pharmacy, so do not add these rows. Pharmacies with no IP billing show zero.',
        'Antibiotic units and value per admission use IP net sales (returns netted) divided by admissions that bought at least one antibiotic unit.',
        'The Class Name is the only antibiotic marker in the data (list in settings.json). Drug and salt names are masked, so individual molecules cannot be named.',
        'There is no department or ward in the data. "Unit" here means pharmacy and city.'], col=2, width=12)
    widths(ws, [2, 44, 14, 15, 12, 15, 15, 13] + [14] * n + [12])
    bar_chart(ws, 'Antibiotic value by pharmacy (Rs)', 4, 6, 7, last, 2, f'{L(trc+2)}6')
    # top items
    title(tw, 'Top 50 antibiotic items by sale value (all pharmacies)', 'Item and salt names are masked codes in the source data.')
    tc = ['Rank', 'Item Cd', 'Item Name', 'Class Name', 'Form', 'Salt code', 'Pharmacies selling'] + [f'{m} qty' for m in ML] + ['Total qty', 'Sale value (Rs)', 'Share of top-50 value']
    header(tw, 4, tc, height=40)
    if len(top):
        tv = pd.DataFrame({'r': range(1, len(top) + 1), 'i': top['Item Cd'], 'n': top.Name, 'c': top.Cls, 'f': top.Form, 'g': top.Gen, 'p': top.Pharm,
                           **{f'm{k}': top[m] for k, m in enumerate(months)}, 't': None, 'v': top.Val.round(0), 's': None})
        put_df(tw, tv, 5, fmts={f'm{k}': '#,##0;-#,##0;-' for k in range(n)} | {'v': '#,##0'})
        TW = 4 + len(tv)
        cT_, cV_, cS_ = 8 + n, 9 + n, 10 + n
        for r in range(5, TW + 1):
            tw.cell(row=r, column=cT_, value=f'=SUM(H{r}:{L(7+n)}{r})').number_format = '#,##0'
            tw.cell(row=r, column=cS_, value=f'=IF(${L(cV_)}${TW+2}=0,0,{L(cV_)}{r}/${L(cV_)}${TW+2})').number_format = '0.0%'
            for c in (cT_, cS_):
                tw.cell(row=r, column=c).font = F()
        tw.cell(row=TW + 2, column=cT_ - 1, value='Total').font = F(bold=True)
        for c in (cT_, cV_):
            tw.cell(row=TW + 2, column=c, value=f'=SUM({L(c)}5:{L(c)}{TW})').number_format = '#,##0'
            tw.cell(row=TW + 2, column=c).font = F(bold=True)
    widths(tw, [6, 12, 12, 30, 14, 12, 10] + [9] * n + [11, 14, 11])
    tw.freeze_panes = 'D5'
    # generic vs branded
    title(gd, f'Sales by pharmacy, month and group ({C["label"]})', 'Category is looked up from the mapping table on Generic_Branded_Summary.')
    header(gd, 4, ['Pharmacy', 'Month', 'Group Name', 'Net qty', 'Sale value (Rs)', 'Category'])
    put_df(gd, gbd, 5, fmts={'Qty': '#,##0', 'Val': '#,##0'})
    GN = 4 + len(gbd)
    widths(gd, [40, 10, 22, 12, 15, 12])
    gd.freeze_panes = 'A5'
    gd.auto_filter.ref = f'A4:F{GN}'
    title(gs, 'Generic vs Branded Utilization', f'Share of net sales by category and pharmacy, {C["label"]}. Change the blue mapping cells to re-class a group.')
    gs['B4'] = 'Group mapping (blue = change me)'
    gs['B4'].font = F(bold=True, color=NAVY)
    header(gs, 5, ['Group Name', 'Category'], start=2, height=22)
    groups_in_data = sorted(set(s['Group Name'].dropna().astype(str)) | set(GMAP))
    maps = [(k, GMAP.get(k, 'Other')) for k in groups_in_data]
    for i, (k, v) in enumerate(maps):
        gs.cell(row=6 + i, column=2, value=k).font = F()
        c = gs.cell(row=6 + i, column=3, value=v)
        c.font = F(color='0000FF', bold=True)
        gs.cell(row=6 + i, column=2).border = BORDER
        c.border = BORDER
    M0, M1 = 6, 6 + len(maps) - 1
    for r in range(5, GN + 1):
        gd.cell(row=r, column=6, value=f'=IFERROR(INDEX(Generic_Branded_Summary!$C${M0}:$C${M1},MATCH(C{r},Generic_Branded_Summary!$B${M0}:$B${M1},0)),"Other")').font = F()
    rg = lambda c: f'GB_Data!${c}$5:${c}${GN}'
    r = M1 + 3
    gs.cell(row=r, column=2, value='Utilization by pharmacy').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(gs, r, ['Pharmacy', 'Generic qty', 'Branded qty', 'Generic share of qty (generic + branded)', 'Generic value (Rs)', 'Branded value (Rs)', 'Generic share of value (generic + branded)', 'OTC value (Rs)', 'Other value (Rs)'], start=2, height=62)
    r += 1
    g0 = r
    for ph in order:
        gs.cell(row=r, column=2, value=ph)
        q = f'{rg("A")},$B{r}'
        gs.cell(row=r, column=3, value=f'=SUMIFS({rg("D")},{q},{rg("F")},"Generic")')
        gs.cell(row=r, column=4, value=f'=SUMIFS({rg("D")},{q},{rg("F")},"Branded")')
        gs.cell(row=r, column=5, value=f'=IF(C{r}+D{r}=0,0,C{r}/(C{r}+D{r}))')
        gs.cell(row=r, column=6, value=f'=SUMIFS({rg("E")},{q},{rg("F")},"Generic")')
        gs.cell(row=r, column=7, value=f'=SUMIFS({rg("E")},{q},{rg("F")},"Branded")')
        gs.cell(row=r, column=8, value=f'=IF(F{r}+G{r}=0,0,F{r}/(F{r}+G{r}))')
        gs.cell(row=r, column=9, value=f'=SUMIFS({rg("E")},{q},{rg("F")},"OTC")')
        gs.cell(row=r, column=10, value=f'=SUMIFS({rg("E")},{q},{rg("F")},"Other")')
        r += 1
    gl = r - 1
    total_row(gs, r, 'Total', {c: f'=SUM({L(c)}{g0}:{L(c)}{gl})' for c in (3, 4, 6, 7, 9, 10)}, first_col=2)
    gs.cell(row=r, column=5, value=f'=IF(C{r}+D{r}=0,0,C{r}/(C{r}+D{r}))')
    gs.cell(row=r, column=8, value=f'=IF(F{r}+G{r}=0,0,F{r}/(F{r}+G{r}))')
    box(gs, g0, r, 2, 10, {**{c: '#,##0' for c in range(3, 11)}, 5: '0.0%', 8: '0.0%'}, bold_last=True)
    r += 3
    gs.cell(row=r, column=2, value='Savings opportunity (indicative)').font = F(bold=True, color=NAVY, size=11)
    r += 1
    gs.cell(row=r, column=2, value='Branded sales that could move to a cheaper generic with the same salt and form (see GB_Savings)').font = F()
    gs.cell(row=r, column=6, value='=GB_Savings!J3').number_format = '#,##0'
    gs.cell(row=r + 1, column=2, value='Branded value of the pairs counted (Rs)').font = F()
    gs.cell(row=r + 1, column=6, value='=GB_Savings!K3').number_format = '#,##0'
    gs.cell(row=r + 2, column=2, value='Saving as share of that branded value').font = F()
    gs.cell(row=r + 2, column=6, value=f'=IF(F{r+1}=0,0,F{r}/F{r+1})').number_format = '0.0%'
    for k in range(3):
        gs.cell(row=r + k, column=6).font = F(bold=True)
    note_block(gs, r + 5, [
        'Default mapping: Generic = GENERIC DRUGS; Branded = DRUGS and Ethical Drugs; OTC = OTC PRODUCTS; Other = DISPOSABLES and Equipments Medical (edit in settings.json or the blue cells). Confirm "DRUGS" is branded stock.',
        'Shares compare generic against branded only (OTC and Other are shown but not in the share).',
        'Savings use the sale rate gap: (branded rate - generic rate) x branded qty, for salt-and-form pairs sold in both categories where the generic is cheaper. Pairs where the generic is cheaper than the cap on GB_Savings are the only ones counted. The data has no strength or pack size, so treat the figure as a pointer, not a promise.'], col=2, width=10)
    widths(gs, [2, 44, 14, 14, 14, 15, 15, 15, 14, 14])
    bar_chart(gs, 'Generic share of generic + branded value', 8, g0 - 1, g0, gl, 2, 'L5', fmt='0%')
    title(sw, 'Generic substitution - savings opportunity (indicative)', 'Salt-and-form pairs sold as both generic and branded, with the generic cheaper per unit. Sorted by saving.')
    sw['A3'] = 'Ignore pairs with rate gap above (blue = change me)'
    sw['A3'].font = F()
    sw['C3'] = cfg['savings_rate_gap_cap']
    sw['C3'].number_format = '0%'
    sw['C3'].font = F(color='0000FF', bold=True)
    sw['J2'] = 'Total saving (Rs)'
    sw['K2'] = 'Branded value of pairs (Rs)'
    for c in ('J2', 'K2'):
        sw[c].font = F(bold=True)
    header(sw, 5, ['Salt code', 'Form', 'Branded qty', 'Branded value (Rs)', 'Branded rate (Rs/unit)', 'Generic qty', 'Generic value (Rs)', 'Generic rate (Rs/unit)', 'Rate gap %', 'Saving if branded qty moved to generic (Rs)'], height=48)
    sv_ = pd.DataFrame({'a': pw['Generic Name'], 'b': pw['Form Name'], 'c': pw.QB, 'd': pw.VB.round(0), 'e': None, 'f': pw.QG, 'g': pw.VG.round(0), 'h': None, 'i': None, 'j': None})
    put_df(sw, sv_, 6, fmts={'c': '#,##0', 'd': '#,##0', 'f': '#,##0', 'g': '#,##0'})
    SN = 5 + max(len(sv_), 1)
    for r in range(6, SN + 1):
        sw.cell(row=r, column=5, value=f'=IF(C{r}="","",D{r}/C{r})').number_format = '#,##0.00'
        sw.cell(row=r, column=8, value=f'=IF(F{r}="","",G{r}/F{r})').number_format = '#,##0.00'
        sw.cell(row=r, column=9, value=f'=IF(E{r}="","",1-H{r}/E{r})').number_format = '0%'
        sw.cell(row=r, column=10, value=f'=IF(E{r}="",0,IF(I{r}<=$C$3,(E{r}-H{r})*C{r},0))').number_format = '#,##0'
        for c in (5, 8, 9, 10):
            sw.cell(row=r, column=c).font = F()
    sw['J3'] = f'=SUM(J6:J{SN})'
    sw['K3'] = f'=SUMIFS(D6:D{SN},I6:I{SN},"<="&C3)'
    for c in ('J3', 'K3'):
        sw[c].number_format = '#,##0'
        sw[c].font = F(bold=True)
    widths(sw, [12, 16, 12, 15, 13, 12, 15, 13, 10, 20])
    sw.freeze_panes = 'C6'
    sw.auto_filter.ref = f'A5:J{SN}'
    notes_sheet(wb, [f'Sales data period: {C["label"]}. Returns are negative and netted. Sale value is before discount.',
                     'Antibiotic marker: Class Name (settings.json). Admissions: Admn# on IP bills.',
                     'No purchase cost in the data, so savings are based on sale rates, not what the hospital pays.'])
    path = os.path.join(C['outdir'], f'Report_6_14_Antibiotic_GenericBranded_{C["tag"]}.xlsx')
    finish(wb, path)
    return path


# ------------------------------------------------------------------ REPORT 4 + 5
def write_purchase_salt(C, d):
    cfg, months, ML, order = C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    cities = C['cities']
    have_grn, gcities, cm, grncnt, ti, mf = d['have_grn'], d['gcities'], d['cm'], d['grncnt'], d['ti'], d['mf']
    sales_city, sa, top25, spm = d['sales_city'], d['sa'], d['top25'], d['spm']
    wb = Workbook()
    ws = wb.active
    ws.title = 'Purchase_Summary'
    cmw = wb.create_sheet('PA_CityMonth')
    tiw = wb.create_sheet('PA_TopItems')
    mfw = wb.create_sheet('PA_Manufacturer')
    ss = wb.create_sheet('Salt_Summary')
    sd = wb.create_sheet('Salt_Data')
    sm = wb.create_sheet('Salt_Top25_by_Pharmacy')
    # ---- purchase sheets
    title(ws, 'Purchase Analysis', f'GRN receipts {C["label"]} by city, valued at GRN sale rate. The data has no vendor or purchase rate, so this is volume and value at selling price.')
    if not have_grn:
        ws['B4'] = 'No GRN file found in the input folder - purchase analysis skipped.'
        ws['B4'].font = F(bold=True, color='C00000')
    else:
        title(cmw, 'Purchases (GRN) by city, month and group', 'Quantity includes bonus units. Value = qty x GRN sale rate (no purchase cost in the data).')
        header(cmw, 4, ['City', 'Month', 'Group', 'GRN lines', 'Qty received', 'of which bonus units', 'Value at sale rate (Rs)'])
        put_df(cmw, cm, 5, fmts={'Lines': '#,##0', 'Qty': '#,##0', 'Bonus': '#,##0', 'Val': '#,##0'})
        CN = 4 + len(cm)
        widths(cmw, [26, 10, 22, 10, 13, 14, 18])
        cmw.freeze_panes = 'A5'
        cmw.auto_filter.ref = f'A4:G{CN}'
        rc = lambda c: f'PA_CityMonth!${c}$5:${c}${CN}'
        ws['B4'] = 'Value received at sale rate (Rs) by city and month'
        ws['B4'].font = F(bold=True, color=NAVY, size=11)
        header(ws, 5, ['City'] + ML + ['Total', 'Qty received', 'Bonus units', 'Bonus % of qty'], start=2, height=34)
        cTot = 3 + n
        for i, c in enumerate(gcities):
            r = 6 + i
            ws.cell(row=r, column=2, value=c)
            for k, m in enumerate(months):
                ws.cell(row=r, column=3 + k, value=f'=SUMIFS({rc("G")},{rc("A")},$B{r},{rc("B")},"{m}")')
            ws.cell(row=r, column=cTot, value=f'=SUM(C{r}:{L(cTot-1)}{r})')
            ws.cell(row=r, column=cTot + 1, value=f'=SUMIFS({rc("E")},{rc("A")},$B{r})')
            ws.cell(row=r, column=cTot + 2, value=f'=SUMIFS({rc("F")},{rc("A")},$B{r})')
            ws.cell(row=r, column=cTot + 3, value=f'=IF({L(cTot+1)}{r}=0,0,{L(cTot+2)}{r}/{L(cTot+1)}{r})')
        l1 = 6 + len(gcities) - 1
        T = l1 + 1
        total_row(ws, T, 'Total', {c: f'=SUM({L(c)}6:{L(c)}{l1})' for c in range(3, cTot + 3)}, first_col=2)
        ws.cell(row=T, column=cTot + 3, value=f'=IF({L(cTot+1)}{T}=0,0,{L(cTot+2)}{T}/{L(cTot+1)}{T})')
        box(ws, 6, T, 2, cTot + 3, {**{c: '#,##0' for c in range(3, cTot + 3)}, cTot + 3: '0.0%'}, bold_last=True)
        r = T + 3
        ws.cell(row=r, column=2, value='Number of GRNs by city and month').font = F(bold=True, color=NAVY, size=11)
        r += 1
        header(ws, r, ['City'] + ML + ['Total'], start=2, height=26)
        r += 1
        g0 = r
        gp = grncnt.pivot_table(index='City', columns='Month', values='GRNs', aggfunc='sum', fill_value=0).reindex(index=gcities, columns=months, fill_value=0)
        for c in gcities:
            ws.cell(row=r, column=2, value=c)
            for k, m in enumerate(months):
                ws.cell(row=r, column=3 + k, value=int(gp.loc[c, m]))
            ws.cell(row=r, column=cTot, value=f'=SUM(C{r}:{L(cTot-1)}{r})')
            r += 1
        total_row(ws, r, 'Total', {c: f'=SUM({L(c)}{g0}:{L(c)}{r-1})' for c in range(3, cTot + 1)}, first_col=2)
        box(ws, g0, r, 2, cTot, {c: '#,##0' for c in range(3, cTot + 1)}, bold_last=True)
        r += 3
        ws.cell(row=r, column=2, value='Receipts vs sales by city (both at selling price)').font = F(bold=True, color=NAVY, size=11)
        r += 1
        header(ws, r, ['City', 'Received at sale rate (Rs)', 'Net sales value (Rs)', 'Received / sales', 'Stock build (+) or draw (-) at sale rate (Rs)'], start=2, height=48)
        r += 1
        p0 = r
        for i, c in enumerate(gcities):
            ws.cell(row=r, column=2, value=c)
            ws.cell(row=r, column=3, value=f'={L(cTot)}{6+i}')
            ws.cell(row=r, column=4, value=float(round(sales_city.get(c, 0.0), 2)))
            ws.cell(row=r, column=5, value=f'=IF(D{r}=0,0,C{r}/D{r})')
            ws.cell(row=r, column=6, value=f'=C{r}-D{r}')
            r += 1
        total_row(ws, r, 'Total', {3: f'=SUM(C{p0}:C{r-1})', 4: f'=SUM(D{p0}:D{r-1})', 6: f'=SUM(F{p0}:F{r-1})'}, first_col=2)
        ws.cell(row=r, column=5, value=f'=IF(D{r}=0,0,C{r}/D{r})')
        box(ws, p0, r, 2, 6, {3: '#,##0', 4: '#,##0', 5: '0.00"x"', 6: '#,##0'}, bold_last=True)
        note_block(ws, r + 3, [
            'Value = quantity received x the sale rate on the GRN line, so it is a selling-price figure, not what the hospital paid.',
            'Quantity includes bonus (free) units. Bonus units are shown separately.',
            'GRN is recorded by city, so receipts cannot be split between the pharmacies of one city.',
            'Net sales value is gross of discount and net of returns. A ratio above 1 means more stock came in than was sold in the period (stock build); below 1 means stock was drawn down.',
            'Vendor, purchase rate, invoice and PO numbers are not in the data, so vendor spend, price variance and vendor performance cannot be shown.'], col=2, width=11)
        widths(ws, [2, 40] + [15] * n + [16, 15, 14, 13])
        bar_chart(ws, 'Value received at sale rate by city (Rs)', cTot, 5, 6, l1, 2, f'{L(cTot+5)}4', horizontal=False)
        # top items
        title(tiw, 'Top 100 items by value received', 'Value at GRN sale rate. Rate change compares the average GRN sale rate in later months with earlier months (selling-rate movement, not purchase price).')
        gc = len(gcities)
        tc = ['Rank', 'Item Cd', 'Item Name', 'Group', 'Class'] + gcities + ['Total value (Rs)', 'Qty received', 'Bonus units', 'Bonus % of qty', 'GRN lines', 'Months received', 'Avg rate earlier months (Rs)', 'Avg rate later months (Rs)', 'Rate change']
        header(tiw, 4, tc, height=48)
        tv = pd.DataFrame({'a': range(1, len(ti) + 1), 'b': ti['Item Cd'], 'c': ti.Name, 'd': ti.Grp, 'e': ti.Cls, **{f'c{i}': ti[c] for i, c in enumerate(gcities)},
                           't': None, 'q': ti.Qty, 'bo': ti.Bonus, 'bp': None, 'l': ti.Lines, 'mo': ti.Months, 'r1': ti.R1.round(2), 'r2': ti.R2.round(2), 'rc': None})
        put_df(tiw, tv, 5, fmts={**{f'c{i}': '#,##0' for i in range(gc)}, 'q': '#,##0', 'bo': '#,##0', 'l': '#,##0', 'r1': '#,##0.00', 'r2': '#,##0.00'})
        TI = 4 + len(tv)
        c1 = 6
        cT_, cQ_, cB_, cBP_, cL_, cM_, cR1, cR2, cRC = [6 + gc + i for i in range(9)]
        for r in range(5, TI + 1):
            tiw.cell(row=r, column=cT_, value=f'=SUM({L(c1)}{r}:{L(c1+gc-1)}{r})').number_format = '#,##0'
            tiw.cell(row=r, column=cBP_, value=f'=IF({L(cQ_)}{r}=0,0,{L(cB_)}{r}/{L(cQ_)}{r})').number_format = '0.0%'
            tiw.cell(row=r, column=cRC, value=f'=IF(OR({L(cR1)}{r}="",{L(cR2)}{r}="",{L(cR1)}{r}=0),"",{L(cR2)}{r}/{L(cR1)}{r}-1)').number_format = '0%'
            for c in (cT_, cBP_, cRC):
                tiw.cell(row=r, column=c).font = F()
        tiw.cell(row=TI + 2, column=5, value='Total').font = F(bold=True)
        for c in list(range(c1, c1 + gc)) + [cT_, cQ_, cB_, cL_]:
            tiw.cell(row=TI + 2, column=c, value=f'=SUM({L(c)}5:{L(c)}{TI})').number_format = '#,##0'
            tiw.cell(row=TI + 2, column=c).font = F(bold=True)
        widths(tiw, [6, 12, 12, 16, 22] + [14] * gc + [15, 12, 11, 10, 9, 10, 12, 12, 9])
        tiw.freeze_panes = 'D5'
        title(mfw, 'Top 50 manufacturers by value received', 'Manufacturer names are masked codes in the source data. Vendor is not in the data.')
        header(mfw, 4, ['Rank', 'Manufacturer', 'Items', 'GRN lines', 'Qty received', 'Bonus units', 'Bonus % of qty', 'Value at sale rate (Rs)', 'Share of total received value'], height=44)
        mv = pd.DataFrame({'a': range(1, len(mf) + 1), 'b': mf.Manufacturer, 'c': mf.Items, 'd': mf.Lines, 'e': mf.Qty, 'f': mf.Bonus, 'g': None, 'h': mf.Val.round(0), 'i': None})
        put_df(mfw, mv, 5, fmts={'c': '#,##0', 'd': '#,##0', 'e': '#,##0', 'f': '#,##0', 'h': '#,##0'})
        MN = 4 + len(mv)
        mfw['K4'] = 'All GRN value (Rs)'
        mfw['K4'].font = F(bold=True)
        mfw['L4'] = f'=Purchase_Summary!{L(cTot)}{T}'
        mfw['L4'].number_format = '#,##0'
        mfw['L4'].font = F()
        for r in range(5, MN + 1):
            mfw.cell(row=r, column=7, value=f'=IF(E{r}=0,0,F{r}/E{r})').number_format = '0.0%'
            mfw.cell(row=r, column=9, value=f'=IF($L$4=0,0,H{r}/$L$4)').number_format = '0.0%'
            for c in (7, 9):
                mfw.cell(row=r, column=c).font = F()
        mfw.cell(row=MN + 2, column=7, value='Total top 50').font = F(bold=True)
        mfw.cell(row=MN + 2, column=8, value=f'=SUM(H5:H{MN})').number_format = '#,##0'
        mfw.cell(row=MN + 2, column=9, value=f'=SUM(I5:I{MN})').number_format = '0.0%'
        for c in (8, 9):
            mfw.cell(row=MN + 2, column=c).font = F(bold=True)
        widths(mfw, [6, 16, 9, 10, 13, 12, 12, 18, 16, 3, 18, 16])
        mfw.freeze_panes = 'C5'
    if not have_grn:
        for w_ in (cmw, tiw, mfw):
            wb.remove(w_)
    # ---- salt sheets
    title(sd, f'Salt-wise sales and consumption ({C["label"]})', 'Salt = Generic Name in the sales data (masked codes). Net of returns; sale value before discount. No purchase cost, so no margin.')
    sc_ = ['Rank', 'Salt code', 'Form (most common)', 'Class (most common)', 'Items', 'Pharmacies selling', 'Net qty', 'Sale value (Rs)', 'Discount (Rs)', 'Discount %', 'IP value (Rs)', 'OP value (Rs)'] + [f'{m} value (Rs)' for m in ML] + ['Share of value', 'Cumulative share', 'Later vs earlier months']
    header(sd, 4, sc_, height=48)
    dv = pd.DataFrame({'a': range(1, len(sa) + 1), 'b': sa['Generic Name'], 'c': sa.Form, 'd': sa.Cls, 'e': sa.Items, 'f': sa.Pharm, 'g': sa.Qty, 'h': sa.Val.round(2), 'i': sa.Disc.round(2), 'j': None,
                       'k': sa['IP'].round(2), 'l': sa['OP'].round(2), **{f'm{i}': sa[m].round(2) for i, m in enumerate(months)}, 's': None, 'cu': None, 'tr': None})
    put_df(sd, dv, 5, fmts={**{k: '#,##0' for k in ['e', 'f', 'g', 'h', 'i', 'k', 'l']}, **{f'm{i}': '#,##0' for i in range(n)}})
    SN = 4 + max(len(dv), 1)
    mS = 13
    cSh, cCu, cTr = mS + n, mS + n + 1, mS + n + 2
    for r in range(5, SN + 1):
        sd.cell(row=r, column=10, value=f'=IF(H{r}<=0,0,I{r}/H{r})').number_format = '0.0%'
        sd.cell(row=r, column=cSh, value=f'=IF($H${SN+2}=0,0,H{r}/$H${SN+2})').number_format = '0.00%'
        sd.cell(row=r, column=cCu, value=f'={L(cSh)}{r}' if r == 5 else f'={L(cCu)}{r-1}+{L(cSh)}{r}').number_format = '0.0%'
        if h:
            Es = f'SUM({L(mS+ear[0])}{r}:{L(mS+ear[-1])}{r})'
            As = f'SUM({L(mS+lat[0])}{r}:{L(mS+lat[-1])}{r})'
            sd.cell(row=r, column=cTr, value=f'=IF({Es}<=0,"",{As}/{Es}-1)').number_format = '0%'
        for c in (10, cSh, cCu, cTr):
            sd.cell(row=r, column=c).font = F()
    sd.cell(row=SN + 2, column=7, value='Total').font = F(bold=True)
    for c in [7, 8, 9, 11, 12] + [mS + k for k in range(n)]:
        sd.cell(row=SN + 2, column=c, value=f'=SUM({L(c)}5:{L(c)}{SN})').number_format = '#,##0'
        sd.cell(row=SN + 2, column=c).font = F(bold=True)
    widths(sd, [6, 12, 14, 26, 7, 10, 12, 15, 13, 9, 15, 15] + [13] * n + [10, 11, 11])
    sd.freeze_panes = 'C5'
    sd.auto_filter.ref = f'A4:{L(cTr)}{SN}'
    rs = lambda c: f'Salt_Data!${c}$5:${c}${SN}'
    title(ss, 'Salt-wise Analysis (sales side)', 'Consumption and sale value by salt. Margin needs purchase cost, which is not in the data.')
    ss['B4'] = 'Headline figures'
    ss['B4'].font = F(bold=True, color=NAVY, size=11)
    kp = [('Salts sold', f'=COUNTIF({rs("H")},"<>0")', '#,##0'), ('Net sale value (Rs)', f'=SUM({rs("H")})', '#,##0'), ('Discount given (Rs)', f'=SUM({rs("I")})', '#,##0'),
          ('Discount as % of sale value', '=IF(C6=0,0,C7/C6)', '0.0%'), ('Salts that make up 80% of value', f'=COUNTIF({rs(L(cCu))},"<=0.8")+1', '#,##0'),
          ('Share of value from the top 25 salts', f'=SUM(Salt_Data!${L(cSh)}$5:${L(cSh)}$29)', '0.0%'), ('Salts sold in only one pharmacy', f'=COUNTIF({rs("F")},1)', '#,##0'),
          ('IP share of value', f'=IF(C6=0,0,SUM({rs("K")})/C6)', '0.0%')]
    for i, (lab, fm_, nf) in enumerate(kp):
        ss.cell(row=5 + i, column=2, value=lab).font = F()
        c = ss.cell(row=5 + i, column=3, value=fm_)
        c.number_format = nf
        c.font = F(bold=True)
        ss.cell(row=5 + i, column=2).border = BORDER
        c.border = BORDER
    r = 5 + len(kp) + 2
    ss.cell(row=r, column=2, value='Top 25 salts by sale value').font = F(bold=True, color=NAVY, size=11)
    r += 1
    header(ss, r, ['Salt code', 'Form', 'Class', 'Net qty', 'Sale value (Rs)', 'Share of value', 'Discount %', 'Pharmacies selling', 'Later vs earlier months'], start=2, height=40)
    r += 1
    for i in range(min(25, len(sa))):
        d = 5 + i
        for c, (col, nf) in enumerate([('B', None), ('C', None), ('D', None), ('G', '#,##0'), ('H', '#,##0'), (L(cSh), '0.00%'), ('J', '0.0%'), ('F', '#,##0'), (L(cTr), '0%')], start=2):
            x = ss.cell(row=r, column=c, value=f'=Salt_Data!{col}{d}')
            x.font = F()
            x.border = BORDER
            if nf:
                x.number_format = nf
        r += 1
    note_block(ss, r + 2, [
        'Salt = Generic Name in the sales files. The names are masked codes, so a salt cannot be named; link the codes to your drug master to read them.',
        'Net qty = sales minus returns. Sale value is before discount; discount is shown separately.',
        'Margin (sale value minus purchase cost) is not possible: neither the GRN nor the sales data carries a purchase cost.'], col=2, width=9)
    widths(ss, [2, 38, 14, 30, 13, 16, 12, 11, 12, 12])
    title(sm, 'Top 25 salts by sale value - by pharmacy (Rs)', 'Sale value before discount.')
    header(sm, 4, ['Salt code'] + order + ['Total'], height=70)
    npx = len(order)
    for i, sc in enumerate(top25):
        r = 5 + i
        sm.cell(row=r, column=1, value=sc).font = F()
        for k, p in enumerate(order):
            c = sm.cell(row=r, column=2 + k, value=float(round(spm.loc[sc, p], 2)))
            c.number_format = '#,##0'
            c.font = F()
        c = sm.cell(row=r, column=2 + npx, value=f'=SUM(B{r}:{L(1+npx)}{r})')
        c.number_format = '#,##0'
        c.font = F(bold=True)
    r = 5 + len(top25)
    sm.cell(row=r, column=1, value='Total').font = F(bold=True)
    for c in range(2, 3 + npx):
        x = sm.cell(row=r, column=c, value=f'=SUM({L(c)}5:{L(c)}{r-1})')
        x.number_format = '#,##0'
        x.font = F(bold=True)
    widths(sm, [14] + [14] * (npx + 1))
    sm.freeze_panes = 'B5'
    notes_sheet(wb, [f'Sales data period: {C["label"]}; GRN limited to the same months.',
                     'GRN has no negative lines, so there are no purchase returns in it. Identical lines are kept as supplied.',
                     'GRN Qty = (qty + bonus qty) x packing in the source; the source Qty is used as given.',
                     'PO date is often missing or equal to the GRN date, so lead time is not reported.'])
    path = os.path.join(C['outdir'], f'Report_4_5_Purchase_SaltWise_{C["tag"]}.xlsx')
    finish(wb, path)
    return path
