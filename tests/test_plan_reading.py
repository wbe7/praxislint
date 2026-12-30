"""Read the same synthetic choices in the compact and detailed views."""
from copy import deepcopy
import re
import unittest

import audit_view
import backlog
import brief
import flows
import roadmap
from program import program
from test_backlog import decision, project, report, risk
from test_program import answer
from test_waves import plan


def healthy():
    state = program(plan(1), width=8, project=project())
    while state['jobs']:
        replies = [answer(j) for j in state['jobs']]
        for reply in replies:
            for subject in reply.get('subjects', []):
                for row in subject['checks']:
                    row['source'] = 'units.py:8'
        state = program(state, replies)
    return state


def notes(revision):
    return dict(format=brief.NOTES, revision=revision, lang='ru', tasks=[], risks=[],
                scope='Перевод единиц в одной сборке', limits='Без истории обновлений клиентов.',
                tldr='Неверная единица даёт явную ошибку. Тихой подмены нет в проверенной ветви.',
                first='Сохранить явный отказ при неизвестной единице.',
                keep=['units.py:8 · ветвь проверена по коду, уверенность за пределами снимка ограничена.'],
                areas={'DEV': 'Явный отказ для неверной единицы · units.py:8'},
                gaps=['Сверить расписание выпусков с владельцем клиента в releases.md.'],
                roadmap=dict(next=[], later=[dict(action='Выделить сервис',
                    reason='Отдельный процесс добавит сетевой отказ без пользы для одной сборки.',
                    source='build.md:3', trigger='Появится клиент с независимым выпуском.')]))


def cases(failure=False):
    spec = plan(1)
    flow = dict(id='scale', name='Выдать результат измерения', paths=['E1'],
                effect='Одно показание', source='wire.md:3', risk='medium', reason='Повтор',
                stages=[dict(name='Разбор', source='units.py:7'), dict(name='Ответ', source='wire.py:9')],
                traits=['retry', 'remote'])
    state = program(spec, width=8, flows=flows.compile_map(spec, [flow]))
    job = next(j for j in state['jobs'] if j['intent']=='scenario')
    reply = answer(job)
    if failure:
        reply['subjects'][0]['checks'][0].update(status='FAIL', category='risk', priority='P1',
            cause='Lost unit', consequence='Wrong scale', fix='Reject unknown unit', acceptance='No implicit conversion')
    reply['results'] = [dict(case=c['id'], source='units.py:8', fault='Lost receipt', persisted='Reading',
                             observed='No receipt', recovery='Read the sample again',
                             counterexample='Known unit', checks=[dict(path='E1', id='DEV-001')])
                        for c in job['scenarios']]
    reply['results'][-1] = dict(case=job['scenarios'][-1]['id'], source='wire.md:3', nextCheck='Read timeout trace')
    state = program(state, [reply])
    while state['jobs']:
        replies = []
        for j in state['jobs']:
            entry = answer(j)
            if j['role']=='trace':
                entry['subjects'] = []
            replies.append(entry)
        state = program(state, replies)
    return state


def choices():
    checked = risk(challenge=True, decision='confirmed', verification='units_test.py:4',
                   counterexample='Known unit', cause='Implicit conversion', consequence='Wrong scale',
                   fix='Reject unsupported units', acceptance='Reject an unknown unit', source='units.py:8',
                   quality=dict(supported=True, priority=True, minimal=True, testable=True, rule=True))
    held = risk(key='F2.3', id='TST-003', priority='P1', decision='confirmed',
                verification='wire_test.py:7', cause='Timeout', source='wire.py:9',
                consequence='No reading', fix='Add retry', acceptance='Receive the sample')
    return report(checked, held)


def context():
    return project(stage='pilot', constraints=['One maintenance window'], evidence=['schedule.md:5'],
                   initiatives=[dict(key='I-cache', title='Cache readings', cause='Repeated conversion',
                       consequence='Extra work', source='meter.md:3', fix='Reuse one conversion',
                       acceptance='Same readings')])


def advice(board, verify_first=False):
    request = roadmap.assignment(board)
    steps = []
    order = ['verify', 'propose', 'evaluate'] if verify_first else ['propose', 'verify', 'evaluate']
    for kind in order:
        for choice in request['choices']:
            if choice['purpose'] != kind:
                continue
            step = dict(key=choice['key'], timing='next' if steps else 'first', source='schedule.md:5')
            if kind == 'verify':
                step.update(action='Сверить потерю ответа с журналом измерений',
                            reason='Успеть до ротации журнала' if verify_first else 'Журнал хранится до конца пилота')
            elif kind == 'propose':
                step.update(action='Обсудить явный отказ для неизвестной единицы',
                            reason='Дешевле отклонить ввод, чем пересчитывать архив', cost='Проверка таблицы единиц')
            else:
                step.update(timing='later', action='Оценить кэш', reason='Нет замеров повторной нагрузки',
                            trigger='Профиль покажет повторный расчёт на критическом пути', fallback='Сохранить прямой расчёт')
                step['after'] = [earlier['key'] for earlier in steps]
            steps.append(step)
    return dict(token=request['token'], steps=steps)


class PlanReading(unittest.TestCase):
    def test_keep_without_work_or_consent(self):
        result = program(healthy(), report=True)
        for lang, signal in [('ru', 'Сигнал автора'), ('en', 'Suggested trigger')]:
            data = brief.build(dict(notes(result['revision']), lang=lang), result, project())
            original = deepcopy(data)
            board = data['backlog']
            self.assertFalse(board['items'] or data['tasks'])
            for top in (brief.html(data).split('</section>')[0], brief.markdown(data).split('## ', 2)[1]):
                for part in [signal, 'units.py:8', 'build.md:3', 'независимым выпуском', 'INCOMPLETE']:
                    self.assertTrue(part in top, part)
            self.assertEqual(data, original)
        empty = roadmap.apply(board, advice(board))
        self.assertEqual(empty['steps'], [])
        self.assertIn('Brief', dict(roadmap.rows(empty))['Первое действие'])
        unanswered = backlog.build(program(cases(), report=True), project())
        plan = roadmap.apply(unanswered, advice(unanswered))
        for render in (backlog.brief, backlog.markdown, backlog.html):
            self.assertIn('Read timeout trace', render(unanswered, plan=plan))

    def test_context_changes_sequence_only_on_new_advice(self):
        pilot = backlog.build(choices(), context())
        urgent = backlog.build(choices(), dict(context(), constraints=['Logs expire today']))
        before = advice(pilot)
        with self.assertRaisesRegex(ValueError, 'Changed backlog'):
            roadmap.apply(urgent, before)
        stable = backlog.build(choices(), dict(context(), asOf='2027-02-02'))
        with self.assertRaisesRegex(ValueError, 'Changed backlog'):
            roadmap.apply(stable, before)
        self.assertEqual(before['steps'], advice(stable)['steps'])
        for board, verify_first, priority in [(pilot, False, 'P2'), (urgent, True, 'P1'), (stable, False, 'P2')]:
            original = deepcopy(board)
            plan = roadmap.apply(board, advice(board, verify_first))
            self.assertEqual(plan['backlog'], original)
            self.assertEqual(plan['steps'][2]['after'], [step['key'] for step in plan['steps'][:2]])
            for render in (backlog.html, backlog.brief, backlog.markdown):
                page = render(board, plan=plan)
                lead = page.split('</header>')[0].split('2 · Следом')[0]
                self.assertTrue(priority in lead)
                self.assertTrue(plan['steps'][0]['action'] in lead)
                self.assertTrue('No reading' in lead if verify_first else 'Wrong scale' in lead)
                self.assertTrue('Не готова к передаче' in lead if verify_first else 'на согласование' in lead)
                for word in ['Сигнал автора', 'Зависит от', 'Нет полной независимой проверки качества']:
                    self.assertTrue(word in page, word)
            self.assertEqual(board, original)

    def test_same_key_owner_hold_and_due_review(self):
        held = next(i for i in backlog.build(choices(), context())['items'] if i['priority']=='P1')
        owner = decision(held, status='accepted', due='2027-02-11')
        for date, purpose in [('2027-02-01', 'verify'), ('2027-03-01', 'reconsider')]:
            board = backlog.build(choices(), dict(context(), asOf=date, decisions=[owner]))
            job = roadmap.assignment(board)
            original = deepcopy(board)
            steps = [dict(key=c['key'], timing='first' if i==0 else 'next', action='Check evidence',
                          reason='Before rotation', source='schedule.md:5') for i,c in enumerate(job['choices'])]
            plan = roadmap.apply(board, dict(token=job['token'], steps=steps))
            self.assertEqual(plan['steps'][0]['purpose'], purpose)
            lead = backlog.html(board, plan=plan).split('</header>')[0]
            self.assertTrue('Не готова к передаче' in lead)
            self.assertEqual('Согласованный срок' in lead, purpose=='verify')
            self.assertEqual('Прежнее решение на пересмотре' in lead, purpose=='reconsider')
            self.assertEqual(board, original)

    def test_only_retained_decision_is_not_a_suggested_trigger(self):
        board = backlog.build(report(), context())
        item, = board['items']
        owner = decision(item, status='deferred', triggers=['New client'], review='2027-03-04')
        retained = backlog.build(report(), dict(context(), decisions=[owner]))
        plan = roadmap.apply(retained, advice(retained))
        self.assertEqual(plan['steps'], [])
        for render in (backlog.html, backlog.markdown, backlog.brief):
            page = render(retained, plan=plan)
            lead = page.split('</header>')[0]
            for part in ('Условие владельца', 'New client', '2027-03-04', 'I-cache'):
                self.assertTrue(part in lead, part)
            self.assertNotIn('Сигнал автора', lead)
            self.assertEqual(page.count('Сохранено решение'), 1)

    def test_one_reference_does_not_decide_each_branch(self):
        for failure, status in [(False, 'PASS'), (True, 'FAIL')]:
            result = program(cases(failure), report=True)
            original = deepcopy(result)
            rows = result['scenarioCoverage']['results']
            self.assertEqual(rows[0]['refs'], rows[1]['refs'])
            self.assertEqual(len(rows[0]['refs']), 1)
            self.assertEqual([r['status'] for r in rows], [status, status, 'UNKNOWN'])
            page = audit_view.render(result)
            labels = re.findall('<details class="row"><summary>(.*?)</summary>', page)
            for label in labels[:2]:
                self.assertIn('Связанные проверки · '+status, label)
                self.assertIn('исход ветви сверяйте отдельно', label)
            self.assertIn('нет данных', labels[2])
            self.assertIn('Read timeout trace', page)
            for lang, marker in [('ru', 'Открыто вопросов по сценариям'), ('en', 'Open scenario questions')]:
                memo = dict(notes(result['revision']), lang=lang, keep=[], tldr='Check missing receipt',
                            first='Read timeout trace', roadmap=dict(next=[], later=[]))
                data = brief.build(memo, result)
                self.assertIn(marker+' 1 / 3', brief.markdown(data).split('## ', 2)[1])
                self.assertIn(marker+' 1 / 3', brief.html(data).split('</section>')[0])
            self.assertEqual(result, original)

    def test_groups_are_not_work_orders(self):
        from test_decision_summary import products
        result, raw, config = products()
        page = audit_view.render(result)
        self.assertTrue('7</b>Группы наблюдений' in page)
        self.assertNotIn('Задач и предложений', page)
        self.assertEqual(len(backlog.build(result, config, raw)['items']), 3)
