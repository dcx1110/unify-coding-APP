"""Read-only Linux probe. Send this file to python3 -I -B - over SSH."""

import csv
import io
import json
import os
import pwd
import subprocess
import time


_GPU = "--query-gpu=index,uuid,name,memory.total,memory.used,memory.free,utilization.gpu"
_APPS = "--query-compute-apps=gpu_uuid,pid,used_gpu_memory"
_PROBE_ERRORS = (OSError, subprocess.SubprocessError, ValueError, csv.Error)


def _query(fields):
    result = subprocess.run(
        ["nvidia-smi", fields, "--format=csv,noheader,nounits"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=dict(os.environ, LC_ALL="C"), check=True, timeout=4,
        encoding="utf-8", errors="strict",
    )
    return [
        [value.strip() for value in row]
        for row in csv.reader(io.StringIO(result.stdout), skipinitialspace=True, strict=True)
        if row
    ]


def _number(value):
    return int(value) if value.isascii() and value.isdigit() else None


def _username(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except (KeyError, OSError, OverflowError):
        return None


def _owner(pid):
    # Only inspect the proc directory's UID. Never read cmdline, comm or environ.
    try:
        return _username(os.stat(f"/proc/{pid}").st_uid)
    except OSError:
        return None


def _cards(rows):
    cards = {}
    indices = set()
    for index, uuid, name, total, used, free, util in rows:
        index = _number(index)
        if index is None or index in indices or uuid in cards:
            raise ValueError("invalid GPU table")
        indices.add(index)
        util = _number(util)
        cards[uuid] = dict(
            index=index, name=name, total=_number(total), used=_number(used),
            free=_number(free), util=util if util is not None and util <= 100 else None,
            ownersKnown=uuid.startswith("GPU-"), owners=[],
        )
    if not cards:
        raise ValueError("empty GPU table")
    return cards


def _aggregate(cards, rows):
    by_gpu = {uuid: {} for uuid in cards}
    accounts = {}
    seen = set()
    for uuid, raw_pid, raw_mib in rows:
        # An unmapped record (e.g. a MIG instance) could belong to any card.
        if uuid not in cards:
            raise ValueError("unmapped GPU")
        card = cards[uuid]
        pid = _number(raw_pid)
        if not pid or (uuid, pid) in seen:
            card["ownersKnown"] = False
            continue
        seen.add((uuid, pid))
        if pid not in accounts:
            accounts[pid] = _owner(pid)
        user = accounts[pid]
        if not user:
            card["ownersKnown"] = False
            continue
        entry = by_gpu[uuid].setdefault(user, dict(user=user, used=0, count=0))
        entry["count"] += 1
        mib = _number(raw_mib)
        if mib is None or entry["used"] is None:
            entry["used"] = None
            card["ownersKnown"] = False
        else:
            entry["used"] += mib
    for uuid, card in cards.items():
        card["owners"] = sorted(by_gpu[uuid].values(), key=lambda item: item["user"])


def snapshot():
    result = dict(user=_username(os.getuid()), at=int(time.time()),
                  notice="", ownerNotice="", cards=[])
    try:
        cards = _cards(_query(_GPU))
    except _PROBE_ERRORS:
        result["notice"] = "无法读取 GPU 状态，请检查 nvidia-smi 和驱动。"
        return result
    result["cards"] = sorted(cards.values(), key=lambda card: card["index"])
    try:
        _aggregate(cards, _query(_APPS))
    except _PROBE_ERRORS:
        for card in cards.values():
            card["ownersKnown"] = False
    if not all(card["ownersKnown"] for card in cards.values()):
        result["ownerNotice"] = "部分 GPU 的计算进程或账号信息不可用，无法确认是否空闲。"
    return result


if __name__ == "__main__":
    # Only allow-listed, aggregated fields leave the machine. In particular,
    # no driver diagnostics, exceptions or per-process records are serialized.
    print(json.dumps(snapshot(), ensure_ascii=True))
