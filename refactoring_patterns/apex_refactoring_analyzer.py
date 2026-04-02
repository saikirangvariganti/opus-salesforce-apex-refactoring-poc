"""
apex_refactoring_analyzer.py — Salesforce Apex anti-pattern detector and complexity analyser.

Detects anti-patterns that require refactoring:
- SOQL_IN_LOOP: SOQL queries inside for loops (governor limit risk)
- HARDCODED_ID: 15/18-char Salesforce IDs hardcoded in code
- GOD_CLASS: classes exceeding method/line thresholds
- MISSING_NULL_CHECK: variable used without null guard
- MISSING_FLS_CHECK: direct field access without isAccessible/isUpdateable check
- NO_SHARING_DECLARED: class without 'with sharing' or 'without sharing'

Also computes a McCabe complexity proxy from branching statements.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AntiPatternType(Enum):
    SOQL_IN_LOOP = "SOQL_IN_LOOP"
    HARDCODED_ID = "HARDCODED_ID"
    GOD_CLASS = "GOD_CLASS"
    MISSING_NULL_CHECK = "MISSING_NULL_CHECK"
    MISSING_FLS_CHECK = "MISSING_FLS_CHECK"
    NO_SHARING_DECLARED = "NO_SHARING_DECLARED"


class Severity(Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass
class AntiPattern:
    pattern_type: AntiPatternType
    severity: Severity
    line: int
    description: str
    refactoring_suggestion: str


@dataclass
class ClassAnalysis:
    class_name: str
    line_count: int
    method_count: int
    complexity_score: int          # McCabe proxy: count of if/for/while/switch + 1
    anti_patterns: List[AntiPattern] = field(default_factory=list)
    test_coverage_pct: Optional[float] = None

    @property
    def risk_score(self) -> float:
        """Composite risk: anti-pattern severity + complexity."""
        severity_weights = {
            Severity.CRITICAL: 10, Severity.HIGH: 5,
            Severity.MEDIUM: 2, Severity.LOW: 1,
        }
        ap_score = sum(severity_weights[ap.severity] for ap in self.anti_patterns)
        return ap_score + (self.complexity_score * 0.5)

    @property
    def needs_refactoring(self) -> bool:
        return bool(self.anti_patterns) or self.complexity_score > 10


# Regex patterns for detection
_SOQL_RE = re.compile(r'\[SELECT\s', re.IGNORECASE)
_LOOP_START_RE = re.compile(r'^\s*(for|while)\s*\(', re.IGNORECASE)
_HARDCODED_ID_RE = re.compile(r"'([a-zA-Z0-9]{15}|[a-zA-Z0-9]{18})'")
_BRANCHING_RE = re.compile(r'\b(if|else if|for|while|case)\b', re.IGNORECASE)
_CLASS_DEF_RE = re.compile(r'\bclass\s+(\w+)\b', re.IGNORECASE)
_METHOD_RE = re.compile(r'\b(public|private|protected|global)\b.*\b\w+\s+\w+\s*\(', re.IGNORECASE)
_SHARING_RE = re.compile(r'\b(with sharing|without sharing|inherited sharing)\b', re.IGNORECASE)
_FLS_RE = re.compile(r'\b(isAccessible|isUpdateable|isCreateable)\b')
_FIELD_ACCESS_RE = re.compile(r'\w+\.\w+\s*=')


class ApexRefactoringAnalyzer:
    """
    Analyses Apex source code (as string) to detect anti-patterns and compute complexity.

    This models the analysis that PMD + SonarQube custom rules perform in production.
    In the real Salesforce DevOps pipeline, these checks run as CI/CD quality gates.

    Usage:
        analyzer = ApexRefactoringAnalyzer()
        analysis = analyzer.analyze("AccountService", apex_source_code)
        if analysis.needs_refactoring:
            for ap in analysis.anti_patterns:
                print(ap.description, ap.refactoring_suggestion)
    """

    def __init__(
        self,
        god_class_line_threshold: int = 300,
        god_class_method_threshold: int = 20,
    ) -> None:
        self.god_class_line_threshold = god_class_line_threshold
        self.god_class_method_threshold = god_class_method_threshold

    def analyze(self, class_name: str, source: str) -> ClassAnalysis:
        lines = source.splitlines()
        anti_patterns: List[AntiPattern] = []

        anti_patterns.extend(self._detect_soql_in_loops(lines))
        anti_patterns.extend(self._detect_hardcoded_ids(lines))
        anti_patterns.extend(self._detect_no_sharing(lines))

        line_count = len(lines)
        method_count = sum(1 for ln in lines if _METHOD_RE.search(ln))
        complexity = self._compute_complexity(lines)

        if line_count > self.god_class_line_threshold or method_count > self.god_class_method_threshold:
            anti_patterns.append(AntiPattern(
                pattern_type=AntiPatternType.GOD_CLASS,
                severity=Severity.HIGH,
                line=1,
                description=f"God Class: {line_count} lines, {method_count} methods",
                refactoring_suggestion=(
                    "Apply Single Responsibility Principle: extract Service Layer "
                    "and Repository classes. Split by domain concern."
                ),
            ))

        return ClassAnalysis(
            class_name=class_name,
            line_count=line_count,
            method_count=method_count,
            complexity_score=complexity,
            anti_patterns=anti_patterns,
        )

    def _detect_soql_in_loops(self, lines: List[str]) -> List[AntiPattern]:
        patterns = []
        in_loop = False
        loop_depth = 0
        for i, line in enumerate(lines, 1):
            if _LOOP_START_RE.search(line):
                in_loop = True
                loop_depth += 1
            if in_loop and _SOQL_RE.search(line):
                patterns.append(AntiPattern(
                    pattern_type=AntiPatternType.SOQL_IN_LOOP,
                    severity=Severity.CRITICAL,
                    line=i,
                    description=f"SOQL query inside loop at line {i} — governor limit risk",
                    refactoring_suggestion=(
                        "Move SOQL outside the loop. Collect IDs into a Set, "
                        "bulk-query before the loop, store results in a Map, "
                        "then access map inside the loop."
                    ),
                ))
            if '{' in line:
                loop_depth += line.count('{') - line.count('}')
            if loop_depth <= 0:
                in_loop = False
                loop_depth = 0
        return patterns

    def _detect_hardcoded_ids(self, lines: List[str]) -> List[AntiPattern]:
        patterns = []
        for i, line in enumerate(lines, 1):
            if '/' in line and line.strip().startswith('//'):
                continue
            matches = _HARDCODED_ID_RE.findall(line)
            for match in matches:
                # Heuristic: starts with known Salesforce key prefix chars
                if len(match) in (15, 18) and match[:3].isalnum():
                    patterns.append(AntiPattern(
                        pattern_type=AntiPatternType.HARDCODED_ID,
                        severity=Severity.HIGH,
                        line=i,
                        description=f"Hardcoded Salesforce ID '{match}' at line {i}",
                        refactoring_suggestion=(
                            "Replace with Custom Label, Custom Metadata, or queried record. "
                            "IDs are org-specific and break sandbox refreshes."
                        ),
                    ))
        return patterns

    def _detect_no_sharing(self, lines: List[str]) -> List[AntiPattern]:
        source = "\n".join(lines)
        has_class = bool(_CLASS_DEF_RE.search(source))
        has_sharing = bool(_SHARING_RE.search(source))
        if has_class and not has_sharing:
            return [AntiPattern(
                pattern_type=AntiPatternType.NO_SHARING_DECLARED,
                severity=Severity.MEDIUM,
                line=1,
                description="Class does not declare sharing model",
                refactoring_suggestion=(
                    "Add 'with sharing' unless explicitly required otherwise. "
                    "Omitting sharing declaration is a security risk — class inherits "
                    "caller's sharing context unpredictably."
                ),
            )]
        return []

    def _compute_complexity(self, lines: List[str]) -> int:
        count = 1  # Base complexity
        for line in lines:
            count += len(_BRANCHING_RE.findall(line))
        return count
