#!/usr/bin/env python3
"""
Generate a small synthetic dataset in the CERT Insider Threat r4.2 file format.

Why: the real CERT r4.2 is large (the http log alone is ~14 GB), so this lets
you test the whole Digital Twin pipeline in a couple of minutes, with insiders
whose exact malicious events are known.

What it plants (mirroring the three r4.2 insider scenarios):
  S1  A user who never used USB or worked late starts logging in at night,
      copying files to USB and visiting wikileaks, then leaves the company.
  S2  A user starts browsing job sites, emails a competitor, and in the final
      days copies data to USB at a much higher rate than usual, then leaves.
  S3  A disgruntled IT admin downloads a keylogger, copies it to their
      supervisor's PC, then logs in on that PC after hours and sends a mass
      email, then leaves.

And benign "decoys" that should NOT be treated as attacks:
  - crunch weeks: normal users working late for several days
  - one-off legitimate USB bursts
  - IT admins who use USB heavily every day as part of their job

Usage:
    python generate_sample_data.py --out data/sample_r42 --users 120
"""
import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

FMT = "%m/%d/%Y %H:%M:%S"
DOMAIN = "dtaa.com"
START = date(2010, 1, 4)
END = date(2010, 10, 29)

ROLE_MIX = [("Salesman", 0.25), ("ElectricalEngineer", 0.23), ("ITAdmin", 0.10),
            ("Manager", 0.08), ("AdministrativeAssistant", 0.19), ("Technician", 0.15)]

# role -> email rate, external fraction, P(usb user), usb rate, P(after-hours day)
ROLE_PARAMS = {
    "Salesman":                (14, 0.45, 0.15, 0.3, 0.015),
    "ElectricalEngineer":      (7, 0.08, 0.30, 0.5, 0.03),
    "ITAdmin":                 (6, 0.05, 1.00, 3.0, 0.12),
    "Manager":                 (11, 0.20, 0.20, 0.3, 0.06),
    "AdministrativeAssistant": (9, 0.10, 0.10, 0.3, 0.01),
    "Technician":              (5, 0.05, 0.80, 1.2, 0.04),
}

SYLLABLES = ["net", "web", "info", "news", "shop", "tech", "data", "go", "my", "best",
             "city", "world", "daily", "smart", "pro", "hub", "zone", "line", "media", "sport"]
JOB_SITES = ["www.careerbuilder.com", "www.indeed.com", "www.monster.com",
             "www.simplyhired.com", "www.jobhuntersbible.com"]
CLOUD_SITES = ["www.dropbox.com", "www.box.com"]
LEAK_SITE = "wikileaks.org"
HACK_SITES = ["www.keylogger-pro.com", "www.spyware-tools.net"]
EXTERNAL_DOMAINS = ["gmail.com", "yahoo.com", "hotmail.com", "comcast.net", "aol.com"]
COMPETITOR_DOMAINS = ["rivaltech.com", "apexsystems-corp.com"]
WORDS = ["report", "meeting", "budget", "project", "design", "update", "client", "review",
         "schedule", "contract", "plan", "status", "notes", "draft", "invoice", "order",
         "quote", "spec", "summary", "agenda", "proposal", "data", "results", "team"]
ALNUM = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
FIRST = ["Adam", "Beth", "Carl", "Dana", "Eli", "Fay", "Gus", "Hana", "Ivan", "Jade",
         "Kurt", "Lena", "Moe", "Nora", "Omar", "Pia", "Quinn", "Rosa", "Sam", "Tia"]
LAST = ["Ames", "Banks", "Cole", "Diaz", "Ellis", "Ford", "Grant", "Hayes", "Irwin", "Jones",
        "Klein", "Lowe", "Moss", "Nash", "Owens", "Price", "Reed", "Shaw", "Tate", "Vance"]


class Log:
    """Collects events in CERT format and remembers which ones are malicious."""

    def __init__(self, rng):
        self.rng = rng
        self.rows = {k: [] for k in ["logon", "device", "file", "email", "http"]}
        self.answers = {}          # user -> list of (datetime, answer line fields)

    def _id(self):
        r = self.rng
        part = lambda n: "".join(r.choice(ALNUM) for _ in range(n))
        return "{" + f"{part(4)}-{part(8)}-{part(8)}" + "}"

    def add(self, kind, t, user, pc, fields, mal=False):
        row = [self._id(), t.strftime(FMT), user, pc] + fields
        self.rows[kind].append((t, row))
        if mal:
            self.answers.setdefault(user, []).append((t, [kind] + row))


def rt(rng, a, b):
    """Random datetime between a and b."""
    return a + (b - a) * rng.random()


def words(rng, n=4):
    return " ".join(rng.choice(WORDS) for _ in range(n))


def make_users(n, rng, nr):
    counts = [max(1, round(n * share)) for _, share in ROLE_MIX]
    counts[0] += n - sum(counts)
    roles = [r for (r, _), c in zip(ROLE_MIX, counts) for _ in range(c)]
    rng.shuffle(roles)
    sites = sorted({f"www.{a}{b}.com" for a in SYLLABLES for b in SYLLABLES if a != b})
    used_ids, users = set(), []
    for i, role in enumerate(roles):
        while True:
            uid = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(3)) + f"{rng.randint(0, 9999):04d}"
            if uid not in used_ids:
                used_ids.add(uid)
                break
        email_rate, ext, p_usb, usb_rate, ah = ROLE_PARAMS[role]
        first, last = rng.choice(FIRST), rng.choice(LAST)
        users.append(dict(
            id=uid, role=role, name=f"{first} {last}",
            email=f"{first}.{last}{i}@{DOMAIN}", pc=f"PC-{1000 + i:04d}",
            start=float(nr.normal(8.0, 0.5)), end=float(nr.normal(17.2, 0.5)),
            email_rate=email_rate, ext=ext,
            usb=float(nr.gamma(4, usb_rate / 4)) if rng.random() < p_usb else 0.0,
            ah=ah, web=float(np.clip(nr.normal(18, 5), 5, 40)),
            job=0.01 if rng.random() < 0.25 else 0.0005,
            cloud=0.02 if rng.random() < 0.10 else 0.0,
            sites=rng.sample(sites, 40), left=None, supervisor=None,
        ))
    managers = [u for u in users if u["role"] == "Manager"]
    for u in users:
        if u["role"] != "Manager":
            u["supervisor"] = rng.choice(managers)
    return users


def usb_session(log, rng, nr, u, pc, t, n_files, exts, mal=False, names=None):
    log.add("device", t, u["id"], pc, ["Connect"], mal)
    for k in range(n_files):
        ft = t + timedelta(minutes=rng.uniform(1, 20))
        fname = names[k % len(names)] if names else \
            "R:\\" + "".join(rng.choice(ALNUM) for _ in range(8)) + rng.choice(exts)
        log.add("file", ft, u["id"], pc, [fname, words(rng, 6)], mal)
    log.add("device", t + timedelta(minutes=rng.uniform(20, 60)), u["id"], pc, ["Disconnect"], mal)


def send_email(log, rng, nr, u, t, pc, to, mal=False, attachments=None, sender=None):
    att = int(nr.poisson(0.35)) if attachments is None else attachments
    size = int(nr.lognormal(10, 0.6) * (1 + 3 * att))
    cc = "" if rng.random() < 0.8 else u["supervisor"]["email"] if u["supervisor"] else ""
    log.add("email", t, u["id"], pc,
            [";".join(to), cc, "", sender or u["email"], str(size), str(att), words(rng, 8)], mal)


def normal_day(log, rng, nr, u, d, users, all_pcs, weekend, late_until=None, usb_extra=0):
    day0 = datetime.combine(d, datetime.min.time())
    if weekend:
        start = day0 + timedelta(hours=rng.uniform(9.5, 12))
        end = start + timedelta(hours=rng.uniform(1, 3))
    else:
        start = day0 + timedelta(hours=float(np.clip(nr.normal(u["start"], 0.35), 6.0, 11)))
        end_h = float(np.clip(nr.normal(u["end"], 0.5), 14, 18.8))
        if late_until:
            end_h = late_until
        elif rng.random() < u["ah"]:
            end_h = rng.uniform(19.3, 23.3)
        end = day0 + timedelta(hours=end_h)
    pc = u["pc"]
    log.add("logon", start, u["id"], pc, ["Logon"])
    if rng.random() < 0.5:
        mid = rt(rng, start, end)
        log.add("logon", mid, u["id"], pc, ["Logoff"])
        log.add("logon", mid + timedelta(minutes=rng.randint(10, 50)), u["id"], pc, ["Logon"])
    log.add("logon", end + timedelta(minutes=55), u["id"], pc, ["Logoff"])
    if rng.random() < 0.03:                                    # shared/meeting-room PC
        other = rng.choice(all_pcs)
        if other != pc:
            t = rt(rng, start, end)
            log.add("logon", t, u["id"], other, ["Logon"])
            log.add("logon", t + timedelta(minutes=rng.randint(10, 40)), u["id"], other, ["Logoff"])

    exts = [".doc", ".pdf", ".txt", ".jpg", ".xls", ".zip", ".exe"]
    weights = [15, 15, 15, 5, 10, 15, 25] if u["role"] == "ITAdmin" else [30, 25, 15, 10, 15, 4, 1]
    for _ in range(int(nr.poisson(u["usb"])) + usb_extra):
        n_files = int(nr.poisson(1.3)) + (3 if usb_extra else 0)
        usb_session(log, rng, nr, u, pc, rt(rng, start, end), n_files, rng.choices(exts, weights, k=8))

    colleagues = [x for x in users if x is not u]
    for _ in range(int(nr.poisson(u["email_rate"] * (0.3 if weekend else 1)))):
        to = []
        for _ in range(1 + int(nr.poisson(0.6))):
            if rng.random() < u["ext"]:
                to.append(f"{rng.choice(FIRST).lower()}{rng.randint(1, 99)}@{rng.choice(EXTERNAL_DOMAINS)}")
            else:
                to.append(rng.choice(colleagues)["email"])
        send_email(log, rng, nr, u, rt(rng, start, end), pc, to)

    for _ in range(int(nr.poisson(u["web"] * (0.4 if weekend else 1)))):
        x = rng.random()
        if x < u["job"]:
            site = rng.choice(JOB_SITES)
        elif x < u["job"] + u["cloud"]:
            site = rng.choice(CLOUD_SITES)
        else:
            site = rng.choice(u["sites"])
        url = f"http://{site}/{rng.choice(WORDS)}/{rng.choice(WORDS)}{rng.randint(1, 999)}.html"
        log.add("http", rt(rng, start, end), u["id"], pc, [url, words(rng, 10)])


def workdays(a, b):
    d, out = a, []
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ insider scenarios
def plan_s1(rng, u, start):
    """Night-time USB + wikileaks, then leave."""
    days = sorted(rng.sample(workdays(start, start + timedelta(days=11)), 4))
    u["left"] = days[-1] + timedelta(days=3)
    return {d: "s1_night" for d in days}


def plan_s2(rng, u, start):
    """Job hunting ramps up, emails competitor, USB theft at the end, then leave."""
    days = workdays(start, start + timedelta(days=45))
    u["left"] = days[-1] + timedelta(days=2)
    plan = {}
    for i, d in enumerate(days):
        progress = (i + 1) / len(days)
        plan[d] = ("s2_job", progress, i >= len(days) - 9)   # last ~9 workdays: USB theft
    return plan


def plan_s3(rng, u, start):
    """Keylogger to supervisor's PC, then mass email from supervisor's PC, then leave."""
    days = workdays(start, start + timedelta(days=6))
    u["left"] = days[2] + timedelta(days=1)
    return {days[0]: "s3_plant", days[2]: "s3_mass_email"}


def run_insider_day(log, rng, nr, u, d, action, users):
    uid, pc = u["id"], u["pc"]
    day0 = datetime.combine(d, datetime.min.time())
    if action == "s1_night":
        t = day0 + timedelta(hours=rng.uniform(21, 22.5))
        log.add("logon", t, uid, pc, ["Logon"], True)
        usb_session(log, rng, nr, u, pc, t + timedelta(minutes=10), rng.randint(3, 8),
                    [".doc", ".pdf", ".zip"], mal=True)
        for _ in range(rng.randint(2, 4)):
            log.add("http", t + timedelta(minutes=rng.uniform(20, 70)), uid, pc,
                    [f"http://{LEAK_SITE}/{rng.choice(WORDS)}/upload{rng.randint(1, 99)}.html", words(rng, 10)], True)
        log.add("logon", t + timedelta(minutes=rng.uniform(80, 100)), uid, pc, ["Logoff"], True)

    elif isinstance(action, tuple) and action[0] == "s2_job":
        _, progress, theft = action
        start, end = day0 + timedelta(hours=9), day0 + timedelta(hours=17)
        for _ in range(int(nr.poisson(1 + 7 * progress))):
            site = rng.choice(JOB_SITES)
            log.add("http", rt(rng, start, end), uid, pc,
                    [f"http://{site}/jobs/{rng.choice(WORDS)}{rng.randint(1, 999)}.html", words(rng, 10)], True)
        if rng.random() < 0.2 + 0.3 * progress:
            to = [f"hr{rng.randint(1, 9)}@{rng.choice(COMPETITOR_DOMAINS)}"]
            send_email(log, rng, nr, u, rt(rng, start, end), pc, to, mal=True, attachments=rng.randint(1, 2))
        if theft:
            for _ in range(rng.randint(3, 6)):
                usb_session(log, rng, nr, u, pc, rt(rng, start, end), rng.randint(2, 6),
                            [".doc", ".pdf", ".xls", ".zip"], mal=True)

    elif action == "s3_plant":
        sup = u["supervisor"]
        t = day0 + timedelta(hours=rng.uniform(10, 12))
        for k in range(2):
            log.add("http", t + timedelta(minutes=5 * k), uid, pc,
                    [f"http://{rng.choice(HACK_SITES)}/download/keylogger{k}.html", words(rng, 10)], True)
        usb_session(log, rng, nr, u, pc, t + timedelta(minutes=15), 1, [".exe"], mal=True,
                    names=["R:\\tools\\keylogger.exe"])
        t2 = t + timedelta(hours=rng.uniform(1.5, 3))
        log.add("logon", t2, uid, sup["pc"], ["Logon"], True)
        usb_session(log, rng, nr, u, sup["pc"], t2 + timedelta(minutes=3), 1, [".exe"], mal=True,
                    names=["C:\\Windows\\Temp\\keylogger.exe"])
        log.add("logon", t2 + timedelta(minutes=30), uid, sup["pc"], ["Logoff"], True)

    elif action == "s3_mass_email":
        sup = u["supervisor"]
        t = day0 + timedelta(hours=rng.uniform(20, 21.5))
        log.add("logon", t, uid, sup["pc"], ["Logon"], True)
        everyone = [x["email"] for x in users if x is not u and x is not sup]
        for k in range(rng.randint(2, 3)):
            to = rng.sample(everyone, min(len(everyone), rng.randint(40, 70)))
            send_email(log, rng, nr, u, t + timedelta(minutes=5 + 3 * k), sup["pc"], to,
                       mal=True, attachments=0, sender=sup["email"])
        log.add("logon", t + timedelta(minutes=25), uid, sup["pc"], ["Logoff"], True)


def main(out_dir, n_users=120, seed=7):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng, nr = random.Random(seed), np.random.default_rng(seed)
    users = make_users(n_users, rng, nr)
    all_pcs = [u["pc"] for u in users]
    log = Log(rng)

    # ---- choose insiders (all inside the later "test" half of the timeline)
    plans, scenario_of = {}, {}
    pool = [u for u in users if u["role"] not in ("ITAdmin", "Manager")]
    rng.shuffle(pool)
    s1 = [u for u in pool if u["usb"] == 0 and u["ah"] <= 0.03][:2]
    s2 = [u for u in pool if 0 < u["usb"] < 1.0 and u not in s1 and u["job"] < 0.01][:3]
    s3 = [u for u in users if u["role"] == "ITAdmin"][:2]
    for u in s1:
        plans[u["id"]] = plan_s1(rng, u, date(2010, 7, 20) + timedelta(days=rng.randint(0, 55)))
        scenario_of[u["id"]] = 1
    for u in s2:
        plans[u["id"]] = plan_s2(rng, u, date(2010, 7, 1) + timedelta(days=rng.randint(0, 40)))
        scenario_of[u["id"]] = 2
    for u in s3:
        plans[u["id"]] = plan_s3(rng, u, date(2010, 8, 2) + timedelta(days=rng.randint(0, 60)))
        scenario_of[u["id"]] = 3

    # ---- benign decoys
    decoys = {}
    normals = [u for u in users if u["id"] not in scenario_of]
    for u in rng.sample(normals, 4):                                   # crunch weeks
        s = date(2010, 6, 21) + timedelta(days=rng.randint(0, 90))
        for d in workdays(s, s + timedelta(days=6)):
            decoys.setdefault(u["id"], {})[d] = ("late", rng.uniform(20.5, 23.3))
    for u in rng.sample([x for x in normals if x["role"] in ("Technician", "ElectricalEngineer")], 3):
        d = rng.choice(workdays(date(2010, 6, 21), END))                # one-off USB burst
        decoys.setdefault(u["id"], {})[d] = ("usb", rng.randint(4, 6))

    # ---- simulate every user-day
    d = START
    while d <= END:
        weekend = d.weekday() >= 5
        for u in users:
            if u["left"] and d >= u["left"]:
                continue
            active = rng.random() < (0.04 if weekend else 0.95)
            action = plans.get(u["id"], {}).get(d)
            if not active and action is None:
                continue
            decoy = decoys.get(u["id"], {}).get(d)
            normal_day(log, rng, nr, u, d, users, all_pcs, weekend,
                       late_until=decoy[1] if decoy and decoy[0] == "late" else None,
                       usb_extra=decoy[1] if decoy and decoy[0] == "usb" else 0)
            if action is not None:
                run_insider_day(log, rng, nr, u, d, action, users)
        d += timedelta(days=1)

    # ---- write CERT-format files
    headers = {
        "logon": "id,date,user,pc,activity",
        "device": "id,date,user,pc,activity",
        "file": "id,date,user,pc,filename,content",
        "email": "id,date,user,pc,to,cc,bcc,from,size,attachments,content",
        "http": None,   # written WITHOUT a header, like some CERT releases, to test both paths
    }
    for kind, rows in log.rows.items():
        rows.sort(key=lambda x: x[0])
        with open(out / f"{kind}.csv", "w", newline="") as f:
            w = csv.writer(f)
            if headers[kind]:
                w.writerow(headers[kind].split(","))
            w.writerows(r for _, r in rows)

    ldap = out / "LDAP"
    ldap.mkdir(exist_ok=True)
    m = date(START.year, START.month, 1)
    while m <= END:
        with open(ldap / f"{m:%Y-%m}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["employee_name", "user_id", "email", "role", "business_unit",
                        "functional_unit", "department", "team", "supervisor"])
            for u in users:
                if u["left"] and u["left"] < m:
                    continue
                w.writerow([u["name"], u["id"], u["email"], u["role"], "1", "Unit",
                            "Dept", "Team", u["supervisor"]["name"] if u["supervisor"] else ""])
        m = date(m.year + (m.month // 12), m.month % 12 + 1, 1)

    ans = out / "answers"
    ans.mkdir(exist_ok=True)
    with open(ans / "insiders.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["dataset", "scenario", "details", "user", "start", "end"])
        for uid, events in log.answers.items():
            s = scenario_of[uid]
            events.sort(key=lambda x: x[0])
            name = f"r4.2-{s}-{uid}.csv"
            (ans / f"r4.2-{s}").mkdir(exist_ok=True)
            with open(ans / f"r4.2-{s}" / name, "w", newline="") as g:
                csv.writer(g).writerows(line for _, line in events)
            w.writerow(["4.2", s, name, uid, events[0][0].strftime(FMT), events[-1][0].strftime(FMT)])

    sizes = {k: len(v) for k, v in log.rows.items()}
    print(f"Sample data written to {out}")
    print(f"  users={len(users)}  insiders={len(log.answers)} "
          f"(S1={len(s1)}, S2={len(s2)}, S3={len(s3)})  decoys={len(decoys)}")
    print("  events: " + ", ".join(f"{k}={v:,}" for k, v in sizes.items()))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=None, help="output folder (default: data/sample_r42)")
    p.add_argument("--users", type=int, default=120)
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    import config as C
    main(a.out or C.DEFAULT_DATA_DIR, a.users, a.seed)
