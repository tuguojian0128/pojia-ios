"""Behavioral regression tests. All writes stay in temporary client fixtures."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
_session = tempfile.TemporaryDirectory(prefix="pojia-import-")
os.environ['POJIA_HOME'] = _session.name
import pojia_engine as engine
from pojia_library import Library, digest, SCHEMA
from pojia_workspace import Workspace, sha, redacted, marked


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pojia-integration-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.ws = Workspace(engine, home=self.base / "home", fixture=self.base / "clients")
        self.lib = self.ws.library
        for c in self.ws.clients:
            self.ws.root(c['key']).mkdir(parents=True)

    def phrase(self, **kw):
        return self.lib.save(dict(kind='phrase', name='测试词条', body='正文', **kw))

    def test_seed_categories_and_combined_search(self):
        self.assertEqual(len(self.lib.list()), 39)
        self.assertTrue(self.lib.list(query='测试 边界'))
        self.assertTrue(all(r['kind'] == 'term' for r in self.lib.list(kind='term')))
        self.assertFalse(self.lib.list(query='不存在的一串内容'))

    def test_automatic_path_manual_override_and_reset_persist(self):
        automatic = self.base/'default-client'
        custom = self.base/'custom directory'
        automatic.mkdir(); custom.mkdir()
        home = self.base/'path-settings'
        with patch.object(engine, 'client_root', return_value=automatic):
            workspace = Workspace(engine, home=home)
            self.assertEqual(workspace.root('workbuddy'), automatic)
            workspace.configure('workbuddy', root=str(custom))
            reopened = Workspace(engine, home=home)
            self.assertEqual(reopened.root('workbuddy'), custom)
            self.assertEqual(reopened.automatic_root('workbuddy'), automatic)
            reopened.configure('workbuddy', root='')
            reset = Workspace(engine, home=home)
            self.assertEqual(reset.root('workbuddy'), automatic)
            self.assertEqual(reset.settings['clients']['workbuddy']['root'], '')
            self.assertEqual(workspace.root('claude'), automatic)

    def test_automatic_path_respects_client_environment(self):
        workspace = Workspace(engine, home=self.base/'env-settings')
        codex, dsh = self.base/'codex-env', self.base/'dsh-env'
        with patch.dict(os.environ, {'CODEX_HOME':str(codex), 'DSH_HOME':str(dsh)}):
            self.assertEqual(workspace.root('codex'), codex)
            self.assertEqual(workspace.root('dsh'), dsh)
            workspace.configure('codex', root=str(self.base/'override'))
            self.assertEqual(workspace.root('codex'), self.base/'override')
            self.assertEqual(workspace.automatic_root('codex'), codex)

    def test_edit_history_preserves_source_and_can_restore(self):
        r = self.lib.get('builtin.task'); original = dict(r)
        r['body'] = '我的修改'; self.lib.save(r)
        history = self.lib.history(r['id'])
        self.assertEqual(history[0]['record']['body'], original['body'])
        self.lib.save(history[0]['record'])
        self.assertEqual(self.lib.get(r['id'])['body'], original['body'])

    def test_import_text_and_bom(self):
        p = self.base / '术语.md'; p.write_text('\ufeff这是词汇表\n', encoding='utf-8')
        r = self.lib.import_file(p)[0]
        self.assertEqual(r['body'], '这是词汇表\n')
        self.assertEqual(r['source'], '术语.md')

    def test_composition_order_variables_and_duplicate_dependencies(self):
        a = self.phrase(id='one', variables={'称呼': '默认'})
        b = self.lib.save(dict(kind='phrase', name='后续', body='你好，{{称呼}}'))
        p = self.lib.save(dict(kind='preset', name='组合', body='结束', items=[a['id'], b['id'], a['id']],
                               variables={'称呼': '老板'}))
        out = self.lib.compose(p['id'])
        self.assertEqual(out['text'].count('## 测试词条'), 1)
        self.assertLess(out['text'].index('正文'), out['text'].index('你好'))
        self.assertIn('你好，老板', out['text'])
        self.assertIn('你好，用户', self.lib.compose(p['id'], {'称呼': '用户'})['text'])

    def test_missing_variable_and_client_scope_stop_compilation(self):
        r = self.lib.save(dict(kind='phrase', name='上下文', body='{{项目}}', clients=['claude']))
        with self.assertRaisesRegex(ValueError, '变量'):
            self.lib.compose(r['id'])
        with self.assertRaisesRegex(ValueError, '不适用于'):
            self.lib.compose(r['id'], {'项目': '测试'}, 'codex')

    def test_cycles_and_missing_dependency_do_not_disappear(self):
        p = self.lib.save(dict(id='p', kind='preset', name='p', body='', items=['p']))
        with self.assertRaisesRegex(ValueError, '循环'):
            self.lib.compose(p['id'])
        p['items'] = ['missing']; self.lib.save(p)
        with self.assertRaisesRegex(ValueError, '不存在'):
            self.lib.compose('p')

    def test_export_roundtrip_rewrites_colliding_ids_and_dependencies(self):
        p = self.base / 'pack.json'
        self.lib.export_file(p, ['preset.engineering'])
        records = self.lib.import_file(p)
        self.assertEqual(len(records), 9)
        self.assertNotEqual(records[-1]['id'], 'preset.engineering')
        self.assertEqual(self.lib.compose(records[-1]['id'])['text'], self.lib.compose('preset.engineering')['text'])
        self.assertTrue(all(r['source'] == '志鹏破甲器原创词库' for r in records))

    def test_tampered_pack_is_atomic(self):
        p = self.base / 'pack.json'; self.lib.export_file(p, ['preset.engineering'])
        pack = json.loads(p.read_text()); pack['records'][-1]['body'] = '篡改'
        p.write_text(json.dumps(pack)); before = len(self.lib.list())
        with self.assertRaisesRegex(ValueError, '校验失败'):
            self.lib.import_file(p)
        self.assertEqual(len(self.lib.list()), before)

    def test_delete_referenced_phrase_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '引用'):
            self.lib.delete('builtin.task')

    def test_legacy_resources_searchable_and_readonly(self):
        resources = self.lib.list(resources=True, kind='resource')
        self.assertGreater(len(resources), 400)
        self.assertTrue(resources[0]['source'].startswith('550550123/'))
        with self.assertRaisesRegex(ValueError, '只读'):
            self.lib.save(resources[0])

    def test_preview_then_apply_preserves_original_and_modes(self):
        p = self.ws.root('claude') / 'CLAUDE.md'; p.write_bytes(b'USER ORIGINAL\n'); p.chmod(0o640)
        self.ws.configure('claude', preset='preset.engineering')
        changes = self.ws.plan('claude')
        self.assertEqual(p.read_bytes(), b'USER ORIGINAL\n')
        self.assertIn('USER ORIGINAL', self.ws.preview(changes))
        result = self.ws.apply(changes)
        self.assertTrue(self.ws.inspect('claude')['written'])
        self.assertIn('USER ORIGINAL', p.read_text())
        self.assertEqual(p.stat().st_mode & 0o777, 0o640)
        self.ws.restore(result['id'])
        self.assertEqual(p.read_bytes(), b'USER ORIGINAL\n')

    def test_same_preset_install_is_idempotent(self):
        self.ws.configure('claude', preset='preset.engineering')
        self.ws.apply(self.ws.plan('claude'))
        r = self.ws.apply(self.ws.plan('claude'))
        self.assertEqual(r['changed'], 0)
        self.assertEqual(len(self.ws.ledger()), 1)

    def test_restore_does_not_overwrite_later_manual_edit(self):
        self.ws.configure('codex', preset='preset.debug')
        batch = self.ws.apply(self.ws.plan('codex'))
        p = self.ws.root('codex') / 'AGENTS.md'
        p.write_text(p.read_text() + '\n我后来添加的说明')
        current = p.read_bytes()
        with self.assertRaisesRegex(ValueError, '发生修改'):
            self.ws.restore(batch['id'])
        self.assertEqual(p.read_bytes(), current)

    def test_bad_backup_prevents_partial_restore(self):
        root = self.ws.root('claude')
        for name in ['a', 'b']:
            (root / name).write_bytes(b'original')
        batch = self.ws.apply([self.ws.change('claude', n, b'new') for n in ['a', 'b']])
        (self.ws.transactions / batch['id'] / '1.bak').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, '损坏'):
            self.ws.restore(batch['id'])
        self.assertEqual((root / 'a').read_bytes(), b'new')
        self.assertEqual((root / 'b').read_bytes(), b'new')

    def test_stale_preview_rejected_without_writing(self):
        p = self.ws.root('claude') / 'a'; p.write_bytes(b'old')
        plan = [self.ws.change('claude', 'a', b'new')]
        p.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, '已变化'):
            self.ws.apply(plan)
        self.assertEqual(p.read_bytes(), b'other')

    def test_failed_second_write_rolls_back_first(self):
        import pojia_workspace as module
        original = module.atomic
        root = self.ws.root('claude')
        (root / 'a').write_bytes(b'old')
        def fail(path, data, mode=None):
            if Path(path) == root / 'b':
                raise OSError('模拟磁盘写入失败')
            return original(path, data, mode)
        with patch.object(module, 'atomic', side_effect=fail):
            with self.assertRaisesRegex(ValueError, '回滚'):
                self.ws.apply([self.ws.change('claude', 'a', b'new'), self.ws.change('claude', 'b', b'new')])
        self.assertEqual((root / 'a').read_bytes(), b'old')
        self.assertFalse((root / 'b').exists())
        self.assertEqual(self.ws.ledger()[0]['status'], 'rolled-back')

    def test_multiple_revisions_restore_in_order(self):
        self.ws.configure('claude', preset='preset.debug')
        first = self.ws.apply(self.ws.plan('claude'))
        self.ws.configure('claude', preset='preset.documentation')
        second = self.ws.apply(self.ws.plan('claude'))
        self.assertEqual(self.ws.ledger()[0]['id'], second['id'])
        with self.assertRaisesRegex(ValueError, '修改'):
            self.ws.restore(first['id'])
        self.ws.restore_client('claude')
        self.assertFalse((self.ws.root('claude') / 'CLAUDE.md').exists())

    def test_target_traversal_and_symlink_cannot_escape(self):
        with self.assertRaisesRegex(ValueError, '超出'):
            self.ws.change('claude', '../outside', b'x')
        outside = self.base / 'external'; outside.write_bytes(b'original')
        (self.ws.root('claude') / 'link').symlink_to(outside)
        with self.assertRaisesRegex(ValueError, '符号链接'):
            self.ws.change('claude', 'link', b'x')
        self.assertEqual(outside.read_bytes(), b'original')

    def test_all_extra_client_adapters_install_and_restore(self):
        for key in ['cursor', 'opencode', 'qwen', 'cline', 'copilot']:
            with self.subTest(client=key):
                self.ws.configure(key, preset='preset.engineering')
                plan = self.ws.plan(key)
                batch = self.ws.apply(plan)
                self.assertTrue(self.ws.inspect(key)['written'])
                self.ws.restore(batch['id'])
                self.assertIsNone(Path(plan[0]['path']).read_bytes() if Path(plan[0]['path']).is_file() else None)

    def test_original_nine_resource_plans_reversible(self):
        for c in self.ws.clients[:9]:
            with self.subTest(client=c['key']):
                plan = self.ws.plan(c['key'])
                self.assertTrue(plan)
                batch = self.ws.apply(plan)
                self.assertTrue(self.ws.inspect(c['key'])['written'])
                self.ws.restore(batch['id'])
                self.assertTrue(all(not Path(x['path']).exists() for x in plan))

    def test_mcp_merge_retains_existing_fields_and_rollback(self):
        p = self.ws.root('gemini') / 'settings.json'
        old = {'theme': 'dark', 'mcpServers': {'existing': {'command': 'old', 'env': {'KEY': 'private'}}}}
        p.write_text(json.dumps(old))
        plan = self.ws.mcp_plan('gemini', json.dumps({'mcpServers': {'new': {'command': 'node', 'args': ['server.js']}}}))
        result = self.ws.apply(plan)
        data = json.loads(p.read_text())
        self.assertEqual(data['theme'], 'dark')
        self.assertEqual(data['mcpServers']['existing'], old['mcpServers']['existing'])
        self.assertIn('new', data['mcpServers'])
        self.ws.restore(result['id']); self.assertEqual(json.loads(p.read_text()), old)

    def test_claude_mcp_user_config_is_sibling_of_dot_claude(self):
        plan = self.ws.mcp_plan('claude', '{"mcpServers":{"test":{"command":"node"}}}')
        self.assertEqual(Path(plan[0]['path']), self.ws.root('claude').parent / '.claude.json')

    def test_bad_mcp_json_never_replaces_settings(self):
        p = self.ws.root('gemini') / 'settings.json'; p.write_text('{bad json')
        with self.assertRaises(ValueError):
            self.ws.mcp_plan('gemini', '{"mcpServers":{"test":{}}}')
        self.assertEqual(p.read_text(), '{bad json')

    def test_skill_import_and_sync_no_script_execution(self):
        folder = self.base / 'my-skill'; folder.mkdir()
        (folder / 'SKILL.md').write_text('---\nname: my-skill\n---\n工作流说明')
        (folder / 'script.py').write_text('raise Exception("must not execute")')
        target = self.ws.import_skill(folder)
        skill = next(x for x in self.ws.skills() if x['path'] == str(target))
        batch = self.ws.apply(self.ws.skill_plan('claude', skill))
        self.assertEqual((self.ws.root('claude') / 'skills' / target.name / 'script.py').read_text(), 'raise Exception("must not execute")')
        self.ws.restore(batch['id'])

    def test_diagnostics_hide_secrets_and_never_claim_loaded(self):
        data = redacted({'token': 'private', 'headers': {'Authorization': 'private'}, 'text': 'Bearer abc123'})
        self.assertNotIn('private', json.dumps(data))
        self.assertNotIn('abc123', json.dumps(data))
        info = self.ws.inspect('codex')
        self.assertIn('未知', info['loaded'])
        self.assertIn('未进行', info['tested'])

    def test_broken_markers_do_not_append_second_block(self):
        with self.assertRaisesRegex(ValueError, '标记'):
            marked('<!-- ZHIPENG:PRESET:BEGIN -->\nbroken', 'new')

    def test_deleted_word_can_be_recovered_from_trash(self):
        r = self.phrase()
        self.lib.delete(r['id'])
        self.assertEqual(self.lib.trash()[0]['id'], r['id'])
        self.lib.save(self.lib.trash()[0])
        self.assertEqual(self.lib.get(r['id'])['body'], r['body'])
        self.assertEqual(self.lib.trash(), [])

    def test_cursor_frontmatter_is_first_in_file(self):
        self.ws.configure('cursor', preset='preset.debug')
        self.assertTrue(self.ws.plan('cursor')[0]['content'].startswith(b'---\n'))

    def test_loading_evidence_rejects_assistant_echo_and_invalidates_edits(self):
        self.ws.configure('codex', preset='preset.debug')
        self.ws.apply(self.ws.plan('codex'))
        body = self.lib.compose('preset.debug')['text']
        p = self.base / 'session.jsonl'
        p.write_text(json.dumps({'type':'response_item','payload':{'role':'assistant','instructions':body}}))
        with self.assertRaisesRegex(ValueError, '未在'):
            self.ws.verify_loading('codex', p)
        p.write_text(json.dumps({'type':'turn_context','payload':{'user_instructions':body}}))
        self.ws.verify_loading('codex', p)
        self.assertIn('已匹配', self.ws.inspect('codex')['loaded'])
        p.write_text('{}')
        self.assertIn('过期', self.ws.inspect('codex')['loaded'])

    def test_legacy_restore_only_removes_recorded_verified_targets(self):
        root = self.ws.root('workbuddy')
        c = self.ws.client('workbuddy')
        first, second = c['targets'][:2]
        dest = root / first['dest']; dest.parent.mkdir(parents=True)
        dest.write_bytes((engine.PAYLOADS / first['payload']).read_bytes())
        manual = root / second['dest']; manual.write_text('USER MANUAL FILE')
        state = self.base / 'state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            engine.write_state('workbuddy', [{'dest':str(dest),'kind':'file','existed':False,'backup':None}])
            result = self.ws.legacy_restore('workbuddy')
            self.assertTrue(result['ok'])
            self.assertFalse(dest.exists())
            self.assertEqual(manual.read_text(), 'USER MANUAL FILE')
            self.assertFalse(engine.read_state('workbuddy'))

    def test_import_cycle_has_no_partial_records(self):
        records = [{'id':'a','kind':'preset','name':'a','body':'','items':['b'],'sha256':digest('')},
                   {'id':'b','kind':'preset','name':'b','body':'','items':['a'],'sha256':digest('')}]
        p = self.base / 'cycle.json'; p.write_text(json.dumps({'schema':SCHEMA, 'records':records}))
        with self.assertRaisesRegex(ValueError, '循环'):
            self.lib.import_file(p)
        self.assertEqual(len(self.lib.list()), 39)

    def test_rule_preset_switch_removes_previous_managed_files(self):
        key = 'workbuddy'
        self.ws.apply(self.ws.plan(key))
        self.ws.configure(key, preset='preset.debug')
        switched = self.ws.apply(self.ws.plan(key))
        root = self.ws.root(key)
        self.assertFalse((root / 'rules/01-core.md').exists())
        self.assertTrue((root / 'rules/pojia-preset.md').is_file())
        self.ws.restore(switched['id'])
        self.assertTrue((root / 'rules/01-core.md').is_file())
        self.assertFalse((root / 'rules/pojia-preset.md').exists())

    def test_switch_preset_in_marked_file_does_not_retain_legacy_payload(self):
        key = 'codex'
        self.ws.apply(self.ws.plan(key))
        self.ws.configure(key, preset='preset.debug')
        self.ws.apply(self.ws.plan(key))
        body = (self.ws.root(key) / 'AGENTS.md').read_text()
        self.assertNotIn('POPO-CODEX-POJIA:BEGIN', body)
        self.assertIn('ZHIPENG:PRESET:BEGIN', body)

    def test_mcp_install_does_not_claim_rules_written(self):
        self.ws.apply(self.ws.mcp_plan('gemini', '{"mcpServers":{"a":{}}}'), kind='mcp')
        self.assertFalse(self.ws.inspect('gemini')['written'])

    def test_changed_preset_is_pending_apply(self):
        self.ws.configure('claude', preset='preset.debug')
        self.ws.apply(self.ws.plan('claude'))
        phrase = self.lib.get('builtin.diagnosis'); phrase['body'] += '\n改动'
        self.lib.save(phrase)
        self.assertFalse(self.ws.inspect('claude')['written'])
        self.assertTrue(self.ws.inspect('claude')['needs_apply'])

    def test_deleted_preset_does_not_crash_diagnostics(self):
        self.ws.configure('claude', preset='preset.debug')
        self.lib.delete('preset.debug')
        self.assertIn('不存在', self.ws.inspect('claude')['preset_error'])

    def test_different_client_root_is_not_reported_written(self):
        self.ws.configure('claude', preset='preset.debug')
        self.ws.apply(self.ws.plan('claude'))
        self.ws.fixture = self.base / 'other-clients'
        self.ws.root('claude').mkdir(parents=True)
        self.assertFalse(self.ws.inspect('claude')['written'])

    def test_moving_root_keeps_new_roots_manual_files(self):
        self.ws.apply(self.ws.plan('workbuddy'))
        old = self.ws.root('workbuddy')
        self.ws.fixture = self.base / 'different'
        new = self.ws.root('workbuddy'); (new / 'rules').mkdir(parents=True)
        user = new / 'rules/02-crack.md'; user.write_text('USER MANUAL FILE')
        self.ws.configure('workbuddy', preset='preset.debug')
        self.ws.apply(self.ws.plan('workbuddy'))
        self.assertEqual(user.read_text(), 'USER MANUAL FILE')
        self.assertFalse((old / 'rules/01-core.md').exists())
        self.assertTrue((new / 'rules/pojia-preset.md').is_file())

    def test_legacy_directory_records_can_be_restored(self):
        state = self.base / 'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            root = self.ws.root('dsh')
            result = engine.inject(self.ws.client('dsh'), root_override=str(root))
            self.assertTrue(result['ok'])
            self.assertTrue((root / 'skills/popo-pentest/SKILL.md').is_file())
            result = self.ws.legacy_restore('dsh')
            self.assertTrue(result['ok'])
            self.assertFalse((root / 'skills/popo-pentest/SKILL.md').exists())

    def test_switch_preserves_old_user_content_and_restores_new_user_content(self):
        key = 'codex'; p = self.ws.root(key) / 'AGENTS.md'; p.write_text('我原来的规则\n')
        self.ws.apply(self.ws.plan(key)); self.ws.configure(key, preset='preset.debug')
        self.ws.apply(self.ws.plan(key))
        self.assertIn('我原来的规则', p.read_text())
        self.ws.restore_client(key)
        self.assertEqual(p.read_text(), '我原来的规则\n')

    def test_legacy_restore_audit_is_not_reversed_by_regular_restore(self):
        state = self.base / 'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            root = self.ws.root('workbuddy')
            engine.inject(self.ws.client('workbuddy'), root_override=str(root))
            self.ws.legacy_restore('workbuddy')
            self.ws.configure('workbuddy', preset='preset.debug')
            self.ws.apply(self.ws.plan('workbuddy'))
            self.ws.restore_client('workbuddy')
            self.assertFalse((root / 'rules/01-core.md').exists())
            self.assertFalse((root / 'rules/pojia-preset.md').exists())

    def test_legacy_marked_crlf_payload_restores_original(self):
        state = self.base / 'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            root = self.ws.root('claude'); dest = root / 'CLAUDE.md'
            dest.write_text('ORIGINAL\n')
            engine.inject(self.ws.client('claude'), root_override=str(root))
            self.ws.legacy_restore('claude')
            self.assertEqual(dest.read_bytes(), b'ORIGINAL\n')

    def test_independent_switch_controls_only_selected_client_rules(self):
        for key in ['claude', 'codex']:
            self.ws.configure(key, preset='preset.debug')
            self.ws.set_rules_enabled(key, True)
        self.ws.apply(self.ws.mcp_plan('claude', '{"mcpServers":{"a":{"command":"node"}}}'), kind='mcp')
        self.ws.set_rules_enabled('claude', False)
        self.assertFalse((self.ws.root('claude')/'CLAUDE.md').exists())
        self.assertTrue(self.ws.inspect('codex')['written'])
        self.assertTrue((self.ws.root('claude').parent/'.claude.json').is_file())

    def test_independent_switch_can_restore_verified_legacy_rules(self):
        state = self.base/'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            root = self.ws.root('workbuddy')
            engine.inject(self.ws.client('workbuddy'), root_override=str(root))
            self.assertTrue(self.ws.inspect('workbuddy')['legacy'])
            result = self.ws.set_rules_enabled('workbuddy', False)
            self.assertTrue(result['ok'])
            self.assertFalse((root/'rules/01-core.md').exists())
            self.assertFalse(self.ws.inspect('workbuddy')['legacy'])

    def test_switch_conflict_retains_installed_state_and_user_edit(self):
        self.ws.configure('claude', preset='preset.debug')
        self.ws.set_rules_enabled('claude', True)
        p = self.ws.root('claude')/'CLAUDE.md'
        p.write_text(p.read_text()+'\nUSER EDIT')
        with self.assertRaisesRegex(ValueError, '发生修改'):
            self.ws.set_rules_enabled('claude', False)
        self.assertIn('USER EDIT', p.read_text())
        self.assertTrue(self.ws.inspect('claude')['rules_active'])

    def test_single_client_restore_rejects_mixed_batch(self):
        changes = [self.ws.change(key, 'file.txt', b'test') for key in ['codex', 'claude']]
        self.ws.apply(changes)
        with self.assertRaisesRegex(ValueError, '跨客户端'):
            self.ws.restore_client('claude')
        self.assertTrue(all((self.ws.root(key)/'file.txt').exists() for key in ['codex','claude']))

    def test_legacy_repeated_install_restores_first_absent_baseline(self):
        state = self.base/'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            key = 'workbuddy'; root = self.ws.root(key)
            engine.inject(self.ws.client(key), root_override=str(root))
            first = engine.read_state(key)
            repeated = []
            for record in first:
                p = Path(record['dest']); backup = Path(str(p)+'.pojia.bak')
                backup.write_bytes(p.read_bytes())
                repeated.append(dict(record, existed=True, backup=str(backup)))
            engine.write_state(key, first + repeated)
            original_records = engine.state_path(key).read_bytes()
            result = self.ws.legacy_restore(key)
            self.assertEqual(result['legacy_records'], 46)
            self.assertEqual(result['legacy_targets'], 23)
            self.assertEqual(result['changed'], 23)
            self.assertTrue(all(not Path(r['dest']).exists() for r in first))
            self.assertEqual(Path(result['legacy_archive']).read_bytes(), original_records)
            self.assertTrue(all(Path(r['backup']).exists() for r in repeated))
            self.assertFalse(engine.state_path(key).exists())

    def test_legacy_duplicates_preserve_existing_original_not_later_backup(self):
        state = self.base/'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            key='workbuddy'; root=self.ws.root(key)
            target=root/'rules/01-core.md'; target.parent.mkdir(parents=True)
            original=b'USER ORIGINAL\r\n'
            target.write_bytes(original)
            engine.inject(self.ws.client(key), root_override=str(root))
            first=engine.read_state(key)
            later_backup=self.base/'later-injected.bak'; later_backup.write_bytes(target.read_bytes())
            engine.write_state(key, first+[dict(first[0], backup=str(later_backup))])
            self.ws.legacy_restore(key)
            self.assertEqual(target.read_bytes(), original)

    def test_legacy_duplicate_restore_still_stops_on_manual_edits(self):
        state=self.base/'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            key='workbuddy'; root=self.ws.root(key)
            engine.inject(self.ws.client(key),root_override=str(root))
            records=engine.read_state(key)
            engine.write_state(key, records+[dict(records[0],existed=True,backup=None)])
            target=root/'rules/01-core.md'; target.write_bytes(target.read_bytes()+b'\nUSER EDIT')
            before=engine.state_path(key).read_bytes()
            with self.assertRaisesRegex(ValueError,'文件已变化'):
                self.ws.legacy_restore(key)
            self.assertTrue(target.read_bytes().endswith(b'USER EDIT'))
            self.assertEqual(engine.state_path(key).read_bytes(),before)

    def test_legacy_inject_reinstall_does_not_duplicate_baseline(self):
        state=self.base/'legacy-state'; state.mkdir()
        with patch.object(engine, 'STATE_DIR', state):
            key='workbuddy'; root=self.ws.root(key)
            engine.inject(self.ws.client(key),root_override=str(root))
            first=engine.read_state(key)
            engine.inject(self.ws.client(key),root_override=str(root))
            engine.inject(self.ws.client(key),root_override=str(root))
            self.assertEqual(engine.read_state(key),first)
            self.assertEqual(len(first),23)

    def test_doubao_skill_switch_preserves_other_skills_and_restores(self):
        root = self.ws.root('doubao')
        user_skill = root/'.user_skills/my-skill/SKILL.md'
        user_skill.parent.mkdir(parents=True)
        user_skill.write_text('USER SKILL\n')
        built_in = root/'.skills/original/SKILL.md'
        built_in.parent.mkdir(parents=True); built_in.write_text('BUILTIN\n')
        result = self.ws.set_rules_enabled('doubao', True)
        target = root/'.user_skills/zhipeng-pojia/SKILL.md'
        installed = target.read_text()
        self.assertEqual(result['changed'], 1)
        self.assertTrue(installed.startswith('---\nname: zhipeng-pojia\ndescription:'))
        self.assertIn('志鹏', installed)
        self.assertIn(self.lib.compose('preset.engineering', client='doubao')['text'], installed)
        self.assertTrue(self.ws.inspect('doubao')['written'])
        self.assertFalse((root/'AGENTS.md').exists())
        self.ws.set_rules_enabled('doubao', False)
        self.assertFalse(target.exists())
        self.assertEqual(user_skill.read_text(), 'USER SKILL\n')
        self.assertEqual(built_in.read_text(), 'BUILTIN\n')
        self.assertIn('本地工作任务', self.ws.inspect('doubao')['usage'])

    def test_doubao_skill_collision_and_manual_edits_stop_changes(self):
        target = self.ws.root('doubao')/'.user_skills/zhipeng-pojia/SKILL.md'
        target.parent.mkdir(parents=True); target.write_text('EXISTING USER FILE\n')
        with self.assertRaisesRegex(ValueError, '已有其他内容'):
            self.ws.set_rules_enabled('doubao', True)
        self.assertEqual(target.read_text(), 'EXISTING USER FILE\n')
        target.unlink()
        self.ws.set_rules_enabled('doubao', True)
        target.write_text(target.read_text()+'\nUSER EDIT\n')
        with self.assertRaisesRegex(ValueError, '发生修改'):
            self.ws.set_rules_enabled('doubao', False)
        self.assertTrue(target.read_text().endswith('USER EDIT\n'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
