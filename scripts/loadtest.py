"""Yuklama sinovi: N ta o'quvchi bir vaqtda imtihon topshiradi.
Ishlatish (server ishlayotganda, backend papkasida, .venv faol):
    python ../scripts/loadtest.py --base http://127.0.0.1:8000 --users 50 --password Demo12345
Oldindan: python -m app.manage create-student ... bilan load1..loadN akkauntlarini yarating (yoki --prefix ni o'zgartiring),
imtihon profili nashr qilingan bo'lsin. Parol birinchi kirishda almashtirilgan bo'lishi kerak (--password shu parol).
Natija: so'rov kechikishi (p50/p95/max) va xatolar soni. Maqsad: p95 < 1 s, xatolar 0.
"""
import argparse
import asyncio
import statistics
import time

import httpx


async def student(i, a, lat, errs):
    async with httpx.AsyncClient(base_url=a.base, timeout=30) as c:
        async def call(method, url, **kw):
            t = time.perf_counter()
            r = await c.request(method, url, headers={"X-CSRF-Token": c.csrf} if getattr(c, "csrf", None) else {}, **kw)
            lat.append(time.perf_counter() - t)
            if r.status_code >= 400:
                errs.append((url, r.status_code, r.text[:120]))
            return r
        r = await call("POST", "/api/v1/auth/login", json={"username": f"{a.prefix}{i}", "password": a.password})
        if r.status_code != 200:
            return
        c.csrf = r.json().get("csrf_token")
        prof = (await call("GET", "/api/v1/exam/profiles")).json()["items"]
        if not prof:
            return
        att = (await call("POST", "/api/v1/exam/start", json={"kind": "exam", "profile_id": prof[0]["id"]})).json()
        aid = att.get("attempt_id") or att.get("id")
        for q in (await call("GET", f"/api/v1/exam/{aid}")).json().get("questions", []):
            await call("POST", f"/api/v1/exam/{aid}/answer", json={"question_id": q["question_id"], "selected": [q["options"][0]["key"]], "response_time_ms": 3000})
            await asyncio.sleep(0.2)
        await call("POST", f"/api/v1/exam/{aid}/submit")
        await call("POST", "/api/v1/auth/logout")


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8000"); p.add_argument("--users", type=int, default=50)
    p.add_argument("--prefix", default="load"); p.add_argument("--password", required=True)
    a = p.parse_args()
    lat, errs = [], []
    t = time.perf_counter()
    await asyncio.gather(*(student(i, a, lat, errs) for i in range(1, a.users + 1)))
    lat.sort()
    if lat:
        print(f"So'rovlar: {len(lat)}  vaqt: {time.perf_counter() - t:.1f}s  p50={statistics.median(lat)*1000:.0f}ms  p95={lat[int(len(lat)*.95)-1]*1000:.0f}ms  max={lat[-1]*1000:.0f}ms")
    print(f"Xatolar: {len(errs)}")
    for e in errs[:10]:
        print("  ", e)

asyncio.run(main())
