"""User-owned content: playbook, knowledge base and conversation style.

The product ships a generic template (Agentcore/templates/general). Each user
gets their own copy in CREATOROPS_CONTENT on first run; upgrades refresh only
the system manual (00-autopilot.md), never the user's rules or knowledge.

Two parts are edited as forms and rendered into markdown the agent reads:
  playbook.json → playbook/01-goal.md   (goal, stages, done, hand-offs)
  style.json    → playbook/02-turing.md (identity, tone, length, honesty …)
Everything else is plain markdown the user (or the agent) can write freely.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / 'templates' / 'general'
SYSTEM_FILES = {'00-autopilot.md', '01-goal.md', '02-turing.md'}

GOAL_DEFAULT = {
    'goal': '',
    'stages': ['了解对方的需求和情况', '介绍最合适的方案', '确认关键细节', '对方确认下一步'],
    'done': '对方明确确认下一步（例如确认时间、下单、留下联系方式）。',
    'handoff': ['涉及退款、赔偿、改价或收款信息', '知识库里没有、而对方决定所需的关键事实', '对方投诉或情绪激动'],
}
STYLE_DEFAULT = {
    'identity_scope':'shared','platform_profiles':{},
    'identity': '', 'signature': 'we', 'name': '', 'address': '', 'language': 'follow',
    'tone': 'warm', 'length': 'short', 'max_sentences': 3, 'split': True,
    'emoji': 'few', 'emoji_set': '', 'avoid': [], 'ai_question': 'handoff', 'notes': '',
}
TONES = {'warm': '温暖、友好，像一个靠谱的熟人', 'professional': '专业、得体、有分寸', 'casual': '轻松、口语化，可以用语气词',
         'concise': '简洁直接，不寒暄'}
LANG = {'follow': '用对方使用的语言回复', 'zh': '一律用中文回复', 'en': '一律用英文回复（对方用中文也回英文）'}
LENGTH = {'short': '宁短勿长，通常一两句', 'medium': '中等长度，把一件事讲清楚即可'}
EMOJI = {'none': '不用 emoji', 'few': '偶尔用一个 emoji，放句末；对方不开心时不用', 'natural': '可以像日常聊天一样自然使用 emoji'}


def _read_json(path: Path, default):
    try:
        return {**default, **json.loads(path.read_text())}
    except (OSError, ValueError):
        return dict(default)


def _safe_name(name: str) -> str:
    name = Path(str(name or '')).name.strip()
    if not name or name.startswith('.') or '..' in name or '/' in name or '\\' in name:
        raise ValueError('文件名不合法')
    return name if name.endswith('.md') else name + '.md'


class Content:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.playbook = self.root / 'playbook'
        self.knowledge = self.root / 'knowledge'
        self.ensure()

    # ---------- setup ----------
    def ensure(self):
        fresh = not self.root.exists() or not any(self.root.iterdir())
        self.playbook.mkdir(parents=True, exist_ok=True)
        self.knowledge.mkdir(parents=True, exist_ok=True)
        if fresh:
            self.reset(keep_knowledge=False)
        # The system manual belongs to the product: always the shipped version.
        shutil.copyfile(TEMPLATE / 'playbook' / '00-autopilot.md', self.playbook / '00-autopilot.md')
        if not (self.root / 'playbook.json').exists():
            self.save_goal({})
        if not (self.root / 'style.json').exists():
            self.save_style({})

    def reset(self, keep_knowledge=True):
        """Replace the playbook with the template; knowledge stays unless asked."""
        for f in self.playbook.glob('*.md'):
            f.unlink()
        for f in (TEMPLATE / 'playbook').glob('*.md'):
            shutil.copyfile(f, self.playbook / f.name)
        if not keep_knowledge:
            for f in (TEMPLATE / 'knowledge').glob('*.md'):
                shutil.copyfile(f, self.knowledge / f.name)
        for name in ('playbook.json', 'style.json'):
            (self.root / name).unlink(missing_ok=True)
        self.save_goal({})
        self.save_style({})
        return self.overview()

    # ---------- goal & stages ----------
    def goal(self):
        return _read_json(self.root / 'playbook.json', GOAL_DEFAULT)

    def save_goal(self, body):
        data = {**self.goal(), **{k: v for k, v in (body or {}).items() if k in GOAL_DEFAULT}}
        data['goal'] = str(data.get('goal') or '').strip()[:1000]
        data['done'] = str(data.get('done') or '').strip()[:1000]
        for key in ('stages', 'handoff'):
            items = data.get(key) or []
            if isinstance(items, str):
                items = items.split('\n')
            data[key] = [str(x).strip()[:300] for x in items if str(x).strip()][:20]
        (self.root / 'playbook.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
        (self.playbook / '01-goal.md').write_text(self.render_goal(data))
        return data

    @staticmethod
    def render_goal(d):
        lines = ['# 目标与阶段', '', '> 由「剧本」页面生成，请在页面里修改。', '']
        lines += ['## 总目标', d['goal'] or '（还没填写：按对话推进到对方确认下一步）', '']
        if d['stages']:
            lines += ['## 推进阶段', '每次回复都把对话往下一个阶段推一步：']
            lines += [f'{i}. {s}' for i, s in enumerate(d['stages'], 1)] + ['']
        lines += ['## 怎样算达成', d['done'] or '对方明确确认下一步。', '']
        if d['handoff']:
            lines += ['## 这些情况交给用户（不回复）'] + [f'- {h}' for h in d['handoff']] + ['']
        return '\n'.join(lines)

    # ---------- style (the Turing test) ----------
    def style(self):
        return _read_json(self.root / 'style.json', STYLE_DEFAULT)

    def effective_identity(self, channel, url='', channels=()):
        from urllib.parse import urlsplit
        style=self.style();keys=['identity','signature','name','address','language']
        result={k:style[k] for k in keys}
        if style.get('identity_scope')!='platform':return result
        host=lambda value:(urlsplit(value or '').hostname or '').removeprefix('www.')
        exact=[c for c in channels if channel in {c.get('id'),c.get('name')}]
        matches=exact or [c for c in channels if host(url) and host(c.get('url'))==host(url)]
        candidates=([matches[0].get('id'),matches[0].get('name')] if len(matches)==1 else [])+[channel,host(url)]
        profiles=style.get('platform_profiles') or {}
        for key in candidates:
            if key and isinstance(profiles.get(key),dict):
                result.update({k:v for k,v in profiles[key].items() if k in keys});break
        return result

    def save_style(self, body):
        data = {**self.style(), **{k: v for k, v in (body or {}).items() if k in STYLE_DEFAULT}}
        for key, allowed in (('tone', TONES), ('language', LANG), ('length', LENGTH), ('emoji', EMOJI)):
            if data[key] not in allowed:
                data[key] = STYLE_DEFAULT[key]
        data['identity_scope']='platform' if data.get('identity_scope')=='platform' else 'shared'
        profiles=data.get('platform_profiles') or {}
        if not isinstance(profiles,dict) or len(profiles)>100:raise ValueError('平台身份设置格式不正确')
        clean={}
        for key,profile in profiles.items():
            if not isinstance(key,str) or len(key)>200 or not isinstance(profile,dict):raise ValueError('平台身份设置格式不正确')
            item={k:str(v or '').strip()[:300] for k,v in profile.items() if k in {'identity','name','address','label'}}
            if 'signature' in profile:item['signature']='name' if profile['signature']=='name' else 'we'
            if 'language' in profile:item['language']=profile['language'] if isinstance(profile['language'],str) and profile['language'] in LANG else 'follow'
            clean[key]=item
        data['platform_profiles']=clean
        data['signature'] = 'name' if data.get('signature') == 'name' else 'we'
        data['ai_question'] = 'honest' if data.get('ai_question') == 'honest' else 'handoff'
        data['split'] = bool(data.get('split'))
        try:
            data['max_sentences'] = max(1, min(8, int(data.get('max_sentences') or 3)))
        except (TypeError, ValueError):
            data['max_sentences'] = 3
        avoid = data.get('avoid') or []
        if isinstance(avoid, str):
            avoid = re.split(r'[\n,，]+', avoid)
        data['avoid'] = [a.strip()[:120] for a in avoid if a.strip()][:40]
        for key in ('identity', 'name', 'address', 'emoji_set', 'notes'):
            data[key] = str(data.get(key) or '').strip()[:2000 if key == 'notes' else 300]
        (self.root / 'style.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
        (self.playbook / '02-turing.md').write_text(self.render_style(data))
        return data

    @staticmethod
    def render_style(s):
        who = s['identity'] or '用户的团队'
        me = f'以个人名字「{s["name"]}」自称' if s['signature'] == 'name' and s['name'] else '自称 "we" / "我们"，不报个人名字'
        emoji = EMOJI[s['emoji']] + (f'；只用这些：{s["emoji_set"]}' if s['emoji_set'] and s['emoji'] != 'none' else '')
        ai = ('认真被问"你是不是机器人 / AI"时，坦诚说明自己是团队的运营助手，然后继续帮对方解决问题。'
              if s['ai_question'] == 'honest' else
              '认真被问"你是不是机器人 / AI"时，这条不回复，交给用户决定怎么回。')
        lines = [
            '# 说话风格（图灵测试）', '', '> 由「剧本 · 说话风格」页面生成，请在页面里修改。', '',
            '目标是对方的体验：读起来像一个靠谱、友好的人在认真回复，而不是模板或机器。每条回复发出前对照一遍。', '',
            '## 身份', f'- 我们是：{who}', f'- {me}',
        ]
        if s['address']:
            lines.append(f'- 称呼对方：{s["address"]}（对方先用名字称呼我们时，可以用对方的名字回称）')
        lines += ['', '## 语气和长度', f'- {LANG[s["language"]]}', f'- 语气：{TONES[s["tone"]]}',
                  f'- {LENGTH[s["length"]]}，一条不超过 {s["max_sentences"]} 句',
                  '- 信息多时拆成两三条短消息，每条都能单独读懂' if s['split'] else '- 一次只发一条消息', f'- {emoji}', '',
                  '## 像人一样说话',
                  '- 先接住对方刚说的那句话，再往下推进；对方问 A，第一句就答 A。',
                  '- 用具体的词，少用空话；同一段对话里不重复同一句客套话，不复述对方原话。',
                  '- 不列一二三点（菜单、条款除外），不用 Markdown 加粗或标题，私信里不渲染。',
                  '- 不说"作为 AI"、"很高兴为您服务"、"如有任何问题请随时联系"这类套话。']
        if s['avoid']:
            lines += ['', '## 绝不出现'] + [f'- {a}' for a in s['avoid']]
        lines += ['', '## 诚实底线', f'- {ai}', '- 不说"我是真人"；不编事实来显得像人；没确认的事不说确认了。']
        if s['notes']:
            lines += ['', '## 补充', s['notes']]
        if s.get('identity_scope')=='platform':
            lines += ['', '## 平台身份', '已启用分平台身份。当前任务附带的平台身份与回复语言优先于上面的共用默认值；未配置的平台沿用共用默认值，不能套用其他平台的身份。']
            for key,profile in (s.get('platform_profiles') or {}).items():
                lines += ['', f'### {profile.get("label") or key}（{key}）', '仅用于该平台；字段未列出时沿用共用默认值。']
                for field,label in [('identity','身份'),('signature','自称方式'),('name','署名'),('address','称呼对方'),('language','回复语言')]:
                    if field in profile:lines.append(f'- {label}：{LANG.get(profile[field],profile[field]) if field=="language" else profile[field]}')
        return '\n'.join(lines) + '\n'

    # ---------- documents ----------
    def _dir(self, kind):
        if kind == 'playbook':
            return self.playbook
        if kind == 'knowledge':
            return self.knowledge
        raise ValueError('未知的资料类型')

    def documents(self, kind):
        base = self._dir(kind)
        items = []
        for f in sorted(base.glob('*.md')):
            text = f.read_text()
            title = next((l.lstrip('# ').strip() for l in text.splitlines() if l.startswith('# ')), f.stem)
            items.append({'kind': kind, 'name': f.name, 'title': title, 'lines': len(text.splitlines()),
                          'system': kind == 'playbook' and f.name in SYSTEM_FILES})
        return items

    def read(self, kind, name):
        f = self._dir(kind) / _safe_name(name)
        if not f.is_file():
            raise ValueError('文档不存在')
        return {'kind': kind, 'name': f.name, 'text': f.read_text()}

    def write(self, kind, name, text):
        name = _safe_name(name)
        if kind == 'playbook' and name in SYSTEM_FILES:
            raise ValueError('这份由页面表单生成，请在表单里修改')
        text = str(text or '')
        if len(text) > 200_000:
            raise ValueError('文档太长')
        (self._dir(kind) / name).write_text(text)
        return {'ok': True, 'name': name}

    def delete(self, kind, name):
        name = _safe_name(name)
        if kind == 'playbook' and name in SYSTEM_FILES:
            raise ValueError('系统文件不能删除')
        (self._dir(kind) / name).unlink(missing_ok=True)
        return {'ok': True}

    def overview(self):
        return {'root': str(self.root), 'goal': self.goal(), 'style': self.style(),
                'playbook': self.documents('playbook'), 'knowledge': self.documents('knowledge')}
