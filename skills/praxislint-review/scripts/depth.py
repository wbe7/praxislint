"""Static trace obligations and observations. Hints never count as proof."""
from collections import Counter, defaultdict
from html import escape
from pathlib import PurePosixPath
import re

import activity
import discovery
import evidence
from assessment import array, fields, require, strings, text


BASE = ('entry','handler','dependency','effect','observable','failure','recovery')
OPTIONAL = ('background','lifetime')
EXCLUDABLE = {'dependency','recovery',*OPTIONAL}
STAGES = dict(entry='Вход',handler='Обработчик',dependency='Зависимость',
              effect='Эффект',observable='Получатель',failure='Отказ',
              recovery='Восстановление',background='Фоновая работа',lifetime='Длительная операция')
SPECIAL = dict(worker='background',schedule='background',maintenance='recovery',
               shutdown='lifetime',restart='recovery')
LONG = re.compile(r'(?i)(?:\b(?:StreamingResponse|EventSourceResponse|WebSocket|Flush|NewTicker)\b'
                  r'|text/event-stream|(?:^|[/_. -])(?:stream|watch|subscribe|poll)(?:$|[/_. (]))')
DECL = re.compile(r'^(?:func (?:\([^)]*\)\s*)?|(?:async )?def )([A-Za-z_]\w*)\s*\(')
CALL = re.compile(r'\b([A-Za-z_]\w{1,79})\s*\(')
EFFECT = re.compile(r'(?i)\b(?:save|insert|commit|delete|update|publish|send|write|writefile|'
                    r'execcontext|exec|enqueue|put|flush|create)\s*\(')
METRICS = ('inputTokens','outputTokens','elapsedMs','costMicroUSD')


def location(value, bounds=None):
    path,_,n=text(value).rpartition(':')
    require(value==value.strip() and evidence.safe_path(path),
            'Expected safe file:line. Restricted paths, including @, brackets and leading spaces, '
            'require manual review. Keep the original path.')
    require(re.fullmatch('[1-9][0-9]{0,7}',n), 'Expected safe file:line')
    if bounds is not None:
        require(int(n)<=bounds.get(path,0),f'Outside trace snapshot: {value}')


def include(name):
    p=PurePosixPath(name)
    return evidence.safe_path(name) and (activity.eligible(name) or discovery.eligible(name)
        or p.suffix in discovery.SOURCES | evidence.DOCUMENTS | {'.sql','.proto','.vue','.toml','.mod'}
        or p.name=='Makefile' or 'contract' in evidence.path_kinds(name))


GO_METHOD = re.compile(r'^func \(\w+\s+\*?(\w+)\)\s+(\w+)\(')
GO_BIND = re.compile(r'^\s*(\w+)\s*:=\s*(?:\w+\.)?New(\w+)\(')
STREAM = re.compile(r'\b(?:StreamingResponse|EventSourceResponse|WebSocket|NewTicker|'
                    r'NewEventSource|EventSource)\s*\(|text/event-stream|'
                    r'\b(?:for await|await .*?\.receive_text\()')


def definitions(files):
    """Resolve only unique top-level declarations in a Go directory or Python module."""
    index=defaultdict(list)
    for name,lines in files.items():
        if not name.endswith(('.go','.py')):
            continue
        scope=name.rpartition('/')[0] if name.endswith('.go') else name
        for n,line in enumerate(lines,1):
            if name.endswith('.go'):
                method=GO_METHOD.match(line[:256])
                if method:
                    index['go',method[1],method[2]].append((name,n))
                binding=GO_BIND.match(line[:256])
                if binding:
                    index['binding',name,binding[1]].append(binding[2])
            match=DECL.match(line[:256])
            if match:
                index[scope,match[1]].append((name,n))
    return {k:rows[0] for k,rows in index.items() if len(rows)==1}


def handler(path,files,index):
    source=path.get('source','')
    name,_,n=source.partition(':')
    lines=files.get(name,[])
    if path.get('surface')=='entry':
        return index.get((name.rpartition('/')[0] if name.endswith('.go') else name,'main'))
    if not re.fullmatch('[1-9][0-9]{0,7}',n) or int(n)>len(lines):
        return
    n=int(n)
    if name.endswith('.go'):
        match=re.search(r',\s*([\w.]+)\s*\)\s*$',lines[n-1][:2048])
        if match:
            receiver,_,symbol=match[1].rpartition('.')
            if receiver:
                typename=index.get(('binding',name,receiver))
                return index.get(('go',typename,symbol))
            return index.get((name.rpartition('/')[0],symbol))
    if name.endswith('.py'):
        for row in lines[n-1:n+9]:
            if row.strip() and not row.lstrip().startswith(('@','#')):
                match=DECL.match(row[:256])
                if match:
                    return index.get((name,match[1]))
                break


def hints(start,files,index):
    if not start:
        return []
    name,n=start
    scope=name.rpartition('/')[0] if name.endswith('.go') else name
    links=[dict(kind='handler',at=f'{name}:{n}')]
    for i,line in enumerate(files[name][n-1:n+199],n):
        line=line[:2048]
        if i>n and (DECL.match(line) or line=='}' or line.startswith(('@','class '))):
            break
        if line.lstrip().startswith(('#','//')):
            continue
        for match in CALL.finditer(line):
            dest=index.get((scope,match[1]))
            if dest and dest!=start:
                at=f'{dest[0]}:{dest[1]}'
                if not any(link['at']==at for link in links):
                    links.append(dict(kind='dependency',at=at,via=f'{name}:{i}'))
            if len(links)>=12:
                break
        for kind,pattern in [('effect',EFFECT),('lifetime',LONG)]:
            if pattern.search(line):
                links.append(dict(kind=kind,at=f'{name}:{i}'))
        if len(links)>=12:
            break
    return links[:12]


def collect(repo,revision,paths,additional=()):
    stats=Counter()
    files={}
    mapped=set()
    signals=activity.collect(repo,revision,paths,per_kind=discovery.MAX_ENTRIES)
    probes=[dict(key=f'B{i}',stage=SPECIAL[row['kind']],**row)
            for i,row in enumerate((r for r in signals['candidates'] if r['kind'] in SPECIAL),1)]
    # Match the map's bounded source window before indexing supporting files.
    # A large test suite must not push mapped executable sources out of scope.
    for name,body in discovery.blobs(repo,revision,stats):
        if not evidence.safe_path(name):
            continue
        lines=files[name]=discovery.git_lines(body)
        for kind,group,label,suffix in discovery.signals(name,body):
            mapped.add((name+suffix,kind,label))
        if name.endswith(('.go','.py','.ts','.js','.rs')):
            for n,line in enumerate(lines,1):
                if line.lstrip().startswith(('#','//')) or not STREAM.search(line[:2048]):
                    continue
                if stats['longCandidates']>=discovery.MAX_ENTRIES:
                    stats['truncated']+=1
                    break
                stats['longCandidates']+=1
                probes.append(dict(key=f'B{len(probes)+1}',stage='lifetime',
                                   kind='stream',source=f'{name}:{n}',paths=[]))
    index=definitions(files)
    cache={}
    targets={}
    for key,p in paths.items():
        start=handler(p,files,index)
        if start not in cache:
            cache[start]=hints(start,files,index)
        links=cache[start]
        required=list(BASE)
        if p.get('surface')=='worker':
            required.append('background')
        if LONG.search(p.get('label','')) or any(r['kind']=='lifetime' for r in links):
            required.append('lifetime')
        targets[key]=dict(required=required,hints=links,
                          mapped=(p.get('source'),p.get('surface'),p.get('label')) in mapped)
    # Exact mapped inputs and explicitly authorised supporting sources are indexed
    # even when no language-specific registration detector understands the suffix.
    import survey
    explicit={x['file'] for x in survey.inspect(paths.values(),{})['files']}
    explicit.update(strings(list(additional)))
    require(all(evidence.safe_path(name) for name in explicit),'Invalid supporting file')
    extra=Counter()
    bounds={name:len(lines) for name,lines in files.items()}
    for name,body in discovery.blobs(repo,revision,extra,select=lambda p:p not in files and (p in explicit or include(p))):
        bounds[name]=survey.source_lines(body)
    require(set(additional)<=bounds.keys(),'Supporting file absent or outside snapshot limits')
    limited=any(c.get(k) for c in (stats,extra,signals['stats']) for k in
                ('overLimit','binary','nonRegular','longLines','overReferenceLimit','truncated'))
    return dict(targets=targets,probes=probes,stats=dict(stats),activityStats=signals['stats'],
                limited=limited,bounds=bounds,supportStats=dict(extra))


def preview(plan):
    return dict(paths=len(plan['targets']),mapped=sum(t['mapped'] for t in plan['targets'].values()),
                stages=dict(Counter(s for t in plan['targets'].values() for s in t['required'])),
                probes=dict(Counter(p['stage'] for p in plan['probes'])),limited=plan['limited'],
                withHints=sum(bool(t['hints']) for t in plan['targets'].values()))


def assignments(probes,size):
    for stage in ('background','lifetime','recovery'):
        selected=[p for p in probes if p['stage']==stage]
        for i in range(0,len(selected),size):
            yield dict(role='practice',intent='probe',areas=['REL'],probes=selected[i:i+size])


def validate(job,reply,bounds=None):
    if 'usage' in reply:
        usage=reply['usage']
        fields(usage,'',' '.join(METRICS))
        require(usage and all(type(n) is int and n>=0 for n in usage.values()),'Invalid usage')
    if 'probes' in reply:
        pending={p['key'] for p in job.get('probes',[])}
        for result in array(reply['probes']):
            fields(result,'key status note','at unmapped entry')
            key=text(result['key'])
            require(key==result['key'] and key in pending,'Unexpected or repeated probe')
            pending.remove(key)
            text(result['note'])
            require(result['status'] in ('checked','excluded','unknown'),'Invalid probe result')
            if 'entry' in result:
                require(result.get('unmapped') is True,'Entry requires a confirmed missing operation')
                fields(result['entry'],'at name')
                location(result['entry']['at'],bounds)
                text(result['entry']['name'])
            if 'unmapped' in result:
                require(result['unmapped'] is True and result['status']=='checked',
                        'Only a confirmed missing entry can expand the map')
            if 'at' in result or result['status']!='unknown':
                location(result.get('at'),bounds)
    if 'traces' not in reply:
        return
    targets=job.get('depth',{})
    pending=set(targets)
    for trace in array(reply['traces']):
        fields(trace,'paths stages')
        keys=strings(trace['paths'])
        require(keys and keys==trace['paths'] and set(keys)<=pending,'Unexpected or repeated trace')
        pending.difference_update(keys)
        stages=trace['stages']
        fields(stages,'',' '.join(STAGES))
        require(stages,'Expected observations')
        seen=set()
        for stage,row in stages.items():
            if isinstance(row,dict) and 'gap' in row:
                fields(row,'gap')
                text(row['gap'])
                continue
            if stage=='entry' and isinstance(row,dict) and 'mapped' in row:
                fields(row,'mapped note')
                require(row['mapped'] is True and all(targets[k]['mapped'] for k in keys),
                        'Entry absent from snapshot. Give an explicit location')
            else:
                fields(row,'at note','excluded')
                location(row['at'],bounds)
                if 'excluded' in row:
                    require(stage in EXCLUDABLE and row['excluded'] is True,'Cannot exclude this stage')
            # Several effects can share a line. Each still needs its own observation.
            identity=(row.get('at'),' '.join(text(row['note']).casefold().split()))
            require(identity not in seen,'Explain each trace stage separately')
            seen.add(identity)


def requirements(state):
    required={key:set(row['required']) for key,row in state['depthPlan']['targets'].items()}
    for item in state['history']:
        for trace in item['reply'].get('traces',[]):
            for key in trace['paths']:
                required[key].update(trace['stages'])
    return required


def complete_in_job(required,reply):
    """Critical reviews must independently cover the chain in each blind assignment."""
    result=set()
    for trace in reply.get('traces',[]):
        stages=trace['stages']
        if any('gap' in row for row in stages.values()):
            continue
        for key in trace['paths']:
            if required[key]<=stages.keys():
                result.add(key)
    return result


def measured(state):
    rows=state['history'][state['reused']:]
    totals={}
    for key in METRICS:
        values=[r['reply']['usage'][key] for r in rows if key in r['reply'].get('usage',{})]
        if values:
            totals[key]=dict(sum=sum(values),reported=len(values))
    return dict(assignments=len(rows),metrics=totals)


def coverage(state,keys=None):
    plan=state['depthPlan']
    observations=defaultdict(lambda:defaultdict(list))
    probes={}
    unmapped={}
    for record in state['history']:
        reply=record['reply']
        for row in reply.get('probes',[]):
            probes[row['key']]=row
            if row.get('unmapped'):
                unmapped[row['key']]=row
        for trace in reply.get('traces',[]):
            for key in trace['paths']:
                if keys is not None and key not in keys:
                    continue
                for stage,row in trace['stages'].items():
                    observations[key][stage].append(dict(job=record['job']['number'],**row))
    paths={}
    counts={stage:dict(observed=0,excluded=0,missing=0,conflict=0) for stage in STAGES}
    for key in plan['targets'] if keys is None else keys:
        target=plan['targets'][key]
        stages=observations[key]
        required=list(dict.fromkeys(target['required']+sorted(stages)))
        missing=[]
        conflicts=[]
        excluded=[]
        for stage in required:
            answers={r.get('excluded',False) for r in stages.get(stage,[]) if 'gap' not in r}
            if not answers:
                missing.append(stage)
                counts[stage]['missing']+=1
            elif len(answers)>1:
                conflicts.append(stage)
                counts[stage]['conflict']+=1
            elif True in answers:
                excluded.append(stage)
                counts[stage]['excluded']+=1
            else:
                counts[stage]['observed']+=1
        paths[key]=dict(missing=missing,conflicts=conflicts,excluded=excluded,
                        observations=dict(stages),required=required)
    if keys is not None:
        return paths
    unresolved=[p for p in plan['probes'] if probes.get(p['key'],{}).get('status') not in ('checked','excluded')]
    opened=[key for key,row in paths.items() if row['missing'] or row['conflicts']]
    return dict(paths=paths,stages=counts,open=opened,complete=len(paths)-len(opened),summary=preview(plan),
                probes=plan['probes'],openProbes=unresolved,probeResults=probes,
                unmappedEvidence=unmapped,unmapped=[p for p in plan['probes'] if p['key'] in unmapped])


def section(result):
    paths=result['paths']
    parts=['<h2>Глубина разбора</h2>',
           f'<p>Все этапы разобраны · {result["complete"]} из {len(paths)}. '
           f'Отдельные проверки без решения · {len(result["openProbes"])} из {len(result["probes"])}.</p>',
           '<p>Ссылки и выводы исполнителей требуют содержательной сверки. '
           'Обоснованное исключение этапа учитывается отдельно.</p>']
    parts.append('<details class="block"><summary>Какие этапы остались открытыми</summary>')
    if result['unmapped']:
        parts.insert(1,'<p class="notice">Уточните карту и запустите проверку по новой карте. '
                     'Точки с операциями вне карты · '+', '.join(escape(p['key']) for p in result['unmapped'])+'</p>')
    for stage,counts in result['stages'].items():
        if any(counts.values()):
            parts.append(f'<p><b>{STAGES[stage]}</b> · Есть наблюдение {counts["observed"]} · '
                         f'Исключено {counts["excluded"]} · Пропуск {counts["missing"]} · '
                         f'Спор {counts["conflict"]}</p>')
    parts.append('</details>')
    for key,row in paths.items():
        labels=[STAGES[k] for k in row['missing']+row['conflicts']]
        status='Открыто · '+', '.join(labels) if labels else 'Этапы разобраны'
        parts.append(f'<details class="block"><summary>{escape(key)} · {status}</summary>')
        for stage,rows in row['observations'].items():
            for answer in rows:
                label='Исключено' if answer.get('excluded') else 'Пробел' if 'gap' in answer else ''
                source=answer.get('at','По карте' if answer.get('mapped') else '')
                note=answer.get('note',answer.get('gap',''))
                parts.append(f'<p><b>{STAGES[stage]}</b> · №{answer["job"]} {label} '
                             f'<code>{escape(source)}</code> {escape(note)}</p>')
        parts.append('</details>')
    parts.append('<details class="block"><summary>Фоновые процессы, длительные операции и восстановление</summary>')
    for probe in result['probes']:
        answer=result['probeResults'].get(probe['key'],{})
        prior=result['unmappedEvidence'].get(probe['key'])
        if prior and prior!=answer:
            parts.append(f'<p>Вне карты · {escape(prior["key"])} · {escape(prior["at"])} '
                         f'{escape(prior["note"])}</p>')
        parts.append(f'<p>{escape(probe["key"])} · {STAGES[probe["stage"]]} · <code>{escape(probe["source"])}</code> · '
                     f'{escape(answer.get("status","Нет ответа"))} {escape(answer.get("at",""))} '
                     f'{escape(answer.get("note",""))}</p>')
    return ''.join(parts)+'</details>'


def expand_map(state):
    """Start a fresh map. Never transfer results or infer aliases from a filename."""
    from copy import deepcopy
    plan=deepcopy(state['plan'])
    require('depthPlan' in state,'Expansion needs a repository program')
    found=coverage(state)['unmappedEvidence']
    inv=plan['inventory']
    known={entry['source'] for entry in inv['entries']}
    before=len(known)
    for row in found.values():
        marker=row.get('entry',{})
        source=marker.get('at',row['at'])
        if source in known:
            continue
        known.add(source)
        key='E'+str(len(inv['entries'])+1)
        label=marker.get('name',source)
        inv['entries'].append(dict(id=key,surface='observed',label=label,source=source))
        plan['audit']['operations'].append(dict(component=source.rpartition(':')[0],
            operation='observed '+key,entries=[key],paths=[key]))
    require(len(known)>before,'No new entry locations. Check the reported aliases')
    inv['stats']['observed']=inv['stats'].get('observed',0)+len(known)-before
    plan['inventoryDigest']=discovery.fingerprint(inv)
    for op in plan['audit']['operations']:
        op.pop('observations',None)
    return plan
