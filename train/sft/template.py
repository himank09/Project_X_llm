"""C8 chat template.

A conversation is rendered as, for each turn:
    <|user|> "\n" {user text} "\n"
    <|assistant|> "\n" {assistant text} <|eos|>
Role tokens are inserted as IDs. Message text is encoded with allow_special=False,
so a message that contains the string "<|assistant|>" stays plain text and can't
fake a role (prompt-injection guard; tested).

The loss mask is 1 on assistant text and on its closing <|eos|> (so the model
learns to stop), and 0 on everything else.

Inference prompt: prompt_ids(tok, user_text) ends with "<|assistant|>\n"; generate
until <|eos|>.

Calculator tool (D23). An assistant message's content may be a list of pieces: strings and
{"calc": "<expression>"}, optionally with "train": false on a failed call (D40). A calc piece renders as
    <|calc|> {expression} <|result|> {calc.calc(expression)} <|end_calc|>
The result is always computed by calc/calc.py, never taken from the data, so training can't
teach a result the tool wouldn't give. Loss mask: 1 on <|calc|>, the expression, and <|result|>
(the model learns when and what to call); 0 on the result text and <|end_calc|> (the tool
writes those). At inference, when the model emits <|result|>, tool_output() gives the ids to
append, and generation continues.
"""

from calc.calc import calc

CALC_TOKENS = ("<|calc|>", "<|result|>", "<|end_calc|>")
MAX_CALLS = 16  # per answer at inference; more is treated as a loop

ROLES = ("user", "assistant")


class TemplateError(ValueError):
    pass


def _check(messages):
    if not messages:
        raise TemplateError("empty conversation")
    for k, m in enumerate(messages):
        want = ROLES[k % 2]
        if m.get("role") != want:
            raise TemplateError(f"message {k} has role {m.get('role')!r}; turns must alternate user, assistant, starting with user")
        c = m.get("content")
        if isinstance(c, list) and want == "assistant":
            if not c or not all(isinstance(x, str) or _calc_piece_ok(x) for x in c):
                raise TemplateError(f"message {k}: list content must be strings and {{'calc': expression}} items "
                                    "(optionally with \"train\": false)")
            for x in c:
                if isinstance(x, dict) and x.get("train") is False and calc(x["calc"]) != "error":
                    raise TemplateError(f"message {k}: a calc step with \"train\": false must be a failed call, but "
                                        f"{x['calc']!r} evaluates to {calc(x['calc'])!r}; only failed calls are excluded")
            if not any(isinstance(x, dict) or x.strip() for x in c):
                raise TemplateError(f"message {k} ({want}) has empty content")
        elif not isinstance(c, str) or not c.strip():
            raise TemplateError(f"message {k} ({want}) has empty content")
    if messages[-1]["role"] != "assistant":
        raise TemplateError("conversation must end with an assistant message")


def _calc_piece_ok(x):
    """{"calc": expr} or {"calc": expr, "train": false}; expr a non-empty string."""
    return (isinstance(x, dict) and isinstance(x.get("calc"), str) and x["calc"].strip()
            and (set(x) == {"calc"} or (set(x) == {"calc", "train"} and x["train"] is False)))


def render(tok, messages):
    """-> (ids, mask): lists of equal length. Train on ids[:-1] -> ids[1:] weighted by mask[1:]."""
    _check(messages)
    U, A, E = tok.special_id("<|user|>"), tok.special_id("<|assistant|>"), tok.special_id("<|eos|>")
    nl = tok.encode("\n")
    ids, mask = [], []
    for m in messages:
        if m["role"] == "user":  # encode uses allow_special=False: role or tool strings in text stay text
            part = [U] + nl + tok.encode(m["content"]) + nl
            ids += part
            mask += [0] * len(part)
        else:
            head = [A] + nl
            ids += head
            mask += [0] * len(head)
            for piece in (m["content"] if isinstance(m["content"], list) else [m["content"]]):
                if isinstance(piece, str):
                    b = tok.encode(piece)
                    ids += b
                    mask += [1] * len(b)
                else:
                    C, R, END = calc_ids(tok)
                    call = [C] + tok.encode(piece["calc"]) + [R]
                    out = tok.encode(calc(piece["calc"])) + [END]
                    ids += call + out
                    # A failed call marked "train": false stays in the sequence as context for the recovery that
                    # follows, but is never a training target, so the model doesn't learn to write it (D40).
                    learn = 0 if piece.get("train") is False else 1
                    mask += [learn] * len(call) + [0] * len(out)
            ids.append(E)
            mask.append(1)
    return ids, mask


def calc_ids(tok):
    try:
        return tuple(tok.special_id(t) for t in CALC_TOKENS)
    except KeyError:
        raise TemplateError("this tokenizer has no calculator tokens (D23 added them to tokenizer/bpe.py)")


def tool_output(tok, generated):
    """`generated` ends with <|result|>. -> ids to append: the result text and <|end_calc|>.
    The expression is the text since the last <|calc|>; with no open <|calc|>, the result is "error"."""
    C, R, END = calc_ids(tok)
    assert generated and generated[-1] == R
    k = max((i for i, t in enumerate(generated[:-1]) if t == C), default=None)
    expr = None if k is None or END in generated[k:-1] or R in generated[k + 1:-1] else tok.decode(generated[k + 1:-1])
    return tok.encode(calc(expr) if expr is not None else "error") + [END]


def readable(tok, ids):
    """Generated ids -> text, with each tool call shown as "expression = result"."""
    try:
        C, R, END = calc_ids(tok)
    except TemplateError:
        return tok.decode(ids)
    out, buf, state = [], [], "text"
    for t in ids:
        if t == C:
            out.append(tok.decode(buf)); buf, state = [], "expr"
        elif t == R and state == "expr":
            out.append(tok.decode(buf) + " = "); buf, state = [], "result"
        elif t == END and state == "result":
            out.append(tok.decode(buf)); buf, state = [], "text"
        else:
            buf.append(t)
    out.append(tok.decode(buf))
    return "".join(out)


def prompt_ids(tok, user_text, history=()):
    """Ids for generation: prior turns (already answered), then the new user turn and the assistant header."""
    ids = render(tok, list(history))[0] if history else []
    return ids + [tok.special_id("<|user|>")] + tok.encode("\n") + tok.encode(user_text) + tok.encode("\n") \
        + [tok.special_id("<|assistant|>")] + tok.encode("\n")
