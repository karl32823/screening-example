import json
import os
import time
import urllib.request

from ranking import rank_projects, score_project


BASE = os.path.dirname(os.path.abspath(__file__))

SYSTEM_PROMPT = """你是临床试验入排标准审核员。逐条判断受试者是否符合入排标准。

判定规则：
- 只依据病历中写明的信息。病历没写、写“不详”或无法推断的，判 unknown，绝不根据常识或人口学信息推测。
- 病历明确满足该条判 pass；明确违反判 fail。
- 排除标准按“患者不触发该排除条件 -> pass；触发 -> fail”判断。
- 每条标准同时给出 core：true 表示决定能否入组、且病历中应当记载的关键条件；知情同意、避孕、样本采集、随访安排、筛选期检查、可测量病灶与影像评估、预计生存时间、洗脱期与合并用药限制等程序性条款，core=false。
- core=true 时给出 level：1=瘤种/病理类型/分期/转移部位；2=分子分型、基因状态、PD-L1等检测；3=既往治疗线数及药物；core=false 时 level 留空。
- core=true 且 verdict=unknown 时给出 need：12字内写清需要补什么（如“PD-L1表达”“HER2突变检测”）；其它情况 need 留空。
- reason 只写判断依据，不超过40字。
- 每条标准都必须返回 verdict，id 原样返回。
- 只输出 JSON，不要输出任何其它文字：{"verdicts":[{"id":"I1","verdict":"pass|fail|unknown","core":true,"level":1,"need":"","reason":"..."}]}"""


def load_config():
    path = os.path.join(BASE, 'config.json')
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    missing = [k for k in ('base_url', 'api_key', 'model') if not str(cfg.get(k) or '').strip()]
    if missing:
        raise SystemExit('请先在 config.json 中填写：' + '、'.join(missing))
    return cfg


def chat(cfg, messages, timeout=120):
    url = cfg['base_url'].rstrip('/') + '/chat/completions'
    body = json.dumps({
        'model': cfg['model'],
        'temperature': 0,
        'messages': messages,
    }).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + cfg['api_key'],
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode('utf-8'))
    return data['choices'][0]['message']['content'].strip()


def parse_verdicts(content, criteria):
    text = (content or '').strip()
    if text.startswith('```'):
        text = text.strip('`')
        if text.lower().startswith('json'):
            text = text[4:].lstrip()
    start, end = text.find('{'), text.rfind('}')
    if start >= 0 and end > start:
        text = text[start:end + 1]
    data = json.loads(text)
    items = data.get('verdicts') or []
    by_id = {str(v.get('id', '')).strip(): v for v in items if isinstance(v, dict)}
    out = []
    for c in criteria:
        cid = c['id']
        v = by_id.get(cid, {})
        verdict = str(v.get('verdict') or 'unknown').lower()
        if verdict not in ('pass', 'fail', 'unknown'):
            verdict = 'unknown'
        level = v.get('level')
        try:
            level = int(level) if level not in (None, '') else 0
        except (TypeError, ValueError):
            level = 0
        out.append({
            'id': cid,
            'text': c['text'],
            'verdict': verdict,
            'core': bool(v.get('core')),
            'level': level,
            'need': str(v.get('need') or '').strip(),
            'reason': str(v.get('reason') or '').strip(),
        })
    return out


def judge_project(cfg, record, project):
    lines = ['病历：', record, '', '项目：%s %s' % (project['code'], project['name']), '入排标准：']
    lines += ['%s：%s' % (c['id'], c['text']) for c in project['criteria']]
    content = chat(cfg, [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': '\n'.join(lines)},
    ])
    verdicts = parse_verdicts(content, project['criteria'])
    return score_project(project['code'], project['name'], verdicts)


def main():
    cfg = load_config()
    with open(os.path.join(BASE, 'case.json'), encoding='utf-8') as f:
        case = json.load(f)
    results = []
    for p in case['projects']:
        t0 = time.time()
        r = judge_project(cfg, case['patient_record'], p)
        r['elapsed_s'] = round(time.time() - t0, 2)
        results.append(r)
        print('%s: %s (pass=%d unknown=%d fail=%d, %.1fs)' % (
            r['code'], r['tier'], r['pass'], r['unknown'], r['fail'], r['elapsed_s']))
    ranked = rank_projects(results)
    out = []
    for i, r in enumerate(ranked, 1):
        r['rank'] = i
        out.append(r)
        print('%d. %s | %s | 强/待补充/不符合=%s | gap=%d | 缺失核心=%d | 待补：%s' % (
            i, r['code'], r['name'][:24], r['tier'], r['weighted_gap'], r['core_missing'],
            r['need_text'] or '无'))
    out_path = os.path.join(BASE, 'output.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump({'case': case, 'results': out}, f, ensure_ascii=False, indent=2)
    print('已写入 output.json')


if __name__ == '__main__':
    main()
