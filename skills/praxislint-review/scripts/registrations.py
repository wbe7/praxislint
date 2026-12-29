"""Conservative literal registration hints. Read source text only."""
import ast
from bisect import bisect_right
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import PurePosixPath
import re
import warnings

NAME = re.compile(r'[\w][\w.-]{0,79}')
PATH = re.compile(r'/[\w./:~{}*<>$-]{0,159}')
VERBS = {'GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS','CONNECT','TRACE'}
EVENTS = {'click','dblclick','change','submit','input','keydown','keyup','reset','drop',
          'pointerdown','pointerup','load','DOMContentLoaded','hashchange','popstate','message'}
LIMIT = 65536


def candidate(surface, label, line):
    return (surface, label, line) if label else ('unresolved', surface, line)


def command_name(node, bindings):
    """Resolve one local argument, never evaluate or import the callable."""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        for term in node.values:
            value = command_name(term, bindings)
            if value != '':
                return value
        return ''
    if isinstance(node, ast.Attribute) and node.attr == '__name__' and isinstance(node.value, ast.Name):
        arg = bindings.get(node.value.id)
        return arg.id if isinstance(arg, ast.Name) and NAME.fullmatch(arg.id) else None
    if isinstance(node, ast.Name):
        node = bindings.get(node.id)
    if isinstance(node, ast.Constant):
        if node.value is None or node.value == '':
            return ''
        if isinstance(node.value, str) and NAME.fullmatch(node.value):
            return node.value
    return None


def argument(call):
    return call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg=='name'), None)


def bound(fn, call):
    params = [p.arg for p in fn.args.posonlyargs + fn.args.args]
    if (len(call.args)>len(params) or any(isinstance(x,ast.Starred) for x in call.args)
            or fn.args.vararg or fn.args.kwarg):
        return {}
    values = dict(zip(reversed(params), reversed(fn.args.defaults)))
    values.update((p.arg,v) for p,v in zip(fn.args.kwonlyargs,fn.args.kw_defaults))
    given = dict(zip(params,call.args))
    legal = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
    for kw in call.keywords:
        if kw.arg not in legal or kw.arg in given:
            return {}
        given[kw.arg] = kw.value
    values.update(given)
    if any(values.get(k) is None for k in params) or None in values.values():
        return {}
    return values


def python_sites(body, stats):
    # Python counts CR, CRLF and LF as line breaks. Git only counts LF.
    # Keep discovery order when several Python lines share one Git line.
    rows = sorted(_python_sites(body, stats), key=lambda row: row[2])
    if '\r' not in body:
        yield from rows
        return
    lines = [1]
    for end in re.finditer(r'\r\n?|\n', body):
        lines.append(lines[-1] + int(end[0].endswith('\n')))
    for surface, label, line in rows:
        yield surface, label, lines[line-1]


def _python_sites(body, stats):
    # Bound parser depth even for pathological strings of unary/binary operators.
    if len(re.findall(r'[^\w\s]',body)) > 3500 or len(re.findall(r'[-+~*/.|^&%]|\bnot\b',body)) > 800:
        stats['registrationLimit'] += 1
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', SyntaxWarning)
            tree = ast.parse(body.removeprefix('\ufeff'))
    except (SyntaxError, ValueError, RecursionError):
        stats['registrationSyntax'] += 1
        return
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    owners = {tree:tree}
    # A second binding is a reason to ask, even if some calls could be resolved.
    bindings = Counter()
    aliases = set()
    calls = defaultdict(list)
    wrappers = defaultdict(list)
    for node in ast.walk(tree):
        scope = owners[node]
        child_scope = node if isinstance(node, functions + (ast.ClassDef, ast.Lambda)) else scope
        for child in ast.iter_child_nodes(node):
            owners[child] = child_scope
        if isinstance(node, ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)):
            bindings[scope,node.id] += 1
            aliases.add((scope,node.id))
        if isinstance(node,(ast.MatchAs,ast.MatchStar,ast.MatchMapping,ast.ExceptHandler)):
            captured = node.rest if isinstance(node,ast.MatchMapping) else node.name
            if captured:
                bindings[scope,captured] += 1
                aliases.add((scope,captured))
        if isinstance(node, ast.alias):
            bindings[scope,node.asname or node.name] += 1
            if node.asname:
                aliases.add((scope,node.asname))
        if isinstance(node, functions + (ast.ClassDef,)):
            bindings[scope,node.name] += 1
        if isinstance(node, functions):
            for deco in node.decorator_list:
                if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='command':
                    arg = argument(deco)
                    if arg is None and not deco.keywords:
                        name = node.name.lower().replace('_','-')
                    else:
                        name = command_name(arg,{})
                    yield candidate('command',name,deco.lineno)
        if not isinstance(node,ast.Call):
            continue
        if isinstance(node.func,ast.Name):
            calls[scope,node.func.id].append(node)
        elif isinstance(node.func,ast.Attribute) and node.func.attr=='add_parser':
            arg = argument(node)
            literal = command_name(arg,{})
            if literal:
                yield candidate('command',literal,node.lineno)
            elif isinstance(scope,functions):
                wrappers[owners[scope],scope.name].append((scope,node,arg))
            else:
                yield candidate('command',None,node.lineno)
    for key, sites in wrappers.items():
        if len(sites)!=1 or not calls[key]:
            for _,node,_ in sites:
                yield candidate('command',None,node.lineno)
            continue
        fn,_,arg = sites[0]
        for call in calls[key]:
            args = bound(fn,call)
            for k,v in list(args.items()):
                if bindings[fn,k] or (isinstance(v,ast.Name) and
                                      ((key[0],v.id) in aliases or (tree,v.id) in aliases)):
                    del args[k]
            safe = bindings[key]==1 and not fn.decorator_list
            yield candidate('command',command_name(arg,args) if safe else None,call.lineno)


class Downloads(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag=='a' and 'download' in fields:
            url = fields.get('href') or ''
            label = 'download '+url if re.fullmatch(r'/(?!/)[\w./~-]{0,159}',url) else None
            self.results.append(candidate('event',label,self.getpos()[0]))


def sites(path, body, stats):
    ext = PurePosixPath(path.lower()).suffix
    if ext not in {'.py','.go','.js','.jsx','.ts','.tsx','.html','.htm'}:
        return
    if len(body.encode('utf8')) > LIMIT:
        stats['registrationLimit'] += 1
        return
    if ext == '.py':
        yield from python_sites(body,stats)
        return
    elif ext in {'.html','.htm'}:
        parser = Downloads()
        try:
            parser.feed(body)
            parser.close()
        except (ValueError, AssertionError):
            stats['registrationSyntax'] += 1
            return
        rows = parser.results
    else:
        rows = script_sites(body,ext=='.go',stats)
    yield from sorted(rows,key=lambda row:row[2])


TOKEN = re.compile(r"""\s+|//[^\n]*|/\*.*?(?:\*/|\Z)|[\w$]+|=>|.""",re.S)


def tokens(body, go, stats):
    # Skip literal examples and comments. Stop at unsupported nested syntax.
    pos = 0
    line = 1
    previous = ''
    while pos < len(body):
        start = pos
        part = TOKEN.match(body,pos)[0]
        pos += len(part)
        regex = not go and part=='/' and previous in {'','=','(',':','[',',','return','=>','&','|','!','?'}
        apostrophe = (not go and part=="'" and start and body[start-1].isalnum()
                      and pos<len(body) and body[pos].isalnum())
        if (part[0] in "'\"`" and not apostrophe) or regex:
            in_class = False
            while pos < len(body):
                ch = body[pos]
                pos += 1
                if ch==part and not in_class:
                    break
                if regex and ch in '[]':
                    in_class = ch=='['
                if ch=='\n' and part!='`':
                    stats['registrationSyntax'] += 1
                    return
                if ch=='\\' and not (go and part=='`'):
                    pos += 1
            else:
                stats['registrationSyntax'] += 1
                return
            part = body[start:pos]
            if not go and part.startswith('`') and '${' in part and part.count('${')>part.count('}'):
                stats['registrationSyntax'] += 1
                return
        if not part.isspace() and not part.startswith(('//','/*')):
            yield part,line
            previous = part
        line += part.count('\n')


def literal(term):
    if len(term)<2 or term[0] not in "'\"`" or term[-1]!=term[0]:
        return ''
    return '' if '\\' in term or '${' in term else term[1:-1]


def route(value):
    verb,_,path = value.partition(' ')
    return value if verb in VERBS and PATH.fullmatch(path) else None


def tables(words, lines, stats):
    """Match literal method/path pairs in a map with a later lexical lookup."""
    stack = []
    braces = []
    lookups = defaultdict(list)
    scopes = {}
    closing = {}
    opening = {}
    shadows = defaultdict(list)
    parameters = {}
    for i in range(1,len(lines)+1):
        token = words[i]
        if token in ('[','(','{'):
            stack.append(i)
            if token=='{':
                braces.append(i)
                # Ignore lookups on simple function parameters of the same name.
                j = i-2 if words[i-1]=='=>' else i-1
                if words[j]==')' and j in opening and (
                        words[i-1]=='=>' or words[opening[j]-2]=='function' or words[opening[j]-1]=='function'):
                    args = words[opening[j]+1:j]
                    parameters[i] = set(args)
                    for name in parameters[i]:
                        shadows[name].append(i)
        elif token in (']',')','}'):
            if not stack or words[stack[-1]]!={']':'[',')':'(','}':'{'}[token]:
                stats['registrationSyntax'] += 1
                return
            opening[i] = stack.pop()
            closing[opening[i]] = i
            if token=='}':
                for name in parameters.pop(braces.pop(),()):
                    shadows[name].pop()
        elif words[i+1:i+4]==['.','get','(']:
            if not shadows[token]:
                lookups[token].append(i)
        elif words[i+1:i+4]==['=','new','Map']:
            scopes[i] = braces[-1] if braces else 0
    if stack:
        stats['registrationSyntax'] += 1
        return
    for i,scope in scopes.items():
        indices = lookups[words[i]]
        after = bisect_right(indices,i)
        if after==len(indices) or indices[after]>=closing.get(scope,len(lines)+1):
            continue
        j = i+4
        if words[j]=='<':
            depth = 1
            j += 1
            while depth and j<=min(i+64,len(lines)):
                if words[j]=='<':
                    depth += 1
                if words[j]=='>':
                    depth -= 1
                j += 1
            if depth:
                stats['registrationLimit'] += 1
                continue
        if words[j:j+2]!=['(','[']:
            continue
        end = closing[j+1]
        if words[end+1]!=')' and words[end+1:end+3]!=[',',')']:
            stats['registrationSyntax'] += 1
            continue
        hits = []
        k = j+2
        while k < end:
            if words[k]=='[' and words[k-1] in (',','[') and words[closing[k]+1] in (',',']'):
                name = route(literal(words[k+1])) if words[k+2]==',' else None
                hits.append(candidate('http',name,lines[k-1]))
            elif words[k:k+3]==['.','.','.']:
                hits.append(candidate('http',None,lines[k-1]))
            k = closing.get(k,k)+1
        if any(hit[0]=='http' for hit in hits):
            yield from hits


def event_target(words,i):
    j = i-2
    if words[j]=='?':
        j -= 1
    if words[j]==')' and j>=4 and words[j-2]=='(' and words[j-3] in ('getElementById','querySelector'):
        value = literal(words[j-1])
        if re.fullmatch(r'[.#]?[\w-]{1,80}',value):
            return value
    if re.fullmatch(r'[\w$]{1,80}',words[j]):
        return words[j]
    return None


def grouped_receivers(body):
    """Conservative file-local hint. Never attach a guessed prefix to an identity."""
    if 'Group' not in body:
        return set()
    words = [token for token, _ in tokens(body, True, Counter())]
    grouped = set()
    aliases = {}
    for i, token in enumerate(words):
        if token != '=' or i < 1 or i + 1 >= len(words):
            continue
        left = i - 2 if words[i-1] == ':' else i - 1
        if left < 0 or not words[left].isidentifier() or not words[i+1].isidentifier():
            continue
        name = words[left]
        if words[i+2:i+5] == ['.', 'Group', '(']:
            grouped.add(name)
        elif words[i+2:i+3] != ['.']:
            aliases.setdefault(words[i+1], set()).add(name)
    pending = list(grouped)
    while pending:
        new = aliases.get(pending.pop(), set()) - grouped
        pending.extend(new)
        grouped.update(new)
    return grouped


def script_sites(body,go,stats):
    pairs = list(tokens(body,go,stats))
    lines = [line for word,line in pairs]
    # Pad for bounded lookahead even on an incomplete line.
    words = ['']+[word for word,line in pairs]+['']*20
    if not go:
        yield from tables(words,lines,stats)
    for i,line in enumerate(lines,1):
        if words[i-1]!='.':
            continue
        member = words[i]
        call = words[i+1]=='('
        if go:
            if not call or member not in ('HandleFunc','Handle','Method','MethodFunc'):
                continue
            arg = literal(words[i+2]) if words[i+3]==',' else ''
            if member.startswith('Method'):
                path_arg = i+4
                if words[i+2:i+4]==['http','.'] and words[i+4].startswith('Method') and words[i+5]==',':
                    arg = words[i+4][6:].upper()
                    path_arg = i+6
                arg += ' '+(literal(words[path_arg]) if words[path_arg+1]==',' else '')
            label = route(arg)
            if PATH.fullmatch(arg):
                label = '* '+arg
            yield candidate('http',label,line)
            continue
        if member=='addEventListener' and call:
            event = literal(words[i+2]) if words[i+3]==',' else ''
            arg = i+4 if words[i+3]==',' else None
        elif member.startswith('on') and member[2:] in EVENTS and words[i+1]=='=' and words[i+2]!='=':
            event = member[2:]
            arg = i+2
        else:
            continue
        if arg and words[arg] in ('null','undefined','void','false','true',')','0',';',''):
            end = arg+2 if words[arg]=='void' else arg+1
            if words[end] not in ('?','|','&'):
                continue
        target = event_target(words,i)
        yield candidate('event',event+' '+target if event in EVENTS and target else None,line)


def dispatch_sites(body, stats):
    """Literal leads only. Reuse the script lexer, never follow or execute a callback."""
    pairs = list(tokens(body, False, stats))
    words = [word for word, _ in pairs] + [''] * 10
    dispatch = set()
    level = 0
    for i, (word, line) in enumerate(pairs):
        if word == '{':
            level += 1
            if i >= 4 and words[i-1] == ')' and words[i-4:i-2] == ['switch', '(']:
                if words[i-2] in ('command', 'cmd', 'subcommand', 'action'):
                    dispatch.add(level)
        elif word == '}':
            dispatch.discard(level)
            level -= 1
        elif word == 'case' and level in dispatch and words[i+2] == ':':
            yield 'branch', literal(words[i+1]), line, None
        elif word == '.' and i and words[i+2] == '(':
            method, name = words[i+1], literal(words[i+3])
            if method == 'command' and words[i+4] in (',', ')'):
                yield 'command', name, line, None
            if method not in ('on', 'once', 'addEventListener') or words[i+4] != ',':
                continue
            callback = words[i+5]
            if callback in ('null','undefined','false','true','void') or not (
                    callback.isidentifier() or callback == '('):
                continue
            # Identical simple calls may be repeated. Preserve every location.
            identity = None
            if (words[i-1].isidentifier() and callback.isidentifier() and words[i+6] == ')'
                    and (i < 2 or words[i-2] != '.')):
                identity = (words[i-1], method, callback)
            yield 'listener', name, line, identity


def boundary_sites(path, body, stats):
    ext = PurePosixPath(path.lower()).suffix
    if ext == '.py' and ('add_parser' in body or 'command' in body):
        for kind, name, line in sites(path, body, stats):
            if kind == 'command':
                yield kind, name, line, None
    elif ext in ('.js', '.jsx', '.ts', '.tsx'):
        if len(body.encode('utf8')) > LIMIT:
            stats['registrationLimit'] += 1
        else:
            yield from dispatch_sites(body, stats)
