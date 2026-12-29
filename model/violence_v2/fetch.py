import paths
import json,urllib.request,urllib.parse,csv,sys,time
RES={2021:"3f71fd16-25b8-4cfe-8661-e6199db3eb12",2022:"a59f3e9e-a7fe-4375-97d0-76cea68382c1",2023:"32aacfc9-3524-4fba-a282-3af052380244",2024:"5fc13c50-b6f3-4712-b831-a75e0f91a17e",2025:"e311b6a1-be5a-4a82-8298-f3afbee07b6b",2026:"e9e26ab0-f91b-412e-98e5-af2ed779d0b8"}
F=["_id","FictiveIDNumber","Year","Quarter","YeshuvKod","StatisticAreaKod","StatisticGroup","StatisticType"]
for y,rid in RES.items():
    off=0;n=0
    with open(f"raw_{y}.csv","w",newline="",encoding="utf-8") as fh:
        w=csv.DictWriter(fh,F);w.writeheader()
        while True:
            u="https://data.gov.il/api/3/action/datastore_search?"+urllib.parse.urlencode({"resource_id":rid,"limit":50000,"offset":off,"sort":"_id","fields":",".join(F)})
            for k in range(5):
                try:
                    r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"LifeGuard-Research/1.0"}),timeout=150))["result"];break
                except Exception as e: print(e,flush=True);time.sleep(5*(k+1))
            else: sys.exit("fail")
            w.writerows(r["records"]);n+=len(r["records"]);off+=50000
            if off>=r["total"]: break
            time.sleep(.5)
    print(y,n,r["total"],flush=True)
