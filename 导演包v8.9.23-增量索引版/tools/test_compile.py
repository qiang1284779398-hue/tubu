#!/usr/bin/env python3
"""Compiler regression tests."""
from pathlib import Path
import importlib.util, sys, tempfile, shutil, re, json

ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('v83_compile_tested',ROOT/'tools'/'compile.py')
compiler=importlib.util.module_from_spec(spec); sys.modules[spec.name]=compiler; spec.loader.exec_module(compiler)
tests=[]
def check(name,fn):
    try:
        ok=bool(fn()); detail=''
    except Exception as e:
        ok=False; detail=f'{type(e).__name__}: {e}'
    tests.append((name,ok,detail))
def cfg():
    return {"book_title":"测试","background":"这是用于回归测试的背景。"*80,
      "total_chapters":1000,"current_arc_chapters":50,"cumulative_chapters":0,
      "batch_chapters":20,"viewpoint":"单视点","narrative_person":"第三人称",
      "topics":["同人","科幻"],"keywords":["末日游戏"],
      "type_intensity":{"爽感":100,"情绪":60,"智斗":80},
      "explicit_intensities":["爽感","情绪","智斗"],"flags":{}}
check("1000章总长/50章当前弧/20章批次/第三人称",lambda:
    (lambda r:not r['errors'] and r['genres']==['科幻','无限流'] and 'V' not in r['active_modules'] and r['format_tags']==['同人'])(compiler.build(cfg())))
def bad_arc():
    c=cfg(); c['current_arc_chapters']=1000
    return any('1–50' in e for e in compiler.build(c)['errors'])
check("1000章不能误作1000章单弧",bad_arc)
def zero_batch():
    c=cfg(); c['batch_chapters']=0
    return any('batch_chapters 必须≥1' in e for e in compiler.build(c)['errors'])
check("零批次被拦截",zero_batch)
def decimal():
    c=cfg(); c['type_intensity']['爽感']=79.9
    return any('不接受小数' in e for e in compiler.build(c)['errors'])
check("小数强度不静默截断",decimal)
check("末日游戏按最长别名只命中无限流",lambda:
    compiler.select_genres([],['末日游戏'])[0]==['无限流'])
def multi_view():
    c=cfg(); c['viewpoint']='多视角'; r=compiler.build(c)
    return not r['errors'] and 'V' in r['active_modules']
check("多视角别名启用V",multi_view)
def legacy_third():
    c=cfg(); c.pop('narrative_person'); c['viewpoint']='第三人称'; r=compiler.build(c)
    return not r['errors'] and 'V' not in r['active_modules'] and any('兼容处理' in w for w in r['warnings'])
check("旧配置第三人称兼容为单视点",legacy_third)
def default_arc():
    c=cfg(); c.pop('current_arc_chapters')
    return not compiler.build(c)['errors']
check("1000章未指定弧长时默认50章",default_arc)
def bad_format():
    c=cfg(); c['format_terms']={"同人":True}
    return bool(compiler.build(c)['errors'])
check("错误格式标签类型被拦截",bad_format)
def unknown_dimension():
    c=cfg(); c['type_intensity']['文学性']=90
    return any('未知类型强度字段' in e for e in compiler.build(c)['errors'])
check("未知强度维度被拦截",unknown_dimension)
def unmapped_topic():
    c=cfg(); c['topics']=['都市悬疑科幻混合']
    return any('尚未映射到G表' in e for e in compiler.build(c)['errors'])
check("未映射题材明确阻塞",unmapped_topic)
def too_many_genres():
    c=cfg(); c['topics']=['科幻','悬疑','玄幻']
    return any('超过2个' in e for e in compiler.build(c)['errors'])
check("同时超过两个题材包被拦截",too_many_genres)
def bad_arc_boundary():
    c=cfg(); c['current_arc_chapters']=51
    return bool(compiler.build(c)['errors'])
check("51章当前弧被拦截",bad_arc_boundary)


def numeric_strings():
    c=cfg(); c['total_chapters']='1000'; c['current_arc_chapters']='50'; c['batch_chapters']='20'
    c['type_intensity']={'爽感':'100','情绪':'60','智斗':'+80'}
    r=compiler.build(c)
    return not r['errors'] and r['effective_type_intensity']['爽感']==100
check("整数数字字符串配置可解析",numeric_strings)

def bad_unknown_key():
    c=cfg(); c['total_chaptrs']=1000
    return any('未知项目配置字段' in e for e in compiler.build(c)['errors'])
check("拼错的配置键不会静默忽略",bad_unknown_key)

def bad_flag():
    c=cfg(); c['flags']['surprise']=True
    return any('未知flags字段' in e for e in compiler.build(c)['errors'])
check("未知触发标志被拦截",bad_flag)

def bad_word_config():
    c=cfg(); c['word_count']={'min':'1.5','max':3000}
    return any('不接受小数' in e for e in compiler.build(c)['errors'])
check("字数区间的小数配置被拦截",bad_word_config)

def bad_title_path():
    c=cfg(); c['book_title']='../out'
    return any('禁用字符' in e for e in compiler.build(c)['errors'])
check("书名不能逃逸为文件路径",bad_title_path)

def bad_control_title():
    c=cfg(); c['book_title']='测试\n注入'
    return any('禁用字符' in e for e in compiler.build(c)['errors'])
check("书名控制字符注入被拦截",bad_control_title)

def bad_continue_token():
    c=cfg(); c['continue_token']='go\nextra'
    return any('单行字符串' in e for e in compiler.build(c)['errors'])
check("继续词不得包含换行",bad_continue_token)

def bad_continue_control():
    c=cfg(); c['continue_token']='go\textra'
    return any('控制字符' in e for e in compiler.build(c)['errors'])
check("继续词不得包含制表符等控制字符",bad_continue_control)

def duplicate_explicit():
    c=cfg(); c['explicit_intensities']=['爽感','爽感','情绪','智斗']
    return any('重复维度' in e for e in compiler.build(c)['errors'])
check("重复显式强度维度被拦截",duplicate_explicit)

def bad_explicit_type():
    c=cfg(); c['explicit_intensities']=42
    return any('字符串或字符串数组' in e for e in compiler.build(c)['errors'])
check("错误类型的显式强度配置会阻塞而非抛异常",bad_explicit_type)



def missing_explicit():
    c=cfg(); c['explicit_intensities']=['爽感','情绪','沉浸']
    return any('未提供数值' in e for e in compiler.build(c)['errors'])
check("显式强度维度缺数值被拦截",missing_explicit)

def default_person():
    c=cfg(); c.pop('narrative_person')
    r=compiler.build(c)
    return not r['errors'] and r['narrative_person']=='第一人称' and any('第一人称' in w for w in r['warnings'])
check("默认叙述人称与v7.6s一致且明示警告",default_person)

def atomic_failure_preserves_previous():
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'compiled'; out.mkdir(); (out/'sentinel.txt').write_text('old',encoding='utf-8')
        old=compiler.RULEBOOK
        try:
            fake=Path(td)/'bad-rule.md'; fake.write_text('not a valid rulebook',encoding='utf-8')
            compiler.RULEBOOK=fake
            try: compiler.write_outputs(cfg(),out)
            except Exception: pass
            return (out/'sentinel.txt').read_text(encoding='utf-8')=='old'
        finally: compiler.RULEBOOK=old
check("新编译失败时保留旧compiled产物",atomic_failure_preserves_previous)

def rollback_after_swap_failure():
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'compiled'; out.mkdir(); (out/'sentinel.txt').write_text('old',encoding='utf-8')
        real_replace=compiler.os.replace; state={'calls':0}
        def fail_second(src,dst):
            state['calls']+=1
            if state['calls']==2: raise OSError('模拟切换失败')
            return real_replace(src,dst)
        compiler.os.replace=fail_second
        try:
            try: compiler.write_outputs(cfg(),out)
            except OSError: pass
            return (out/'sentinel.txt').read_text(encoding='utf-8')=='old' and state['calls']>=3
        finally: compiler.os.replace=real_replace
check("切换新产物失败时自动回滚旧compiled目录",rollback_after_swap_failure)


def staged_success_replaces_tree():
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'compiled'; out.mkdir(); (out/'sentinel.txt').write_text('old',encoding='utf-8')
        compiler.write_outputs(cfg(),out)
        return not (out/'sentinel.txt').exists() and (out/'BOOTSTRAP_RULES.md').is_file()
check("成功编译切换旧产物",staged_success_replaces_tree)

def refuses_core_output_target():
    targets=[compiler.ROOT/'rules',compiler.ROOT/'tools'/'should-not-exist',compiler.ROOT/'templates'/'nested']
    for target in targets:
        try: compiler.write_outputs(cfg(),target)
        except SystemExit as e:
            if '核心目录' not in str(e): return False
        else: return False
    return (compiler.ROOT/'rules'/'v7.6s-完整规则.md').is_file() and (compiler.ROOT/'tools'/'compile.py').is_file()
check("编译输出不能覆盖规则/脚本/模板目录",refuses_core_output_target)

def generated_load_bundle():
    c=cfg()
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'compiled'
        compiler.write_outputs(c,out)
        src=compiler.RULEBOOK.read_text(encoding='utf-8')
        sections=compiler._top_sections(src)
        ids=['E','0','1','2','3','4','5','8','10']+compiler.build(c)['active_modules']
        expected='\n\n---\n\n'.join(sections[x][1] for x in ids)
        actual=(out/'BOOTSTRAP_RULES.md').read_text(encoding='utf-8')
        idx=(out/'RULE_INDEX.md').read_text(encoding='utf-8')
        line_ok=all(re.search(rf'^\| `{re.escape(sid)}` \| .* \| {bounds[2]} \| {bounds[3]} \|$',idx,re.M) for sid,bounds in sections.items())
        return actual==expected and '源 SHA256：'+compiler.source_sha256() in idx and line_ok and all((out/'modules'/f'{m}.md').is_file() for m in compiler.build(c)['active_modules'])
check("启动规则包逐字来自权威原文且索引带源哈希",generated_load_bundle)

failed=0
for name,ok,detail in tests:
    print(('PASS' if ok else 'FAIL')+'｜'+name+(('｜'+detail) if detail else ''))
    failed+=not ok
print(f'编译器测试：{len(tests)-failed}/{len(tests)} 通过；失败 {failed}')
sys.exit(1 if failed else 0)
