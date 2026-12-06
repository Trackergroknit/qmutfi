# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Mining module: ships, yield/refinery math and sell planning.

Reference ship data is approximate public knowledge (cargo/mining capacity
in SCU); always labelled as reference, never as live game state.
"""
import math

# name, mining capacity SCU (saddle bags / hold), crew, note CZ, note EN
SHIPS = [
    ("Greycat ROC", 0.8, 1, "Pozemní těžba gemů", "Ground gem mining"),
    ("Greycat ROC-DS", 1.2, 2, "Pozemní těžba gemů pro dva", "Two-seat ground gem mining"),
    ("MISC Prospector", 48, 1, "Sólo těžba, 4× 8 SCU vaky", "Solo mining, 4x 8 SCU bags"),
    ("ARGO MOLE", 96, 4, "Vícečlenná těžba, 8× 12 SCU vaky", "Multi-crew mining, 8x 12 SCU bags"),
    ("ARGO MOLE Carbon Edition", 96, 4, "Vícečlenná těžba", "Multi-crew mining"),
    ("MISC Expanse", 32, 2, "Mobilní rafinace (koncept)", "Mobile refinery (concept)"),
    ("RSI Orion", 384, 7, "Velká těžební loď (koncept)", "Large mining ship (concept)"),
    ("Drake Golem", 32, 1, "Sólo těžba", "Solo mining"),
]

ORES = ["Quantanium", "Bexalite", "Taranite", "Borase", "Laranite", "Agricium",
        "Hephaestanite", "Titanium", "Gold", "Copper", "Beryl", "Corundum",
        "Quartz", "Aluminium", "Iron", "Tungsten", "Diamond", "Lindinium"]


def _num(v, lo, hi):
    v = float(v)
    if not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError("Hodnota mimo rozsah.")
    return v


def yield_calc(volume_scu, concentration_pct, refinery_yield_pct,
               price_per_scu, cost=0, minutes=60):
    """Refined output and profit estimate from manual inputs."""
    vol = _num(volume_scu, 0, 100000)
    conc = _num(concentration_pct, 0, 100)
    yld = _num(refinery_yield_pct, 0, 100)
    price = _num(price_per_scu, 0, 1e9)
    cost = _num(cost, 0, 1e12)
    mins = _num(minutes, 1, 100000)
    raw = vol * conc / 100
    refined = raw * yld / 100
    revenue = refined * price
    profit = revenue - cost
    return {"raw_scu": round(raw, 3), "refined_scu": round(refined, 3),
            "revenue": round(revenue, 2), "profit": round(profit, 2),
            "profit_per_hour": round(profit * 60 / mins, 2)}


def ship_fit(ship_name, refined_scu):
    for name, cap, crew, cz, en in SHIPS:
        if name.casefold() == str(ship_name).casefold():
            return {"ship": name, "capacity_scu": cap, "crew": crew,
                    "fits": refined_scu <= cap,
                    "fill_pct": round(100 * refined_scu / cap, 1) if cap else None}
    raise ValueError("Loď není v katalogu mining lodí.")


def sell_plan(offers, qty):
    """Greedy split-sale plan over core.offers() rows (best potential first)."""
    q = _num(qty, 0.01, 100000)
    plan, remaining, total = [], q, 0.0
    for o in offers:
        if remaining <= 0:
            break
        take = min(remaining, o.get("qty") or remaining)
        if take <= 0:
            continue
        plan.append({"place": o.get("place"), "system": o.get("system"),
                     "qty": round(take, 3), "sell": o.get("sell"),
                     "age": o.get("age"), "revenue": round(take * o["sell"], 2)})
        total += take * o["sell"]
        remaining -= take
    return {"plan": plan, "covered_scu": round(q - remaining, 3),
            "uncovered_scu": round(remaining, 3), "total_revenue": round(total, 2)}


def summary(operations):
    """Mining yield summary from finished operations."""
    done = [x for x in operations if x.get("mode") == "mining" and x.get("ended")]
    qty = sum(x.get("qty", 0) for x in done)
    profit = sum(x.get("profit", 0) for x in done)
    hours = sum(max(0, x["ended"] - x.get("created", x["ended"])) for x in done) / 3600
    return {"runs": len(done), "qty_scu": round(qty, 3), "profit": round(profit, 2),
            "profit_per_scu": round(profit / qty, 2) if qty else None,
            "profit_per_hour": round(profit / hours, 2) if hours else None}

# --- Reference data from community guides (patch 4.10.x, verify in game) ---
SIGNATURES = [  # ore, signature per rock, tier
    ("Quantainium",3170,"Legendary"),("Stileron",3185,"Legendary"),("Savrilium",3200,"Legendary"),
    ("Ouratite",3370,"Epic"),("Riccite",3385,"Epic"),("Lindinium",3400,"Epic"),
    ("Beryl",3540,"Rare"),("Taranite",3555,"Rare"),("Borase",3570,"Rare"),
    ("Gold",3585,"Rare"),("Bexalite",3600,"Rare"),
    ("Laranite",3825,"Uncommon"),("Aslarite",3840,"Uncommon"),("Titanium",3855,"Uncommon"),
    ("Tungsten",3870,"Uncommon"),("Agricium",3885,"Uncommon"),("Torite",3900,"Uncommon"),
    ("Hephaestanite",4180,"Common"),("Tin",4195,"Common"),("Quartz",4210,"Common"),
    ("Corundum",4225,"Common"),("Copper",4240,"Common"),("Silicon",4255,"Common"),
    ("Iron",4270,"Common"),("Aluminium",4285,"Common"),("Ice",4300,"Common"),
]
def signature_lookup(value):
    v=_num(value,0,1000000); out=[]
    for ore,sig,tier in SIGNATURES:
        n=v/sig
        if abs(n-round(n))<0.001 and 1<=round(n)<=6:
            out.append({"ore":ore,"rocks":int(round(n)),"tier":tier,"signature":sig})
    return out

LASERS=[ # name,size,power,resistance%,instability%,window%,slots
 ("Arbor MH1",1,2340,25,-35,40,1),("Helix I",1,3900,-30,0,-40,2),
 ("Hofstede-S1",1,2600,-30,10,60,1),("Impact I",1,2600,10,-10,20,2),
 ("Klein-S1",1,3120,-45,35,20,0),("Lancet MH1",1,3120,0,-10,-60,1),
 ("Arbor MH2",2,2900,25,-35,40,2),("Helix II",2,4930,-30,0,-40,3),
 ("Hofstede-S2",2,4060,-30,10,60,2),("Impact II",2,4060,10,-10,20,3),
 ("Klein-S2",2,4350,-45,35,20,0),("Lancet MH2",2,4350,0,-10,-60,2),
]
MODULES=[("Focus III","window +40%, power -5%"),("Rieger C3","power +25%, window -1%"),
 ("Torrent III","charge rate +45%"),("FLTR-XL","inert -24%"),("XTR-L","window +22%, inert filter"),
 ("Surge (active)","power +50%"),("Stampede (active)","power +35%, instability -10%"),
 ("Rime (active)","resistance -25%"),("Optimum (active)","catastrophic rate -80%")]
GADGETS=[("BoreMax","instability -70%"),("Sabir","resistance -50%, window +50%"),
 ("Waveshift","window +100%, instability -35%"),("OptiMax","yield +60%, window -30%"),
 ("Stalwart","instability -35%, rate +50%"),("Okunis","rate +100%, window +50%")]
REFINERY_METHODS=[("Dinyx Solventation","high yield, slow, cheap"),
 ("Ferron Exchange","high yield, medium"),("Cormack","fast, low yield"),
 ("Kazen Winnowing","balanced"),("Pyrometric Chromalysis","fast, expensive")]
HOTSPOTS=[("Aaron Halo","Quantainium, asteroid belt Stanton"),
 ("Aberdeen (Hurston)","Quantainium, Ouratite, ROC gems"),
 ("Lagrange points","asteroid fields per planet"),
 ("Pyro / Nyx","higher quality, higher risk"),
 ("Stanton moons","safer solo, lower quality")]
