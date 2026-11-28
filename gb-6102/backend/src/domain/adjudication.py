"""勘误撤销链裁定。

每张勘误单可以用 ``revokes`` 引用另一张单，表示撤销它；因此每张单最多有
一条出边，引用图是若干条链与树。裁定只依赖当前收录的整份登记表，补录原件
后再次裁定即可沿引用重判。状态含义：

``valid``     有效勘误（含生效中的撤销单），可以入批。
``revoked``   被至少一张有效撤销单撤销，原件不入批。
``suspended`` 撤销单所引用的原件未到，或引用链尚未落定，先挂起。
``cycle``     引用成环，留待人工核对。

同一根引用链里只要出现未到的原件或引用环，依赖它的撤销单都无法落定，一并
挂起；与这条链无关的勘误（即使同海图）仍照常裁定为有效。
"""

from collections import defaultdict

CYCLE = "cycle"
SUSPENDED = "suspended"
REVOKED = "revoked"
VALID = "valid"

STATUS_LABELS = {
    VALID: "有效",
    REVOKED: "撤销",
    SUSPENDED: "挂起",
    CYCLE: "待核对",
}

MISSING = object()


def _parent_map(seqs, rows):
    """revoker -> 目标序号；目标不在登记表内时记作 ``MISSING`` 哨兵不放入。"""
    target = {}
    for row in rows:
        ref = row.get("revokes")
        if ref is not None:
            target[row["seq"]] = ref
    return target


def _cycles(seqs, target):
    """返回成环节点集合；函数图里出度不超过 1，用三色遍历即可。"""
    state = {seq: 0 for seq in seqs}
    cycles = set()
    for start in sorted(seqs):
        if state[start]:
            continue
        path = []
        index = {}
        node = start
        while node is not None and node in seqs and state[node] == 0:
            state[node] = 1
            index[node] = len(path)
            path.append(node)
            child = target.get(node)
            node = child if child in seqs else None
        if node is not None and node in seqs and state.get(node) == 1:
            cycles.update(path[index[node]:])
        for visited in path:
            state[visited] = 2
    return cycles


def _suspended(seqs, target, cycle_nodes):
    """原件未到或指向环的撤销单，以及依赖它们的撤销单，一并挂起。"""
    children = defaultdict(set)
    suspended = set()
    for revoker, ref in target.items():
        if ref in seqs:
            children[ref].add(revoker)
        else:
            suspended.add(revoker)
    for node in cycle_nodes:
        suspended.update(children[node])
    queue = list(suspended)
    while queue:
        node = queue.pop()
        for child in children[node]:
            if child not in suspended and child not in cycle_nodes:
                suspended.add(child)
                queue.append(child)
    return suspended


def _force(nodes, target, seqs):
    """在可以落定的子图里求每张单是否生效：有任一子边生效即被撤销。"""
    children = defaultdict(set)
    for revoker, ref in target.items():
        if ref in seqs and revoker in nodes and ref in nodes:
            children[ref].add(revoker)
    force = {}
    for start in nodes:
        if start in force:
            continue
        stack = [(start, False)]
        while stack:
            node, ready = stack.pop()
            if node in force:
                continue
            kids = [kid for kid in children[node] if kid in nodes]
            if ready:
                force[node] = not any(force.get(kid, False) for kid in kids)
            else:
                stack.append((node, True))
                stack.extend((kid, False) for kid in kids if kid not in force)
    return force, children


def _join(seqs):
    return "、".join(f"#{seq}" for seq in sorted(seqs))


def _revoked_by(seq, children, force):
    return sorted(child for child in children.get(seq, ()) if force.get(child, False))


def adjudicate(rows):
    """返回 ``{seq: {status, label, reason, restored, revokes, revoked_by}}``。"""
    seqs = {row["seq"] for row in rows}
    target = _parent_map(seqs, rows)
    cycle_nodes = _cycles(seqs, target)
    suspended = _suspended(seqs, target, cycle_nodes)
    resolved = seqs - cycle_nodes - suspended
    force, children = _force(resolved, target, seqs)

    result = {}
    for seq in seqs:
        ref = target.get(seq)
        if seq in cycle_nodes:
            status, reason, restored, by = CYCLE, "引用成环，留待核对", False, []
        elif seq in suspended:
            if ref is not None and ref not in seqs:
                reason = f"原件 #{ref} 尚未收录，撤销单先挂起"
            elif ref in cycle_nodes:
                reason = f"引用目标 #{ref} 引用成环，留待核对"
            elif ref in suspended:
                reason = f"引用目标 #{ref} 尚未落定，撤销单挂起"
            else:
                reason = "引用链尚未落定，先挂起"
            status, restored, by = SUSPENDED, False, []
        elif not force.get(seq, False):
            by = _revoked_by(seq, children, force)
            status = REVOKED
            reason = f"被有效撤销单 {_join(by)} 撤销，原件不入批"
            restored = False
        else:
            by = []
            status = VALID
            cancelled = sorted(
                child for child in children.get(seq, ())
                if child in resolved and not force.get(child, False)
            )
            restored = bool(cancelled)
            if restored:
                details = []
                for revoker in cancelled:
                    cancel_by = _revoked_by(revoker, children, force)
                    details.append(f"撤销单 #{revoker} 已被 {_join(cancel_by) or '其它撤销单'} 撤销")
                reason = f"{'；'.join(details)}，原件恢复入批"
            elif ref is not None:
                reason = f"有效撤销单，撤销 #{ref}"
            else:
                reason = "有效勘误，入批"
        result[seq] = {
            "status": status,
            "label": STATUS_LABELS[status],
            "reason": reason,
            "restored": restored,
            "revokes": ref,
            "revoked_by": by,
        }
    return result


def chain_of(rows, roots):
    """沿撤销引用取无向连通分量，补录后需要整条链重判。"""
    seqs = {row["seq"] for row in rows}
    target = _parent_map(seqs, rows)
    adj = defaultdict(set)
    for revoker, ref in target.items():
        if ref in seqs:
            adj[revoker].add(ref)
            adj[ref].add(revoker)
    seen = set()
    stack = [root for root in roots if root in seqs]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adj[node] - seen)
    return seen


def summarise(verdicts):
    counts = {status: 0 for status in STATUS_LABELS}
    restored = 0
    for verdict in verdicts.values():
        counts[verdict["status"]] += 1
        restored += bool(verdict["restored"])
    counts["restored"] = restored
    return counts


def explain(verdicts, statuses):
    """按状态取有缘由的条目，供核收页面说明挂起、撤销与恢复。"""
    labels = {SUSPENDED: "挂起", CYCLE: "待核对", REVOKED: "撤销"}
    seen = set()
    lines = []
    for seq in sorted(verdicts):
        verdict = verdicts[seq]
        if verdict["status"] in statuses and verdict["status"] in labels:
            seen.add(verdict["status"])
            lines.append({"status": verdict["status"], "label": labels[verdict["status"]],
                          "seq": seq, "reason": verdict["reason"]})
        elif verdict["restored"] and "restored" in statuses:
            seen.add("restored")
            lines.append({"status": "restored", "label": "恢复", "seq": seq, "reason": verdict["reason"]})
    return lines
