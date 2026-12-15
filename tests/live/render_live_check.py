"""Live check of a deployed AEGIS V2 (owner: qa-tester). Plain HTTP (httpx), one PASS/FAIL line per check.

    .venv\\Scripts\\python tests\\live\\render_live_check.py https://<service>.onrender.com [--json OUT]
    .venv\\Scripts\\python tests\\live\\render_live_check.py <base> --recheck STATE.json   (after a restart)

Rules (Lead, 15 Dec 2026):
- the official runs are only READ (list, detail, alerts, alert detail, alerts.csv, evidence, verify, ZIP, review
  rules, practice results, monitoring);
- writes go only to ONE new reference check started here (decision, close review, replay, model opinion);
- two QA accounts are added and DELETED at the end; at most 3 wrong sign-ins (the brake must never trip);
- the settings change request (four-eyes) is REJECTED by a second person, never approved;
- nothing secret is printed: no cookie, no key; answers are searched for "aegis_sk" only.
Not a pytest module (the file name does not start with test_): it never runs in the suite.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

SUPER = "admin@societe-generale.fr"
VIEWER = "qa.live.viewer@societe-generale.fr"
REVIEWER = "qa.live.reviewer@societe-generale.fr"
OFFICIAL = ["RUN-20261215-145947-reference-0bb2", "RUN-20261215-150002-reference-6b69", "RUN-20261215-145950-test-4bf3"]
KEY = b"aegis_sk"
TIMEOUT = httpx.Timeout(120.0, connect=60.0)

results: list[tuple[str, str, str]] = []
created: dict = {"accounts_added": [], "accounts_deleted": [], "runs": [], "imports": [], "changes": [],
                 "decisions": [], "timings": {}}
bodies_checked = 0


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append(("PASS" if ok else "FAIL", name, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)
    return ok


def no_key(r: httpx.Response, where: str) -> None:
    global bodies_checked
    bodies_checked += 1
    if KEY in r.content.lower():
        check(f"no 'aegis_sk' in {where}", False, "found")


def client(base: str) -> httpx.Client:
    return httpx.Client(base_url=base, timeout=TIMEOUT, follow_redirects=False,
                        headers={"User-Agent": "aegis-qa-live-check"})


def login(base: str, email: str) -> tuple[httpx.Client, httpx.Response]:
    c = client(base)
    r = c.post("/api/auth/login", json={"email": email})
    return c, r


def poll(c: httpx.Client, job_id: str, limit: float = 900) -> tuple[dict, float, list[str]]:
    t0, notes = time.monotonic(), []
    last = {}
    while time.monotonic() - t0 < limit:
        try:
            r = c.get(f"/api/jobs/{job_id}")
        except httpx.HTTPError as e:
            notes.append(f"{time.monotonic() - t0:.0f}s: {type(e).__name__}")
            time.sleep(5)
            continue
        if r.status_code == 404:
            notes.append(f"{time.monotonic() - t0:.0f}s: job unknown (404) - server restarted?")
            return {"status": "LOST"}, time.monotonic() - t0, notes
        if r.status_code >= 500:
            notes.append(f"{time.monotonic() - t0:.0f}s: HTTP {r.status_code}")
            time.sleep(5)
            continue
        last = r.json()
        if last.get("status") not in ("RUNNING", "QUEUED", "PENDING"):
            return last, time.monotonic() - t0, notes
        time.sleep(3)
    return {"status": "TIMEOUT", **last}, time.monotonic() - t0, notes


def uptime_probe(base: str) -> tuple[int, float]:
    t = time.monotonic()
    try:
        r = httpx.get(base + "/api/health", timeout=90)
        return r.status_code, time.monotonic() - t
    except httpx.HTTPError:
        return 0, time.monotonic() - t


def required_body(rules: dict, status: str, alert_id: str) -> dict:
    body = {"alert_id": alert_id, "status": status}
    for f in rules["required_by_status"][status]:
        if f in ("alert_id", "status", "reviewer_id"):
            continue
        body[f] = "2026-12-31" if f in rules.get("date_fields", []) else "QA live check"
    return body


# =========================================================================== main check
def run(base: str, state_file: Path | None, do_change: bool) -> dict:
    host = urlsplit(base).hostname
    # ---- 0. reachability, cold start
    st, secs = uptime_probe(base)
    created["timings"]["first_health_s"] = round(secs, 2)
    check("health answers", st == 200, f"{st} in {secs:.1f}s")

    anon = client(base)
    r = anon.get("/api/runs")
    check("no session -> 401 on /api/runs", r.status_code == 401, str(r.status_code))
    r = anon.post("/api/runs", json={"dataset": "reference"})
    check("no session -> 401 on POST /api/runs", r.status_code == 401, str(r.status_code))
    r = anon.get("/api/health")
    h = {k.lower(): v for k, v in r.headers.items()}
    check("security headers (CSP, X-Frame-Options, nosniff, Referrer-Policy)",
          "content-security-policy" in h and h.get("x-frame-options", "").upper() == "DENY"
          and h.get("x-content-type-options") == "nosniff" and "referrer-policy" in h,
          ", ".join(k for k in ("content-security-policy", "x-frame-options", "x-content-type-options",
                                "referrer-policy", "strict-transport-security") if k in h))
    try:
        r = httpx.get(base + "/api/health", headers={"Host": "evil.example.com"}, timeout=30)
        check("unknown Host header is not served", r.status_code != 200, f"{r.status_code}")
    except httpx.HTTPError as e:
        check("unknown Host header is not served", True, f"connection refused by the edge ({type(e).__name__})")
    r = anon.get("/api/session")
    s = r.json() if r.status_code == 200 else {}
    check("public mode on, no passcode", s.get("public_mode") is True and not s.get("passcode_set"),
          f"public_mode={s.get('public_mode')}")
    for p in ("/api/unlock", "/api/lock"):
        r = anon.post(p, json={})
        check(f"{p} retired (410)", r.status_code == 410, str(r.status_code))

    # ---- 1. sign-in (2 wrong attempts only), cookie flags
    for email in ("qa.live.nobody@societe-generale.fr", "qa.live@example.com"):
        r = anon.post("/api/auth/login", json={"email": email})
        check(f"sign-in refused for {email.split('@')[1]} unknown/foreign address", r.status_code == 403,
              f"{r.status_code} {r.json().get('detail', '')[:60] if r.headers.get('content-type','').startswith('application/json') else ''}")
    adm, r = login(base, SUPER)
    if not check("superadmin signs in", r.status_code == 200, str(r.status_code)):
        return {}
    sc = "; ".join(v for k, v in r.headers.multi_items() if k.lower() == "set-cookie").lower()
    check("session cookie Secure + HttpOnly + SameSite=Lax", "secure" in sc and "httponly" in sc and "samesite=lax" in sc)
    me = adm.get("/api/auth/me").json()
    check("/api/auth/me superadmin", me.get("email") == SUPER and me.get("is_superadmin") is True)

    # ---- 2. storage + model service status
    p0 = adm.get("/api/persistence/status")
    p0j = p0.json() if p0.status_code == 200 else {}
    check("storage status (admin): on, restored, no error", p0j.get("enabled") is True and p0j.get("restored") is True
          and p0j.get("last_error") is None, json.dumps({k: p0j.get(k) for k in ("enabled", "restored", "files", "bytes",
                                                                                "restored_at_start", "last_error")}))
    ms = adm.get("/api/model-service/status")
    no_key(ms, "model status")
    msj = ms.json()
    check("model service status available", msj.get("available") is True or msj.get("status") in ("available", "ready"),
          f"{ {k: msj.get(k) for k in ('available', 'status', 'service_host', 'settings_version')} }")
    msc = adm.get("/api/model-service/status?check=true")
    no_key(msc, "model status check")
    chk = (msc.json().get("check") or {}) if msc.status_code == 200 else {}
    check("model service reachable (check=true: /health and /models)", chk.get("reachable") is True,
          f"{msc.status_code} latency={chk.get('latency_ms')} ms error={str(chk.get('error'))[:80]}")

    # ---- 3. official runs, read-only
    runs = adm.get("/api/runs")
    ids = [x.get("run_id") for x in (runs.json().get("runs") if isinstance(runs.json(), dict) else runs.json())]
    check("official runs listed", all(o in ids for o in OFFICIAL), f"{sum(o in ids for o in OFFICIAL)}/3 of {len(ids)} runs")
    for rid in OFFICIAL:
        d = adm.get(f"/api/runs/{rid}")
        a = adm.get(f"/api/runs/{rid}/alerts")
        alerts = a.json().get("alerts", []) if a.status_code == 200 else []
        ok = d.status_code == 200 and a.status_code == 200 and len(alerts) > 0
        if alerts:
            aid = alerts[0]["alert_id"]
            ad = adm.get(f"/api/runs/{rid}/alerts/{quote(aid, safe='')}")
            ok = ok and ad.status_code == 200 and bool(ad.json().get("reason_code") or ad.json().get("alert", {}).get("reason_code"))
            no_key(ad, "alert detail")
        csvr = adm.get(f"/api/runs/{rid}/alerts.csv")
        ok = ok and csvr.status_code == 200 and csvr.text.count("\n") >= len(alerts)
        ev = adm.get(f"/api/runs/{rid}/evidence")
        evj = ev.json() if ev.status_code == 200 else {}
        ver = evj.get("version")
        vr = adm.post(f"/api/runs/{rid}/verify", json={"version": ver})
        intact = vr.status_code == 200 and vr.json().get("intact") is True
        z = adm.get(f"/api/runs/{rid}/evidence/{ver}/download")
        zok = z.status_code == 200 and z.content[:2] == b"PK"
        if zok:
            with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
                zkey = any(KEY in zf.read(n).lower() for n in zf.namelist())
        else:
            zkey = False
        rr = adm.get(f"/api/review-rules?run_id={rid}")
        for resp, w in ((d, "run"), (a, "alerts"), (csvr, "alerts.csv"), (ev, "evidence")):
            no_key(resp, w)
        check(f"official {rid[-16:]}: detail, {len(alerts)} alerts, alert detail, alerts.csv, review rules",
              ok and rr.status_code == 200, f"evidence v{ver} {evj.get('status')}")
        check(f"official {rid[-16:]}: verify v{ver} intact", intact, json.dumps(vr.json())[:120] if not intact else "")
        check(f"official {rid[-16:]}: ZIP v{ver} downloads, no key inside", zok and not zkey, f"{len(z.content)} bytes")
        if "-test-" in rid:
            e = adm.get(f"/api/runs/{rid}/evaluation")
            ej = e.json() if e.status_code == 200 else {}
            cnt = ((ej.get("evaluation") or {}).get("counts") or ej.get("counts") or {})
            check("practice results of the official test run (aggregates only)", e.status_code == 200 and bool(ej),
                  f"found={cnt.get('found', cnt.get('true_positives'))} of {cnt.get('errors', cnt.get('total_errors'))}" if cnt else "")
    mon = adm.get("/api/monitoring")
    check("monitoring answers", mon.status_code == 200, str(mon.status_code))

    # ---- 4. accounts
    r = adm.post("/api/admin/users", json={"email": "qa.live.wrong@example.com", "roles": ["viewer"]})
    check("adding a wrong-domain person is refused", r.status_code == 422, f"{r.status_code} {r.json().get('detail', '')[:70]}")
    for email, roles in ((VIEWER, ["viewer"]), (REVIEWER, ["reviewer"])):
        r = adm.post("/api/admin/users", json={"email": email, "roles": roles})
        if r.status_code == 409:  # left over from an interrupted earlier check
            adm.patch(f"/api/admin/users/{quote(email)}", json={"roles": roles, "active": True})
        ok = r.status_code in (201, 409)
        check(f"add {email} as {roles[0]}", ok, str(r.status_code))
        if ok:
            created["accounts_added"].append(email)
    vc, r1 = login(base, VIEWER)
    rc, r2 = login(base, REVIEWER)
    check("viewer and reviewer sign in", r1.status_code == 200 and r2.status_code == 200, f"{r1.status_code}/{r2.status_code}")

    # ---- 5. one new check (the only run written to)
    st0, _ = uptime_probe(base)
    t0 = time.monotonic()
    r = adm.post("/api/runs", json={"dataset": "reference", "run_by": SUPER})
    if not check("start a new reference check", r.status_code == 202, f"{r.status_code} {r.text[:120] if r.status_code != 202 else ''}"):
        return finish(base, adm, vc, rc, None, p0j, do_change)
    job = r.json()
    res, secs, notes = poll(adm, job["job_id"])
    created["timings"]["run_seconds"] = round(time.monotonic() - t0, 1)
    rid = res.get("run_id") or (res.get("result") or {}).get("run_id")
    stx, _ = uptime_probe(base)
    check("new check completed (server stayed up)", res.get("status") == "COMPLETED" and stx == 200,
          f"{res.get('status')} in {secs:.0f}s; notes={notes}")
    if not rid or res.get("status") != "COMPLETED":
        return finish(base, adm, vc, rc, None, p0j, do_change)
    created["runs"].append(rid)
    new = adm.get(f"/api/runs/{rid}").json()
    alerts = adm.get(f"/api/runs/{rid}/alerts").json()["alerts"]
    ev1 = adm.get(f"/api/runs/{rid}/evidence").json()
    check(f"new check {rid}: {len(alerts)} alerts, evidence v1 {ev1.get('status')} {ev1.get('completion_pct', ev1.get('completeness'))}",
          len(alerts) > 0 and ev1.get("version") == 1 and ev1.get("status") == "COMPLETE")
    aid = next(a["alert_id"] for a in alerts if a.get("country"))
    qaid = quote(aid, safe="")

    # ---- 6. permissions of the viewer on the new run
    rules = adm.get(f"/api/review-rules?run_id={rid}").json()
    good = required_body(rules, "Expected movement", aid)
    for meth, url, body in (("post", f"/api/runs/{rid}/reviews", good),
                            ("get", f"/api/runs/{rid}/alerts/{qaid}/model-opinion", None),
                            ("get", "/api/admin/users", None),
                            ("post", "/api/admin/users", {"email": "qa.live.x@societe-generale.fr", "roles": ["viewer"]}),
                            ("post", f"/api/runs/{rid}/close-review", {}),
                            ("post", "/api/runs", {"dataset": "reference"}),
                            ("get", "/api/persistence/status", None)):
        resp = vc.request(meth.upper(), url, json=body) if body is not None else vc.request(meth.upper(), url)
        check(f"viewer gets 403 on {meth.upper()} {url.replace(rid, '<new run>').replace(qaid, '<alert>')}",
              resp.status_code == 403, str(resp.status_code))

    # ---- 7. decision: a missing field -> 422, then the complete one by the reviewer
    missing = {k: v for k, v in good.items() if k != "reason"}
    r = rc.post(f"/api/runs/{rid}/reviews", json=missing)
    check("decision without a required field -> 422 with a plain message", r.status_code == 422,
          f"{r.status_code} {r.json().get('detail', '')[:80] if r.status_code == 422 else ''}")
    r = rc.post(f"/api/runs/{rid}/reviews", json=good)
    if check("reviewer saves a complete decision on the new run", r.status_code == 201, f"{r.status_code} {r.text[:120] if r.status_code != 201 else ''}"):
        created["decisions"].append({"run_id": rid, "alert_id": aid, "status": "Expected movement", "by": REVIEWER})
    own = rc.get(f"/api/runs/{rid}/reviews").text  # the person sees their own address in full
    other = adm.get(f"/api/runs/{rid}/reviews").text  # public mode: other people's addresses are masked
    check("decision recorded as the reviewer's address (masked for others online)",
          REVIEWER in own and REVIEWER not in other and "q***@societe-generale.fr" in other)

    # ---- 8. model opinion (real service): one alert + the volume check
    t = time.monotonic()
    mo = rc.get(f"/api/runs/{rid}/alerts/{qaid}/model-opinion")
    created["timings"]["alert_opinion_s"] = round(time.monotonic() - t, 1)
    no_key(mo, "alert model opinion")
    moj = mo.json() if mo.status_code == 200 else {}
    txt = json.dumps(moj)
    check("model opinion on an alert: labels + percentages", mo.status_code == 200 and
          any(x in txt for x in ("Plausible", "Doubtful", "Implausible")) and "confidence" in txt,
          f"{mo.status_code} {created['timings']['alert_opinion_s']}s {(moj.get('plausibility') or {}).get('label')}"
          f" {(moj.get('plausibility') or {}).get('confidence_pct')}%")
    t = time.monotonic()
    qo = rc.get(f"/api/runs/{rid}/quality/model-opinion")
    no_key(qo, "volume model opinion")
    qtxt = qo.text
    check("model opinion on the data volume: label + percentage", qo.status_code == 200 and
          any(x in qtxt for x in ("Stable", "Drifting", "Broken")) and "confidence" in qtxt,
          f"{qo.status_code} {time.monotonic() - t:.1f}s")

    # ---- 9. close review -> evidence v2, verify every version, ZIP has model_opinions.jsonl, no key
    r = rc.post(f"/api/runs/{rid}/close-review", json={})
    check("reviewer closes the review", r.status_code == 200, f"{r.status_code} {r.text[:120] if r.status_code != 200 else ''}")
    ev2 = adm.get(f"/api/runs/{rid}/evidence").json()
    check("evidence v2 created after the decision", ev2.get("version") == 2, f"v{ev2.get('version')} {ev2.get('status')}")
    files = json.dumps(ev2)
    check("model_opinions.jsonl is in the evidence", "model_opinions.jsonl" in files)
    for v in range(1, (ev2.get("version") or 1) + 1):
        vr = adm.post(f"/api/runs/{rid}/verify", json={"version": v})
        check(f"new check: verify v{v} intact", vr.status_code == 200 and vr.json().get("intact") is True)
    z = adm.get(f"/api/runs/{rid}/evidence/{ev2.get('version')}/download?include=manifest")  # the full pack
    if z.status_code == 200 and z.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
            names = zf.namelist()
            zkey = any(KEY in zf.read(n).lower() for n in names)
        check("new check ZIP: model_opinions.jsonl inside, no key", any(n.endswith("model_opinions.jsonl") for n in names) and not zkey,
              f"{len(names)} files")
    else:
        check("new check ZIP downloads", False, str(z.status_code))
    mf = adm.get(f"/api/runs/{rid}/files/model_opinions.jsonl")
    no_key(mf, "model_opinions.jsonl")
    check("model_opinions.jsonl has the 2 requests", mf.status_code == 200 and len(mf.text.strip().splitlines()) >= 2,
          f"{len(mf.text.strip().splitlines()) if mf.status_code == 200 else mf.status_code} lines")
    fb = adm.get(f"/api/runs/{rid}/feedback.csv")
    check("feedback.csv has the decision", fb.status_code == 200 and aid in fb.text, f"{fb.status_code}")

    # ---- 10. replay (a second job, after the first)
    t = time.monotonic()
    r = adm.post(f"/api/runs/{rid}/replay", json={})
    if check("replay starts", r.status_code == 202, f"{r.status_code} {r.text[:100] if r.status_code != 202 else ''}"):
        res, secs, notes = poll(adm, r.json()["job_id"])
        rr = res.get("result") or {}
        created["timings"]["replay_seconds"] = round(time.monotonic() - t, 1)
        if rr.get("replay_run_id"):
            created["runs"].append(rr["replay_run_id"])
        diff = rr.get("max_score_diff")
        check("replay: identical alert IDs, score diff <= 1e-9",
              res.get("status") == "COMPLETED" and rr.get("ids_identical") is True and diff is not None and float(diff) <= 1e-9,
              f"{res.get('status')} {secs:.0f}s ids_identical={rr.get('ids_identical')} max_diff={diff} {notes}")
    return finish(base, adm, vc, rc, rid, p0j, do_change, aid)


def finish(base, adm, vc, rc, rid, p0j, do_change, aid=None) -> dict:
    # ---- 11. imports
    tpl = adm.get("/api/imports/template.csv")
    check("import template downloads", tpl.status_code == 200 and "," in tpl.text, f"{tpl.status_code}")
    if tpl.status_code == 200:
        rows = list(csv.reader(io.StringIO(tpl.text)))
        tiny = "\n".join(",".join(r) for r in rows[: min(len(rows), 6)]) + "\n"
        r = adm.post("/api/imports", files={"file": ("qa_live_tiny.csv", tiny.encode("utf-8"), "text/csv")},
                     data={"label": "QA live check - tiny file from the template"})
        rj = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        iid = rj.get("import_id") or (rj.get("import") or {}).get("import_id")
        ok_tiny = r.status_code in (200, 201) and bool(iid)
        check("tiny import built from the template is accepted (or refused in plain English)",
              ok_tiny or (r.status_code in (400, 422) and isinstance(rj.get("detail"), str)),
              f"{r.status_code} {iid or str(rj.get('detail'))[:120]}")
        if iid:
            created["imports"].append(iid)
    r = adm.post("/api/imports", files={"file": ("qa_live_invalid.csv", b"hello,world\nnot,bis\n", "text/csv")},
                 data={"label": "QA live check - invalid file"})
    rj = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    det = rj.get("detail")
    check("invalid import refused in plain English", r.status_code in (400, 422) and isinstance(det, str) and len(det) > 10,
          f"{r.status_code} {str(det)[:120]}")
    if r.status_code in (200, 201) and (rj.get("import_id")):
        created["imports"].append(rj["import_id"])
    li = adm.get("/api/imports")
    check("imports list answers", li.status_code == 200)

    # ---- 12. reviewer timing test: GET only
    for p in ("/api/reviewer-time/settings", "/api/reviewer-time/sessions", "/api/reviewer-time/summary"):
        r = adm.get(p)
        check(f"GET {p}", r.status_code == 200, str(r.status_code))

    # ---- 13. settings: reads, four-eyes (request -> own approval refused -> rejected by a second person)
    for p in ("/api/settings", "/api/catalogue", "/api/profiles", "/api/changes", "/api/datasets"):
        r = adm.get(p)
        check(f"GET {p}", r.status_code == 200, str(r.status_code))
    active_before = [v.get("version") for v in adm.get("/api/profiles").json().get("versions", []) if v.get("active")]
    if do_change:
        r = adm.post("/api/changes", json={"param": "detection.robust_z.threshold", "value": 3.6,
                                           "reason": "QA live check: four-eyes test, to be REJECTED"})
        if check("change request accepted (saved, not in use)", r.status_code == 202, f"{r.status_code} {r.text[:120] if r.status_code != 202 else ''}"):
            res, secs, notes = poll(adm, r.json()["job_id"])
            cr = res.get("result") or {}
            cid = cr.get("change_id")
            created["changes"].append({"change_id": cid, "new_version": cr.get("new_version"), "activated": cr.get("activated")})
            created["timings"]["change_request_seconds"] = round(secs, 1)
            check("change request never activates", cr.get("activated") is False, f"{res.get('status')} v{cr.get('new_version')} {secs:.0f}s")
            if cid:
                r = adm.post(f"/api/changes/{cid}/approve", json={"reason": "QA: must be refused"})
                check("requester cannot approve own change (four-eyes) -> 403", r.status_code == 403, f"{r.status_code} {r.json().get('detail', '')[:70]}")
                r = rc.post(f"/api/changes/{cid}/reject", json={"reason": "QA"})
                check("a reviewer (no settings.approve) cannot reject -> 403", r.status_code == 403, str(r.status_code))
                # edit roles: give the reviewer the approver role, then reject (never approve)
                r = adm.patch(f"/api/admin/users/{quote(REVIEWER)}", json={"roles": ["reviewer", "approver"]})
                check("edit roles: reviewer + approver", r.status_code == 200 and sorted(rc.get("/api/auth/me").json().get("roles", [])) == ["approver", "reviewer"],
                      str(r.status_code))
                r = rc.post(f"/api/changes/{cid}/reject", json={"reason": "QA live check: test request, rejected on purpose"})
                check("a second person rejects the change", r.status_code == 200, f"{r.status_code} {r.text[:100] if r.status_code != 200 else ''}")
                created["changes"][-1]["rejected"] = r.status_code == 200
    else:
        r = adm.patch(f"/api/admin/users/{quote(REVIEWER)}", json={"roles": ["reviewer", "approver"]})
        check("edit roles: reviewer + approver", r.status_code == 200, str(r.status_code))
    active_after = [v.get("version") for v in adm.get("/api/profiles").json().get("versions", []) if v.get("active")]
    check("active settings unchanged", active_before == active_after, f"{active_before} -> {active_after}")

    # ---- 14. storage after writes
    time.sleep(12)  # sync every 5 s
    p1 = adm.get("/api/persistence/status").json()
    check("storage grew, no error", (p1.get("files") or 0) > (p0j.get("files") or 0) and p1.get("last_error") is None,
          f"files {p0j.get('files')} -> {p1.get('files')}, bytes {p0j.get('bytes')} -> {p1.get('bytes')}")

    # ---- 15. delete the QA accounts
    for email, c in ((VIEWER, vc), (REVIEWER, rc)):
        r = adm.delete(f"/api/admin/users/{quote(email)}")
        if check(f"delete {email}", r.status_code == 200, str(r.status_code)):
            created["accounts_deleted"].append(email)
        check(f"{email.split('@')[0]}: session ends at once", c.get("/api/runs").status_code == 401)
    people = [u["email"] for u in adm.get("/api/admin/users").json()["users"]]
    check("QA accounts are gone from the list", VIEWER not in people and REVIEWER not in people)
    r = client(base).post("/api/auth/login", json={"email": VIEWER})
    check("deleted viewer gets 'no access' at sign-in (3rd and last wrong sign-in)", r.status_code == 403, str(r.status_code))
    st, _ = uptime_probe(base)
    check("server still up at the end", st == 200)
    check(f"no 'aegis_sk' in {bodies_checked} answers", not any(n.startswith("no 'aegis_sk'") for _, n, _ in results))
    return {"run_id": rid, "alert_id": aid}


# =========================================================================== re-check after a restart
def recheck(base: str, state: dict) -> None:
    st, secs = uptime_probe(base)
    check("health after restart", st == 200, f"{st} first answer in {secs:.1f}s (cold start)")
    adm, r = login(base, SUPER)
    check("superadmin signs in after restart", r.status_code == 200)
    p = adm.get("/api/persistence/status").json()
    check("storage restored at start, no error", p.get("restored") is True and p.get("last_error") is None
          and (p.get("restored_at_start") or 0) > 0, json.dumps(p))
    rid = state["run_id"]
    d = adm.get(f"/api/runs/{rid}")
    check(f"new check {rid} is back", d.status_code == 200)
    revs = adm.get(f"/api/runs/{rid}/reviews")
    check("the QA decision is back", revs.status_code == 200 and state["alert_id"] in revs.text
          and "q***@societe-generale.fr" in revs.text)  # masked online: the account was deleted
    ev = adm.get(f"/api/runs/{rid}/evidence").json()
    check("evidence v2 is back", ev.get("version") == 2, f"v{ev.get('version')} {ev.get('status')}")
    for v in (1, 2):
        vr = adm.post(f"/api/runs/{rid}/verify", json={"version": v})
        check(f"verify v{v} intact after restore", vr.status_code == 200 and vr.json().get("intact") is True)
    mf = adm.get(f"/api/runs/{rid}/files/model_opinions.jsonl")
    check("model_opinions.jsonl is back", mf.status_code == 200 and len(mf.text.strip().splitlines()) >= 2)
    for rr in state.get("other_runs", []):
        check(f"replay run {rr} is back", adm.get(f"/api/runs/{rr}").status_code == 200)
    people = [u["email"] for u in adm.get("/api/admin/users").json()["users"]]
    check("deleted QA accounts stay deleted", VIEWER not in people and REVIEWER not in people)
    for o in OFFICIAL:
        ev = adm.get(f"/api/runs/{o}/evidence").json()
        vr = adm.post(f"/api/runs/{o}/verify", json={"version": ev.get("version")})
        check(f"official {o[-16:]} intact after restore", vr.status_code == 200 and vr.json().get("intact") is True)
    for c in state.get("changes", []):
        ch = adm.get("/api/changes").text
        check(f"change {c.get('change_id')} still recorded after restore", c.get("change_id", "") in ch)
    for i in state.get("imports", []):
        check(f"import {i} is back", i in adm.get("/api/imports").text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--json", type=Path, help="write the state (run ID, created items) here")
    ap.add_argument("--recheck", type=Path, help="state file of an earlier check: re-check after a restart")
    ap.add_argument("--no-change-request", action="store_true", help="skip the four-eyes change request")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if a.recheck:
        recheck(base, json.loads(a.recheck.read_text(encoding="utf-8")))
    else:
        try:
            out = run(base, a.json, not a.no_change_request)
        except Exception as e:  # noqa: BLE001 - never leave the QA accounts behind
            check("script finished without an error", False, f"{type(e).__name__}: {str(e)[:200]}")
            out = {}
            adm, r = login(base, SUPER)
            for email in (VIEWER, REVIEWER):
                d = adm.delete(f"/api/admin/users/{quote(email)}")
                if d.status_code == 200:
                    created["accounts_deleted"].append(email)
        state = {**out, **created, "other_runs": created["runs"][1:]}
        if a.json:
            a.json.write_text(json.dumps(state, indent=2), encoding="utf-8")
        print("CREATED", json.dumps(created))
    n_fail = sum(1 for r in results if r[0] == "FAIL")
    print(f"LIVE CHECK: {len(results) - n_fail} PASS, {n_fail} FAIL")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
