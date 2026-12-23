import re


TEST_HINTS = re.compile(
    r'检测|突变|表达|扩增|融合|免疫组化|IHC|FISH|TPS|CPS|MSI|TMB|'
    r'PD-L1|HER2|KRAS|EGFR|ALK|ROS1|MET|NTRK|BRAF|RET|CLDN|Claudin|'
    r'HIV|HBV|HCV|乙肝|丙肝|梅毒|TPHA|RPR|CMV|EBV|结核|T-SPOT|PPD|'
    r'血常规|尿常规|肝功能|肾功能|凝血|血型|HCG|妊娠', re.I)


def _uniq_needs(items):
    out, seen = [], set()
    for s in items:
        key = re.sub(r'[\s/／、，,；;]|基因', '', s)
        if key and key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _needs_by_kind(core_missing):
    tests, others = [], []
    for v in core_missing:
        label = v.get('need') or (v.get('reason') or '')[:12]
        if re.search(r'ECOG|KPS|体能|体力评分', label, re.I):
            continue
        (tests if TEST_HINTS.search(label) else others).append(label)
    return _uniq_needs(tests)[:3], _uniq_needs(others)[:3]


def _aggregate(verdicts):
    counts = {'pass': 0, 'fail': 0, 'unknown': 0}
    for v in verdicts:
        counts[v['verdict']] += 1
    core_missing = [v for v in verdicts if v.get('core') and v['verdict'] == 'unknown']
    core_missing = [
        v for v in core_missing
        if not re.search(r'ECOG|KPS|体能|体力评分',
                         v.get('need') or (v.get('reason') or '')[:12], re.I)
    ]
    core_inclusion = [v for v in verdicts
                      if v.get('core') and str(v.get('id', '')).startswith('I')]
    if counts['fail']:
        return 'excluded', counts, core_missing
    if len(core_missing) > 2:
        test_needs, _ = _needs_by_kind(core_missing)
        if not test_needs and counts['pass'] >= 15:
            return 'strong', counts, core_missing
        return 'weak', counts, core_missing
    if core_inclusion:
        return ('strong' if counts['pass'] >= 2 else 'weak'), counts, core_missing
    strong = counts['pass'] >= 2 and counts['pass'] >= counts['unknown']
    return ('strong' if strong else 'weak'), counts, core_missing


def score_project(code, name, verdicts):
    verdicts = [v for v in verdicts if v.get('verdict') in ('pass', 'fail', 'unknown')]
    tier, counts, core_missing = _aggregate(verdicts)
    core_missing = [v for v in core_missing if not v.get('timeout')]
    core_missing.sort(key=lambda v: v.get('level') or 4)
    missing = [
        {'id': v.get('id', ''), 'level': v.get('level') or 0,
         'need': v.get('need') or '', 'reason': (v.get('reason') or '')[:24]}
        for v in core_missing[:4]
    ]
    level_counts = {}
    for v in core_missing:
        lv = v.get('level') or 0
        level_counts[lv] = level_counts.get(lv, 0) + 1
    weighted_gap = (3 * level_counts.get(1, 0) + 2 * level_counts.get(2, 0)
                    + level_counts.get(3, 0))
    need_text = '、'.join(_uniq_needs(
        [v.get('need') or '条款%s' % v.get('id', '') for v in core_missing])[:3])
    if len(core_missing) > 3:
        need_text += ' 等%d项' % len(core_missing)
    test_needs, other_needs = _needs_by_kind(core_missing)
    judged = counts['pass'] + counts['unknown'] + counts['fail']
    ratio = (counts['pass'] / judged) if judged else 0
    return {
        'code': code,
        'name': name,
        'tier': tier,
        'pass': counts['pass'],
        'unknown': counts['unknown'],
        'fail': counts['fail'],
        'core_missing': len(core_missing),
        'missing': missing,
        'level_counts': level_counts,
        'weighted_gap': weighted_gap,
        'need_text': need_text,
        'test_needs': test_needs,
        'other_needs': other_needs,
        'pass_ratio': ratio,
        'findings': verdicts,
    }


def rank_key(r):
    group = {'strong': 0, 'weak': 1}.get(r.get('tier'), 2)
    low_evidence = 1 if r.get('pass', 0) < 5 else 0
    judged = r.get('pass', 0) + r.get('unknown', 0) + r.get('fail', 0)
    ratio = (r.get('pass', 0) / judged) if judged else 0
    return (group, low_evidence, r.get('weighted_gap', 99), -ratio, -r.get('pass', 0))


def rank_projects(results):
    return sorted(results, key=rank_key)
