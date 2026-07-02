import csv, os

OUT="/sessions/vibrant-admiring-cannon/mnt/Capstone/app_backend/data/segment_market"
# fallback to host path if mnt not present
if not os.path.isdir(OUT):
    OUT=os.path.dirname(os.path.abspath(__file__))

HEADER=["ticker","segment_name","fiscal_period","period_end","fiscal_year","revenue_usd_m","method","source_accession"]

# ===== ACLS : Systems / Aftermarket (thousands) =====
# (fiscal_period, period_end, fiscal_year, method, accession, {seg:thousands}, total_thousands)
acls=[
 ("Q1","2024-03-31",2024,"disclosed","0001558370-24-006510",{"Systems":195432,"Aftermarket":56940},252372),
 ("Q2","2024-06-30",2024,"disclosed","0001558370-24-010589",{"Systems":198645,"Aftermarket":57867},256512),
 ("Q3","2024-09-30",2024,"disclosed","0001558370-24-014856",{"Systems":201037,"Aftermarket":55527},256564),
 ("Q4","2024-12-31",2024,"derived","0001558370-25-001855",{"Systems":187445,"Aftermarket":64972},252417),
 ("Q1","2025-03-31",2025,"disclosed","0001558370-25-006534",{"Systems":137609,"Aftermarket":54954},192563),
 ("Q2","2025-06-30",2025,"derived","0001558370-25-010325",{"Systems":133287,"Aftermarket":61257},194544),
 ("Q3","2025-09-30",2025,"disclosed","0001104659-25-107689",{"Systems":143668,"Aftermarket":69943},213611),
 ("Q4","2025-12-31",2025,"derived","0001104659-26-020461",{"Systems":156455,"Aftermarket":81875},238330),
]

# ===== GTLB : 4-way (thousands). FY ends Jan 31. =====
gtlb=[
 ("Q1","2024-04-30",2025,"disclosed","0001628280-24-026458",{"Subscription—self-managed":103673,"SaaS":47506,"License—self-managed":14837,"Professional services and other":3171},169187),
 ("Q2","2024-07-31",2025,"disclosed","0001628280-24-039196",{"Subscription—self-managed":111546,"SaaS":51635,"License—self-managed":15802,"Professional services and other":3601},182584),
 ("Q3","2024-10-31",2025,"disclosed","0001628280-24-050129",{"Subscription—self-managed":118525,"SaaS":56732,"License—self-managed":16655,"Professional services and other":4135},196047),
 ("Q4","2025-01-31",2025,"derived","0001628280-25-014344",{"Subscription—self-managed":125139,"SaaS":60423,"License—self-managed":21072,"Professional services and other":4797},211431),
 ("Q1","2025-04-30",2026,"disclosed","0001628280-25-030546",{"Subscription—self-managed":130296,"SaaS":64185,"License—self-managed":15028,"Professional services and other":5000},214509),
 ("Q2","2025-07-31",2026,"disclosed","0001653482-25-000010",{"Subscription—self-managed":140654,"SaaS":72030,"License—self-managed":18143,"Professional services and other":5133},235960),
 ("Q3","2025-10-31",2026,"disclosed","0001628280-25-054840",{"Subscription—self-managed":146379,"SaaS":76883,"License—self-managed":15525,"Professional services and other":5566},244353),
 ("Q4","2026-01-31",2026,"derived","0001628280-26-018731",{"Subscription—self-managed":151130,"SaaS":83147,"License—self-managed":20174,"Professional services and other":5951},260402),
]

def build(ticker, data, segorder):
    rows=[]; issues=[]
    for fp,pe,fy,method,acc,segs,total in data:
        s=sum(segs.values())
        diff=abs(s-total)/total
        if diff>0.005:
            issues.append((fp,pe,s,total,diff));
            continue
        for name in segorder:
            v=segs[name]
            rows.append([ticker,name,fp,pe,fy,round(v/1000.0,3),method,acc])
    return rows,issues

acls_rows,acls_iss=build("ACLS",acls,["Systems","Aftermarket"])
gtlb_rows,gtlb_iss=build("GTLB",gtlb,["Subscription—self-managed","SaaS","License—self-managed","Professional services and other"])

for tk,rows,iss in [("ACLS",acls_rows,acls_iss),("GTLB",gtlb_rows,gtlb_iss)]:
    p=os.path.join(OUT,f"extracted_{tk}.csv")
    with open(p,"w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(HEADER); w.writerows(rows)
    qs=sorted(set((r[2],r[3]) for r in rows))
    print(f"{tk}: wrote {len(rows)} rows, {len(qs)} quarters -> {p}")
    if iss: print("  SUMCHECK FAILS:",iss)
