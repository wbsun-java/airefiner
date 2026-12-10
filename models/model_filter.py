"""
Model filtering - identifies text-based models suitable for content refinement.
"""

import re
from typing import Dict, List

from config.constants import ModelFiltering
from utils.logger import debug

# Date token: YYYY-MM-DD, 8-digit YYYYMMDD, MM-DD, or valid 4-digit MMDD (0101–1231)
_DATE_TOKEN = (
    r'(\d{4}-\d{2}-\d{2}'
    r'|\d{8}'
    r'|(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])'
    r'|(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))'
)
# Trailing date suffix, optionally followed by -preview / -exp / -beta
# e.g. gpt-4o-2024-11-20, claude-sonnet-4-20250514, gpt-4-0125-preview, grok-4-0709
_TRAILING_DATE = re.compile(rf'-{_DATE_TOKEN}(?:-(?:preview|exp|beta))?$')
# Inline date before a variant suffix, e.g. grok-4.20-0309-non-reasoning -> grok-4.20-non-reasoning
_INLINE_DATE = re.compile(rf'-{_DATE_TOKEN}(?=-)')
# Any date segment bounded by '-' or end-of-string (used for clean display names)
_DATE_SEGMENT = re.compile(rf'-{_DATE_TOKEN}(?=-|$)')


def clean_display_name(model_id: str) -> str:
    """
    Strip release date timestamps from a model ID for cleaner UI display.
    The original model_id is still preserved in model_name for provider API calls.
    e.g. 'grok-4.20-0309-non-reasoning' -> 'grok-4.20-non-reasoning'
         'grok-4.20-0309-reasoning'     -> 'grok-4.20-reasoning'
         'grok-4-0709'                  -> 'grok-4'
    """
    cleaned = _DATE_SEGMENT.sub('', model_id)
    return cleaned or model_id


def deduplicate_models(model_ids: List[str]) -> List[str]:
    """
    Keep base/undated models only. Dated snapshots are dropped when a base exists.
    If no base exists for a dated model, keep the latest snapshot as fallback.
    e.g. gpt-4o, gpt-4o-2024-05-13, gpt-4o-2024-11-20 -> gpt-4o
         grok-4.20-non-reasoning, grok-4.20-0309-non-reasoning -> grok-4.20-non-reasoning
    """
    model_set = set(model_ids)
    dated: Dict[str, list] = {}
    undated: List[str] = []

    for model_id in model_ids:
        m = _TRAILING_DATE.search(model_id)
        if m:
            base = model_id[:m.start()]
            dated.setdefault(base, []).append((model_id, m.group(1)))
            continue

        m = _INLINE_DATE.search(model_id)
        if m:
            base = model_id[:m.start()] + model_id[m.end():]
            dated.setdefault(base, []).append((model_id, m.group(1)))
            continue

        undated.append(model_id)

    result = list(undated)
    for base, versions in dated.items():
        latest = max(versions, key=lambda x: x[1])[0]
        if base not in model_set and clean_display_name(latest) not in model_set:
            result.append(latest)

    return sorted(result)


def natural_sort_key(text: str) -> list:
    """Sort key that treats numeric segments as integers for correct ordering.
    e.g. 'gpt-oss-20b' < 'gpt-oss-120b', 'llama-3.1' < 'llama-3.3'
    """
    return [int(s) if s.isdigit() else s.lower() for s in re.split(r'(\d+)', text)]


_WORD_SPLIT = re.compile(r'[-_.:/\s]+')
# Single-word keywords at least this long may also match the start of a word.
_PREFIX_MATCH_MIN_LEN = 5


def _split_words(text: str) -> List[str]:
    return [w for w in _WORD_SPLIT.split(text.lower()) if w]


def _keyword_matches(keyword: str, words: List[str]) -> bool:
    """
    Whole-word keyword matching against a model ID's words.
    - Multi-word keywords ('computer-use') must appear as consecutive words.
    - Single-word keywords match a word exactly, or as a word prefix when the
      keyword is long enough to be unambiguous ('health' -> 'healthcare').
    """
    kw_words = _split_words(keyword)
    if not kw_words:
        return False

    if len(kw_words) > 1:
        n = len(kw_words)
        return any(words[i:i + n] == kw_words for i in range(len(words) - n + 1))

    kw = kw_words[0]
    if len(kw) >= _PREFIX_MATCH_MIN_LEN:
        return any(w.startswith(kw) for w in words)
    return kw in words


def is_text_model(model_id: str, provider: str = "") -> bool:
    """
    Filter to identify text-based models suitable for content refinement.
    Uses whole-word keyword heuristics to exclude image/audio/video/embedding models.
    """
    words = _split_words(model_id)

    for keyword in ModelFiltering.NON_TEXT_KEYWORDS:
        if _keyword_matches(keyword, words):
            debug(f"🔎 Filtering out non-text model ({keyword}): {model_id}")
            return False

    for excluded in ModelFiltering.PROVIDER_EXCLUSIONS.get(provider, []) if provider else []:
        if _keyword_matches(excluded, words):
            debug(f"🔎 Filtering out provider-specific non-text model ({excluded}): {model_id}")
            return False

    return True
