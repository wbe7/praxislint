"""Evidence-backed separation of checks on a shared input. Never resolve by wording alone."""
from assessment import require, fields, array, strings, text


def comparison_checks(report):
    shared={(r['scope'],p,r['id']) for r in report['checks'] if r.get('relatedChecks')
            for p in r['paths']}
    rows=[r for r in report['checks'] if r.get('relatedChecks') or
          (r['status'] in ('PASS','FAIL') and any((r['scope'],p,r['id']) in shared for p in r['paths']))]
    checks=[{k:r[k] for k in ('key','scope','target','paths','id','source','flow','aspect') if k in r}
            for r in rows]
    return checks


def worksheet(state, report):
    require(state['status']=='stopped','Finish the program before reconciling checks')
    checks=comparison_checks(report)
    known=[g for g in state.get('guarantees',[]) if any(r['key'] in g['checks'] for r in checks)]
    return dict(**({'known':known} if known else {}),revision=report['revision'],snapshot=state['seal'],checks=checks)


def identity(group):
    return tuple(' '.join(text(group[k]).casefold().split()) for k in ('operation','stage','condition','promise'))


def bind(sheet, answer):
    """Every linked claim is from this export. Unbound conflicts stay unresolved."""
    fields(answer,'snapshot groups')
    require(answer['snapshot']==sheet['snapshot'],'Wrong reconciliation snapshot')
    allowed={r['key']:r for r in sheet['checks']}
    claimed=set()
    names=set()
    groups=array(answer['groups'])
    require(groups,'Expected at least one guarantee')
    for group in groups:
        fields(group,'operation stage condition promise source checks')
        name=identity(group)
        require(name not in names,'Combine references to the same guarantee')
        names.add(name)
        text(group['source'])
        keys=strings(group['checks'])
        require(keys and keys==group['checks'] and set(keys)<=allowed.keys()
                and not claimed.intersection(keys),'Invalid or repeated check reference')
        require(len({allowed[k]['scope'] for k in keys})==1,'Different scopes need separate guarantees')
        claimed.update(keys)
    return groups


def extend(existing, groups):
    known={identity(g):g for g in existing}
    previous={key for g in existing for key in g['checks']}
    for group in groups:
        require(not previous.intersection(group['checks']),'Old assignments cannot be overwritten')
        name=identity(group)
        if name in known:
            before=known[name]
            group=dict(group,checks=before['checks']+group['checks'],
                       source=before['source']+' · '+group['source'])
        known[name]=group
    return list(known.values())


def describe(g):
    return ' · '.join(text(g[k]) for k in ('operation','stage','condition','promise','source'))


def coverage(groups, rows):
    """The rule overview counts paths. Retain separate results for each promise."""
    by_key={r['key']:r for r in rows}
    results=[]
    for n,g in enumerate(groups):
        rules={}
        for key in g['checks']:
            row=by_key[key]
            rules.setdefault(row['id'],[]).append(dict(key=key,status=row['status'],paths=row['paths']))
        for rule,checks in rules.items():
            statuses={r['status'] for r in checks}
            results.append(dict(group=n,id=rule,checks=checks,
                                open=bool(statuses-{'PASS','FAIL','N/A'})))
    return results


def section(groups, results):
    from html import escape
    parts=['<h2 id="guarantees">Гарантии после сопоставления</h2>',
           '<p>Показаны только разобранные группы. Сверьте условия и этапы перед передачей в работу.</p>']
    for i,g in enumerate(groups):
        parts.append('<details class="block"><summary>'+escape(g['operation']+' · '+g['stage'])
                     +'</summary><p>'+escape(g['condition']+' → '+g['promise'])+'</p>'
                     +'<small>'+escape(g['source'])+'</small>')
        for result in results:
            if result['group']==i:
                outcomes=', '.join(c['key']+' '+c['status'] for c in result['checks'])
                parts.append('<p>'+escape(result['id']+' · '+outcomes)+'</p>')
        parts.append('</details>')
    return ''.join(parts)
