"""Run locally over SSH; never expose as a public endpoint."""
import argparse, json
import server as s
p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
a=sub.add_parser('add-unit');a.add_argument('unit');a.add_argument('model');a.add_argument('rate_paise',type=int);a.add_argument('deposit_paise',type=int)
a=sub.add_parser('disable-unit');a.add_argument('unit')
a=sub.add_parser('reconcile');a.add_argument('order');a.add_argument('payment')
a=sub.add_parser('block');a.add_argument('unit');a.add_argument('start');a.add_argument('end');a.add_argument('reason')
a=sub.add_parser('unblock');a.add_argument('id',type=int)
sub.add_parser('list-blocks');sub.add_parser('list-bookings');sub.add_parser('list-units');args=p.parse_args()
with s.db() as c:
 if args.action=='add-unit':
  if args.model not in s.VEHICLES or args.rate_paise<=0 or args.deposit_paise<0: p.error('Invalid model or price')
  c.execute('INSERT INTO units VALUES(?,?,?,?,1)',(args.unit,args.model,args.rate_paise,args.deposit_paise))
 elif args.action=='disable-unit':c.execute('UPDATE units SET active=0 WHERE id=?',(args.unit,))
 elif args.action=='block':
  start,end=s.stamp(args.start),s.stamp(args.end)
  if end<=start:p.error('End must be later than start')
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM units WHERE id=?',(args.unit,)).fetchone():p.error('Unknown unit')
  if c.execute("SELECT 1 FROM bookings WHERE unit=? AND start<? AND end>? AND (status='confirmed' OR (status IN ('creating','pending') AND expires>?))",(args.unit,end,start,int(s.time.time()))).fetchone():p.error('Conflicts with an existing booking or hold')
  c.execute('INSERT INTO blocks(unit,start,end,reason) VALUES(?,?,?,?)',(args.unit,start,end,args.reason));c.commit()
 elif args.action=='unblock':c.execute('DELETE FROM blocks WHERE id=?',(args.id,))
 elif args.action=='list-blocks':print(json.dumps([dict(r) for r in c.execute('SELECT * FROM blocks')],indent=2))
 elif args.action=='list-units':print(json.dumps([dict(r) for r in c.execute('SELECT * FROM units')],indent=2))
 elif args.action=='list-bookings':print(json.dumps([dict(r) for r in c.execute('SELECT id,unit,model,start,end,area,amount,status,order_id,payment_id FROM bookings ORDER BY created DESC')],indent=2))
 elif args.action=='reconcile':
  if not s.enabled():p.error('Configure payment provider first')
  print(s.settle(args.order,args.payment))
