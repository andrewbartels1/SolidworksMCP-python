"""Measure whether a skill helps: grade agent runs against the U-Joint sample.

A *task* is one prompt with an answer key; a *trial* is one agent session
on it; an *arm* is one setup (a model, an effort level, with or without a
skill). Trials are graded on what they saved, against the sample measured
by :mod:`.answer_key`, and their transcripts are reduced to process figures
(:mod:`.metrics`). :mod:`.report` compares arms with bootstrap intervals.
See ``openspec/changes/skill-evaluation-harness`` (#207).
"""
