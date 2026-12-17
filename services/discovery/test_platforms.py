import unittest
from unittest.mock import patch
import tempfile, os
from creatorops import platforms as p, index, research
from creatorops.providers import social, kuplo


class Platforms(unittest.TestCase):
    def test_routes(self):
        keys = p.targets("所有平台")
        self.assertEqual(len(keys), 18)
        self.assertEqual(set(p.targets("国内 海外")), set(keys))
        self.assertEqual(
            set(p.targets("找 B站、抖音、X 和 Instagram 的博主")),
            {"bilibili", "douyin", "x", "instagram"},
        )
        self.assertEqual(p.targets("fitness expert"), [])
        routes = p.routes(keys, "test&next=https://other.test", social.PILOT)
        self.assertEqual(sum(x["managed"] for x in routes), 4)
        for route in routes:
            self.assertNotIn("&next=", route["browser"])
        self.assertEqual(p.platform_for_host("space.bilibili.com"), "bilibili")
        self.assertEqual(p.platform_for_host("mp.weixin.qq.com"), "wechat_mp")
        self.assertEqual(p.platform_for_host("evilinstagram.com"), "evilinstagram.com")

    def test_isolated_dispatch(self):
        calls = []

        def run(action, body):
            self.assertNotIn("brief", body)
            calls.append(body)
            if body["platform"] == "douyin":
                raise OSError()
            return dict(id=body["id"], status="pending")

        plan = p.routes(["douyin", "zhihu", "youtube", "linkedin"], "tea", social.PILOT)
        for _ in range(2):
            p.dispatch(
                plan,
                "tea",
                dict(location="Melbourne", brief="private"),
                "operation",
                run,
            )
        self.assertEqual(
            [route["next"] for route in plan],
            ["browser", "research-status", "youtube", "browser"],
        )
        self.assertEqual(calls[:2], calls[2:])
        self.assertNotEqual(calls[0]["id"], calls[1]["id"])

    def test_payloads(self):
        users = dict(
            instagram=dict(username="studio"),
            douyin=dict(user_info=dict(sec_uid="uid", unique_id="studio")),
            xiaohongshu=dict(user_id="uid"),
            bilibili=dict(mid=123),
            weibo=dict(uid=234),
            kuaishou=dict(userId="uid"),
            zhihu=dict(object=dict(url_token="studio")),
            xigua=dict(data=dict(user_info=dict(user_id=123))),
            wechat_mp=dict(accTypeName="公众号", jumpInfo=dict(userName="gh_id")),
            wechat_channels=dict(accTypeName="视频号", jumpInfo=dict(userName="id")),
            x=dict(screen_name="studio"),
            reddit=dict(username="studio"),
            youtube=dict(channel_id="UCtest"),
        )
        self.assertEqual(users.keys(), social.SEARCH.keys())
        for platform, obj in users.items():
            with self.subTest(platform=platform):
                rows = social.decode(platform, dict(data=dict(items=[obj, obj])))
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["platform"], platform)
                self.assertEqual(
                    bool(rows[0]["url"]), not platform.startswith("wechat")
                )
        with self.assertRaises(ValueError):
            social.decode("instagram", dict(data=[dict(username="../bad")]))

    def test_unverified_and_cached(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(
                os.environ, CREATOROPS_HOME=folder, CREATOROPS_DB=folder + "/db"
            ),
            patch.object(kuplo, "config", return_value=("local", "synthetic")),
        ):
            for platform, obj in [
                ("douyin", dict(user_id="123", nick_name="A")),
                ("zhihu", dict(url_token="tea")),
            ]:
                with patch.object(
                    kuplo,
                    "lookup",
                    return_value=social.decode(platform, dict(data=[obj])),
                ) as lookup:
                    job = research.submit(
                        dict(
                            provider="kuplo",
                            platform=platform,
                            query="tea",
                            mode="accounts",
                        ),
                        None,
                        sync=True,
                    )
                    self.assertEqual(job["status"], "completed", job["message"])
                    self.assertEqual(lookup.call_args.args[3], platform)
                    self.assertEqual(job["rows"][0]["verified"], platform == "zhihu")
            routes = p.plan_search("", "tea", ["douyin", "zhihu"])
            self.assertEqual(routes[0]["cached"], [])
            self.assertEqual(routes[1]["cached"][0]["handle"], "tea")
            self.assertNotIn("email", routes[1]["cached"][0])
            with self.assertRaises(ValueError):
                research.submit(
                    dict(
                        provider="kuplo",
                        platform="instagram",
                        mode="accounts",
                        query="tea",
                    ),
                    None,
                )
