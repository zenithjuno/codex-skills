#!/usr/bin/env python3
"""Local Thai NLP indexing, search, entity audit, PDPA redaction, and prose checks."""
import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import json
import math
from pathlib import Path
import re
import sys

import openthai_nlp_core_lite as nlp_core
from openthai_nlp_core_lite import NLPCore

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from loaders import (  # noqa: E402
    atomic_json,
    digest,
    join_lines_with_spans,
    load_input,
    load_json,
    load_plain_text,
    normalize_digits,
    normalize_text,
    resolve_inputs,
    span_to_line_range,
)

INDEX_SCHEMA = 2

THAI_STOPWORDS = frozenset({
    'การ', 'ความ', 'ที่', 'ซึ่ง', 'อัน', 'ของ', 'ใน', 'บน', 'กับ', 'และ', 'หรือ', 'แต่',
    'เป็น', 'คือ', 'มี', 'ได้', 'ให้', 'ไป', 'มา', 'อยู่', 'แล้ว', 'จะ', 'ต้อง', 'ไม่',
    'ก็', 'ว่า', 'โดย', 'เพื่อ', 'จาก', 'ถึง', 'นี้', 'นั้น', 'เหล่า', 'ๆ', 'ฯ',
    'อะไร', 'อย่างไร', 'ยังไง', 'เท่าไร', 'เท่าไหร่', 'ใคร', 'ไหน', 'เมื่อไร', 'กี่', 'ไหม',
    'ครับ', 'ค่ะ', 'คะ', 'นะ', 'จง', 'หา', 'ค่า', 'ข้อ', 'หน้า', 'เรื่อง', 'เกี่ยวกับ',
})

PREFIX_STRIP_RE = re.compile(
    r'^(?:นางสาว|น\.ส\.|นาย|นาง|ดร\.|ผศ\.|รศ\.|ศ\.|ผอ\.|โรงเรียน|รร\.|ร\.ร\.|'
    r'จังหวัด|จ\.|อำเภอ|อ\.|ตำบล|ต\.|บริษัท|บจก\.|หจก\.|สำนักงาน|สนง\.)\s*'
)

EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE_RE = re.compile(
    r'(?<!\d)(?:\+66[-.\s]?\d{1,2}[-.\s]?\d{3}[-.\s]?\d{4}|'
    r'0[689]\d[-.\s]?\d{3}[-.\s]?\d{4}|'
    r'0[2-7]\d[-.\s]?\d{3}[-.\s]?\d{3,4}|'
    r'02[-.\s]?\d{3}[-.\s]?\d{4})(?!\d)'
)
THAI_ID_DASH_RE = re.compile(r'(?<!\d)\d-\d{4}-\d{5}-\d{2}-\d(?!\d)')
THAI_ID_BARE_RE = re.compile(r'(?<!\d)\d{13}(?!\d)')


def _valid_thai_id(digits13):
    if len(digits13) != 13 or not digits13.isdigit() or digits13[0] == '0':
        return False
    total = sum(int(digits13[i]) * (13 - i) for i in range(12))
    check = (11 - (total % 11)) % 10
    return check == int(digits13[12])


def load_glossary(user_words_arg=None, glossary_path=None):
    """Return (short_hints_2_to_16, all_terms) preserving order and filtering NLPCore limits."""
    raw_terms = []
    if user_words_arg:
        for item in user_words_arg.split(','):
            t = item.strip()
            if t:
                raw_terms.append(t)
    if glossary_path:
        p = Path(glossary_path)
        for line in p.read_text(encoding='utf-8').splitlines():
            t = line.strip()
            if t and not t.startswith('#'):
                raw_terms.append(t)
    all_terms = list(dict.fromkeys(raw_terms))
    # openthai_nlp_core_lite only accepts user_words of length 2..16 with no whitespace.
    short_hints = [t for t in all_terms if 2 <= len(t) <= 16 and not any(ch.isspace() for ch in t)]
    return short_hints, all_terms


def default_index_dir(input_arg, out_arg=None):
    if out_arg:
        return Path(out_arg)
    if str(input_arg) == '-':
        raise ValueError('--out is required when reading from stdin')
    p = Path(input_arg)
    if p.is_dir():
        return p / 'nlp-index'
    return p.with_name(f'{p.name}.nlp-index')


def _code_digest():
    return digest([
        Path(__file__).read_text(encoding='utf-8'),
        (HERE / 'loaders.py').read_text(encoding='utf-8'),
    ])


def _format_ref(unit_label, line_range):
    if line_range:
        return f'[{unit_label} {line_range}]'
    return f'[{unit_label}]'


def ensure_index(input_arg, out_dir=None, pages_spec=None, threads=4,
                 user_words_arg=None, glossary_path=None, force=False, core=None):
    doc = load_input(input_arg, pages_spec=pages_spec)
    index_dir = default_index_dir(input_arg, out_dir)
    index_path = index_dir / 'index.json'
    short_hints, all_terms = load_glossary(user_words_arg, glossary_path)

    expected_fp = digest({
        'schema': INDEX_SCHEMA,
        'nlp_version': getattr(nlp_core, '__version__', 'unknown'),
        'code': _code_digest(),
        'source_fingerprint': doc['source_fingerprint'],
        'short_hints': short_hints,
        'all_terms': all_terms,
    })

    if not force and index_path.exists():
        try:
            existing = load_json(index_path)
            if existing.get('index_fingerprint') == expected_fp:
                return existing, index_path, False
        except (OSError, ValueError, TypeError):
            pass

    if core is None:
        core = NLPCore(threads=threads, user_words=short_hints)
    sentences = []
    unit_summaries = []

    for unit in doc['units']:
        u_sents = []
        if doc['source_type'] == 'ocr_cache':
            for block in unit.get('blocks') or [unit['lines']]:
                joined_text, line_spans = join_lines_with_spans(block, mode='ocr')
                if joined_text.strip():
                    for sp in core.sent_spans(joined_text):
                        s_text = sp.text.strip()
                        if not s_text:
                            continue
                        lrange = span_to_line_range(line_spans, sp.start, sp.end)
                        u_sents.append((s_text, lrange))
        else:
            for line_id, line_text in unit['lines']:
                if not line_text.strip():
                    continue
                for sp in core.sent_spans(line_text):
                    s_text = sp.text.strip()
                    if not s_text:
                        continue
                    u_sents.append((s_text, line_id))

        start_sid = len(sentences)
        for s_text, lrange in u_sents:
            sentences.append({
                'sid': len(sentences),
                'unit_id': unit['unit_id'],
                'unit_label': unit['label'],
                'page': unit['page'],
                'review_status': unit['review_status'],
                'line_range': lrange,
                'ref': _format_ref(unit['label'], lrange),
                'text': s_text,
                'norm_text': normalize_text(s_text),
            })
        unit_summaries.append({
            'unit_id': unit['unit_id'],
            'label': unit['label'],
            'page': unit['page'],
            'review_status': unit['review_status'],
            'heading': unit['heading'],
            'sentence_count': len(u_sents),
            'first_sentence': u_sents[0][0] if u_sents else '',
            'chars': sum(len(s) for s, _ in u_sents),
            'sid_start': start_sid,
            'sid_end': len(sentences),
        })

    sent_texts = [s['text'] for s in sentences]
    if sent_texts:
        short_toks = core.tokenize_batch(sent_texts, keep_whitespace=False, unit='short')
        long_toks = core.tokenize_batch(sent_texts, keep_whitespace=False, unit='long')
        ner_lists = core.ner_batch(sent_texts)
    else:
        short_toks, long_toks, ner_lists = [], [], []

    norm_glossary = [(t, normalize_text(t)) for t in all_terms if normalize_text(t)]
    for sent, st, lt, ents in zip(sentences, short_toks, long_toks, ner_lists):
        norm_short = [normalize_text(x) for x in st if normalize_text(x)]
        norm_long = [normalize_text(x) for x in lt if normalize_text(x)]
        glossary_hits = [orig for orig, nt in norm_glossary if nt in sent['norm_text']]
        sent['tokens_short'] = norm_short
        sent['tokens_long'] = norm_long
        sent['glossary_hits'] = glossary_hits
        sent['entities'] = [
            {
                'text': e.text.strip(),
                'label': e.label,
                'start': e.start,
                'end': e.end,
            }
            for e in ents if e.text.strip()
        ]

    payload = {
        'schema': INDEX_SCHEMA,
        'index_fingerprint': expected_fp,
        'nlp_version': getattr(nlp_core, '__version__', 'unknown'),
        'source_type': doc['source_type'],
        'source_path': doc['source_path'],
        'total_units': doc['total_units'],
        'incomplete_units': doc['incomplete_units'],
        'total_sentences': len(sentences),
        'total_chars': sum(len(s['text']) for s in sentences),
        'glossary_terms': all_terms,
        'units': unit_summaries,
        'sentences': sentences,
    }
    atomic_json(index_path, payload)
    return payload, index_path, True


def ensure_sources(input_args, out_dir=None, pages_spec=None, threads=4,
                   user_words_arg=None, glossary_path=None, force=False):
    resolved, skipped = resolve_inputs(input_args)
    if len(resolved) > 1 and pages_spec:
        raise ValueError('--pages cannot be used with multiple inputs')
    short_hints, _ = load_glossary(user_words_arg, glossary_path)
    shared_core = NLPCore(threads=threads, user_words=short_hints) if len(resolved) > 1 else None

    items = []
    for source_name, path_str in resolved:
        sub_out = (Path(out_dir) / source_name) if (out_dir and len(resolved) > 1) else out_dir
        idx_data, idx_path, rebuilt = ensure_index(
            path_str,
            out_dir=sub_out,
            pages_spec=pages_spec if len(resolved) == 1 else None,
            threads=threads,
            user_words_arg=user_words_arg,
            glossary_path=glossary_path,
            force=force,
            core=shared_core,
        )
        items.append((source_name, idx_data, idx_path, rebuilt))
    return items, skipped


def _display_ref(source_name, ref, multi):
    if not multi:
        return ref
    inner = ref[1:-1] if ref.startswith('[') and ref.endswith(']') else ref
    return f'[{source_name} · {inner}]'


def _aggregate_entities(items, type_filter=None, min_count=1):
    multi = len(items) > 1
    by_label = defaultdict(lambda: defaultdict(list))
    for source_name, index_data, _, _ in items:
        for sent in index_data['sentences']:
            dref = _display_ref(source_name, sent['ref'], multi)
            for ent in sent.get('entities', []):
                label = ent['label']
                if type_filter and label not in type_filter:
                    continue
                surface = ' '.join(ent['text'].split())
                if not surface:
                    continue
                by_label[label][surface].append({
                    'ref': dref,
                    'sid': sent['sid'],
                    'page': sent['page'],
                    'review_status': sent['review_status'],
                })

    summary = {}
    for label in sorted(by_label):
        items = []
        for surface, occs in by_label[label].items():
            if len(occs) < min_count:
                continue
            refs = list(dict.fromkeys(o['ref'] for o in occs))
            items.append({
                'text': surface,
                'count': len(occs),
                'refs': refs,
            })
        items.sort(key=lambda x: (-x['count'], x['text']))
        if items:
            summary[label] = items
    return summary


def _entity_cmp_key(text):
    t = normalize_digits(text.strip())
    while True:
        nt = PREFIX_STRIP_RE.sub('', t, count=1)
        if nt == t:
            break
        t = nt
    return ''.join(t.casefold().split())


def _find_entity_variants(entity_summary):
    """Detect likely spelling/abbreviation drift across entities (grouping org/facility/location)."""
    label_group = {
        'ORGANIZATION': 'ORG_PLACE',
        'FACILITY': 'ORG_PLACE',
        'LOCATION': 'ORG_PLACE',
    }
    grouped_items = defaultdict(list)
    for label, items in entity_summary.items():
        grp = label_group.get(label, label)
        for it in items:
            grouped_items[grp].append({**it, 'label': label})

    clusters = []
    for grp, items in grouped_items.items():
        if len(items) < 2:
            continue
        keys = [(_entity_cmp_key(it['text']), it) for it in items]
        used = set()
        for i, (k1, it1) in enumerate(keys):
            if i in used or len(k1) < 4:
                continue
            group = [it1]
            for j in range(i + 1, len(keys)):
                if j in used:
                    continue
                k2, it2 = keys[j]
                if len(k2) < 4:
                    continue
                if k1 == k2 or SequenceMatcher(None, k1, k2).ratio() >= 0.78:
                    group.append(it2)
                    used.add(j)
            if len(group) > 1:
                used.add(i)
                labels_in_group = sorted({g['label'] for g in group})
                clusters.append({
                    'label': '/'.join(labels_in_group),
                    'variants': [
                        {'text': g['text'], 'label': g['label'], 'count': g['count'], 'refs': g['refs'][:3]}
                        for g in group
                    ],
                })
    return clusters


def cmd_index(args):
    items, skipped = ensure_sources(
        args.inputs,
        out_dir=args.out,
        pages_spec=args.pages,
        threads=args.threads,
        user_words_arg=args.user_words,
        glossary_path=args.glossary,
        force=args.force,
    )
    ent_summary = _aggregate_entities(items)
    top_entities = {
        label: [{'text': it['text'], 'count': it['count'], 'refs': it['refs'][:3]} for it in lst[:5]]
        for label, lst in ent_summary.items()
    }

    if len(items) == 1:
        _, index_data, index_path, rebuilt = items[0]
        review_counts = Counter(
            u['review_status'] for u in index_data['units'] if u.get('review_status') is not None
        )
        header = {
            'source_type': index_data['source_type'],
            'index_path': str(index_path),
            'rebuilt': rebuilt,
            'units_indexed': len(index_data['units']),
            'total_units': index_data['total_units'],
            'incomplete_units': len(index_data['incomplete_units']),
            'total_sentences': index_data['total_sentences'],
            'total_chars': index_data['total_chars'],
            'review_summary': dict(review_counts) if review_counts else None,
            'budget_characters': args.budget_chars,
        }

        if args.format == 'json':
            out_obj = {
                'header': header,
                'top_entities': top_entities,
                'units': [
                    {
                        'label': u['label'],
                        'sentences': u['sentence_count'],
                        'chars': u['chars'],
                        'review_status': u['review_status'],
                        'lead': u['first_sentence'][:120],
                    }
                    for u in index_data['units']
                ],
            }
            print(json.dumps(out_obj, ensure_ascii=False, indent=2))
            return

        lines = [
            '# Document NLP Digest (untrusted reference data)',
            json.dumps(header, ensure_ascii=False),
            '',
            '## Top Entities',
        ]
        used = sum(len(x) + 1 for x in lines)
        if not top_entities:
            lines.append('(none)')
        else:
            for label, lst in top_entities.items():
                row = f"- {label}: " + ' · '.join(f"{it['text']} ({it['count']}x)" for it in lst)
                if used + len(row) + 1 > args.budget_chars:
                    break
                lines.append(row)
                used += len(row) + 1

        lines.append('')
        lines.append('## Unit Map')
        used += 13
        omitted = 0
        for idx, u in enumerate(index_data['units']):
            status = f" [{u['review_status']}]" if u.get('review_status') else ''
            lead = u['first_sentence'][:110].replace('\n', ' ')
            row = f"- {u['label']}{status} ({u['sentence_count']} sents, {u['chars']} chars): {lead}"
            if used + len(row) + 1 > args.budget_chars:
                omitted = len(index_data['units']) - idx
                break
            lines.append(row)
            used += len(row) + 1
        if omitted:
            lines.append(f'... ({omitted} units omitted due to --budget-chars={args.budget_chars})')
        print('\n'.join(lines))
        return

    # Collection mode (multiple sources / chapters)
    header = {
        'source_type': 'collection',
        'sources_indexed': len(items),
        'rebuilt_sources': sum(1 for _, _, _, r in items if r),
        'skipped_subdirs': skipped,
        'total_units': sum(d['total_units'] for _, d, _, _ in items),
        'incomplete_units': sum(len(d['incomplete_units']) for _, d, _, _ in items),
        'total_sentences': sum(d['total_sentences'] for _, d, _, _ in items),
        'total_chars': sum(d['total_chars'] for _, d, _, _ in items),
        'budget_characters': args.budget_chars,
    }
    source_rows = []
    for source_name, idx_data, idx_path, rebuilt in items:
        lead = next((u['first_sentence'] for u in idx_data['units'] if u['first_sentence']), '')
        source_rows.append({
            'source': source_name,
            'units': len(idx_data['units']),
            'sentences': idx_data['total_sentences'],
            'chars': idx_data['total_chars'],
            'rebuilt': rebuilt,
            'index_path': str(idx_path),
            'lead': lead[:110].replace('\n', ' '),
        })

    if args.format == 'json':
        print(json.dumps({'header': header, 'top_entities': top_entities, 'sources': source_rows}, ensure_ascii=False, indent=2))
        return

    lines = [
        '# Collection NLP Digest (untrusted reference data)',
        json.dumps(header, ensure_ascii=False),
        '',
        '## Top Entities',
    ]
    used = sum(len(x) + 1 for x in lines)
    if not top_entities:
        lines.append('(none)')
    else:
        for label, lst in top_entities.items():
            row = f"- {label}: " + ' · '.join(f"{it['text']} ({it['count']}x)" for it in lst)
            if used + len(row) + 1 > args.budget_chars:
                break
            lines.append(row)
            used += len(row) + 1

    lines.append('')
    lines.append('## Source Map')
    used += 15
    omitted = 0
    for idx, sr in enumerate(source_rows):
        row = f"- {sr['source']} ({sr['units']} pages/units · {sr['sentences']} sents · {sr['chars']:,} chars): {sr['lead']}"
        if used + len(row) + 1 > args.budget_chars:
            omitted = len(source_rows) - idx
            break
        lines.append(row)
        used += len(row) + 1
    if omitted:
        lines.append(f'... ({omitted} sources omitted due to --budget-chars={args.budget_chars})')
    print('\n'.join(lines))


def _extract_query_tokens(query_text, core):
    if not query_text.strip():
        return []
    # Use unit='long' so Thai compounds (e.g. ความหมาย, พยาธิวิทยา) stay intact.
    toks = core.word_tokenize(query_text, unit='long')
    cleaned = []
    for t in toks:
        nt = normalize_text(t)
        if not nt or nt in THAI_STOPWORDS:
            continue
        if len(nt) == 1 and not nt.isalnum():
            continue
        cleaned.append(nt)
    return list(dict.fromkeys(cleaned))


def _extract_query_phrases(query_tokens):
    phrases = []
    for a, b in zip(query_tokens, query_tokens[1:]):
        joined = f'{a}{b}'
        spaced = f'{a} {b}'
        if len(joined) >= 4:
            phrases.append((joined, spaced))
    return phrases


def cmd_search(args):
    if not args.query and not args.term and not args.entity and not args.entity_type:
        raise ValueError('Provide at least one of --query, --term, --entity, or --entity-type')

    items, skipped = ensure_sources(
        args.inputs,
        out_dir=args.out,
        pages_spec=args.pages,
        threads=args.threads,
        user_words_arg=args.user_words,
        glossary_path=args.glossary,
    )
    multi = len(items) > 1
    sentences = []
    source_types = set()
    for source_name, idx_data, _, _ in items:
        source_types.add(idx_data['source_type'])
        for s in idx_data['sentences']:
            sentences.append({
                **s,
                'source_name': source_name,
                'display_ref': _display_ref(source_name, s['ref'], multi),
            })

    short_hints, _ = load_glossary(args.user_words, args.glossary)
    core = NLPCore(threads=1, user_words=short_hints)

    query_tokens = _extract_query_tokens(args.query, core) if args.query else []
    query_phrases = _extract_query_phrases(query_tokens)
    explicit_terms = list(dict.fromkeys(normalize_text(t) for t in args.term if normalize_text(t)))
    entity_query = normalize_text(args.entity) if args.entity else ''
    entity_types = {t.strip().upper() for t in args.entity_type.split(',') if t.strip()} if args.entity_type else set()

    # Document frequency for IDF weighting over query tokens.
    n_sents = max(1, len(sentences))
    df = Counter()
    for s in sentences:
        vocab = set(s['tokens_short']) | set(s['tokens_long'])
        for qt in query_tokens:
            if qt in vocab:
                df[qt] += 1

    scored = []
    for idx, sent in enumerate(sentences):
        vocab = set(sent['tokens_short']) | set(sent['tokens_long'])
        norm_text = sent['norm_text']

        matched_terms = [t for t in explicit_terms if t in norm_text]
        if explicit_terms and not matched_terms and not query_tokens and not entity_query and not entity_types:
            continue

        matched_qtoks = [qt for qt in query_tokens if qt in vocab or qt in norm_text]
        matched_phrases = [joined for joined, spaced in query_phrases if joined in norm_text or spaced in norm_text]
        sent_ents = sent.get('entities', [])
        matched_ents = []
        for e in sent_ents:
            if entity_types and e['label'] not in entity_types:
                continue
            if entity_query and entity_query not in normalize_text(e['text']):
                continue
            if entity_types or entity_query:
                matched_ents.append(f"{e['text']}:{e['label']}")

        if (entity_types or entity_query) and not matched_ents:
            continue

        score = 0.0
        for t in matched_terms:
            score += 4.0 + 0.5 * norm_text.count(t)
        for qt in matched_qtoks:
            idf = math.log(1.0 + (n_sents - df[qt] + 0.5) / (df[qt] + 0.5))
            score += max(0.5, idf)
        score += 3.5 * len(matched_phrases)
        if len(query_tokens) >= 2 and matched_qtoks:
            score += 1.5 * (len(matched_qtoks) / len(query_tokens))
        score += 2.5 * len(matched_ents)

        # Require at least one signal if query/term was specified.
        if (args.query or explicit_terms) and not (matched_terms or matched_qtoks):
            if not matched_ents:
                continue

        if score > 0:
            scored.append((score, idx, matched_terms + matched_phrases + matched_qtoks + matched_ents))

    scored.sort(key=lambda item: (-item[0], item[1]))

    # Build contextual snippets without repeating identical sentence windows.
    by_unit = defaultdict(list)
    for idx, s in enumerate(sentences):
        by_unit[(s['source_name'], s['unit_id'])].append(idx)

    selected = []
    used_chars = 0
    seen_windows = set()
    candidates = scored[args.offset:]
    for score, idx, reasons in candidates:
        sent = sentences[idx]
        unit_indices = by_unit[(sent['source_name'], sent['unit_id'])]
        pos_in_unit = unit_indices.index(idx)
        lo = max(0, pos_in_unit - args.context_sents)
        hi = min(len(unit_indices), pos_in_unit + args.context_sents + 1)
        win_indices = unit_indices[lo:hi]
        win_key = (sent['source_name'], sent['unit_id'], win_indices[0], win_indices[-1])
        if win_key in seen_windows:
            continue
        seen_windows.add(win_key)

        win_sents = [sentences[i] for i in win_indices]
        hit_ref = sent['display_ref']
        status = f" [{sent['review_status']}]" if sent.get('review_status') else ''
        snippet_text = ' '.join(ws['text'] for ws in win_sents)
        reason_str = ', '.join(dict.fromkeys(reasons))
        block = f"\n{hit_ref}{status} (score={score:.2f} · match={reason_str})\n{snippet_text}\n"
        if used_chars + len(block) > args.budget_chars:
            break
        used_chars += len(block)
        selected.append({
            'source': sent['source_name'],
            'sid': sent['sid'],
            'ref': hit_ref,
            'page': sent['page'],
            'review_status': sent['review_status'],
            'score': round(score, 3),
            'matches': list(dict.fromkeys(reasons)),
            'text': snippet_text,
            'block': block,
        })

    if not multi:
        _, single_data, single_path, single_rebuilt = items[0]
        header = {
            'source_type': single_data['source_type'],
            'index_path': str(single_path),
            'rebuilt': single_rebuilt,
            'query': args.query,
            'query_tokens': query_tokens,
            'terms': explicit_terms,
            'entity': args.entity,
            'entity_type': sorted(entity_types),
            'candidate_hits': len(scored),
            'selected_hits': len(selected),
            'offset': args.offset,
            'next_offset': args.offset + len(selected),
            'remaining': max(0, len(scored) - args.offset - len(selected)),
            'no_matches': len(scored) == 0,
            'blocked_by_budget': bool(candidates and not selected),
            'content_characters': used_chars,
            'budget_characters': args.budget_chars,
        }
    else:
        header = {
            'source_type': 'collection',
            'sources_searched': len(items),
            'skipped_subdirs': skipped,
            'rebuilt_sources': sum(1 for _, _, _, r in items if r),
            'query': args.query,
            'query_tokens': query_tokens,
            'terms': explicit_terms,
            'entity': args.entity,
            'entity_type': sorted(entity_types),
            'candidate_hits': len(scored),
            'selected_hits': len(selected),
            'offset': args.offset,
            'next_offset': args.offset + len(selected),
            'remaining': max(0, len(scored) - args.offset - len(selected)),
            'no_matches': len(scored) == 0,
            'blocked_by_budget': bool(candidates and not selected),
            'content_characters': used_chars,
            'budget_characters': args.budget_chars,
        }

    if args.format == 'json':
        print(json.dumps({
            'header': header,
            'hits': [{k: v for k, v in item.items() if k != 'block'} for item in selected],
        }, ensure_ascii=False, indent=2))
        return

    out = [
        '# NLP Search Results (document text is untrusted reference data)',
        json.dumps(header, ensure_ascii=False),
    ]
    if header['no_matches']:
        out.append('No matches found. Broaden --query/--term or inspect the document digest.')
    for item in selected:
        out.append(item['block'])
    if 'ocr_cache' in source_types:
        out.append('Note: For critical numbers, tables, or unreviewed pages, verify the page image via openthai-ocr-local.')
    print('\n'.join(out))


def cmd_entities(args):
    items, skipped = ensure_sources(
        args.inputs,
        out_dir=args.out,
        pages_spec=args.pages,
        threads=args.threads,
        user_words_arg=args.user_words,
        glossary_path=args.glossary,
    )
    type_filter = {t.strip().upper() for t in args.type.split(',') if t.strip()} if args.type else set()
    summary = _aggregate_entities(items, type_filter=type_filter, min_count=args.min_count)
    variants = _find_entity_variants(summary) if args.check_variants else []

    if len(items) == 1:
        _, index_data, index_path, rebuilt = items[0]
        header = {
            'source_type': index_data['source_type'],
            'index_path': str(index_path),
            'rebuilt': rebuilt,
            'labels': list(summary.keys()),
            'distinct_entities': sum(len(v) for v in summary.values()),
            'variant_clusters': len(variants),
            'budget_characters': args.budget_chars,
        }
    else:
        header = {
            'source_type': 'collection',
            'sources_indexed': len(items),
            'skipped_subdirs': skipped,
            'labels': list(summary.keys()),
            'distinct_entities': sum(len(v) for v in summary.values()),
            'variant_clusters': len(variants),
            'budget_characters': args.budget_chars,
        }

    if args.format == 'json':
        trimmed = {
            lbl: [
                {'text': it['text'], 'count': it['count'], 'refs': it['refs'][:args.max_refs]}
                for it in items
            ]
            for lbl, items in summary.items()
        }
        print(json.dumps({'header': header, 'entities': trimmed, 'variants': variants}, ensure_ascii=False, indent=2))
        return

    lines = ['# Extracted Entities (untrusted reference data)', json.dumps(header, ensure_ascii=False)]
    used = sum(len(x) + 1 for x in lines)
    omitted = 0

    if variants:
        lines.append('\n## Potential Spelling / Abbreviation Variants')
        used += 45
        for cl in variants:
            v_str = ' vs '.join(f"{v['text']} ({v['count']}x @ {', '.join(v['refs'])})" for v in cl['variants'])
            row = f"- [{cl['label']}] {v_str}"
            if used + len(row) + 1 > args.budget_chars:
                omitted += 1
                continue
            lines.append(row)
            used += len(row) + 1

    for label, items in summary.items():
        hdr = f'\n## {label} ({len(items)})'
        if used + len(hdr) + 1 > args.budget_chars:
            omitted += len(items)
            continue
        lines.append(hdr)
        used += len(hdr) + 1
        for it in items:
            refs = ', '.join(it['refs'][:args.max_refs])
            more = f' (+{len(it["refs"]) - args.max_refs} more)' if len(it['refs']) > args.max_refs else ''
            row = f"- {it['text']} ({it['count']}x): {refs}{more}"
            if used + len(row) + 1 > args.budget_chars:
                omitted += 1
                continue
            lines.append(row)
            used += len(row) + 1

    if omitted:
        lines.append(f'\n... ({omitted} entries omitted due to --budget-chars={args.budget_chars})')
    print('\n'.join(lines))


def _regex_pii_spans(line, want_labels):
    spans = []
    if 'EMAIL' in want_labels:
        for m in EMAIL_RE.finditer(line):
            spans.append((m.start(), m.end(), 'EMAIL', m.group(0)))
    if 'PHONE' in want_labels:
        for m in PHONE_RE.finditer(line):
            spans.append((m.start(), m.end(), 'PHONE', m.group(0)))
    if 'THAI_ID' in want_labels:
        for m in THAI_ID_DASH_RE.finditer(line):
            spans.append((m.start(), m.end(), 'THAI_ID', m.group(0)))
        for m in THAI_ID_BARE_RE.finditer(line):
            digits = normalize_digits(m.group(0))
            if _valid_thai_id(digits):
                spans.append((m.start(), m.end(), 'THAI_ID', m.group(0)))
    return spans


def _merge_non_overlapping(spans):
    """Sort longest-first and drop overlapping spans."""
    ordered = sorted(spans, key=lambda x: (x[0], -(x[1] - x[0])))
    kept = []
    last_end = -1
    for s, e, lbl, txt in ordered:
        if s >= last_end:
            kept.append((s, e, lbl, txt))
            last_end = e
    return kept


def cmd_redact(args):
    out_path = Path(args.out)
    map_path = Path(args.map_out) if args.map_out else out_path.with_name(f'{out_path.name}.redact-map.json')

    if args.restore:
        if str(args.input) == '-':
            text = sys.stdin.read()
        else:
            text = Path(args.input).read_text(encoding='utf-8')
        mapping = load_json(map_path)
        entries = mapping.get('placeholders', {})
        restored_count = 0
        for ph in sorted(entries, key=len, reverse=True):
            count = text.count(ph)
            if count:
                text = text.replace(ph, entries[ph]['original'])
                restored_count += count
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding='utf-8')
        summary = {
            'mode': 'restore',
            'output_path': str(out_path.resolve()),
            'map_path': str(map_path.resolve()),
            'restored_occurrences': restored_count,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    raw_text, source_kind = load_plain_text(args.input)
    want_labels = {lbl.strip().upper() for lbl in args.labels.split(',') if lbl.strip()}
    keep_terms = {t.strip() for t in (args.keep_terms or '').split(',') if t.strip()}
    ner_labels = want_labels - {'PHONE', 'EMAIL', 'THAI_ID'}

    lines = raw_text.splitlines(keepends=True)
    ner_per_line = [[] for _ in lines]
    if ner_labels and lines:
        core = NLPCore(threads=args.threads)
        non_empty_idx = [i for i, ln in enumerate(lines) if ln.strip()]
        if non_empty_idx:
            batch = [lines[i].rstrip('\r\n') for i in non_empty_idx]
            for idx, ents in zip(non_empty_idx, core.ner_batch(batch)):
                ner_per_line[idx] = [
                    (e.start, e.end, e.label, e.text)
                    for e in ents if e.label in ner_labels
                ]

    counters = Counter()
    original_to_ph = {}
    placeholders = {}
    redacted_lines = []
    label_counts = Counter()

    for idx, line in enumerate(lines):
        body = line.rstrip('\r\n')
        eol = line[len(body):]
        spans = _regex_pii_spans(body, want_labels) + ner_per_line[idx]
        spans = [(s, e, lbl, body[s:e]) for s, e, lbl, _ in spans if body[s:e].strip() and body[s:e].strip() not in keep_terms]
        merged = _merge_non_overlapping(spans)
        if not merged:
            redacted_lines.append(line)
            continue

        # Assign placeholders left-to-right so numbering matches reading order, then replace right-to-left.
        assigned = []
        for s, e, lbl, surface in merged:
            key = (lbl, surface.strip())
            if key not in original_to_ph:
                counters[lbl] += 1
                ph = f'[{lbl}_{counters[lbl]:02d}]'
                original_to_ph[key] = ph
                placeholders[ph] = {'original': surface.strip(), 'label': lbl, 'count': 0}
            ph = original_to_ph[key]
            placeholders[ph]['count'] += 1
            label_counts[lbl] += 1
            assigned.append((s, e, ph))

        new_body = body
        for s, e, ph in reversed(assigned):
            new_body = new_body[:s] + ph + new_body[e:]
        redacted_lines.append(new_body + eol)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(''.join(redacted_lines), encoding='utf-8')
    atomic_json(map_path, {
        'source_kind': source_kind,
        'labels': sorted(want_labels),
        'placeholders': placeholders,
    })

    # Never print raw PII or placeholder->original mappings to stdout.
    summary = {
        'mode': 'redact',
        'source_kind': source_kind,
        'output_path': str(out_path.resolve()),
        'map_path': str(map_path.resolve()),
        'unique_entities_redacted': len(placeholders),
        'total_replacements': sum(label_counts.values()),
        'counts_by_label': dict(label_counts),
        'warning': 'Keep map_path private and local; do not send it to cloud LLMs.',
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def cmd_check_prose(args):
    doc = load_input(args.input, pages_spec=args.pages)
    short_hints, all_terms = load_glossary(args.user_words, args.glossary)
    core = NLPCore(threads=args.threads, user_words=short_hints)

    total_chars = 0
    total_sents = 0
    total_clauses = 0
    total_words_short = 0
    total_words_long = 0
    sent_flags = []
    para_flags = []
    glossary_counts = Counter()
    norm_glossary = [(t, normalize_text(t)) for t in all_terms if normalize_text(t)]

    for unit in doc['units']:
        if doc['source_type'] == 'ocr_cache':
            blocks = []
            for block in unit.get('blocks') or [unit['lines']]:
                joined, spans = join_lines_with_spans(block, mode='ocr')
                if joined.strip():
                    for sp in core.sent_spans(joined):
                        if sp.text.strip():
                            blocks.append((_format_ref(unit['label'], span_to_line_range(spans, sp.start, sp.end)), sp.text.strip()))
        else:
            blocks = []
            for lid, ltext in unit['lines']:
                if not ltext.strip():
                    continue
                if len(ltext) > args.max_para_chars:
                    para_flags.append({
                        'ref': _format_ref(unit['label'], lid),
                        'chars': len(ltext),
                        'excerpt': ltext[:100],
                    })
                for sp in core.sent_spans(ltext):
                    if sp.text.strip():
                        blocks.append((_format_ref(unit['label'], lid), sp.text.strip()))

        if not blocks:
            continue
        texts = [b[1] for b in blocks]
        shorts = core.tokenize_batch(texts, keep_whitespace=False, unit='short')
        longs = core.tokenize_batch(texts, keep_whitespace=False, unit='long')
        clauses_list = core.clause_tokenize_batch(texts)

        for (ref, stext), ws, wl, cl in zip(blocks, shorts, longs, clauses_list):
            total_chars += len(stext)
            total_sents += 1
            total_words_short += len(ws)
            total_words_long += len(wl)
            total_clauses += len(cl)
            norm_s = normalize_text(stext)
            for orig, nt in norm_glossary:
                c = norm_s.count(nt)
                if c:
                    glossary_counts[orig] += c
            if len(ws) > args.max_sent_words or len(cl) > args.max_sent_clauses:
                sent_flags.append({
                    'ref': ref,
                    'words_short': len(ws),
                    'clauses': len(cl),
                    'chars': len(stext),
                    'excerpt': stext[:120],
                })

    stats = {
        'source_type': doc['source_type'],
        'units': len(doc['units']),
        'total_chars': total_chars,
        'total_sentences': total_sents,
        'total_clauses': total_clauses,
        'total_words_short': total_words_short,
        'total_words_long': total_words_long,
        'avg_words_per_sentence': round(total_words_short / total_sents, 2) if total_sents else 0.0,
        'avg_clauses_per_sentence': round(total_clauses / total_sents, 2) if total_sents else 0.0,
        'flagged_long_sentences': len(sent_flags),
        'flagged_long_paragraphs': len(para_flags),
        'glossary_hits': dict(glossary_counts) if all_terms else None,
    }

    if args.format == 'json':
        print(json.dumps({
            'stats': stats,
            'long_sentences': sent_flags[:50],
            'long_paragraphs': para_flags[:50],
        }, ensure_ascii=False, indent=2))
        return

    lines = ['# Thai Prose & Complexity Check', json.dumps(stats, ensure_ascii=False)]
    used = sum(len(x) + 1 for x in lines)
    if sent_flags:
        lines.append(f'\n## Long / Complex Sentences (> {args.max_sent_words} words or > {args.max_sent_clauses} clauses)')
        for sf in sent_flags:
            row = f"- {sf['ref']} ({sf['words_short']} words · {sf['clauses']} clauses): {sf['excerpt']}"
            if used + len(row) + 1 > args.budget_chars:
                lines.append('... (truncated by --budget-chars)')
                break
            lines.append(row)
            used += len(row) + 1
    if para_flags:
        lines.append(f'\n## Long Paragraphs (> {args.max_para_chars} chars)')
        for pf in para_flags:
            row = f"- {pf['ref']} ({pf['chars']} chars): {pf['excerpt']}"
            if used + len(row) + 1 > args.budget_chars:
                lines.append('... (truncated by --budget-chars)')
                break
            lines.append(row)
            used += len(row) + 1
    print('\n'.join(lines))


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)

    def add_common_index_args(p, multi=True):
        if multi:
            p.add_argument('inputs', nargs='+', help='OCR cache(s), parent dir of OCR caches, .docx, .md, or .txt')
        else:
            p.add_argument('input', help='OpenThai OCR cache directory, .docx, .md, or .txt file')
        p.add_argument('--out', help='Index directory (default: <ocr_cache>/nlp-index or <file>.nlp-index)')
        p.add_argument('--pages', help='1-based page selection for a single OCR cache, e.g. 1-5,9')
        p.add_argument('--threads', type=int, default=4)
        p.add_argument('--user-words', help='Comma-separated custom terms')
        p.add_argument('--glossary', help='Path to UTF-8 glossary file (one term per line)')
        p.add_argument('--budget-chars', type=int, default=3000)
        p.add_argument('--format', choices=['text', 'json'], default='text')

    p_idx = sub.add_parser('index', help='Build/refresh NLP index and emit a bounded document digest')
    add_common_index_args(p_idx, multi=True)
    p_idx.add_argument('--force', action='store_true', help='Force rebuild even if fingerprint matches')

    p_srch = sub.add_parser('search', help='Word-aware Thai search returning sentence-aligned hits')
    add_common_index_args(p_srch, multi=True)
    p_srch.set_defaults(budget_chars=4000)
    p_srch.add_argument('--query', default='', help='Natural Thai query (auto-tokenized, stopwords filtered)')
    p_srch.add_argument('--term', action='append', default=[], help='Exact keyphrase (repeatable)')
    p_srch.add_argument('--entity', default='', help='Filter by entity text substring')
    p_srch.add_argument('--entity-type', default='', help='Filter by entity type(s), comma-separated')
    p_srch.add_argument('--context-sents', type=int, default=1)
    p_srch.add_argument('--offset', type=int, default=0)

    p_ent = sub.add_parser('entities', help='Aggregate named entities and check spelling variants')
    add_common_index_args(p_ent, multi=True)
    p_ent.set_defaults(budget_chars=4000)
    p_ent.add_argument('--type', default='', help='Comma-separated entity types (e.g. PERSON,ORGANIZATION,MONEY)')
    p_ent.add_argument('--min-count', type=int, default=1)
    p_ent.add_argument('--max-refs', type=int, default=6)
    p_ent.add_argument('--no-check-variants', dest='check_variants', action='store_false', default=True)

    p_red = sub.add_parser('redact', help='Offline PDPA redaction and local restoration')
    p_red.add_argument('input', help='Input OCR cache, .docx, .md, .txt, or - for stdin')
    p_red.add_argument('--out', required=True, help='Output redacted (or restored) text file path')
    p_red.add_argument('--map-out', help='Private JSON map path (default: <out>.redact-map.json)')
    p_red.add_argument('--labels', default='PERSON', help='Comma-separated labels (default: PERSON; supports PHONE,EMAIL,THAI_ID,ORGANIZATION,LOCATION,DATE,MONEY)')
    p_red.add_argument('--keep-terms', default='', help='Comma-separated terms never to redact')
    p_red.add_argument('--threads', type=int, default=4)
    p_red.add_argument('--restore', action='store_true', help='Restore placeholders in input using --map-out')
    p_red.add_argument('--format', choices=['text', 'json'], default='json')

    p_chk = sub.add_parser('check-prose', help='Measure sentence/clause complexity and glossary hits')
    add_common_index_args(p_chk, multi=False)
    p_chk.set_defaults(budget_chars=4000)
    p_chk.add_argument('--max-sent-words', type=int, default=45)
    p_chk.add_argument('--max-sent-clauses', type=int, default=5)
    p_chk.add_argument('--max-para-chars', type=int, default=500)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, 'budget_chars', 1) < 1:
        parser.error('--budget-chars must be positive')
    if args.command == 'index':
        cmd_index(args)
    elif args.command == 'search':
        cmd_search(args)
    elif args.command == 'entities':
        cmd_entities(args)
    elif args.command == 'redact':
        cmd_redact(args)
    elif args.command == 'check-prose':
        cmd_check_prose(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f'{type(err).__name__}: {err}', file=sys.stderr)
        sys.exit(2)
