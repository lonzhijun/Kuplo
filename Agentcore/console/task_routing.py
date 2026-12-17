"""Local routing for explicit new tasks only. Never classify tool output or inbound DMs."""
import re
from dataclasses import dataclass
from creator_actions import ALIASES, platform_host

PLATFORMS = {**ALIASES, 'ig':'instagram','ins':'instagram','小红薯':'xiaohongshu','推特':'x',
             '微信':'wechat','微博':'weibo','快手':'kuaishou','whatsapp':'whatsapp','telegram':'telegram'}
INBOX = re.compile(r'私信|收件箱|未读消息|未回复|待回复|回复.{0,16}消息|消息.{0,10}回复|谁.{0,8}等回复|\b(?:inbox|dms?|direct messages?)\b')
ACTION = re.compile(r'回复|回一下|跟进|待办|回消息|回信|回私聊|联系|发消息|\b(?:reply|follow up)\b')
ALL = re.compile(r'(?:全部|所有|每个|各个|各|全部的|所有的)(?:平台|渠道|收件箱|账号|bot)|\ball (?:inboxes|bots|platforms)\b')
# Don't broadcast quoted messages or instructions with exceptions as a common task.
COMPLEX = re.compile(r'除外|除了|不含|排除|只在|不要在|别在|而不是|但|或者|\b(?:except|excluding|instead|or)\b|[“”「」"@]|https?://')
SEARCH = re.compile(r'(?:找|搜|筛选|发现).{0,24}(?:达人|博主|创作者|kol|网红)|(?:find|search).{0,24}(?:creators?|influencers?)')


@dataclass(frozen=True)
class Plan:
    targets: tuple = ()
    question: str = ''


def mentions(text, name):
    token = name.strip().casefold()
    if not token:
        return False
    # Chinese usually has no whitespace around a Latin platform or Bot name.
    return bool(re.search(r'(?<![a-z0-9_@])' + re.escape(token) + r'(?![a-z0-9_])', text))


def plan_task(text, channels):
    text = text.strip().casefold()
    if not channels or SEARCH.search(text):
        return Plan()
    enabled = [c for c in channels if c['enabled']]
    named = [c for c in channels if mentions(text,c.get('bot_name','')) or mentions(text,c['name'])]
    platforms = {platform for word,platform in PLATFORMS.items() if mentions(text,word)}
    explicit = re.search(r'^(?:请|让|交给|请让|叫)?\s*(?:bot\s*[:：]?\s*|@)', text)
    if explicit:
        named = [c for c in channels if any(n and mentions(text.replace('@',' '),n)
                 for n in (c.get('bot_name',''),c['name']))]
    addressed = named and (explicit or any(
        re.match(r'^(?:交给|让|请|叫)?\s*'+re.escape(c['bot_name'].casefold())+r'\s*(?:bot\b|[，,:：])', text)
        for c in named if c.get('bot_name')))
    if not (INBOX.search(text) or addressed or (ACTION.search(text) and (named or platforms or ALL.search(text)))):
        return Plan()
    def ask(reason):
        return Plan(tuple(enabled), reason)
    if not enabled:
        return ask('没有已启用的收件箱。请先启用，或交给通用助手。')
    if not named and not platforms and not ALL.search(text):
        if re.search(r'微信|邮件|邮箱|短信|\b(?:email|sms)\b',text) or len(enabled) != 1:
            return ask('这项任务要交给哪个收件箱？')
        # A missing platform is safe to infer only for a sole configured inbox.
        if len(channels) > 1:
            return ask('请确认要使用的收件箱。')
    scope = text.replace('@','',1) if explicit and named else text
    if COMPLEX.search(scope) and (len(channels)>1 or platforms or named):
        return ask('这条指令可能包含例外或引用，请确认执行范围。')
    if ALL.search(text):
        if named or platforms:
            return ask('请确认需要处理的收件箱。')
        targets = enabled
    else:
        targets = list(named)
        for platform in sorted(platforms):
            matches = [c for c in channels if platform_host(c['url']) == platform
                       or PLATFORMS.get(c['name'].casefold()) == platform]
            chosen = [c for c in matches if c in named and c.get('bot_name') and mentions(text,c['bot_name'])]
            if len(chosen) == 1:
                targets = [c for c in targets if c not in matches]
                matches = chosen
            if len(matches) != 1:
                return ask('平台没有唯一对应的收件箱，请选择执行的 Bot。')
            if matches[0] not in targets:
                targets.append(matches[0])
        if not targets:
            targets = enabled
        if any(c not in enabled for c in targets):
            return ask('指定的收件箱已停用，请确认执行范围。')
        if len({c.get('bot_name') or c['name'] for c in targets}) != len(targets):
            return ask('有多个同名 Bot，请按收件箱选择。')
    if len(targets) > 1 and not ALL.search(text) and not re.search(r'和|与|及|、|&|以及|\band\b', text):
        return ask('指令提到了多个收件箱，请确认要交给哪些 Bot。')
    if len(targets)>1 and (re.search(r'[；;。\n]|发送|(?<!未)(?<!待)回复|并回|发给|外发|联系|删除|标记|跟进|\bsend\b', text)
                           or not re.search(r'汇总|统计|整理|总结|查看|看看|检查|列出|梳理|对比|概括|\b(?:list|summari[sz]e|check)\b',text)):
        return ask('请选出需要执行的 Bot。勾选多个时，每个都会收到这条指令。')
    return Plan(tuple(c for c in channels if c in targets))
