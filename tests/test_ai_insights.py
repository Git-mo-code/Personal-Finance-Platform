import io
import json
import re
import threading
import time
import unittest
from urllib.error import HTTPError, URLError
from werkzeug.test import Client
from werkzeug.wrappers import Response
import test_foundation as foundation
from finance.ai_insights import (GeminiInsights, InsightService, AIUnavailable,
                                build_summary, validate_output, configured_adapter)
from finance.analytics import dashboard_data
from finance.models import Transaction
from finance.web import create_app
from datetime import date
from pathlib import Path

GOOD=json.dumps({'observations':[{'fact_id':'overview','explanation':'The recorded totals summarize this period rather than an account balance.'}]})


class Substitute:
    """Test only: never selected by the application or passed off as live AI."""
    ready=True
    def __init__(self, output=GOOD):
        self.output=output
        self.calls=[]
    def generate(self,summary):
        self.calls.append(summary)
        if isinstance(self.output,Exception):raise self.output
        return self.output


class AIUnitTests(unittest.TestCase):
    def summary(self):
        data=dashboard_data([Transaction(1,'2026-10-01','expense',1000,'Food','PRIVATE merchant and account 123')],'2026-10',date(2026,11,19))
        return build_summary(data,[])

    def test_summary_is_allowlisted_and_evidence_is_local(self):
        summary=self.summary()
        raw=json.dumps(summary)
        self.assertNotIn('PRIVATE',raw)
        self.assertNotIn('description',raw)
        self.assertNotIn('transaction_id',raw)
        output=validate_output(GOOD,summary)
        self.assertEqual(output[0]['evidence'],summary['facts'][0]['text'])
        self.assertIn('$10.00',output[0]['evidence'])

    def test_invalid_output_rejected(self):
        for value in ['bad','[]','{}',json.dumps({'observations':[]}),
                      json.dumps({'observations':[{'fact_id':'invented','explanation':'Unsupported claim.'}]}),
                      json.dumps({'observations':[{'fact_id':'overview','explanation':'You spent $999.'}]}),
                      json.dumps({'observations':[{'fact_id':'overview','explanation':'Invest in stocks now.'}]}),
                      json.dumps({'observations':[{'fact_id':'overview','explanation':'<script>alert()</script>'}]}),
                      json.dumps({'observations':[{'fact_id':'overview','explanation':'A'*401}]})]:
            with self.subTest(value=value),self.assertRaises(AIUnavailable):validate_output(value,self.summary())

    def test_missing_config_and_cooldown(self):
        with self.assertRaises(AIUnavailable) as caught:InsightService(GeminiInsights()).explain(1,self.summary())
        self.assertEqual(caught.exception.code,'not_configured')
        adapter=Substitute()
        service=InsightService(adapter)
        self.assertEqual(len(service.explain(1,self.summary())),1)
        with self.assertRaises(AIUnavailable) as caught:service.explain(1,self.summary())
        self.assertEqual(caught.exception.code,'cooldown')
        service.explain(2,self.summary())
        self.assertEqual(len(adapter.calls),2)

    def test_deadline_discards_late_output_and_bounds_workers(self):
        release=threading.Event()
        class Slow(Substitute):
            def generate(self,summary):
                release.wait(2)
                return GOOD
        service=InsightService(Slow(),deadline=.01,cooldown=0)
        try:
            for user in [1,2]:
                with self.assertRaises(AIUnavailable) as caught:service.explain(user,self.summary())
                self.assertEqual(caught.exception.code,'timeout')
            with self.assertRaises(AIUnavailable) as caught:service.explain(3,self.summary())
            self.assertEqual(caught.exception.code,'busy')
        finally:release.set()

    def test_adapter_http_contract_and_safe_errors(self):
        class Opener:
            def __init__(self, response=None, exc=None):self.response=response;self.exc=exc
            def open(self,req,timeout):
                self.req=req
                self.timeout=timeout
                if self.exc:raise self.exc
                return io.BytesIO(self.response)
        body=json.dumps({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':GOOD}]}}]}).encode()
        opener=Opener(body)
        adapter=GeminiInsights('test-key-not-a-real-key','test-model',opener)
        self.assertEqual(adapter.generate(self.summary()),GOOD)
        self.assertNotIn('test-key',opener.req.full_url)
        self.assertEqual(opener.req.get_header('X-goog-api-key'),'test-key-not-a-real-key')
        self.assertEqual(opener.timeout,12)
        request_body=json.loads(opener.req.data)
        self.assertNotIn('PRIVATE',json.dumps(request_body))
        self.assertIn('responseJsonSchema',request_body['generationConfig'])
        for status,expected in [(403,'authentication'),(429,'quota'),(500,'provider_error'),(302,'provider_error')]:
            with self.subTest(status=status),self.assertRaises(AIUnavailable) as caught:
                GeminiInsights('test-key-not-a-real-key','test-model',Opener(exc=HTTPError('https://example.invalid',status,'secret',{},io.BytesIO()))).generate(self.summary())
            self.assertEqual(caught.exception.code,expected)
        with self.assertRaises(AIUnavailable) as caught:
            GeminiInsights('test-key-not-a-real-key','test-model',Opener(exc=URLError('private'))).generate(self.summary())
        self.assertEqual(caught.exception.code,'network')
        for raw in [b'bad',b'{}',b'x'*65537,json.dumps({'candidates':[{'finishReason':'MAX_TOKENS'}]}).encode()]:
            with self.assertRaises(AIUnavailable):GeminiInsights('test-key-not-a-real-key','test-model',Opener(raw)).generate(self.summary())


class AIRouteTests(unittest.TestCase):
    setUp=foundation.FoundationTests.setUp
    token=foundation.FoundationTests.token
    register=foundation.FoundationTests.register
    add=foundation.FoundationTests.add

    def start(self, output=GOOD):
        self.adapter=Substitute(output)
        self.app=create_app(self.temp.name,ai_adapter=self.adapter)
        self.a=Client(self.app,Response)
        self.b=Client(self.app,Response)
        self.register(self.a,'alice')
        self.add(self.a,date='2026-10-01',description='PRIVATE account and merchant name')

    def form(self, client):
        page=client.get('/insights?month=2026-10')
        return dict(month='2026-10',consent='yes',csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1),
                    ticket=re.search(r'name="ticket" value="([^"]+)"',page.text).group(1))

    def test_explicit_consent_no_get_call_and_success_no_writes(self):
        self.start()
        form=self.form(self.a)
        self.assertEqual(self.adapter.calls,[])
        self.assertEqual(self.a.post('/insights',data=dict(form,consent='')).status_code,400)
        self.assertEqual(self.adapter.calls,[])
        before=self.app.extensions['finance']['records'].list(1)
        result=self.a.post('/insights',data=form)
        self.assertEqual(result.status_code,200)
        self.assertIn('AI-generated explanation',result.text)
        self.assertIn('Calculated evidence',result.text)
        self.assertNotIn('PRIVATE',result.text)
        self.assertEqual(before,self.app.extensions['finance']['records'].list(1))
        self.assertEqual(len(self.adapter.calls),1)
        self.assertEqual(self.a.post('/insights',data=form).status_code,400)

    def test_csrf_tampering_stale_summary_and_cross_user_ticket(self):
        self.start()
        form=self.form(self.a)
        self.assertEqual(self.a.post('/insights',data=dict(form,csrf='bad')).status_code,400)
        self.assertEqual(self.a.post('/insights',data=dict(form,ticket='bad')).status_code,400)
        self.add(self.a,date='2026-10-02',amount='2')
        self.assertEqual(self.a.post('/insights',data=form).status_code,400)
        form=self.form(self.a)
        self.register(self.b,'bob')
        self.add(self.b,date='2026-10-01')
        other=self.form(self.b)
        self.assertEqual(self.b.post('/insights',data=dict(other,ticket=form['ticket'])).status_code,400)
        self.assertEqual(self.adapter.calls,[])

    def test_missing_configuration_and_empty_month_do_not_send(self):
        self.start()
        self.app.extensions['finance']['insights'].adapter=GeminiInsights()
        page=self.a.get('/insights?month=2026-10')
        self.assertIn('AI is not configured yet',page.text)
        result=self.a.post('/insights',data=self.form(self.a))
        self.assertEqual(result.status_code,200)
        self.assertIn('not configured',result.text)
        self.app.extensions['finance']['insights'].adapter=self.adapter
        self.app.extensions['finance']['records'].delete(1,1)
        self.a.post('/insights',data=self.form(self.a))
        self.assertEqual(self.adapter.calls,[])

    def test_provider_failure_and_bad_output_keep_core_available(self):
        for output in [AIUnavailable('quota'),'not json']:
            with self.subTest(output=type(output).__name__):
                self.start(output)
                result=self.a.post('/insights',data=self.form(self.a))
                self.assertEqual(result.status_code,200)
                self.assertNotIn('AI-generated explanation',result.text)
                self.assertEqual(self.a.get('/dashboard').status_code,200)
                self.assertEqual(len(self.app.extensions['finance']['records'].list(1)),1)
                # Each iteration gets a fresh temporary DB through the fixture.
                self.temp.cleanup()
                self.setUp()
