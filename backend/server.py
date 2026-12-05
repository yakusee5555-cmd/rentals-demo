"""WSGI booking service. All money amounts are integer paise; all trips use IST."""
import os, json, sqlite3, time, secrets, hmac, hashlib, re, base64, mimetypes, math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import unquote
ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'site'; CONFIG=json.loads((ROOT/'source/business.json').read_text()); VEHICLES={v['id']:v for v in json.loads((ROOT/'source/vehicles.json').read_text())}
DB=Path(os.environ.get('BOOKING_DB',str(ROOT/'private'/('bookings-'+os.environ.get('BOOKING_MODE','disabled')+'.sqlite3'))))
KEY=os.environ.get('RAZORPAY_KEY_ID',''); SECRET=os.environ.get('RAZORPAY_KEY_SECRET',''); WEBHOOK=os.environ.get('RAZORPAY_WEBHOOK_SECRET','')
MODE=os.environ.get('BOOKING_MODE','disabled'); IST=timezone(timedelta(hours=5,minutes=30)); HOLD=900
class Error(Exception):
 def __init__(self,msg,status=400): self.msg=msg; self.status=status

class ClosingConnection(sqlite3.Connection):
 def __exit__(self,*args):
  try:return super().__exit__(*args)
  finally:self.close()

def db():
 DB.parent.mkdir(mode=0o700,parents=True,exist_ok=True); c=sqlite3.connect(DB,timeout=15,isolation_level=None,factory=ClosingConnection); c.row_factory=sqlite3.Row
 c.execute('PRAGMA journal_mode=WAL'); c.executescript('''CREATE TABLE IF NOT EXISTS units(id TEXT PRIMARY KEY, model TEXT NOT NULL, rate INTEGER NOT NULL, deposit INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1); CREATE TABLE IF NOT EXISTS bookings(id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, unit TEXT NOT NULL, model TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL, area TEXT NOT NULL, name TEXT NOT NULL, phone TEXT NOT NULL, amount INTEGER NOT NULL, rent INTEGER NOT NULL, deposit INTEGER NOT NULL, status TEXT NOT NULL, expires INTEGER NOT NULL, order_id TEXT UNIQUE, payment_id TEXT UNIQUE, created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS blocks(id INTEGER PRIMARY KEY, unit TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL, reason TEXT NOT NULL); CREATE INDEX IF NOT EXISTS booking_overlap ON bookings(unit,start,end,status);'''); return c

def enabled():
 prefix='rzp_test_' if MODE=='test' else 'rzp_live_'
 ready=MODE in ('test','live') and KEY.startswith(prefix) and SECRET and WEBHOOK
 if MODE=='live':
  ready=ready and CONFIG['production'] and CONFIG['contact_verified'] and CONFIG.get('booking_enabled') and CONFIG.get('approved_vehicle_ids') and CONFIG.get('booking_areas') and set(CONFIG['booking_areas']).issubset(CONFIG['approved_locations']) and all(CONFIG['policy'].get(k) for k in ('fuel','eligibility','cancellation','deposit','payment','delivery'))
 return bool(ready)

def provider(method,path,data=None):
 req=Request('https://api.razorpay.com/v1/'+path,data=json.dumps(data).encode() if data is not None else None,method=method,headers={'Authorization':'Basic '+base64.b64encode((KEY+':'+SECRET).encode()).decode(),'Content-Type':'application/json'})
 try:
  with urlopen(req,timeout=12) as res:return json.load(res)
 except (HTTPError,URLError,TimeoutError,ValueError):raise Error('Payment provider unavailable. Do not pay again until the booking status is checked.',502)

def stamp(value):
 try:return int(datetime.strptime(value,'%Y-%m-%dT%H:%M').replace(tzinfo=IST).timestamp())
 except (ValueError,TypeError):raise Error('Choose valid pickup and return times (IST).')

def clean(v,n):
 if not isinstance(v,str) or not v.strip() or len(v)>n:raise Error('Missing or invalid booking information.')
 return v.strip()

def trip(d):
 model=clean(d.get('model'),80); area=clean(d.get('area'),120); start=stamp(d.get('start')); end=stamp(d.get('end')); now=int(time.time())
 if model not in VEHICLES or VEHICLES[model].get('monthly') or VEHICLES[model].get('driverIncl'):raise Error('Select an eligible daily self-drive vehicle.')
 if MODE=='live' and (model not in CONFIG['approved_vehicle_ids'] or area not in CONFIG['booking_areas']):raise Error('This model or pickup area requires a manual quote.')
 if MODE=='test' and area not in CONFIG['candidate_areas']:raise Error('Choose a listed pickup area.')
 if start<now or start>now+365*86400 or end<=start or end-start>30*86400:raise Error('Choose future dates, up to 30 days per booking.')
 return model,area,start,end,math.ceil((end-start)/86400)

def available(c,model,start,end,exclude=None):
 return c.execute('''SELECT * FROM units u WHERE model=? AND active=1 AND NOT EXISTS(SELECT 1 FROM blocks x WHERE x.unit=u.id AND x.start<? AND x.end>?) AND NOT EXISTS(SELECT 1 FROM bookings b WHERE b.unit=u.id AND b.start<? AND b.end>? AND b.id!=? AND (b.status='confirmed' OR (b.status IN ('creating','pending') AND b.expires>?))) ORDER BY rate,id LIMIT 1''',(model,end,start,end,start,exclude or '',int(time.time()))).fetchone()

def quote(d):
 model,area,start,end,days=trip(d)
 with db() as c:u=available(c,model,start,end)
 if not u:return {'available':False}
 return {'available':True,'days':days,'rent':u['rate']*days,'deposit':u['deposit'],'amount':u['rate']*days+u['deposit'],'currency':'INR','mode':MODE}

def reserve(d):
 model,area,start,end,days=trip(d); name=clean(d.get('name'),100); phone=clean(d.get('phone'),18)
 if not re.fullmatch(r'\+?[0-9]{10,15}',phone):raise Error('Enter a valid phone number.')
 if d.get('accept') is not True:raise Error('Accept the rental terms before continuing.')
 bid=secrets.token_hex(12); token=secrets.token_urlsafe(32); now=int(time.time()); c=db()
 try:
  c.execute('BEGIN IMMEDIATE'); u=available(c,model,start,end)
  if not u:raise Error('No vehicle is available for those dates.',409)
  rent=u['rate']*days; deposit=u['deposit']; amount=rent+deposit
  if d.get('amount')!=amount:raise Error('The price changed. Check availability and the quote again.',409)
  c.execute('INSERT INTO bookings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(bid,hashlib.sha256(token.encode()).hexdigest(),u['id'],model,start,end,area,name,phone,amount,rent,deposit,'creating',now+HOLD,None,None,now));c.commit()
 except: c.rollback();raise
 finally:c.close()
 try:
  order=provider('POST','orders',{'amount':amount,'currency':'INR','receipt':bid,'partial_payment':False})
  if order.get('amount')!=amount or order.get('currency')!='INR' or not re.fullmatch(r'order_[A-Za-z0-9]+',order.get('id','')):raise Error('Unexpected payment order.',502)
 except Error:
  # No checkout details were released; failed order cannot be used by this client.
  with db() as c:c.execute("UPDATE bookings SET status='order_error' WHERE id=?",(bid,))
  raise
 with db() as c:c.execute("UPDATE bookings SET order_id=?,status='pending' WHERE id=?",(order['id'],bid))
 return {'id':bid,'token':token,'order_id':order['id'],'key':KEY,'amount':amount,'currency':'INR','expires':now+HOLD,'mode':MODE}

def lookup(d):
 bid=clean(d.get('id'),64); token=clean(d.get('token'),128)
 with db() as c:b=c.execute('SELECT * FROM bookings WHERE id=?',(bid,)).fetchone()
 if not b or not hmac.compare_digest(b['token_hash'],hashlib.sha256(token.encode()).hexdigest()):raise Error('Booking not found.',404)
 return b

def state(b):
 status=b['status']; status='expired' if status in ('creating','pending') and b['expires']<=time.time() else status
 return {'id':b['id'],'status':status,'amount':b['amount'],'mode':MODE,'model':b['model']}

def signature(secret,data,sig):return isinstance(sig,str) and hmac.compare_digest(hmac.new(secret.encode(),data,hashlib.sha256).hexdigest(),sig)

def settle(order_id,payment_id):
 if not re.fullmatch(r'pay_[A-Za-z0-9]+',payment_id):raise Error('Invalid payment identifier.')
 with db() as c:b=c.execute('SELECT * FROM bookings WHERE order_id=?',(order_id,)).fetchone()
 if not b:raise Error('Unknown order.',404)
 payment=provider('GET','payments/'+payment_id)
 if payment.get('order_id')!=order_id or payment.get('amount')!=b['amount'] or payment.get('currency')!='INR':raise Error('Payment does not match the booking.',409)
 if payment.get('status')!='captured':return state(b)
 c=db()
 try:
  c.execute('BEGIN IMMEDIATE'); b=c.execute('SELECT * FROM bookings WHERE id=?',(b['id'],)).fetchone()
  if b['status'] in ('confirmed','paid_review'):
   if b['payment_id']!=payment_id:raise Error('A different payment already exists; contact the rental desk.',409)
  else:
   # Expired/late payments must not take a slot now promised to another renter.
   conflict=c.execute("SELECT 1 FROM bookings WHERE unit=? AND id!=? AND start<? AND end>? AND (status='confirmed' OR (status IN ('creating','pending') AND expires>?))",(b['unit'],b['id'],b['end'],b['start'],int(time.time()))).fetchone()
   unit=c.execute('SELECT active FROM units WHERE id=?',(b['unit'],)).fetchone()
   blocked=c.execute('SELECT 1 FROM blocks WHERE unit=? AND start<? AND end>?',(b['unit'],b['end'],b['start'])).fetchone()
   status='confirmed' if b['status']=='pending' and b['expires']>time.time() and not conflict and not blocked and unit and unit['active'] else 'paid_review'
   c.execute('UPDATE bookings SET status=?,payment_id=? WHERE id=?',(status,payment_id,b['id']))
  b=c.execute('SELECT * FROM bookings WHERE id=?',(b['id'],)).fetchone();c.commit();return state(b)
 except:c.rollback();raise
 finally:c.close()

def verify(d):
 b=lookup(d); pid=clean(d.get('razorpay_payment_id'),100)
 if not b['order_id'] or d.get('razorpay_order_id')!=b['order_id'] or not signature(SECRET,(b['order_id']+'|'+pid).encode(),d.get('razorpay_signature')):raise Error('Payment signature verification failed.',403)
 return settle(b['order_id'],pid)

def webhook(raw,sig):
 if not WEBHOOK or not signature(WEBHOOK,raw,sig):raise Error('Invalid webhook signature.',403)
 d=json.loads(raw)
 if d.get('event')=='payment.captured':
  p=d['payload']['payment']['entity']; settle(p['order_id'],p['id'])
 return {'received':True}

def application(env,start_response):
 path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); api=path.startswith('/api/'); status=200; headers=[('X-Content-Type-Options','nosniff'),('Referrer-Policy','strict-origin-when-cross-origin'),('X-Frame-Options','SAMEORIGIN')]
 try:
  if api:
   headers.extend([('Content-Type','application/json'),('Cache-Control','no-store')]);
   if path=='/api/config' and method=='GET':
    data={'enabled':enabled(),'mode':MODE,'whatsapp':CONFIG['whatsapp'] if CONFIG['contact_verified'] else '', 'areas':CONFIG.get('booking_areas',[]) if MODE=='live' else CONFIG['candidate_areas'],'terms':CONFIG['policy'],'models':[{'id':v['id'],'name':v['name']} for v in VEHICLES.values() if not v.get('monthly') and not v.get('driverIncl') and (MODE!='live' or v['id'] in CONFIG['approved_vehicle_ids'])]}
   else:
    if method!='POST':raise Error('Method not allowed.',405)
    if not enabled():raise Error('Online booking is not activated. Please request a quote.',503)
    length=int(env.get('CONTENT_LENGTH') or 0)
    if length<=0 or length>65536:raise Error('Invalid request size.',413)
    raw=env['wsgi.input'].read(length)
    if path=='/api/webhook':data=webhook(raw,env.get('HTTP_X_RAZORPAY_SIGNATURE'))
    else:
     if env.get('CONTENT_TYPE','').split(';')[0]!='application/json':raise Error('JSON required.',415)
     d=json.loads(raw)
     if not isinstance(d,dict):raise Error('Invalid request.')
     handlers={'/api/availability':quote,'/api/bookings':reserve,'/api/payment/verify':verify,'/api/status':lambda x:state(lookup(x))}
     if path not in handlers:raise Error('Not found.',404)
     data=handlers[path](d)
   body=json.dumps(data).encode()
  else:
   if method not in ('GET','HEAD'):raise Error('Method not allowed.',405)
   p=(SITE/unquote(path).lstrip('/')).resolve()
   if not p.is_relative_to(SITE.resolve()):raise Error('Not found.',404)
   if p.is_dir():p=p/'index.html'
   if not p.is_file():p=SITE/'404.html';status=404
   body=p.read_bytes(); headers.append(('Content-Type',mimetypes.guess_type(p)[0] or 'application/octet-stream'))
 except (Error,ValueError,KeyError,TypeError) as exc:
  status=exc.status if isinstance(exc,Error) else 400;body=json.dumps({'error':exc.msg if isinstance(exc,Error) else 'Invalid request.'}).encode()
  if not api:headers.append(('Content-Type','application/json'))
 except Exception:
  status=500;body=b'{"error":"Server error. Check booking status before retrying payment."}'
  if not api:headers.append(('Content-Type','application/json'))
 from http import HTTPStatus
 start_response(f'{status} {HTTPStatus(status).phrase}',headers+[('Content-Length',str(len(body)))]);return [b'' if method=='HEAD' else body]

if __name__=='__main__':
 from wsgiref.simple_server import make_server
 print('Local preview: http://127.0.0.1:8000');make_server('127.0.0.1',8000,application).serve_forever()
