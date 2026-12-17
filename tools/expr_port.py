"""A Python port of Kiosk Satellite's template expression language
(app/lib/ui/native_dashboard/template_expr.dart), to check a card's
expressions parse within the 2000 character limit and evaluate as intended."""
import datetime
import re

MAX_LEN = 2000
TWO = ['==', '!=', '<=', '>=', '&&', '||', '??', '=>']
LEVELS = [['??'], ['||'], ['&&'], ['==', '!='], ['<', '<=', '>', '>='], ['+', '-'], ['*', '/', '%']]


def tokenize(s):
    if len(s) > MAX_LEN:
        raise ValueError(f'Expression is too long ({len(s)})')
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if not c.strip():
            i += 1
            continue
        if re.match(r'[0-9.]', c) and (c != '.' or (i + 1 < len(s) and s[i + 1].isdigit())):
            m = re.compile(r'[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?').match(s, i)
            txt = m.group(0)
            out.append(('num', txt, float(txt) if ('.' in txt or 'e' in txt.lower()) else int(txt)))
            i = m.end()
            continue
        if c in '\'"':
            b, j = [], i + 1
            while j < len(s) and s[j] != c:
                if s[j] == '\\' and j + 1 < len(s):
                    j += 1
                b.append(s[j])
                j += 1
            if j >= len(s):
                raise ValueError('Unclosed string')
            out.append(('str', s[i:j + 1], ''.join(b)))
            i = j + 1
            continue
        m = re.compile(r'[A-Za-z_][A-Za-z0-9_]*').match(s, i)
        if m:
            out.append(('name', m.group(0), None))
            i = m.end()
            continue
        if s[i:i + 2] in TWO:
            out.append(('op', s[i:i + 2], None))
            i += 2
            continue
        if c in '+-*/%<>!?:.,()[]':
            out.append(('op', c, None))
            i += 1
            continue
        raise ValueError(f'Unexpected "{c}"')
    out.append(('end', '', None))
    return out


class Parser:
    def __init__(self, src):
        self.t, self.at = tokenize(src), 0

    def peek(self):
        return self.t[self.at]

    def is_(self, op):
        k, txt, _ = self.peek()
        return k == 'op' and txt == op

    def expect(self, op):
        if not self.is_(op):
            raise ValueError(f'Expected "{op}" at token {self.at}: {self.peek()}')
        self.at += 1

    def parse(self):
        e = self.ternary()
        if self.peek()[0] != 'end':
            raise ValueError(f'Unexpected "{self.peek()[1]}"')
        return e

    def ternary(self):
        test = self.binary(0)
        if self.is_('?'):
            self.at += 1
            then = self.ternary()
            self.expect(':')
            return ('?', test, then, self.ternary())
        return test

    def binary(self, level):
        if level == len(LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while self.peek()[0] == 'op' and self.peek()[1] in LEVELS[level]:
            op = self.t[self.at][1]
            self.at += 1
            left = ('bin', op, left, self.binary(level + 1))
        return left

    def unary(self):
        if self.is_('!') or self.is_('-'):
            op = self.t[self.at][1]
            self.at += 1
            return ('un', op, self.unary())
        return self.postfix(self.primary())

    def postfix(self, e):
        while True:
            if self.is_('.'):
                self.at += 1
                k, txt, _ = self.t[self.at]
                self.at += 1
                if k != 'name':
                    raise ValueError('Expected a name')
                e = ('mem', e, ('lit', txt))
            elif self.is_('['):
                self.at += 1
                key = self.ternary()
                self.expect(']')
                e = ('mem', e, key)
            else:
                return e

    def argument(self):
        if self.t[self.at][0] == 'name' and self.t[self.at + 1][:2] == ('op', '=>'):
            name = self.t[self.at][1]
            self.at += 2
            return ('fn', name, self.ternary())
        return self.ternary()

    def primary(self):
        k, txt, val = self.t[self.at]
        self.at += 1
        if k in ('num', 'str'):
            return ('lit', val)
        if k == 'name':
            if txt in ('true', 'false', 'null'):
                return ('lit', {'true': True, 'false': False, 'null': None}[txt])
            if self.is_('('):
                self.at += 1
                args = []
                if not self.is_(')'):
                    args.append(self.argument())
                    while self.is_(','):
                        self.at += 1
                        args.append(self.argument())
                self.expect(')')
                return ('call', txt, args)
            return ('name', txt)
        if k == 'op' and txt == '(':
            e = self.ternary()
            self.expect(')')
            return e
        if k == 'op' and txt == '[':
            items = []
            if not self.is_(']'):
                items.append(self.ternary())
                while self.is_(','):
                    self.at += 1
                    items.append(self.ternary())
            self.expect(']')
            return ('list', items)
        raise ValueError(f'Unexpected "{txt}"')


def to_num(v):
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        try:
            return int(v.strip())
        except ValueError:
            try:
                return float(v.strip())
            except ValueError:
                return None
    return None


def truthy(v):
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v != '' and v not in ('off', 'false')
    if isinstance(v, (list, dict)):
        return len(v) > 0
    return True


def to_text(v):
    if v is None:
        return ''
    if isinstance(v, float) and v == round(v):
        return str(int(v))
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def equal(a, b):
    if (isinstance(a, (int, float)) and not isinstance(a, bool)) or (isinstance(b, (int, float)) and not isinstance(b, bool)):
        x, y = to_num(a), to_num(b)
        if x is not None and y is not None:
            return x == y
    return a == b or (a is not None and b is not None and to_text(a) == to_text(b))


# Dart intl DateFormat, en_US, for the pattern letters the card uses.
def dart_format(t, pattern, locale_h24):
    skeletons = {'yMMMMEEEEd': 'EEEE, MMMM d, y', 'yMd': 'M/d/y', 'yMMMd': 'MMM d, y'}
    pattern = skeletons.get(pattern, pattern)
    out = ''
    for m in re.finditer(r"'[^']*'|([A-Za-z])\1*|.", pattern):
        tok = m.group(0)
        c, n = tok[0], len(tok)
        if c == "'":
            out += tok[1:-1]
        elif c == 'y':
            out += f'{t.year % 100:02d}' if n == 2 else str(t.year).zfill(n)
        elif c == 'M':
            out += t.strftime('%B') if n >= 4 else t.strftime('%b') if n == 3 else str(t.month).zfill(n)
        elif c == 'd':
            out += str(t.day).zfill(n)
        elif c == 'E':
            out += t.strftime('%A') if n >= 4 else t.strftime('%a')
        elif c == 'H':
            out += str(t.hour).zfill(n)
        elif c == 'h':
            out += str((t.hour % 12) or 12).zfill(n)
        elif c == 'm':
            out += str(t.minute).zfill(n)
        elif c == 'a':
            out += 'AM' if t.hour < 12 else 'PM'
        elif c.isalpha():
            raise ValueError(f'pattern letter {c} not modelled')
        else:
            out += tok
    return out


class Scope:
    def __init__(self, now, config, h24_device, size_title=20.0):
        self.now, self.config, self.h24 = now, config, h24_device
        self.size = {'title': size_title, 'name': 14.5, 'state': 12.5, 'inset': 14, 'radius': 24}
        self.read_second = False

    def name(self, n):
        if n == 'config':
            return self.config
        if n == 'size':
            return self.size
        if n == 'skin':
            return {'card': '#1e1e1e', 'border': '#333', 'muted': '#888', 'text': '#eee'}
        if n == 'now':
            return NowMap(self)
        return None

    def call(self, fn, a):
        if fn == 'date':
            pat = to_text(a[1]) if len(a) > 1 else 'yMMMd'
            return dart_format(self.now, pat, self.h24)
        if fn == 'time':
            return dart_format(self.now, 'HH:mm' if self.h24 else 'h:mm a', self.h24)
        if fn == 'len':
            v = a[0] if a else None
            return len(v) if isinstance(v, (list, dict)) else len(to_text(v))
        if fn == 'str':
            return to_text(a[0]) if a else ''
        if fn == 'lower':
            return to_text(a[0]).lower() if a else ''
        if fn == 'pad':
            return to_text(a[0]).rjust(int(to_num(a[1]) if len(a) > 1 else 2), '0')
        if fn == 'alpha':
            return f'alpha({to_text(a[0])}, {to_text(a[1])})'
        if fn == 'min':
            xs = [to_num(v) for v in a if to_num(v) is not None]
            return min(xs) if xs else None
        if fn == 'clamp':
            x, lo, hi = (to_num(v) for v in a[:3])
            return None if None in (x, lo, hi) or lo > hi else max(lo, min(hi, x))
        if fn == 'max':
            xs = [to_num(v) for v in a if to_num(v) is not None]
            return max(xs) if xs else None
        raise ValueError(f'function {fn} not modelled')


class NowMap(dict):
    def __init__(self, scope):
        super().__init__()
        self.scope = scope

    def get_key(self, k):
        t = self.scope.now
        if k == 'second':
            self.scope.read_second = True
            return t.second
        return {'minute': t.minute, 'hour': t.hour, 'day': t.day, 'month': t.month,
                'year': t.year, 'weekday': t.isoweekday(), 'iso': t.isoformat()}.get(k)

    def __len__(self):
        return 1


def ev(e, s):
    tag = e[0]
    if tag == 'lit':
        return e[1]
    if tag == 'name':
        return s.name(e[1])
    if tag == 'list':
        return [ev(x, s) for x in e[1]]
    if tag == 'fn':
        return lambda item: ev(e[2], Locals(s, {e[1]: item}))
    if tag == 'call':
        return s.call(e[1], [ev(x, s) for x in e[2]])
    if tag == 'mem':
        t, k = ev(e[1], s), ev(e[2], s)
        if isinstance(t, NowMap):
            return t.get_key(k)
        if isinstance(t, dict):
            return t.get(k, t.get(to_text(k)))
        if isinstance(t, list):
            i = to_num(k)
            if i is not None and 0 <= i < len(t):
                return t[int(i)]
            return len(t) if k == 'length' else None
        if isinstance(t, str) and k == 'length':
            return len(t)
        return None
    if tag == '?':
        return ev(e[2], s) if truthy(ev(e[1], s)) else ev(e[3], s)
    if tag == 'un':
        v = ev(e[2], s)
        return (not truthy(v)) if e[1] == '!' else (None if to_num(v) is None else -to_num(v))
    op, l, r = e[1], e[2], e[3]
    if op == '&&':
        lv = ev(l, s)
        return ev(r, s) if truthy(lv) else lv
    if op == '||':
        lv = ev(l, s)
        return lv if truthy(lv) else ev(r, s)
    if op == '??':
        lv = ev(l, s)
        return lv if lv is not None else ev(r, s)
    a, b = ev(l, s), ev(r, s)
    if op == '==':
        return equal(a, b)
    if op == '!=':
        return not equal(a, b)
    if op == '+':
        x, y = to_num(a), to_num(b)
        if isinstance(a, str) or isinstance(b, str):
            return to_text(a) + to_text(b)
        return None if x is None or y is None else x + y
    x, y = to_num(a), to_num(b)
    if x is None or y is None:
        return None
    return {'-': lambda: x - y, '*': lambda: x * y, '/': lambda: None if y == 0 else x / y,
            '%': lambda: None if y == 0 else x % y, '<': lambda: x < y, '<=': lambda: x <= y,
            '>': lambda: x > y, '>=': lambda: x >= y}[op]()


def evaluate(raw, scope):
    """A template value: an expression when it starts with '=', else itself.
    Errors inside evaluation give null, as in the app."""
    if not (isinstance(raw, str) and raw.startswith('=')):
        return raw
    tree = Parser(raw[1:]).parse()  # parse errors raise: they must not exist
    try:
        return ev(tree, scope)
    except ValueError:
        raise
    except Exception:
        return None


class Locals:
    """A scope with names over a parent: a drawing's box, a repeat's item."""
    def __init__(self, parent, names):
        self.parent, self.names = parent, names

    def name(self, n):
        return self.names[n] if n in self.names else self.parent.name(n)

    def call(self, fn, a):
        return self.parent.call(fn, a)

    def __getattr__(self, k):
        return getattr(self.parent, k)
