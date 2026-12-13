# -*- coding: utf-8 -*-
"""Expressions joined from a dictionary are rarely in frequency lists. Their frequency can be estimated from the
words they are made of: an expression is never more common than the rarest of them."""
from .dictionaries import EXPRESSION_POS
from .morphemizer import Morphemizer, getMorphemizerByName

_GRAMMAR = ('助詞', '助動詞')


def expression_parts(m):
    """The words an expression is made of, without particles and endings; empty for other words"""
    if m.pos != EXPRESSION_POS:
        return []
    # the splitting without the dictionaries
    mecab = getMorphemizerByName('MecabMorphemizer')
    parts = Morphemizer.getMorphemesFromExpr(mecab, m.base)
    if len(parts) < 2:
        return []
    return [p.deinflected() for p in [p for p in parts if p.pos not in _GRAMMAR] or parts]
