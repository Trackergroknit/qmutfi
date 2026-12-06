# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import json, os, sqlite3, sys, tempfile, time, datetime
sys.path.insert(0, os.path.expanduser('~/workspace/verse-trade-oss'))
os.environ['DATA_DIR'] = tempfile.mkdtemp()
import app, core

app.init(); core.install(app); app.connect_api.install(app)
now = time.time()
rows = [
 # place, tid, system, auto, age_h
 ('Seraphim Station', 1, 'Stanton', True, 100),
 ('Seraphim Station', 2, 'Stanton', True, 50),   # TDD same place, fresher
 ('Everus Harbor', 3, 'Stanton', True, 200),
 ('Baijini Point', 4, 'Stanton', True, 2),
 ('Manual Outpost', 5, 'Stanton', False, 999),   # no autoload -> excluded
 ('Port Tressler', 6, 'Stanton', True, None),    # no report -> stalest
 ('Ruin Station', 7, 'Pyro', True, 300),
]
market = [{'tid': t, 'place': p, 'terminal': 'Admin - ' + p, 'system': s, 'auto': a,
           'buy_age': age, 'age': age, 'buy_report_age': None, 'sell_report_age': None,
           'location': 'loc' + str(t), 'commodity': 'X', 'cid': 1} for p, t, s, a, age in rows]
app.market = lambda c: market
with app.db() as c:
    app.put(c, 'terminals', [{'tid': t, 'live': True} for _, t, *_ in rows])

with app.db() as c:
    stops = core.scout_stations(app, c, 'Stanton')
print('order:', [(x['place'], x['age_h'], x['tids']) for x in stops])
assert [x['place'] for x in stops] == ['Port Tressler', 'Everus Harbor', 'Seraphim Station', 'Baijini Point'], stops
assert stops[2]['tids'] == [1, 2] and stops[2]['age_h'] == 50

# start mission
core.action(app, {'action': 'scout_start', 'system': 'Stanton'})
try:
    core.action(app, {'action': 'scout_start', 'system': 'Pyro'}); assert False
except ValueError: pass

# manual toggle
core.action(app, {'action': 'scout_toggle', 'key': 'Everus Harbor', 'done': True})
with app.db() as c: m = app.get(c, 'scout_mission')
assert [x['done'] for x in m['stops']] == [False, True, False, False]

# connect location event after start -> auto check Seraphim (RR_CRU_LEO alias)
with app.db() as c:
    c.execute('create table if not exists connect_events(id text primary key, event_time text not null, payload text not null)')
    ev = {'id': 'e1', 'kind': 'location', 'code': 'RR_CRU_LEO',
          'time': datetime.datetime.fromtimestamp(now + 60, datetime.timezone.utc).isoformat()}
    c.execute('insert into connect_events values(?,?,?)', (ev['id'], ev['time'], json.dumps(ev)))
    # event before mission start must not count
    ev2 = {'id': 'e0', 'kind': 'location', 'code': 'RR_HUR_LEO',
           'time': datetime.datetime.fromtimestamp(now - 3600, datetime.timezone.utc).isoformat()}
    c.execute('insert into connect_events values(?,?,?)', (ev2['id'], ev2['time'], json.dumps(ev2)))
with app.db() as c: m = core.scout_sync(app, c)
print('after connect:', [(x['place'], x['done'], x['done_via']) for x in m['stops']])
assert m['stops'][2]['done'] and m['stops'][2]['done_via'] == 'connect'

# finish remaining -> auto archive
core.action(app, {'action': 'scout_toggle', 'key': 'Port Tressler', 'done': True})
core.action(app, {'action': 'scout_toggle', 'key': 'Baijini Point', 'done': True})
with app.db() as c:
    assert app.get(c, 'scout_mission') is None
    hist = app.get(c, 'scout_history')
print('history:', hist)
assert hist[0]['done'] == 4 and hist[0]['total'] == 4 and hist[0]['system'] == 'Stanton'

# state view + preview
st = core.state(app)
print('preview:', st['scout']['systems'])
assert st['scout']['systems']['Stanton']['stations'] == 4
assert st['scout']['systems']['Pyro']['stations'] == 1
assert st['scout']['systems']['Nyx']['stations'] == 0
print('OK 1.7.7 trade scouting')
