import unittest, tempfile, threading, io, json, hmac, hashlib
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
import server as s
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=s.DB;s.DB=Path(self.tmp.name)/'test.db';s.MODE='test';s.KEY='rzp_test_fake';s.SECRET='secret';s.WEBHOOK='webhook'
  with s.db() as c:c.execute('INSERT INTO units VALUES(?,?,?,?,1)',('car-1','swift',150000,500000))
  start=datetime.now(s.IST)+timedelta(days=2);end=start+timedelta(days=1);self.d={'model':'swift','area':'Baner','start':start.strftime('%Y-%m-%dT%H:%M'),'end':end.strftime('%Y-%m-%dT%H:%M'),'name':'Test renter','phone':'9999999999','accept':True,'amount':650000};self.n=0;self.pay={};self.mock=patch.object(s,'provider',side_effect=self.provider);self.mock.start()
 def tearDown(self):self.mock.stop();s.DB=self.old;self.tmp.cleanup()
 def provider(self,method,path,data=None):
  if method=='POST':self.n+=1;return {'id':'order_'+str(self.n),'amount':data['amount'],'currency':'INR'}
  return self.pay[path.split('/')[-1]]
 def capture(self,b,pid='pay_1',status='captured',amount=650000):
  self.pay[pid]={'order_id':b['order_id'],'amount':amount,'currency':'INR','status':status};sig=hmac.new(s.SECRET.encode(),(b['order_id']+'|'+pid).encode(),hashlib.sha256).hexdigest();return {**b,'razorpay_order_id':b['order_id'],'razorpay_payment_id':pid,'razorpay_signature':sig}
 def test_price_and_overlap(self):
  self.assertEqual(s.quote(self.d)['amount'],650000)
  with self.assertRaises(s.Error):s.reserve({**self.d,'amount':1})
  b=s.reserve(self.d);self.assertFalse(s.quote(self.d)['available']);self.assertEqual(s.verify(self.capture(b))['status'],'confirmed');self.assertEqual(s.verify(self.capture(b))['status'],'confirmed');self.assertFalse(s.quote(self.d)['available'])
 def test_capture_required_and_bad_signature(self):
  b=s.reserve(self.d);p=self.capture(b,status='authorized');self.assertEqual(s.verify(p)['status'],'pending')
  with self.assertRaises(s.Error):s.verify({**p,'razorpay_signature':'bad'})
  with self.assertRaises(s.Error):s.verify(self.capture(b,amount=1))
 def test_late_payment(self):
  b=s.reserve(self.d)
  with s.db() as c:c.execute('UPDATE bookings SET expires=0 WHERE id=?',(b['id'],))
  b2=s.reserve(self.d);self.assertEqual(s.verify(self.capture(b))['status'],'paid_review');self.assertEqual(s.verify(self.capture(b2,'pay_2'))['status'],'confirmed')
 def test_webhook_and_status_privacy(self):
  b=s.reserve(self.d);self.capture(b);raw=json.dumps({'event':'payment.captured','payload':{'payment':{'entity':{'order_id':b['order_id'],'id':'pay_1'}}}}).encode();sig=hmac.new(s.WEBHOOK.encode(),raw,hashlib.sha256).hexdigest();s.webhook(raw,sig);s.webhook(raw,sig);self.assertEqual(s.state(s.lookup(b))['status'],'confirmed')
  with self.assertRaises(s.Error):s.lookup({**b,'token':'wrong'})
  with self.assertRaises(s.Error):s.webhook(raw,'wrong')
 def test_parallel_reservation(self):
  results=[];bar=threading.Barrier(2)
  def run():
   bar.wait()
   try:results.append(s.reserve(self.d))
   except s.Error as e:results.append(e.status)
  t=[threading.Thread(target=run) for _ in range(2)];[x.start() for x in t];[x.join() for x in t];self.assertEqual(sum(isinstance(x,dict) for x in results),1);self.assertIn(409,results)
 def test_manual_block(self):
  _,_,start,end,_=s.trip(self.d)
  with s.db() as c:c.execute('INSERT INTO blocks(unit,start,end,reason) VALUES(?,?,?,?)',('car-1',start,end,'maintenance'))
  self.assertFalse(s.quote(self.d)['available'])
 def test_wsgi_disabled_and_private(self):
  s.MODE='disabled';res=[]
  def request(path):
   body=b''.join(s.application({'PATH_INFO':path,'REQUEST_METHOD':'GET','wsgi.input':io.BytesIO()},lambda status,h:res.append(status)));return body
  self.assertFalse(json.loads(request('/api/config'))['enabled']);request('/private/bookings.sqlite3');self.assertTrue(res[-1].startswith('404'))
if __name__=='__main__':unittest.main(verbosity=2)
