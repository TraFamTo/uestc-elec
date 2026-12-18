"""Offline tests for the school API, login outcome and profile replacement."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'nas'))
import portal,collector

class PortalTests(unittest.TestCase):
    def test_direct(self):
        page=Mock()
        r=page.context.request.get.return_value
        r.status=200
        r.json.return_value={'d':{'syje':'31.07'}}
        self.assertEqual(portal.read_page(page,False,lambda:False),3107)
        page.goto.assert_not_called()
        self.assertEqual(page.context.request.get.call_args.args[0],'https://online.uestc.edu.cn/site/bedroom')
        r.dispose.assert_called_once()
        for value in ['--','',None,'bad']:
            r.json.return_value={'d':{'syje':value}}
            with self.assertRaises(portal.QueryError):portal.direct_balance(page.context.request)
        for status in (401,302):
            r.status=status
            r.headers={'location':'https://idas.uestc.edu.cn/authserver/login?service=private-sample'}
            with self.assertRaises(portal.LoginRequired):portal.direct_balance(page.context.request)
        for status in (302,403,429,500,503):
            r.status=status
            r.headers={'location':'https://example.org/private-sample'}
            with self.assertRaises(portal.QueryError) as exc:portal.direct_balance(page.context.request)
            self.assertNotIn('private-sample',str(exc.exception))
        page.context.request.get.side_effect=portal.Error('connect ETIMEDOUT private-sample')
        with self.assertRaisesRegex(portal.QueryError,'超时') as exc:portal.direct_balance(page.context.request)
        self.assertNotIn('private-sample',str(exc.exception))

    def test_direct_unauthorized_with_working_sso(self):
        page=Mock()
        page.context.request.get.return_value.status=401
        page.url=portal.URL
        hit=Mock(url=portal.API,status=200)
        hit.request.method='GET'
        hit.json.return_value={'d':{'syje':'10.06'}}
        def finish(*args,**kwargs):page.on.call_args.args[1](hit)
        page.goto.side_effect=finish
        renew=Mock()
        for _ in range(3):
            self.assertEqual(portal.read_page(page,False,lambda:False,renew),1006)
        self.assertEqual(renew.call_count,3)
        self.assertEqual(page.goto.call_count,3)
        page.locator.assert_not_called()

    def test_login_is_required_only_when_sso_stays_on_login(self):
        page=Mock()
        page.context.request.get.return_value.status=401
        page.url='https://idas.uestc.edu.cn/authserver/login'
        with patch.object(portal.time,'monotonic',side_effect=range(40)):
            with self.assertRaises(portal.LoginRequired):
                portal.read_page(page,False,lambda:False)
        page.goto.assert_called_once()
        page.locator.assert_not_called()
        page.context.request.get.return_value.status=503
        page.goto.reset_mock()
        with self.assertRaises(portal.QueryError):portal.read_page(page,False,lambda:False)
        page.goto.assert_not_called()

    def test_manual_cancel_and_success(self):
        with tempfile.TemporaryDirectory() as folder:
            profile=Path(folder)/'chromium'
            profile.mkdir()
            (profile/'original').touch()
            with self.assertRaises(InterruptedError):
                with collector.login_profile(True,profile) as new:
                    new.mkdir()
                    raise InterruptedError()
            self.assertTrue((profile/'original').exists())
            with collector.login_profile(True,profile) as new:
                new.mkdir()
                (new/'updated').touch()
            self.assertTrue((profile/'updated').exists())
            self.assertEqual(list(Path(folder).iterdir()),[profile])

if __name__=='__main__':unittest.main()
