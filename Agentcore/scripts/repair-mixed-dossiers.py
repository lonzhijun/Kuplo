#!/usr/bin/env python3
"""Split duty dossiers that merged direct chats into a group by mistake.

A dossier whose stable IDs mix direct and group rooms is restored from the
intact copies kept in `merged_records`: the group keeps only its group IDs, and
each merged contact becomes its own dossier again without a conversation ID, so
the next inbox scan binds it from the page row. Quit Kuplo first; a backup is
written next to the state file. Pass --apply to write; the default is a dry run.
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'console'))
from inbox_routing import _ref_room_type, id_room_types  # noqa: E402

IDENTITY = ('thread_refs', 'conversation_id', 'conversation_type', 'type_confirmed_by_user',
            'merged_records', 'merged_keys', 'aliases', 'identity_matches', 'ambiguous_name')


def split(state):
    changes = []
    for key, conv in list(state['conversations'].items()):
        if len(id_room_types(conv)) < 2:
            continue
        group_refs = [r for r in conv.get('thread_refs', []) if _ref_room_type(r) == 'group']
        conv['thread_refs'] = group_refs
        group_ids = [r.split('|', 2)[2] for r in group_refs]
        if conv.get('conversation_id') not in group_ids:
            conv['conversation_id'] = group_ids[0] if group_ids else None
        conv['conversation_type'] = 'group'
        restored = []
        for record in conv.pop('merged_records', []):
            if record.get('key') == key or record.get('key') in state['conversations']:
                continue
            fresh = {k: v for k, v in copy.deepcopy(record).items() if k not in IDENTITY}
            fresh.update(status='active', updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
            fresh.pop('handoff_reason', None)
            state['conversations'][record['key']] = fresh
            restored.append(record['recipient'])
            for job in state['jobs'].values():
                if job.get('key') == key and job.get('recipient') == record['recipient']:
                    job['key'] = record['key']
        conv['aliases'] = [a for a in conv.get('aliases', []) if a not in restored]
        conv['merged_keys'] = [k for k in conv.get('merged_keys', []) if k not in {f"{conv['channel']}:{n}" for n in restored}]
        conv.pop('handoff_reason', None)
        conv['status'] = 'active'
        changes.append((conv['recipient'], restored))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', default=str(Path.home() / '.Kuplo/state/autopilot/autopilot-state.json'))
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    path = Path(args.state)
    original = path.read_text()
    state = json.loads(original)
    changes = split(state)
    if not changes:
        print('没有需要拆分的档案')
        return
    for group, restored in changes:
        print(f'群档案 {group}：拆回独立单聊 {", ".join(restored) or "（无）"}')
    if not args.apply:
        print('预演结束，未写入。退出 Kuplo 后加 --apply 执行。')
        return
    os.umask(0o077)  # conversation data stays private to this user
    backup = path.with_name(f'autopilot-state.before-split-{time.time_ns()}.json')
    backup.write_text(original)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    tmp.replace(path)
    print(f'已写入；备份在 {backup}')


if __name__ == '__main__':
    main()
