"""
test_refactoring_analyzer.py — Tests for ApexRefactoringAnalyzer.

Covers:
- SOQL_IN_LOOP detection
- HARDCODED_ID detection
- GOD_CLASS detection
- NO_SHARING_DECLARED detection
- Complexity computation
- risk_score and needs_refactoring properties
- Clean class → no anti-patterns
"""
import pytest
from refactoring_patterns import (
    ApexRefactoringAnalyzer,
    AntiPattern,
    AntiPatternType,
    ClassAnalysis,
)
from refactoring_patterns.apex_refactoring_analyzer import Severity


@pytest.fixture
def analyzer():
    return ApexRefactoringAnalyzer()


# ---------------------------------------------------------------------------
# SOQL in Loop
# ---------------------------------------------------------------------------

class TestSoqlInLoop:
    def test_detects_soql_in_for_loop(self, analyzer, apex_with_soql_in_loop):
        result = analyzer.analyze("BadAccountService", apex_with_soql_in_loop)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert len(soql_patterns) >= 1

    def test_soql_in_loop_is_critical(self, analyzer, apex_with_soql_in_loop):
        result = analyzer.analyze("BadAccountService", apex_with_soql_in_loop)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert all(ap.severity == Severity.CRITICAL for ap in soql_patterns)

    def test_soql_in_loop_refactoring_suggestion_mentions_bulk(self, analyzer, apex_with_soql_in_loop):
        result = analyzer.analyze("BadAccountService", apex_with_soql_in_loop)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert soql_patterns
        assert "bulk" in soql_patterns[0].refactoring_suggestion.lower() or \
               "loop" in soql_patterns[0].refactoring_suggestion.lower()

    def test_no_soql_in_loop_for_clean_class(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert soql_patterns == []

    def test_soql_outside_loop_not_flagged(self, analyzer):
        source = """
public with sharing class SafeService {
    public void run() {
        List<Account> accs = [SELECT Id, Name FROM Account WHERE IsActive__c = true];
        for (Account acc : accs) {
            acc.Description = 'processed';
        }
        update accs;
    }
}
"""
        result = analyzer.analyze("SafeService", source)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert soql_patterns == []

    def test_soql_in_while_loop_flagged(self, analyzer):
        source = """
public with sharing class WhileService {
    public void run(Integer i) {
        while (i > 0) {
            List<Contact> cs = [SELECT Id FROM Contact LIMIT 1];
            i--;
        }
    }
}
"""
        result = analyzer.analyze("WhileService", source)
        soql_patterns = [ap for ap in result.anti_patterns
                         if ap.pattern_type == AntiPatternType.SOQL_IN_LOOP]
        assert len(soql_patterns) >= 1


# ---------------------------------------------------------------------------
# Hardcoded ID
# ---------------------------------------------------------------------------

class TestHardcodedId:
    def test_detects_hardcoded_18_char_id(self, analyzer, apex_with_hardcoded_id):
        result = analyzer.analyze("HardcodedIdService", apex_with_hardcoded_id)
        id_patterns = [ap for ap in result.anti_patterns
                       if ap.pattern_type == AntiPatternType.HARDCODED_ID]
        assert len(id_patterns) >= 1

    def test_hardcoded_id_severity_is_high(self, analyzer, apex_with_hardcoded_id):
        result = analyzer.analyze("HardcodedIdService", apex_with_hardcoded_id)
        id_patterns = [ap for ap in result.anti_patterns
                       if ap.pattern_type == AntiPatternType.HARDCODED_ID]
        assert all(ap.severity == Severity.HIGH for ap in id_patterns)

    def test_hardcoded_id_refactoring_mentions_custom_label(self, analyzer, apex_with_hardcoded_id):
        result = analyzer.analyze("HardcodedIdService", apex_with_hardcoded_id)
        id_patterns = [ap for ap in result.anti_patterns
                       if ap.pattern_type == AntiPatternType.HARDCODED_ID]
        assert id_patterns
        suggestion = id_patterns[0].refactoring_suggestion.lower()
        assert "custom label" in suggestion or "custom metadata" in suggestion

    def test_no_hardcoded_id_in_clean_class(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        id_patterns = [ap for ap in result.anti_patterns
                       if ap.pattern_type == AntiPatternType.HARDCODED_ID]
        assert id_patterns == []

    def test_short_string_not_flagged_as_id(self, analyzer):
        source = """
public with sharing class ShortStringService {
    String code = 'ABC123';
}
"""
        result = analyzer.analyze("ShortStringService", source)
        id_patterns = [ap for ap in result.anti_patterns
                       if ap.pattern_type == AntiPatternType.HARDCODED_ID]
        assert id_patterns == []


# ---------------------------------------------------------------------------
# No Sharing Declared
# ---------------------------------------------------------------------------

class TestNoSharingDeclared:
    def test_detects_missing_sharing(self, analyzer, apex_no_sharing):
        result = analyzer.analyze("NoSharingClass", apex_no_sharing)
        sharing_patterns = [ap for ap in result.anti_patterns
                            if ap.pattern_type == AntiPatternType.NO_SHARING_DECLARED]
        assert len(sharing_patterns) == 1

    def test_no_sharing_severity_is_medium(self, analyzer, apex_no_sharing):
        result = analyzer.analyze("NoSharingClass", apex_no_sharing)
        sharing_patterns = [ap for ap in result.anti_patterns
                            if ap.pattern_type == AntiPatternType.NO_SHARING_DECLARED]
        assert sharing_patterns[0].severity == Severity.MEDIUM

    def test_with_sharing_not_flagged(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        sharing_patterns = [ap for ap in result.anti_patterns
                            if ap.pattern_type == AntiPatternType.NO_SHARING_DECLARED]
        assert sharing_patterns == []

    def test_without_sharing_not_flagged(self, analyzer):
        source = """
public without sharing class SystemService {
    public void run() {}
}
"""
        result = analyzer.analyze("SystemService", source)
        sharing_patterns = [ap for ap in result.anti_patterns
                            if ap.pattern_type == AntiPatternType.NO_SHARING_DECLARED]
        assert sharing_patterns == []

    def test_inherited_sharing_not_flagged(self, analyzer):
        source = """
public inherited sharing class InheritedService {
    public void run() {}
}
"""
        result = analyzer.analyze("InheritedService", source)
        sharing_patterns = [ap for ap in result.anti_patterns
                            if ap.pattern_type == AntiPatternType.NO_SHARING_DECLARED]
        assert sharing_patterns == []


# ---------------------------------------------------------------------------
# God Class
# ---------------------------------------------------------------------------

class TestGodClass:
    def test_detects_god_class_by_method_count(self, analyzer, apex_god_class):
        result = analyzer.analyze("GodClass", apex_god_class)
        god_patterns = [ap for ap in result.anti_patterns
                        if ap.pattern_type == AntiPatternType.GOD_CLASS]
        assert len(god_patterns) == 1

    def test_god_class_severity_is_high(self, analyzer, apex_god_class):
        result = analyzer.analyze("GodClass", apex_god_class)
        god_patterns = [ap for ap in result.anti_patterns
                        if ap.pattern_type == AntiPatternType.GOD_CLASS]
        assert god_patterns[0].severity == Severity.HIGH

    def test_god_class_refactoring_mentions_srp(self, analyzer, apex_god_class):
        result = analyzer.analyze("GodClass", apex_god_class)
        god_patterns = [ap for ap in result.anti_patterns
                        if ap.pattern_type == AntiPatternType.GOD_CLASS]
        assert "Single Responsibility" in god_patterns[0].refactoring_suggestion or \
               "Service Layer" in god_patterns[0].refactoring_suggestion

    def test_small_class_not_god_class(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        god_patterns = [ap for ap in result.anti_patterns
                        if ap.pattern_type == AntiPatternType.GOD_CLASS]
        assert god_patterns == []

    def test_custom_threshold_reduces_god_class_trigger(self):
        analyzer_strict = ApexRefactoringAnalyzer(
            god_class_line_threshold=50,
            god_class_method_threshold=3,
        )
        source = """
public with sharing class BigService {
    public void a() {}
    public void b() {}
    public void c() {}
    public void d() {}
}
"""
        result = analyzer_strict.analyze("BigService", source)
        god_patterns = [ap for ap in result.anti_patterns
                        if ap.pattern_type == AntiPatternType.GOD_CLASS]
        assert len(god_patterns) == 1


# ---------------------------------------------------------------------------
# Complexity
# ---------------------------------------------------------------------------

class TestComplexity:
    def test_base_complexity_is_one(self, analyzer):
        source = "public with sharing class Empty {}"
        result = analyzer.analyze("Empty", source)
        assert result.complexity_score >= 1

    def test_branching_increases_complexity(self, analyzer):
        source = """
public with sharing class BranchService {
    public void run(Boolean a, Boolean b) {
        if (a) { System.debug('a'); }
        if (b) { System.debug('b'); }
        for (Integer i = 0; i < 10; i++) {}
        while (a) { break; }
    }
}
"""
        result = analyzer.analyze("BranchService", source)
        # if, if, for, while = 4 branches + base 1
        assert result.complexity_score >= 5

    def test_needs_refactoring_high_complexity(self, analyzer):
        branches = "\n".join(f"        if (x) {{ y = {i}; }}" for i in range(15))
        source = f"""
public with sharing class ComplexService {{
    public void run(Boolean x) {{
{branches}
    }}
}}
"""
        result = analyzer.analyze("ComplexService", source)
        assert result.needs_refactoring is True

    def test_needs_refactoring_false_for_clean_class(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        assert result.needs_refactoring is False


# ---------------------------------------------------------------------------
# ClassAnalysis risk_score
# ---------------------------------------------------------------------------

class TestRiskScore:
    def test_risk_score_zero_for_no_antipatterns(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        assert result.anti_patterns == []
        assert result.risk_score == result.complexity_score * 0.5

    def test_risk_score_increases_with_critical_pattern(self, analyzer, apex_with_soql_in_loop):
        result = analyzer.analyze("BadService", apex_with_soql_in_loop)
        critical_count = sum(1 for ap in result.anti_patterns
                             if ap.severity == Severity.CRITICAL)
        assert result.risk_score >= critical_count * 10

    def test_class_analysis_fields(self, analyzer, minimal_apex_source):
        result = analyzer.analyze("AccountService", minimal_apex_source)
        assert result.class_name == "AccountService"
        assert result.line_count > 0
        assert result.complexity_score >= 1
        assert isinstance(result.anti_patterns, list)
