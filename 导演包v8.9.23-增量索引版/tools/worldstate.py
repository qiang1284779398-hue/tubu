#!/usr/bin/env python3
"""ULF 2.0 narrative-world constraints: knowledge, memory, causality, space, relationships.

This module verifies declared structure and provenance links only. It does not infer
truth from prose or replace semantic review.
"""
from __future__ import annotations

from typing import Any

MISSING = {'$ulf_missing': True}
WORLD_SCHEMA = 'ulf-world-v1'
EVENT_SCHEMA_V2 = 'ulf-events-v2'
TRACKED_DIMENSIONS = {'spatial', 'knowledge', 'memory', 'relationships', 'causality'}
KNOWLEDGE_SOURCES = {'baseline', 'observation', 'testimony', 'document', 'inference', 'public_record'}
MEMORY_STATUSES = {'active', 'faded', 'forgotten'}
EVENT_KINDS = {'state', 'character', 'movement', 'inventory', 'knowledge', 'memory', 'relationship', 'time', 'feature', 'deadline', 'persona'}

# v8.9.1 未结项账管辖的三个既有状态分区：开了头的东西（押金/承诺/伏笔/任务）在此登记。
OPEN_ITEM_SECTIONS = ('debts', 'tasks', 'plot_threads')
OPEN_ITEM_STATUSES = {'open', 'closed'}
DEADLINE_STATUSES = {'open', 'met', 'missed', 'waived'}


class WorldStateError(ValueError):
    pass


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise WorldStateError(message)


def _is_missing(value: Any) -> bool:
    return isinstance(value, dict) and value == MISSING


def _location_value(value: Any, locations: dict, strict: bool, label: str) -> None:
    if value is None:
        return
    _need(isinstance(value, dict), f'{label}必须是位置对象或null')
    place = value.get('place_id')
    _need(isinstance(place, str) and place in locations, f'{label}.place_id必须引用已登记地点')
    zone = value.get('zone_id')
    if zone is not None:
        _need(isinstance(zone, str) and bool(zone), f'{label}.zone_id必须是非空字符串或null')
        zones = locations[place].get('zones', [])
        if zones:
            allowed = set(zones.keys()) if isinstance(zones, dict) else set(zones)
            _need(zone in allowed, f'{label}.zone_id={zone!r}未在地点{place!r}的zones登记')
    position = value.get('position')
    if position is not None:
        _need(isinstance(position, dict) and set(position) == {'x', 'y'},
              f'{label}.position必须且只能包含x、y')
        _need(_is_int(position['x']) and _is_int(position['y']),
              f'{label}.position坐标必须是整数，禁止浮点数')
    if strict:
        _need(set(value).issubset({'place_id', 'zone_id', 'position', 'certainty'}),
              f'{label}含未知位置字段')
        certainty = value.get('certainty', 'known')
        _need(certainty in {'known', 'approximate', 'last_known'}, f'{label}.certainty非法')


def _place_distance(locations: dict, src: str | None, dest: str | None) -> int | None:
    """地图跳数距离：同地点=0，相邻=1；不可达或未登记返回None。"""
    if not isinstance(src, str) or not isinstance(dest, str):
        return None
    if src not in locations or dest not in locations:
        return None
    if src == dest:
        return 0
    seen = {src}
    frontier = [src]
    hops = 0
    while frontier:
        hops += 1
        nxt = []
        for place in frontier:
            for target, edge in locations[place].get('connections', {}).items():
                enabled = edge is True or (isinstance(edge, dict) and edge.get('enabled') is True)
                if enabled and target in locations and target not in seen:
                    if target == dest:
                        return hops
                    seen.add(target)
                    nxt.append(target)
        frontier = nxt
    return None


def _char_place(state: dict, char_id: str) -> str | None:
    char = state.get('characters', {}).get(char_id)
    if isinstance(char, dict) and isinstance(char.get('location'), dict):
        return char['location'].get('place_id')
    return None


def _item_place(state: dict, item_id: str) -> str | None:
    item = state.get('items', {}).get(item_id)
    if not isinstance(item, dict):
        return None
    loc = item.get('location')
    if isinstance(loc, dict) and loc.get('place_id'):
        return loc['place_id']
    holder = None
    for candidate in (item.get('holder'), item.get('holder_id'),
                      loc.get('holder_id') if isinstance(loc, dict) else None):
        if isinstance(candidate, str):
            holder = candidate
            break
    if isinstance(holder, str):
        return _char_place(state, holder)
    return None


def _perception_caps(state: dict, char_id: str) -> dict:
    """感知上限（地图跳数）：优先读状态内登记的perception_rules（入指纹），缺省用内置常人档。

    特殊能力须先登记在 characters.<id>.abilities.perception 内才生效，增益值同样取自规则表。
    """
    rules = state.get('world_model', {}).get('perception_rules') or {}
    raw_caps = rules.get('caps') or {}
    caps = {}
    for channel in ('see', 'hear', 'read'):
        for granularity in ('action', 'content'):
            key = f'{channel}_{granularity}'
            default = {('see', 'action'): 2, ('see', 'content'): 0, ('hear', 'action'): 1,
                       ('hear', 'content'): 0, ('read', 'action'): 0, ('read', 'content'): 0}[(channel, granularity)]
            value = raw_caps.get(key)
            caps[(channel, granularity)] = value if isinstance(value, int) and not isinstance(value, bool) else default
    bonuses = rules.get('ability_bonuses') or {
        'far_sight': {'see_action': 3, 'see_content': 1},
        'far_hearing': {'hear_action': 2, 'hear_content': 1}}
    char = state.get('characters', {}).get(char_id, {})
    abilities = char.get('abilities') if isinstance(char, dict) else None
    perception = abilities.get('perception') if isinstance(abilities, dict) else None
    if isinstance(perception, dict):
        for ability, active in perception.items():
            bonus = bonuses.get(ability)
            if active is True and isinstance(bonus, dict):
                for key, value in bonus.items():
                    channel, _, granularity = key.partition('_')
                    if (channel, granularity) in caps and isinstance(value, int):
                        caps[(channel, granularity)] = max(caps[(channel, granularity)], value)
    return caps


def validate_world_state(state: dict, chapter: int, known_ids: set[str] | None = None,
                         *, baseline: bool = False) -> None:
    """Validate configured narrative-world state; legacy states without config are replayable."""
    if 'world_model' not in state:
        return
    model = state['world_model']
    _need(isinstance(model, dict), 'world_model必须是对象')
    _need({'schema', 'tracked_dimensions', 'tracked_characters', 'strict_spatial'} <= set(model)
          <= {'schema', 'tracked_dimensions', 'tracked_characters', 'strict_spatial',
              'perception_strict', 'perception_rules',
              'open_items_strict', 'deadlines_strict'},
          'world_model字段只能是schema/tracked_dimensions/tracked_characters/strict_spatial与可选perception_strict/perception_rules/open_items_strict/deadlines_strict')
    _need(model.get('perception_strict', False) in (True, False),
          'world_model.perception_strict必须是布尔值')
    _need(model.get('open_items_strict', False) in (True, False),
          'world_model.open_items_strict必须是布尔值')
    _need(model.get('deadlines_strict', False) in (True, False),
          'world_model.deadlines_strict必须是布尔值')
    rules = model.get('perception_rules')
    if rules is not None:
        # v8.9：感知规则本身登记在状态内，随 state_hash 进入全链指纹；改规则即断链。
        _need(isinstance(rules, dict) and isinstance(rules.get('version'), str) and rules['version'].strip(),
              'world_model.perception_rules必须包含非空version')
        caps = rules.get('caps')
        _need(isinstance(caps, dict)
              and all(isinstance(caps.get(k), int) and not isinstance(caps.get(k), bool) and 0 <= caps[k] <= 9
                      for k in ('see_action', 'see_content', 'hear_action', 'hear_content',
                                'read_action', 'read_content')),
              'world_model.perception_rules.caps必须为六个0-9整数（see/hear/read × action/content，单位地图跳数）')
        bonuses = rules.get('ability_bonuses', {})
        _need(isinstance(bonuses, dict)
              and all(isinstance(v, dict) for v in bonuses.values()),
              'world_model.perception_rules.ability_bonuses必须是对象')
    _need(model.get('schema') == WORLD_SCHEMA, f'world_model.schema必须为{WORLD_SCHEMA}')
    dimensions = model.get('tracked_dimensions')
    _need(isinstance(dimensions, list) and all(isinstance(x, str) for x in dimensions)
          and len(dimensions) == len(set(dimensions)),
          'world_model.tracked_dimensions必须是无重复字符串数组')
    _need(set(dimensions) == TRACKED_DIMENSIONS,
          'world_model必须完整追踪spatial/knowledge/memory/relationships/causality五个维度')
    tracked = model.get('tracked_characters')
    _need(isinstance(tracked, list) and all(isinstance(x, str) for x in tracked)
          and len(tracked) == len(set(tracked)),
          'world_model.tracked_characters必须是无重复字符串角色ID数组')
    _need(isinstance(model.get('strict_spatial'), bool), 'world_model.strict_spatial必须是布尔值')
    strict_spatial = model['strict_spatial']

    characters = state.get('characters', {})
    locations = state.get('locations', {})
    relationships = state.get('relationships', {})
    _need(isinstance(characters, dict), 'characters必须是对象')
    _need(isinstance(locations, dict), 'locations必须是对象')
    _need(isinstance(relationships, dict), 'relationships必须是对象')

    for loc_id, loc in locations.items():
        _need(isinstance(loc, dict), f'地点{loc_id!r}必须是对象')
        _need(isinstance(loc.get('name'), str) and loc['name'].strip(), f'地点{loc_id!r}缺少name')
        connections = loc.get('connections', {})
        _need(isinstance(connections, dict), f'地点{loc_id!r}.connections必须是对象')
        zones = loc.get('zones', [])
        _need(isinstance(zones, (list, dict)), f'地点{loc_id!r}.zones必须是数组或对象')
        if isinstance(zones, list):
            _need(all(isinstance(z, str) and z for z in zones) and len(zones) == len(set(zones)),
                  f'地点{loc_id!r}.zones必须是无重复非空字符串')
        zone_names = set(zones.keys()) if isinstance(zones, dict) else set(zones)
        zone_connections = loc.get('zone_connections', {})
        _need(isinstance(zone_connections, dict), f'地点{loc_id!r}.zone_connections必须是对象')
        for source_zone, targets in zone_connections.items():
            _need(source_zone in zone_names, f'地点{loc_id!r}.zone_connections起点{source_zone!r}未登记')
            _need(isinstance(targets, list) and all(isinstance(z, str) and z in zone_names for z in targets),
                  f'地点{loc_id!r}.zone_connections[{source_zone!r}]必须是已登记zone的数组')
            _need(len(targets) == len(set(targets)), f'地点{loc_id!r}.zone_connections[{source_zone!r}]不得重复')
        for dest, edge in connections.items():
            _need(dest in locations, f'地点{loc_id!r}连接了未登记地点{dest!r}')
            if isinstance(edge, bool):
                _need(edge, f'地点{loc_id!r}到{dest!r}的连接必须启用')
            else:
                _need(isinstance(edge, dict) and edge.get('enabled') is True,
                      f'地点{loc_id!r}到{dest!r}的连接必须为true或enabled=true对象')
                # v8.9.3 场景距离入账：边可登记steps（正整数步数），登记后成为
                # 单章卡路线与正文步数的机器对表基准；未登记steps的边不参与对表。
                if isinstance(edge, dict) and 'steps' in edge:
                    _need(_is_int(edge['steps']) and edge['steps'] > 0,
                          f'地点{loc_id!r}到{dest!r}的steps必须是正整数')

    ids = set(known_ids or set())
    for char_id in tracked:
        _need(isinstance(char_id, str) and char_id in characters,
              f'受追踪角色{char_id!r}没有对应characters记录')
        char = characters[char_id]
        _need(isinstance(char, dict), f'角色{char_id!r}必须是对象')
        for key in ('location', 'knowledge', 'memory'):
            _need(key in char, f'受追踪角色{char_id!r}缺少{key}维度')
        _need(isinstance(char['knowledge'], dict), f'角色{char_id!r}.knowledge必须是对象')
        _need(isinstance(char['memory'], dict), f'角色{char_id!r}.memory必须是对象')
        _location_value(char['location'], locations, strict_spatial, f'角色{char_id!r}.location')

        # v8.9 特征账：features 存在时逐项校验结构（desc/mutability 必备）。
        features = char.get('features')
        if features is not None:
            _need(isinstance(features, dict), f'角色{char_id!r}.features必须是对象')
            for feature_id, feature in features.items():
                flabel = f'角色{char_id!r}特征{feature_id!r}'
                _need(isinstance(feature, dict), f'{flabel}必须是对象')
                _need(isinstance(feature.get('desc'), str) and feature['desc'].strip(),
                      f'{flabel}缺少desc')
                _need(feature.get('mutability') in {'immutable', 'mutable'},
                      f'{flabel}.mutability必须是immutable或mutable')
                if 'keywords' in feature:
                    _need(isinstance(feature['keywords'], list)
                          and all(isinstance(x, str) and x for x in feature['keywords']),
                          f'{flabel}.keywords必须是非空字符串数组')
                if 'changed_chapter' in feature:
                    _need(_is_int(feature['changed_chapter']) and 0 <= feature['changed_chapter'] <= chapter,
                          f'{flabel}.changed_chapter超出当前时间')
                    _need(isinstance(feature.get('cause'), str) and len(feature['cause'].strip()) >= 4,
                          f'{flabel}有changed_chapter时必须登记至少4字的cause')

        # v8.9.3 人设账：persona 存在时逐项校验结构（desc/mode/behavior_terms/status 必备）。
        persona = char.get('persona')
        if persona is not None:
            _need(isinstance(persona, dict), f'角色{char_id!r}.persona必须是对象')
            for trait_id, trait in persona.items():
                tlabel = f'角色{char_id!r}人设{trait_id!r}'
                _need(isinstance(trait, dict), f'{tlabel}必须是对象')
                _need(isinstance(trait.get('desc'), str) and trait['desc'].strip(),
                      f'{tlabel}缺少desc')
                _need(trait.get('mode') in {'never', 'always'},
                      f'{tlabel}.mode必须是never（禁忌）或always（习惯）')
                _need(isinstance(trait.get('behavior_terms'), list)
                      and trait['behavior_terms']
                      and all(isinstance(x, str) and x for x in trait['behavior_terms']),
                      f'{tlabel}.behavior_terms必须是非空字符串数组（正文提示的盯防词）')
                _need(trait.get('status', 'active') in {'active', 'lifted'},
                      f'{tlabel}.status必须是active或lifted')
                if trait.get('status') == 'lifted':
                    _need(_is_int(trait.get('changed_chapter'))
                          and 0 <= trait['changed_chapter'] <= chapter,
                          f'{tlabel}已解除（lifted）必须登记changed_chapter且不得超前')
                    _need(isinstance(trait.get('cause'), str) and len(trait['cause'].strip()) >= 4,
                          f'{tlabel}已解除（lifted）必须登记至少4字的cause（因何破戒/解除）')

        for fact_id, fact in char['knowledge'].items():
            label = f'角色{char_id!r}知识{fact_id!r}'
            _need(isinstance(fact, dict), f'{label}必须是对象')
            _need(isinstance(fact.get('claim'), str) and fact['claim'].strip(), f'{label}缺少claim')
            learned = fact.get('learned_chapter')
            _need(_is_int(learned) and 0 <= learned <= chapter, f'{label}.learned_chapter超出当前时间')
            source_type = fact.get('source_type')
            _need(isinstance(source_type, str) and source_type in KNOWLEDGE_SOURCES, f'{label}.source_type非法')
            if source_type == 'baseline':
                _need(isinstance(fact.get('baseline_ref'), str) and fact['baseline_ref'].strip(),
                      f'{label}基线知识必须有baseline_ref')
                _need(fact.get('source_event_id') in (None, ''), f'{label}基线知识不得伪造事件ID')
            else:
                source_event = fact.get('source_event_id')
                _need(isinstance(source_event, str) and source_event in ids,
                      f'{label}.source_event_id未在已重放事件链中出现')
                _need(isinstance(fact.get('source_ref'), str) and fact['source_ref'].strip(),
                      f'{label}必须填写source_ref（具体来源）')
                if source_type == 'testimony':
                    speaker = fact.get('source_character_id')
                    _need(isinstance(speaker, str) and speaker in characters,
                          f'{label}的证言来源source_character_id必须是已登记角色')
                if source_type == 'inference':
                    basis = fact.get('basis_event_ids')
                    _need(isinstance(basis, list) and basis and all(x in ids for x in basis),
                          f'{label}推断知识必须列出已存在basis_event_ids')

        superseded = []
        for fact_id, fact in char['knowledge'].items():
            target = fact.get('supersedes_fact_id') if isinstance(fact, dict) else None
            if target is not None:
                _need(isinstance(target, str) and target in char['knowledge'] and target != fact_id,
                      f'角色{char_id!r}知识{fact_id!r} supersedes_fact_id必须引用另一条本角色既有知识')
                target_fact = char['knowledge'][target]
                _need(isinstance(target_fact, dict)
                      and target_fact.get('learned_chapter', chapter + 1) <= fact.get('learned_chapter', -1),
                      f'角色{char_id!r}新知识不能修正尚未获得的未来知识')
                superseded.append(target)
        _need(len(superseded) == len(set(superseded)),
              f'角色{char_id!r}同一知识条目被多次互相覆盖；请拆分为明确的新事实链')
        supersedes_graph = {fid: fact.get('supersedes_fact_id') for fid, fact in char['knowledge'].items()
                            if isinstance(fact, dict) and fact.get('supersedes_fact_id') is not None}
        for start in supersedes_graph:
            visited = set()
            current = start
            while current in supersedes_graph:
                _need(current not in visited, f'角色{char_id!r}知识修正链存在循环引用')
                visited.add(current)
                current = supersedes_graph[current]

        for memory_id, memory in char['memory'].items():
            label = f'角色{char_id!r}记忆{memory_id!r}'
            _need(isinstance(memory, dict), f'{label}必须是对象')
            _need(isinstance(memory.get('content'), str) and memory['content'].strip(), f'{label}缺少content')
            formed = memory.get('formed_chapter')
            _need(_is_int(formed) and 0 <= formed <= chapter, f'{label}.formed_chapter超出当前时间')
            _need(isinstance(memory.get('status'), str) and memory.get('status') in MEMORY_STATUSES, f'{label}.status必须是active/faded/forgotten')
            memory_of = memory.get('memory_of_event_id')
            if isinstance(memory_of, str) and memory_of.startswith('baseline:'):
                _need(isinstance(memory.get('baseline_ref'), str) and memory['baseline_ref'].strip(),
                      f'{label}基线记忆必须有baseline_ref')
            else:
                _need(isinstance(memory_of, str) and memory_of in ids,
                      f'{label}.memory_of_event_id未在已重放事件链中出现')

    items = state.get('items', {})
    _need(isinstance(items, dict), 'items必须是对象')
    for item_id, item in items.items():
        _need(isinstance(item, dict), f'物品{item_id!r}必须是对象')
        holder = item.get('holder')
        if holder is not None:
            _need(isinstance(holder, str) and holder in characters, f'物品{item_id!r}.holder必须引用已登记人物或null')
        item_location = item.get('location')
        if item_location is not None:
            _need(isinstance(item_location, dict), f'物品{item_id!r}.location必须是对象')
            if 'holder_id' in item_location:
                _need(set(item_location) == {'holder_id'} and isinstance(item_location['holder_id'], str)
                      and item_location['holder_id'] in characters,
                      f'物品{item_id!r}.location.holder_id必须引用已登记人物')
            else:
                _location_value(item_location, locations, strict_spatial, f'物品{item_id!r}.location')

    timeline = state.get('timeline', {})
    _need(isinstance(timeline, dict) and isinstance(timeline.get('world_clock'), dict),
          '启用世界连续性时必须登记timeline.world_clock对象')
    tick = timeline['world_clock'].get('tick')
    _need(_is_int(tick) and tick >= 0, 'timeline.world_clock.tick必须是非负整数')

    # v8.9.1 未结项账（状态层结构）：开启后，debts/tasks/plot_threads 中带 status 的
    # 条目即受管辖条目，结构必须完整；不带 status 的存量条目视为未登记，不纳管
    # （迁移口径：逐项补 status 即纳入，见 v8.9.1 补丁）。基线不查结构。
    if model.get('open_items_strict') and not baseline:
        for section in OPEN_ITEM_SECTIONS:
            entries = state.get(section, {})
            _need(isinstance(entries, dict), f'{section}必须是对象')
            for item_id, item in entries.items():
                if not (isinstance(item, dict) and 'status' in item):
                    continue
                label = f'未结项{section}.{item_id}'
                _need(item.get('status') in OPEN_ITEM_STATUSES,
                      f'{label}.status必须是open或closed')
                opened = item.get('opened_chapter')
                _need(_is_int(opened) and 0 <= opened <= chapter,
                      f'{label}必须登记合法的opened_chapter')
                if item['status'] == 'closed':
                    closed = item.get('closed_chapter')
                    _need(_is_int(closed) and opened <= closed <= chapter,
                          f'{label}已关项必须登记closed_chapter（不早于opened_chapter）')
                else:
                    _need('closed_chapter' not in item,
                          f'{label}未关项不得预填closed_chapter')
                if 'due_chapter' in item:
                    _need(_is_int(item['due_chapter']) and item['due_chapter'] >= opened,
                          f'{label}.due_chapter不得早于opened_chapter')
                if 'due_tick' in item:
                    _need(_is_int(item['due_tick']) and item['due_tick'] >= 0,
                          f'{label}.due_tick必须是非负整数')

    # v8.9.1 期限账（状态层结构）：deadlines 分区，开启后逐项校验。
    if model.get('deadlines_strict'):
        deadlines = state.get('deadlines', {})
        _need(isinstance(deadlines, dict), 'deadlines必须是对象')
        for deadline_id, entry in deadlines.items():
            label = f'期限{deadline_id!r}'
            _need(isinstance(entry, dict), f'{label}必须是对象')
            _need(isinstance(entry.get('label'), str) and entry['label'].strip(),
                  f'{label}缺少label')
            set_chapter = entry.get('set_chapter')
            _need(_is_int(set_chapter) and 0 <= set_chapter <= chapter,
                  f'{label}.set_chapter超出当前时间')
            has_due_chapter = 'due_chapter' in entry
            has_due_tick = 'due_tick' in entry
            _need(has_due_chapter != has_due_tick,
                  f'{label}必须且只能登记due_chapter或due_tick之一')
            if has_due_chapter:
                _need(_is_int(entry['due_chapter']) and entry['due_chapter'] >= set_chapter,
                      f'{label}.due_chapter不得早于set_chapter')
            else:
                _need(_is_int(entry['due_tick']) and entry['due_tick'] >= 0,
                      f'{label}.due_tick必须是非负整数')
            _need(entry.get('status') in DEADLINE_STATUSES,
                  f'{label}.status必须是open/met/missed/waived')
            if entry['status'] == 'open':
                _need('resolved_chapter' not in entry,
                      f'{label}未了结不得预填resolved_chapter')
            else:
                resolved = entry.get('resolved_chapter')
                _need(_is_int(resolved) and set_chapter <= resolved <= chapter,
                      f'{label}已了结必须登记resolved_chapter')

    for rel_id, rel in relationships.items():
        label = f'关系{rel_id!r}'
        _need(isinstance(rel, dict), f'{label}必须是对象')
        participants = rel.get('participants')
        _need(isinstance(participants, list) and len(participants) == 2
              and all(isinstance(p, str) for p in participants)
              and participants[0] != participants[1]
              and all(p in characters for p in participants),
              f'{label}.participants必须是两个不同的已登记角色')
        if 'trust' in rel:
            _need(_is_int(rel['trust']) and -100 <= rel['trust'] <= 100,
                  f'{label}.trust必须是-100到100之间的整数')
        if 'last_changed_chapter' in rel:
            _need(_is_int(rel['last_changed_chapter']) and 0 <= rel['last_changed_chapter'] <= chapter,
                  f'{label}.last_changed_chapter超出当前时间')
        basis = rel.get('basis_event_ids', [])
        _need(isinstance(basis, list) and all(isinstance(x, str) for x in basis), f'{label}.basis_event_ids必须是字符串数组')
        if basis:
            _need(all(x in ids for x in basis), f'{label}.basis_event_ids含未知事件')
        else:
            _need(rel.get('source_type') == 'baseline'
                  and isinstance(rel.get('baseline_ref'), str) and rel['baseline_ref'].strip(),
                  f'{label}没有basis_event_ids时必须明确登记baseline_ref')


def validate_world_event(state_before: dict, event: dict, chapter: int,
                         known_ids: set[str]) -> None:
    """Validate v2 event causality and domain-specific state transitions."""
    _need('world_model' in state_before, '当前ULF基线没有world_model；必须先执行世界连续性迁移，不能以v1空白账本冒充已追踪')
    event_id = event['id']
    _need(isinstance(event.get('reason'), str), f'事件{event_id}.reason必须是字符串')
    kind = event.get('kind')
    _need(isinstance(kind, str) and kind in EVENT_KINDS, f'事件{event_id}的kind必须是{sorted(EVENT_KINDS)}之一')
    causal = event.get('causality')
    _need(isinstance(causal, dict) and set(causal) == {'mode', 'caused_by', 'explanation'},
          f'事件{event_id}.causality必须且只能包含mode/caused_by/explanation')
    mode, causes, explanation = causal['mode'], causal['caused_by'], causal['explanation']
    _need(isinstance(mode, str) and mode in {'triggered', 'autonomous', 'correction'}, f'事件{event_id}因果mode非法')
    _need(isinstance(causes, list) and all(isinstance(x, str) for x in causes)
          and len(causes) == len(set(causes)), f'事件{event_id}.caused_by必须是无重复事件ID字符串数组')
    _need(all(x in known_ids for x in causes),
          f'事件{event_id}因果引用只能指向此前已发生事件，不能引用未来事件或自身')
    _need(isinstance(explanation, str) and len(explanation.strip()) >= 8,
          f'事件{event_id}必须填写至少8字因果说明')
    if mode == 'triggered':
        _need(bool(causes), f'事件{event_id} mode=triggered必须至少引用一个先行事件')
    elif mode == 'autonomous':
        _need(not causes, f'事件{event_id} mode=autonomous不得填写caused_by')
    else:
        _need(bool(causes) and ('纠错' in explanation or '纠错' in event['reason']),
              f'事件{event_id} mode=correction必须引用原事件，并明确写出“纠错”')

    path = event['path']
    parts = path[1:].split('/') if isinstance(path, str) and path.startswith('/') else []
    op = event['op']
    before, after = event['before'], event['after']
    if kind == 'state':
        protected = (
            parts and parts[0] == 'world_model',
            parts and parts[0] == 'characters' and len(parts) <= 2,
            len(parts) >= 3 and parts[0] == 'characters' and parts[2] == 'location',
            len(parts) >= 3 and parts[0] == 'characters' and parts[2] in {'knowledge', 'memory'},
            len(parts) >= 3 and parts[0] == 'characters' and parts[2] == 'features',
            len(parts) >= 3 and parts[0] == 'characters' and parts[2] == 'persona',
            parts and parts[0] == 'relationships',
            parts[:2] == ['timeline', 'world_clock'],
            parts and parts[0] == 'items' and len(parts) == 2,
            len(parts) >= 3 and parts[0] == 'items' and parts[2] in {'location', 'holder'},
            parts and parts[0] == 'deadlines',
        )
        _need(not any(protected), f'事件{event_id}修改了专用维度，必须使用movement/inventory/knowledge/memory/relationship/time事件kind（特征维度另用feature事件kind，期限维度另用deadline事件kind，人设维度另用persona事件kind）')

        # v8.9.1 未结项账（事件层流转）：已登记条目不得删除、不得重开、opened_chapter 不得改写。
        # 路径层级：/分区/条目 = 2 段（整条目），/分区/条目/字段 = 3 段。
        if state_before.get('world_model', {}).get('open_items_strict') and parts and parts[0] in OPEN_ITEM_SECTIONS:
            if op == 'delete':
                _need(len(parts) > 2,
                      f'事件{event_id}未结项账管辖分区内的条目只进不删；了结请用set把status改为closed并登记closed_chapter')
            if len(parts) == 2 and isinstance(before, dict) and 'status' in before:
                _need(isinstance(after, dict), f'事件{event_id}未结项条目after必须是对象')
                if before.get('status') == 'closed':
                    _need(after.get('status') == 'closed'
                          and after.get('closed_chapter') == before.get('closed_chapter'),
                          f'事件{event_id}已关项不得重开或改写关项记录')
                if 'opened_chapter' in before:
                    _need(after.get('opened_chapter') == before.get('opened_chapter'),
                          f'事件{event_id}未结项opened_chapter一经登记不得改写')
            if len(parts) == 3 and parts[2] == 'status':
                _need(not (before == 'closed' and after == 'open'),
                      f'事件{event_id}已关项不得改回open（重开请新建条目ID）')
            if len(parts) == 3 and parts[2] == 'opened_chapter':
                _need(_is_missing(before) or after == before,
                      f'事件{event_id}未结项opened_chapter一经登记不得改写')

    elif kind == 'character':
        _need(op == 'set' and len(parts) == 2 and parts[0] == 'characters',
              f'事件{event_id} kind=character必须set /characters/{{character_id}}以登记新角色')
        character_id = parts[1]
        _need(_is_missing(before) and character_id not in state_before.get('characters', {}),
              f'事件{event_id} character事件只能新增角色，不能覆盖或重新登记既有角色')
        _need(character_id not in state_before.get('world_model', {}).get('tracked_characters', []),
              f'事件{event_id}角色已在追踪列表中，不得重复登记')
        _need(isinstance(after, dict), f'事件{event_id}新角色after必须是对象')
        _need('location' in after and isinstance(after.get('knowledge'), dict)
              and isinstance(after.get('memory'), dict),
              f'事件{event_id}新角色必须同时提供location、knowledge、memory三个连续性字段')
        _location_value(after['location'], state_before.get('locations', {}),
                        state_before['world_model']['strict_spatial'], f'事件{event_id}.after.location')

    elif kind == 'feature':
        # v8.9 特征账：特征只能经专用feature事件登记或变更；不可变特征拒绝一切变更。
        _need(op == 'set' and len(parts) == 4 and parts[0] == 'characters' and parts[2] == 'features',
              f'事件{event_id} kind=feature必须set /characters/{{id}}/features/{{feature_id}}；不得delete')
        char_id, feature_id = parts[1], parts[3]
        _need(char_id in state_before.get('characters', {}),
              f'事件{event_id}特征所属角色{char_id!r}未登记')
        _need(isinstance(after, dict), f'事件{event_id}特征after必须是对象')
        _need(isinstance(after.get('desc'), str) and after['desc'].strip(),
              f'事件{event_id}特征缺少desc')
        _need(after.get('mutability') in {'immutable', 'mutable'},
              f'事件{event_id}特征mutability必须是immutable或mutable')
        if _is_missing(before):
            pass  # 首次登记：结构已由上方与状态校验把关
        else:
            _need(isinstance(before, dict), f'事件{event_id}特征before必须是对象')
            _need(after.get('mutability') == before.get('mutability'),
                  f'事件{event_id}特征mutability一经登记不得更改（防把不可变改成可变绕过保护）')
            if before.get('mutability') == 'immutable':
                _need(after == before,
                      f'事件{event_id}特征{feature_id!r}登记为不可变，拒绝一切变更')
            else:
                _need(after.get('changed_chapter') == chapter
                      and isinstance(after.get('cause'), str) and len(after['cause'].strip()) >= 4,
                      f'事件{event_id}可变特征变更必须登记changed_chapter=当前章且cause至少4字')

    elif kind == 'persona':
        # v8.9.3 人设账：人设条目只能经专用persona事件登记或变更；desc/mode一经登记
        # 不得改写（防把禁忌改成习惯绕过保护）；status由active变lifted（破戒/解除）
        # 必须登记changed_chapter=当前章与cause。行为本身不经事件登记时，
        # 由 change_scan 的 PERSONA_HINT 正文提示兜底（只提示不拦截）。
        _need(op == 'set' and len(parts) == 4 and parts[0] == 'characters' and parts[2] == 'persona',
              f'事件{event_id} kind=persona必须set /characters/{{id}}/persona/{{trait_id}}；不得delete')
        char_id, trait_id = parts[1], parts[3]
        _need(char_id in state_before.get('characters', {}),
              f'事件{event_id}人设所属角色{char_id!r}未登记')
        _need(isinstance(after, dict), f'事件{event_id}人设after必须是对象')
        _need(isinstance(after.get('desc'), str) and after['desc'].strip(),
              f'事件{event_id}人设缺少desc')
        _need(after.get('mode') in {'never', 'always'},
              f'事件{event_id}人设mode必须是never（禁忌）或always（习惯）')
        _need(isinstance(after.get('behavior_terms'), list) and after['behavior_terms']
              and all(isinstance(x, str) and x for x in after['behavior_terms']),
              f'事件{event_id}人设behavior_terms必须是非空字符串数组')
        _need(after.get('status', 'active') in {'active', 'lifted'},
              f'事件{event_id}人设status必须是active或lifted')
        if not _is_missing(before):
            _need(isinstance(before, dict), f'事件{event_id}人设before必须是对象')
            _need(after.get('desc') == before.get('desc')
                  and after.get('mode') == before.get('mode'),
                  f'事件{event_id}人设desc/mode一经登记不得改写')
            if before.get('status', 'active') != after.get('status', 'active'):
                _need(after.get('changed_chapter') == chapter
                      and isinstance(after.get('cause'), str) and len(after['cause'].strip()) >= 4,
                      f'事件{event_id}人设状态变更（破戒/解除）必须登记changed_chapter=当前章且cause至少4字')
            else:
                _need(after == before,
                      f'事件{event_id}人设{trait_id!r}无状态变更时不得改动既有登记')

    elif kind == 'movement':
        _need(op == 'set' and len(parts) == 3 and parts[2] == 'location' and parts[0] in {'characters', 'items'},
              f'事件{event_id} kind=movement必须set /characters/{{id}}/location或/items/{{id}}/location')
        entity_id = parts[1]
        if parts[0] == 'characters':
            _need(entity_id in state_before.get('world_model', {}).get('tracked_characters', []),
                  f'移动角色{entity_id!r}未列入world_model.tracked_characters')
        else:
            _need(entity_id in state_before.get('items', {}), f'移动物品{entity_id!r}未登记')
        locations = state_before.get('locations', {})
        if parts[0] == 'characters':
            _need(isinstance(after, dict), f'事件{event_id}角色移动after必须是具体位置对象')
            _location_value(after, locations, state_before['world_model']['strict_spatial'], f'事件{event_id}.after')
        else:
            _need(isinstance(after, dict), f'事件{event_id}物品位置必须是对象')
            if 'holder_id' in after:
                _need(set(after).issubset({'holder_id'}) and isinstance(after['holder_id'], str)
                      and after['holder_id'] in state_before.get('characters', {}),
                      f'事件{event_id}物品holder_id必须引用已登记人物')
            else:
                _location_value(after, locations, state_before['world_model']['strict_spatial'], f'事件{event_id}.after')
        if parts[0] == 'characters':
            src = before.get('place_id') if isinstance(before, dict) else None
            dest = after.get('place_id') if isinstance(after, dict) else None
        else:
            def resolve_item_place(value):
                if not isinstance(value, dict):
                    return None
                if value.get('place_id'):
                    return value.get('place_id')
                holder_id = value.get('holder_id')
                if holder_id in state_before.get('characters', {}):
                    holder_loc = state_before['characters'][holder_id].get('location')
                    return holder_loc.get('place_id') if isinstance(holder_loc, dict) else None
                return None
            src, dest = resolve_item_place(before), resolve_item_place(after)
        if src and dest and src != dest:
            _need(src in locations, f'事件{event_id}移动起点未登记')
            edge = locations[src].get('connections', {}).get(dest)
            allowed = edge is True or (isinstance(edge, dict) and edge.get('enabled') is True)
            _need(allowed, f'空间连续性失败：{src!r}到{dest!r}没有启用的直接通路；必须拆成逐站移动事件')
        elif (src and dest and src == dest and isinstance(before, dict) and isinstance(after, dict)
              and 'place_id' in before and 'place_id' in after):
            old_zone, new_zone = before.get('zone_id'), after.get('zone_id')
            if old_zone != new_zone and (old_zone is not None or new_zone is not None):
                zone_edges = locations[src].get('zone_connections', {})
                _need(isinstance(old_zone, str) and isinstance(new_zone, str)
                      and new_zone in zone_edges.get(old_zone, []),
                      f'空间连续性失败：地点{src!r}内{old_zone!r}到{new_zone!r}没有登记的zone通路')
            old_pos, new_pos = before.get('position'), after.get('position')
            if old_pos is not None:
                _need(new_pos is not None, f'事件{event_id}不得无说明丢弃已知网格坐标')
            if old_pos is not None and new_pos is not None and old_zone == new_zone:
                distance = abs(old_pos['x'] - new_pos['x']) + abs(old_pos['y'] - new_pos['y'])
                _need(distance <= 1, f'空间连续性失败：同一zone网格移动必须逐格登记，当前曼哈顿距离={distance}')
        elif before is None or _is_missing(before):
            _need(mode in {'autonomous', 'triggered'}, f'事件{event_id}首次定位必须说明来源')

    elif kind == 'inventory':
        _need(op == 'set' and len(parts) == 3 and parts[0] == 'items' and parts[2] == 'holder',
              f'事件{event_id} kind=inventory必须set /items/{{id}}/holder')
        _need(parts[1] in state_before.get('items', {}), f'物品{parts[1]!r}未登记')
        _need(after is None or (isinstance(after, str) and after in state_before.get('characters', {})),
              f'事件{event_id}物品新持有人必须是已登记角色ID或null')
        if isinstance(before, str) and isinstance(after, str):
            old_loc = state_before['characters'][before].get('location')
            new_loc = state_before['characters'][after].get('location')
            _need(isinstance(old_loc, dict) and isinstance(new_loc, dict)
                  and old_loc.get('place_id') == new_loc.get('place_id'),
                  f'事件{event_id}物品交接双方不在同一地点；必须先移动到同一地点或登记物品空间移动')
        elif (before is None or _is_missing(before)) and isinstance(after, str):
            item = state_before.get('items', {}).get(parts[1], {})
            item_loc = item.get('location') if isinstance(item, dict) else None
            target_loc = state_before['characters'][after].get('location')
            _need(isinstance(item_loc, dict) and item_loc.get('place_id'),
                  f'事件{event_id}首次授予持有人前必须先登记物品所在地点')
            _need(isinstance(target_loc, dict) and target_loc.get('place_id') == item_loc.get('place_id'),
                  f'事件{event_id}拾取物品的人物与物品不在同一地点')
        elif isinstance(before, str) and after is None:
            item = state_before.get('items', {}).get(parts[1], {})
            item_loc = item.get('location') if isinstance(item, dict) else None
            old_loc = state_before['characters'][before].get('location')
            _need(isinstance(item_loc, dict) and item_loc.get('place_id')
                  and isinstance(old_loc, dict) and old_loc.get('place_id') == item_loc.get('place_id'),
                  f'事件{event_id}丢弃物品前必须把物品位置登记在持有人当前地点')

    elif kind == 'knowledge':
        _need(op == 'set' and len(parts) == 4 and parts[0] == 'characters' and parts[2] == 'knowledge',
              f'事件{event_id} kind=knowledge必须set /characters/{{id}}/knowledge/{{fact_id}}；不得delete')
        _need(_is_missing(before), f'事件{event_id}知识记录只能追加，不得覆盖旧认知；修正/反证请新建fact_id并登记supersedes_fact_id')
        char_id = parts[1]
        _need(char_id in state_before.get('world_model', {}).get('tracked_characters', []),
              f'知识接收者{char_id!r}未列入world_model.tracked_characters')
        _need(isinstance(after, dict), f'事件{event_id}知识after必须是对象')
        _need(isinstance(after.get('claim'), str) and after['claim'].strip(), f'事件{event_id}知识缺少claim')
        _need(after.get('learned_chapter') == chapter, f'事件{event_id}知识learned_chapter必须等于当前章')
        source_type = after.get('source_type')
        _need(isinstance(source_type, str) and source_type in {'observation', 'testimony', 'document', 'inference', 'public_record'},
              f'事件{event_id}新增知识不能使用baseline来源')
        source_event = after.get('source_event_id')
        _need(isinstance(source_event, str), f'事件{event_id}知识缺少source_event_id')
        _need(isinstance(after.get('source_ref'), str) and after['source_ref'].strip(),
              f'事件{event_id}知识缺少source_ref')
        if source_type == 'observation':
            _need(source_event == event_id, f'事件{event_id}直接观察必须把自身事件ID作为source_event_id')
        else:
            _need(source_event in causes, f'事件{event_id}非直接观察知识必须把来源事件列入caused_by')
        if source_type == 'testimony':
            speaker = after.get('source_character_id')
            _need(isinstance(speaker, str) and speaker in state_before.get('characters', {}),
                  f'事件{event_id}证言必须登记source_character_id')
        if source_type == 'inference':
            basis = after.get('basis_event_ids')
            _need(isinstance(basis, list) and basis and all(isinstance(x, str) and x in causes for x in basis),
                  f'事件{event_id}推断知识basis_event_ids必须非空且属于caused_by')
        supersedes = after.get('supersedes_fact_id')
        if supersedes is not None:
            _need(isinstance(supersedes, str) and supersedes in state_before['characters'][char_id].get('knowledge', {}),
                  f'事件{event_id}supersedes_fact_id必须指向该角色已有知识条目')
        # v8.9 感知账：world_model.perception_strict=true 时，知识四入口全过感知关。
        if state_before.get('world_model', {}).get('perception_strict') is True \
                and source_type in {'observation', 'testimony', 'document', 'public_record'}:
            locations = state_before.get('locations', {})
            learner_place = _char_place(state_before, char_id)
            perception = after.get('perception')
            _need(isinstance(perception, dict)
                  and perception.get('channel') in {'see', 'hear', 'read'}
                  and perception.get('granularity') in {'action', 'content'},
                  f'事件{event_id}感知账要求知识after.perception必须声明channel(see/hear/read)与granularity(action/content)')
            channel, granularity = perception['channel'], perception['granularity']
            caps = _perception_caps(state_before, char_id)
            if source_type == 'observation':
                _need(channel in {'see', 'hear'},
                      f'事件{event_id}观察型知识channel只能是see或hear')
                targets = [k for k in ('target_character_id', 'target_item_id', 'target_place_id') if k in after]
                _need(len(targets) == 1,
                      f'事件{event_id}观察型知识必须且只能声明一个感知目标target_character_id/target_item_id/target_place_id')
                if targets == ['target_character_id']:
                    target_place = _char_place(state_before, after['target_character_id'])
                elif targets == ['target_item_id']:
                    target_place = _item_place(state_before, after['target_item_id'])
                else:
                    target_place = after['target_place_id']
                distance = _place_distance(locations, learner_place, target_place)
                _need(distance is not None,
                      f'事件{event_id}感知失败：观察者位置{learner_place!r}与目标位置{target_place!r}无法在地图上核定距离')
                _need(distance <= caps[(channel, granularity)],
                      f'事件{event_id}感知失败：{channel}/{granularity}在距离{distance}跳外超出角色感知上限{caps[(channel, granularity)]}跳（如有特殊感知能力须先登记abilities.perception）')
                v_target_place, v_distance, v_cap = target_place, distance, caps[(channel, granularity)]
            elif source_type == 'testimony':
                _need(channel == 'hear' and granularity == 'content',
                      f'事件{event_id}证言型知识channel必须是hear、granularity必须是content')
                speaker = after.get('source_character_id')
                speaker_place = _char_place(state_before, speaker) if isinstance(speaker, str) else None
                _need(speaker_place is not None and speaker_place == learner_place,
                      f'事件{event_id}感知失败：证言说话者{speaker!r}不在听者所在地点（说话者在{speaker_place!r}，听者在{learner_place!r}）；隔空传闻不得登记为当面证言')
                speaker_fact = after.get('speaker_fact_id')
                speaker_knowledge = state_before['characters'].get(speaker, {}).get('knowledge', {}) \
                    if isinstance(speaker, str) else {}
                _need(isinstance(speaker_fact, str) and speaker_fact in speaker_knowledge,
                      f'事件{event_id}感知失败：证言必须登记speaker_fact_id且该事实须已在说话者知识账内（说话者须先有资格知道）')
                v_target_place, v_distance, v_cap = speaker_place, 0, 0
            elif source_type == 'document':
                _need(channel == 'read' and granularity == 'content',
                      f'事件{event_id}文件型知识channel必须是read、granularity必须是content')
                doc_item = after.get('document_item_id')
                _need(isinstance(doc_item, str) and doc_item in state_before.get('items', {}),
                      f'事件{event_id}感知失败：文件型知识必须登记document_item_id且物品须已登记')
                item = state_before['items'][doc_item]
                holder = item.get('holder') or item.get('holder_id')
                if not isinstance(holder, str) and isinstance(item.get('location'), dict):
                    holder = item['location'].get('holder_id')
                if not (isinstance(holder, str) and holder == char_id):
                    doc_place = _item_place(state_before, doc_item)
                    _need(doc_place is not None and doc_place == learner_place,
                          f'事件{event_id}感知失败：文件{doc_item!r}不在阅读者所在地点且未由阅读者持有，够不着就读不到')
                v_target_place, v_distance, v_cap = learner_place, 0, 0
            elif source_type == 'public_record':
                _need(channel == 'read',
                      f'事件{event_id}公开记录型知识channel必须是read')
                _need(after.get('target_place_id') == learner_place,
                      f'事件{event_id}感知失败：公开记录必须在记录所在地点查阅（记录在{after.get("target_place_id")!r}，角色在{learner_place!r}）')
                v_target_place, v_distance, v_cap = learner_place, 0, 0
            # 感知校验记录：由重放生成、随本章 perception_hash 进入全链指纹（见 ledger.expected_root）。
            return {'event_id': event_id, 'learner': char_id, 'source_type': source_type,
                    'channel': channel, 'granularity': granularity,
                    'observer_place': learner_place, 'target_place': v_target_place,
                    'distance': v_distance, 'cap': v_cap, 'result': 'pass'}
        if state_before.get('world_model', {}).get('perception_strict') is True \
                and source_type == 'inference':
            learner_place = _char_place(state_before, char_id)
            return {'event_id': event_id, 'learner': char_id, 'source_type': 'inference',
                    'channel': 'inference', 'granularity': 'content',
                    'observer_place': learner_place, 'target_place': learner_place,
                    'distance': 0, 'cap': 0,
                    'basis_event_ids': list(after.get('basis_event_ids') or []), 'result': 'pass'}

    elif kind == 'memory':
        _need(op == 'set' and len(parts) == 4 and parts[0] == 'characters' and parts[2] == 'memory',
              f'事件{event_id} kind=memory必须set /characters/{{id}}/memory/{{memory_id}}')
        char_id = parts[1]
        _need(char_id in state_before.get('world_model', {}).get('tracked_characters', []),
              f'记忆所属角色{char_id!r}未列入world_model.tracked_characters')
        _need(isinstance(after, dict), f'事件{event_id}记忆after必须是对象')
        _need(isinstance(after.get('content'), str) and after['content'].strip(), f'事件{event_id}记忆缺少content')
        if _is_missing(before):
            _need(after.get('formed_chapter') == chapter, f'事件{event_id}新记忆formed_chapter必须等于当前章')
        elif isinstance(before, dict):
            _need(after.get('formed_chapter') == before.get('formed_chapter'), f'事件{event_id}既有记忆formed_chapter不可修改')
        _need(isinstance(after.get('status'), str) and after.get('status') in MEMORY_STATUSES, f'事件{event_id}记忆status非法')
        memory_of = after.get('memory_of_event_id')
        _need(isinstance(memory_of, str) and (memory_of == event_id or memory_of in known_ids),
              f'事件{event_id}记忆必须指向已发生或本事件所记录的事件')
        if op == 'delete':
            raise WorldStateError(f'事件{event_id}不得直接删除记忆；必须保留记录并把status改为forgotten')
        if not _is_missing(before):
            _need(isinstance(before, dict) and before.get('memory_of_event_id') == memory_of,
                  f'事件{event_id}不得把一条记忆改指向另一个历史事件')
            _need(after.get('content') == before.get('content')
                  and after.get('formed_chapter') == before.get('formed_chapter'),
                  f'事件{event_id}记忆内容/形成章不可覆盖；只能改变status，重新解释须建立新memory_id')
            old_status = before.get('status')
            new_status = after.get('status')
            allowed = {'active': {'active', 'faded', 'forgotten'},
                       'faded': {'faded', 'forgotten'},
                       'forgotten': {'forgotten'}}
            _need(new_status in allowed.get(old_status, set()),
                  f'事件{event_id}记忆状态不能逆转（forgotten不可恢复；需建立新记忆ID）')

    elif kind == 'relationship':
        _need(op == 'set' and len(parts) == 2 and parts[0] == 'relationships',
              f'事件{event_id} kind=relationship必须set /relationships/{{relationship_id}}')
        _need(isinstance(after, dict), f'事件{event_id}关系after必须是对象')
        participants = after.get('participants')
        chars = state_before.get('characters', {})
        _need(isinstance(participants, list) and len(participants) == 2
              and all(isinstance(x, str) for x in participants)
              and participants[0] != participants[1] and all(x in chars for x in participants), f'事件{event_id}关系participants必须是两个已登记角色')
        _need(after.get('last_changed_chapter') == chapter, f'事件{event_id}关系last_changed_chapter必须等于当前章')
        basis = after.get('basis_event_ids')
        _need(isinstance(basis, list) and basis and all(isinstance(x, str) and x in causes for x in basis),
              f'事件{event_id}关系变化必须列出属于caused_by的basis_event_ids')
        if 'trust' in after:
            _need(_is_int(after['trust']) and -100 <= after['trust'] <= 100,
                  f'事件{event_id}trust必须是-100到100的整数')
        if not _is_missing(before):
            _need(isinstance(before, dict) and set(before.get('participants', [])) == set(participants),
                  f'事件{event_id}不得把既有关系ID换绑到另一组角色')

    elif kind == 'time':
        _need(op == 'set' and parts == ['timeline', 'world_clock', 'tick'],
              f'事件{event_id} kind=time必须set /timeline/world_clock/tick')
        _need(_is_int(after) and after >= 0, f'事件{event_id}时间tick必须是非负整数')
        if _is_int(before):
            _need(after >= before or mode == 'correction', f'事件{event_id}时间不可无因倒退')

    elif kind == 'deadline':
        # v8.9.1 期限账：期限只能经专用deadline事件登记/展期/了结；到期点只许顺延不许回缩。
        _need(op == 'set' and len(parts) == 2 and parts[0] == 'deadlines',
              f'事件{event_id} kind=deadline必须set /deadlines/{{deadline_id}}；不得delete')
        _need(isinstance(after, dict), f'事件{event_id}期限after必须是对象')
        _need(isinstance(after.get('label'), str) and after['label'].strip(),
              f'事件{event_id}期限缺少label')
        has_due_chapter = 'due_chapter' in after
        has_due_tick = 'due_tick' in after
        _need(has_due_chapter != has_due_tick,
              f'事件{event_id}期限必须且只能登记due_chapter或due_tick之一')
        if _is_missing(before):
            _need(after.get('set_chapter') == chapter,
                  f'事件{event_id}新登记期限set_chapter必须等于当前章')
            _need(after.get('status') == 'open',
                  f'事件{event_id}新登记期限status必须是open（了结另发事件）')
            _need('resolved_chapter' not in after,
                  f'事件{event_id}新登记期限不得预填resolved_chapter')
        else:
            _need(isinstance(before, dict), f'事件{event_id}期限before必须是对象')
            _need(after.get('set_chapter') == before.get('set_chapter'),
                  f'事件{event_id}期限set_chapter一经登记不得改写')
            due_key = 'due_chapter' if has_due_chapter else 'due_tick'
            if due_key in before:
                _need(mode == 'correction' or after[due_key] >= before[due_key],
                      f'事件{event_id}期限到期点只许顺延（展期），不得回缩；确属登记错误请用correction模式并在说明中写明纠错')
            else:
                _need(mode == 'correction',
                      f'事件{event_id}期限不得更换到期口径（due_chapter与due_tick互换仅限correction纠错）')
            before_status = before.get('status')
            if before_status != 'open':
                _need(after == before or mode == 'correction',
                      f'事件{event_id}期限已了结（{before_status}），记录不得改写')
            else:
                _need(after.get('status') in DEADLINE_STATUSES,
                      f'事件{event_id}期限status必须是open/met/missed/waived')
                if after.get('status') == 'open':
                    _need('resolved_chapter' not in after,
                          f'事件{event_id}期限未了结不得预填resolved_chapter')
                else:
                    _need(after.get('resolved_chapter') == chapter,
                          f'事件{event_id}期限了结必须登记resolved_chapter=当前章')


def overdue_ledger_entries(state: dict, chapter: int) -> dict[str, str]:
    """v8.9.1 活账逾期表：返回 {条目标识: 说明}，只含当前仍 open 且已越过到期点的条目。

    到期语义：due_chapter=D 表示承诺在第 D 章内了结——评判第 N 章时，D<N 才算逾期；
    due_tick=T 同理，当前 tick>T 才算逾期。门禁口径（见 ledger.validate_and_apply_events）：
    本章开始时已逾期的条目，若本章结束时仍未了结/展期/认账，拦截本章。
    本章内新跨过到期点的条目给到下一章处理，不在本章追溯拦截。
    """
    model = state.get('world_model', {})
    tick = state.get('timeline', {}).get('world_clock', {}).get('tick')
    problems: dict[str, str] = {}
    if model.get('open_items_strict'):
        for section in OPEN_ITEM_SECTIONS:
            entries = state.get(section, {})
            if not isinstance(entries, dict):
                continue
            for item_id, item in entries.items():
                if not (isinstance(item, dict) and item.get('status') == 'open'):
                    continue
                due_chapter = item.get('due_chapter')
                if _is_int(due_chapter) and due_chapter < chapter:
                    problems[f'{section}.{item_id}'] = (
                        f'未结项{section}.{item_id}（opened={item.get("opened_chapter")}，'
                        f'due_chapter={due_chapter}，已至第{chapter}章仍未关项）')
                due_tick = item.get('due_tick')
                if _is_int(due_tick) and _is_int(tick) and tick > due_tick:
                    problems[f'{section}.{item_id}'] = (
                        f'未结项{section}.{item_id}（due_tick={due_tick}，当前tick={tick}仍未关项）')
    if model.get('deadlines_strict'):
        deadlines = state.get('deadlines', {})
        if isinstance(deadlines, dict):
            for deadline_id, entry in deadlines.items():
                if not (isinstance(entry, dict) and entry.get('status') == 'open'):
                    continue
                due_chapter = entry.get('due_chapter')
                if _is_int(due_chapter) and due_chapter < chapter:
                    problems[f'deadlines.{deadline_id}'] = (
                        f'期限{deadline_id}「{entry.get("label")}」（due_chapter={due_chapter}，'
                        f'已至第{chapter}章仍未了结）')
                due_tick = entry.get('due_tick')
                if _is_int(due_tick) and _is_int(tick) and tick > due_tick:
                    problems[f'deadlines.{deadline_id}'] = (
                        f'期限{deadline_id}「{entry.get("label")}」（due_tick={due_tick}，'
                        f'当前tick={tick}仍未了结）')
    return problems


def find_overdue_ledgers(state: dict, chapter: int) -> list[str]:
    """逾期说明列表（overdue_ledger_entries 的值）。"""
    return list(overdue_ledger_entries(state, chapter).values())


def validate_event_document_schema(events_doc: dict, chapter: int, *, require_v2: bool = False) -> str:
    schema = events_doc.get('schema') if isinstance(events_doc, dict) else None
    if schema == 'ulf-events-v1':
        if require_v2:
            raise WorldStateError('新章节必须使用ulf-events-v2，并为每条事件填写kind和causality')
        return 'v1'
    if schema == EVENT_SCHEMA_V2:
        _need(set(events_doc) == {'schema', 'chapter', 'no_change_reason', 'view_change_reason',
                                  'checked_dimensions', 'events'},
              f'第{chapter}章v2事件文件字段缺失或含未知字段')
        checked = events_doc.get('checked_dimensions')
        _need(isinstance(checked, list) and all(isinstance(x, str) for x in checked)
              and len(checked) == len(set(checked)) and set(checked) == TRACKED_DIMENSIONS,
              f'第{chapter}章必须逐项声明已检查五个连续性维度：{sorted(TRACKED_DIMENSIONS)}')
        return 'v2'
    raise WorldStateError(f'第{chapter}章事件schema必须是ulf-events-v1（仅历史兼容）或{EVENT_SCHEMA_V2}')
