import unittest
from test_overview import server


class RoutingTests(unittest.TestCase):
    a = dict(id='a',name='抖音',bot_name='jj',url='https://douyin.com/inbox',enabled=True)
    b = dict(id='b',name='Instagram',url='https://instagram.com/inbox',enabled=True)

    def test_platform_or_direct_address(self):
        for text in ('帮我回复抖音私信','@jj 看下今天进度','jj，看看待办'):
            self.assertEqual(server.plan_task(text,[self.a,self.b]).targets,(self.a,))
        for text in ('整理全部平台的私信','汇总抖音和 IG 私信'):
            self.assertEqual(server.plan_task(text,[self.a,self.b]).targets,(self.a,self.b))

    def test_uncertain_scope(self):
        for text in ('查看私信','看看微信私信','除了 IG 的所有平台私信','抖音和 IG 私信发送邀请','查看抖音私信里提到 IG 的内容','查看并回复抖音和 IG 私信'):
            self.assertTrue(server.plan_task(text,[self.a,self.b]).question)
        other = dict(self.a,id='c',name='分店',bot_name='c')
        self.assertTrue(server.plan_task('查抖音私信',[self.a,other]).question)
        self.assertTrue(server.plan_task('查抖音私信',[dict(self.a,enabled=False),self.b]).question)

    def test_generic_or_discovery(self):
        for text in ('帮我总结一下这份报告','抖音，分析一下趋势','找 5 个 IG 达人并发私信'):
            plan = server.plan_task(text,[self.a,self.b])
            self.assertFalse(plan.question or plan.targets)
