OPTIONAL INPUTS FOR THE PURCHASE ORDER (Phase 2)
================================================
Put any of these CSV files in this folder. Each is optional; the run's
Data check / "Check before using" notes say which were used.
Name the pharmacy either as  pharmacy  = "City | Pharmacy" (as in the dashboard)
or as  stock_point  = the stock point name in pharmacy_master.csv.

stock_on_hand.csv   every item's stock today (replaces the non-moving lists)
    stock_point,item_cd,qty,batch,expiry
    BIKANER GOOD HOPE PHARMACY,ITEM002380,120,B001,2027-08-31
    (batch and expiry are optional; expiry lets transfers send the earliest
    expiring stock first)

open_orders.csv     orders already placed but not received
    stock_point,item_cd,qty

item_terms.csv      supplier terms per item (blank = the default in settings.json)
    item_cd,lead_time_days,pack_size,moq,shelf_life_months,discontinued
    ITEM002380,10,10,50,24,
    ITEM000705,,,,,yes
