"""Compare scoped checks in local exports independently of the task backlog."""
from collections import Counter
from pathlib import Path
import sys

import backlog
import continuity
import flow_sources
import praxislint as pl
from assessment import array, fields, obligations, require, strings, text
from discovery import fingerprint
from revise import validate_projection

FORMAT = 'praxislint-drift-1'
DECIDED = ('PASS', 'FAIL', 'N/A')
UNRESOLVED = ('UNKNOWN', 'PARTIAL', 'NOT_CHECKED')
# Prefer the most specific blocker, independently of the order of parallel checks.
REASONS = ('identity_unknown', 'conflict', 'source_missing', 'unknown', 'not_checked', 'partial')


def configure(actions):
    from program import Once
    parser = actions.add_parser('drift', help='Compare commitments across audit exports')
    parser.add_argument('--project', type=Path, required=True, action=Once)
    parser.add_argument('--repo', action=Once,
                        help='Verify explicit project IDs and commit ancestry in this authorized local Git root')
    parser.add_argument('--previous', type=Path, action=Once,
                        help='Previous drift output or previous audit export')


def command(args):
    project = pl.strict_json(args.project.read_text(encoding='utf8'))
    previous = None
    if args.previous:
        previous = pl.strict_json(args.previous.read_text(encoding='utf8'))
        require(isinstance(previous, dict), 'Expected previous drift snapshot or report')
    report = pl.strict_json(sys.stdin.read())
    result = build(report, project, previous)
    if args.repo is not None:
        from quick import verify_revisions
        require(report.get('projectId') and (previous is None or previous.get('projectId')),
                'Git comparison requires an explicit projectId on both snapshots')
        base = result['previousRevision']
        verify_revisions(args.repo, result['revision'], base)
        # A gap can carry a reference older than the previous export. Check
        # those endpoints too, even for a sealed chain made without --repo.
        if base:
            references = {item['before']['revision'] for item in result['items'] if item['before']}
            for revision in sorted(references - {base}):
                verify_revisions(args.repo, base, revision)
    return result


def identity(project_id, subject):
    parts = [project_id, subject]
    if 'guarantee' in subject:
        # A folded legacy tuple can look exactly like a lowercase literal.
        # Separate only these keys, keeping the four fields and all other IDs.
        values = array(subject['guarantee'])
        require(len(values) == 4, 'Expected four guarantee fields')
        for value in values:
            text(value)  # Validate without stripping meaningful whitespace.
        parts.append('literal-guarantee-1')
    return 'D-' + fingerprint(parts)[:24]


def subjects(row, project_id):
    """Resolve each entry separately so a shared observation cannot mask a lost path."""
    paths = strings(row.get('paths'))
    require(paths == row['paths'], 'Noncanonical paths')
    profile = row.get('profile', {})
    require(isinstance(profile, dict), 'Expected audit profile')
    entries = array(profile.get('entries', []))
    require(all(isinstance(e, dict) for e in entries) and
            [e.get('key') for e in entries] == paths, 'Expected one profile entry per path')
    require(row.get('scope') in pl.SCOPES, 'Unknown scope')
    subject = {k: text(row.get(k)) for k in ('scope', 'target', 'id')}
    if 'aspect' in row:
        subject['aspect'] = text(row['aspect'])
    if 'guarantee' in row:
        group = row['guarantee']
        fields(group, 'operation stage condition promise source checks')
        # Within-review reconciliation deliberately groups similar wording.
        # Across revisions even a single character can select a different case.
        subject['guarantee'] = [group[k] for k in ('operation', 'stage', 'condition', 'promise')]
    for entry in entries or [None]:
        obj = dict(subject)
        if entry:
            obj['entry'] = continuity.entry_address(entry)
        yield identity(project_id, obj), obj, entry and entry['key']


def evidence(row):
    rule = text(row.get('id'))
    require(rule == row['id'], 'Noncanonical rule ID')
    status = row.get('status')
    require(status in DECIDED + UNRESOLVED, 'Unknown check status')
    level = row.get('level')
    require(level in (*pl.LEVELS, 'na', 'unknown', 'project'), 'Unknown rule level')
    result = dict(key=text(row.get('key')), status=status, level=level, source=row.get('source'))
    for field in ('nextCheck', 'verification', 'exclusion', 'profileSource'):
        if field in row:
            result[field] = text(row[field])
    if 'obligation' in row:
        obligations([row['obligation']], [row['id']])
        result['obligation'] = row['obligation']
    if 'basis' in row:
        fields(row['basis'], 'promise at')
        text(row['basis']['promise'])
        text(row['basis']['at'])
        result['basis'] = row['basis']
    require((level == 'project') == rule.startswith('project/'), 'Invalid contract level')
    if level == 'project':
        require('obligation' not in row and ('basis' in row or status in UNRESOLVED),
                'Expected project contract')
    else:
        require('basis' not in row, 'Unexpected contract basis')
    return result


def uncertainty(row, observation):
    """No comparison can upgrade a contested check or a missing source."""
    status, level = observation['status'], observation['level']
    if status == 'NOT_CHECKED':
        return 'not_checked'
    sources = [observation['source']]
    if isinstance(row.get('guarantee'), dict):
        sources.append(row['guarantee'].get('source'))
    for source in sources:
        require(source is None or isinstance(source, str), 'Invalid source')
        if not source or not source.strip():
            return 'source_missing'
    if (row.get('decision', '') not in ('', 'confirmed') or 'heldBy' in row or
            (row.get('decision') == 'confirmed' and not row.get('verification')) or
            (row.get('challenge') and row.get('decision') != 'confirmed')):
        return 'unknown'
    if row.get('challenge'):
        quality = row.get('quality')
        if not isinstance(quality, dict) or not all(quality.get(k) is True for k in backlog.QUALITY.split()):
            return 'unknown'
    if status in UNRESOLVED:
        return status.lower()
    if status == 'N/A':
        if level != 'na' and ('exclusion' not in row or 'obligation' in row):
            return 'unknown'
    elif level in ('na', 'unknown') or (status == 'FAIL' and level == 'may'):
        return 'unknown'


def snapshot(report, project_id, ambiguous=None):
    require(isinstance(report, dict) and report.get('format', 'praxislint-report-1') ==
            'praxislint-report-1', 'Expected audit or program export')
    require(report.get('projectId') in (None, project_id), 'Wrong project')
    validate_projection(report)
    if ambiguous is None:
        ambiguous = continuity.ambiguities(report)
    revision, digest = text(report.get('revision')), text(report.get('digest'))
    scenario = report.get('scenarioCoverage', {})
    require(isinstance(scenario, dict), 'Invalid scenario coverage')
    missing = {ref for refs in flow_sources.affected(scenario).values() for ref in refs}
    records, seen, decisions = {}, set(), {}
    for row in array(report.get('checks')):
        require(isinstance(row, dict), 'Expected check')
        observation = evidence(row)
        require(observation['key'] not in seen, 'Repeated check reference')
        seen.add(observation['key'])
        reason = uncertainty(row, observation)
        if observation['key'] in missing:
            reason = 'source_missing'
        for key, obj, path in subjects(row, project_id):
            record = records.setdefault(key, dict(subject=obj, revision=revision, digest=digest,
                                                   evidence=[], status=observation['status']))
            proofs = record['evidence']
            # Program projects a disagreement to two UNKNOWN questions.
            # A plain data gap next to one decision is not a disagreement.
            conflict = (row.get('reportedStatus') in DECIDED and row.get('decision') == 'disputed'
                        and (row.get('relatedChecks') or row.get('applicabilitySources')))
            if observation['status'] in DECIDED:
                prior = decisions.setdefault(key, observation)
                conflict = conflict or any(prior.get(k) != observation.get(k)
                                           for k in ('status', 'level', 'basis', 'obligation'))
            if path and (not obj['entry']['component'] or fingerprint(obj['entry']) in ambiguous
                         or (proofs and proofs[0].get('path') != path)):
                cause = 'identity_unknown'
            else:
                cause = 'conflict' if conflict else reason
            if cause:
                record['reason'] = min(cause, record.get('reason', cause), key=REASONS.index)
            proofs.append(dict(observation, path=path))
    for record in records.values():
        record['evidence'].sort(key=lambda p: (p['key'], p['path']))
        if 'reason' in record:
            record['status'] = {'not_checked': 'NOT_CHECKED', 'partial': 'PARTIAL'}.get(
                record['reason'], 'UNKNOWN')
    return revision, digest, records


def validate_record(record, key, project_id):
    fields(record, 'subject revision digest evidence status', 'reason')
    subject = record['subject']
    require(isinstance(subject, dict), 'Drift subject mismatch')
    if identity(project_id, subject) != key:
        if 'guarantee' in subject and key == 'D-' + fingerprint([project_id, subject])[:24]:
            raise ValueError('Legacy Drift lost exact guarantee text. Rebuild Drift from the original '
                             'report exports in order, or recheck and start a new baseline.')
        raise ValueError('Drift subject mismatch')
    text(record['revision'])
    text(record['digest'])
    status = record['status']
    require(status in DECIDED + UNRESOLVED, 'Unknown drift result')
    proofs = array(record['evidence'])
    require(all(isinstance(p, dict) and p.get('status') in DECIDED + UNRESOLVED and
                ('priorReason' not in p or (status in UNRESOLVED and p['priorReason'] in REASONS))
                for p in proofs), 'Invalid drift evidence. Rebuild from the original reports')
    if status in DECIDED:
        require(proofs and 'reason' not in record, 'Missing drift evidence')
        for proof in proofs:
            require(proof['status'] == status, 'Conflicting drift evidence')
            text(proof.get('level'))
            text(proof.get('source'))


def comparable(left, right):
    return left['revision'] == right['revision'] and left['digest'] == right['digest']


def assertions(record):
    return {p['status'] for p in record['evidence'] if p['status'] in DECIDED}


def same_revision_conflict(before, current):
    """A gap can prevent a verdict without erasing a contrary assertion."""
    if not before or not comparable(before, current):
        return False
    if current.get('reason') == 'conflict':
        return True
    answers = assertions(current)
    if not answers:
        return False
    return (before.get('reason') == 'conflict' or len(assertions(before) | answers) > 1
            or any(p.get('priorReason') == 'conflict' for p in before['evidence']))


def continue_review(earlier, current):
    """Keep contrary claims on a later revision separate from the older reference."""
    if not comparable(earlier, current) or current.get('reason') == 'identity_unknown':
        return current
    if same_revision_conflict(earlier, current):
        current = dict(current, status='UNKNOWN', reason='conflict')
    elif assertions(current):
        return current
    # Only carry substantive answers or a projected conflict (two UNKNOWNs).
    # Mark them so even a skipped check still shows exactly what was seen now.
    seen = {fingerprint(p) for p in current['evidence']}
    proofs = list(current['evidence'])
    earlier_reason = earlier.get('reason', earlier['status'].lower())
    for proof in earlier['evidence']:
        reason = proof.get('priorReason', earlier_reason)
        if proof['status'] not in DECIDED and reason != 'conflict':
            continue
        token = fingerprint({k:v for k,v in proof.items() if k != 'priorReason'})
        if token not in seen or (reason == 'conflict' and current['reason'] != 'conflict'):
            proofs.append(dict(proof, priorReason=reason))
            seen.add(token)
    return dict(current, evidence=proofs)


def history(previous, project_id):
    """Recover the reference and any open review on a different revision or catalog."""
    if previous is None:
        return None, {}, {}
    require(isinstance(previous, dict), 'Expected previous snapshot')
    if previous.get('format') != FORMAT:
        revision, _, records = snapshot(previous, project_id)
        return revision, records, {}
    fields(previous, 'format projectId revision previousRevision digest counts items seal', 'ambiguousEntries')
    require(previous['projectId'] == project_id, 'Wrong project')
    require(previous['seal'] == fingerprint({k:v for k,v in previous.items() if k != 'seal'}),
            'Drift snapshot changed. Rebuild from the original reports')
    records, pending = {}, {}
    for item in array(previous['items']):
        fields(item, 'key transition before current')
        key = text(item['key'])
        require(key not in records, 'Duplicate drift key')
        current, before = item['current'], item['before']
        validate_record(current, key, project_id)
        require(current['revision'] == previous['revision'] and current['digest'] == previous['digest'],
                'Wrong drift revision or policy')
        if before is not None:
            validate_record(before, key, project_id)
        # Recheck the evidence even in sealed snapshots from older writers.
        # Check keys are local to an export, so only deduplicate identical proofs.
        if current.get('reason') == 'identity_unknown':
            records[key] = current
        elif same_revision_conflict(before, current):
            proofs = {fingerprint(p): p for p in before['evidence'] + current['evidence']}
            records[key] = dict(current, status='UNKNOWN', reason='conflict', evidence=list(proofs.values()))
        elif before and current['status'] == 'NOT_CHECKED' and not current['evidence']:
            # A generated omission has no observation to replace even an open question.
            records[key] = before
        elif current['status'] in UNRESOLVED and before and (
                before['status'] in DECIDED or before.get('reason') in ('identity_unknown', 'conflict') or
                (comparable(before, current) and assertions(before))):
            records[key] = before
            if not comparable(before, current) and current['evidence']:
                pending[key] = current
        else:
            records[key] = current
    return text(previous['revision']), records, pending


def policy(record):
    proof = record['evidence'][0]
    return (record['digest'], proof['level'], proof.get('basis'), proof.get('obligation'))


def transition(before, current):
    if current.get('reason') in ('identity_unknown', 'conflict'):
        return current['reason']
    if same_revision_conflict(before, current):
        return 'same_revision_conflict'
    if 'reason' in current:
        return current['reason']
    if not before:
        return 'new'
    old, new = before['status'], current['status']
    if before['digest'] != current['digest']:
        return 'policy_changed'
    if old in UNRESOLVED:
        return 'first_decision'
    if old == 'N/A':
        return 'still_excluded' if new == 'N/A' else 'now_applicable'
    if new == 'N/A':
        return 'no_longer_applicable'
    if policy(before) != policy(current):
        return 'policy_changed'
    if old == 'PASS':
        return 'preserved' if new == 'PASS' else 'regression'
    return 'now_passing' if new == 'PASS' else 'still_failing'


def build(report, project, previous=None):
    """Project an export as a comparison. No task state changes here."""
    backlog.validate_project(project)
    project_id = project['id']
    previous_revision, old, pending = history(previous, project_id)
    require(isinstance(report, dict), 'Expected audit or program export')
    ambiguous = continuity.ambiguities(report)
    if previous:
        ambiguous.update(strings(previous.get('ambiguousEntries', [])))
    # Before this field existed the collision was recorded only as a reason.
    ambiguous.update(fingerprint(r['subject']['entry']) for r in old.values()
                     if r.get('reason') == 'identity_unknown' and 'entry' in r['subject'])
    revision, digest, new = snapshot(report, project_id, ambiguous)
    items = []
    for key in sorted(old.keys() | new.keys()):
        before, current = old.get(key), new.get(key)
        if current is None:
            current = dict(subject=before['subject'], revision=revision, digest=digest,
                           evidence=[], status='NOT_CHECKED', reason='not_checked')
        if key in pending:
            current = continue_review(pending[key], current)
        items.append(dict(key=key, transition=transition(before, current),
                          before=before, current=current))
    result = dict(format=FORMAT, projectId=project_id, previousRevision=previous_revision,
                  revision=revision, digest=digest, items=items,
                  counts=dict(Counter(item['transition'] for item in items)))
    if ambiguous:
        result['ambiguousEntries'] = sorted(ambiguous)
    return dict(result, seal=fingerprint(result))
