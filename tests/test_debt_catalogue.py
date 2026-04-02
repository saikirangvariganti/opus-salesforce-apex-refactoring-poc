"""
test_debt_catalogue.py — Tests for DebtItem, DebtCatalogue, and prioritisation logic.

Covers:
- priority_score formula: (risk*3) + (complexity*2) - (effort*1)
- priority bands (CRITICAL/HIGH/MEDIUM/LOW)
- add / get / resolve / assign
- prioritised_backlog ordering and filtering
- items_by_category / items_by_priority
- total_fix_effort_days
- generate_report structure
"""
import pytest
from tech_debt import DebtItem, DebtPriority, DebtCatalogue, DebtStatus
from tech_debt.debt_catalogue import DebtCategory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_item(
    item_id="TD-001",
    title="Test Item",
    description="desc",
    category=DebtCategory.PERFORMANCE,
    affected_class="TestClass",
    risk_score=5,
    complexity_score=5,
    fix_effort_days=3.0,
    status=DebtStatus.OPEN,
):
    return DebtItem(
        item_id=item_id,
        title=title,
        description=description,
        category=category,
        affected_class=affected_class,
        risk_score=risk_score,
        complexity_score=complexity_score,
        fix_effort_days=fix_effort_days,
        status=status,
    )


# ---------------------------------------------------------------------------
# DebtItem.priority_score
# ---------------------------------------------------------------------------

class TestPriorityScore:
    def test_formula_basic(self):
        item = make_item(risk_score=8, complexity_score=6, fix_effort_days=2.0)
        # (8*3) + (6*2) - (2*1) = 24 + 12 - 2 = 34
        assert item.priority_score == 34.0

    def test_formula_high_effort_reduces_score(self):
        item = make_item(risk_score=5, complexity_score=5, fix_effort_days=20.0)
        # (5*3) + (5*2) - (20) = 15 + 10 - 20 = 5
        assert item.priority_score == 5.0

    def test_formula_zero_effort(self):
        item = make_item(risk_score=10, complexity_score=10, fix_effort_days=0.0)
        # 30 + 20 - 0 = 50
        assert item.priority_score == 50.0

    def test_formula_float_effort(self):
        item = make_item(risk_score=6, complexity_score=4, fix_effort_days=1.5)
        # 18 + 8 - 1.5 = 24.5
        assert item.priority_score == 24.5


# ---------------------------------------------------------------------------
# DebtItem.priority (banding)
# ---------------------------------------------------------------------------

class TestPriorityBanding:
    def test_critical_band(self):
        # score = 50 → CRITICAL (>=40)
        item = make_item(risk_score=10, complexity_score=10, fix_effort_days=0.0)
        assert item.priority == DebtPriority.CRITICAL

    def test_high_band(self):
        # score = 34 → HIGH (>=25, <40)
        item = make_item(risk_score=8, complexity_score=6, fix_effort_days=2.0)
        assert item.priority == DebtPriority.HIGH

    def test_medium_band(self):
        # score = 5*3 + 2*2 - 5 = 15+4-5 = 14 → MEDIUM (>=12, <25)
        item = make_item(risk_score=5, complexity_score=2, fix_effort_days=5.0)
        assert item.priority == DebtPriority.MEDIUM

    def test_low_band(self):
        # score = 1*3 + 1*2 - 10 = 3+2-10 = -5 → LOW (<12)
        item = make_item(risk_score=1, complexity_score=1, fix_effort_days=10.0)
        assert item.priority == DebtPriority.LOW

    def test_boundary_exactly_40_is_critical(self):
        # 10*3 + 5*2 - 0 = 40 → CRITICAL
        item = make_item(risk_score=10, complexity_score=5, fix_effort_days=0.0)
        assert item.priority_score == 40.0
        assert item.priority == DebtPriority.CRITICAL

    def test_boundary_exactly_25_is_high(self):
        # 7*3 + 2*2 - 0 = 21+4 = 25 → HIGH
        item = make_item(risk_score=7, complexity_score=2, fix_effort_days=0.0)
        assert item.priority_score == 25.0
        assert item.priority == DebtPriority.HIGH

    def test_boundary_exactly_12_is_medium(self):
        item = make_item(risk_score=4, complexity_score=0, fix_effort_days=0.0)
        # 4*3 + 0 - 0 = 12
        assert item.priority_score == 12.0
        assert item.priority == DebtPriority.MEDIUM


# ---------------------------------------------------------------------------
# DebtCatalogue CRUD
# ---------------------------------------------------------------------------

class TestCatalogueCRUD:
    def test_add_and_get(self):
        cat = DebtCatalogue("Test Platform")
        item = make_item("TD-001")
        cat.add(item)
        assert cat.get("TD-001") is item

    def test_get_nonexistent_returns_none(self):
        cat = DebtCatalogue("Test Platform")
        assert cat.get("MISSING") is None

    def test_resolve_sets_status(self):
        cat = DebtCatalogue("Test Platform")
        item = make_item("TD-001")
        cat.add(item)
        result = cat.resolve("TD-001")
        assert result is True
        assert item.status == DebtStatus.RESOLVED

    def test_resolve_nonexistent_returns_false(self):
        cat = DebtCatalogue("Test Platform")
        assert cat.resolve("MISSING") is False

    def test_assign_sets_assignee_and_status(self):
        cat = DebtCatalogue("Test Platform")
        item = make_item("TD-001")
        cat.add(item)
        result = cat.assign("TD-001", "alice")
        assert result is True
        assert item.assignee == "alice"
        assert item.status == DebtStatus.IN_PROGRESS

    def test_assign_nonexistent_returns_false(self):
        cat = DebtCatalogue("Test Platform")
        assert cat.assign("MISSING", "bob") is False


# ---------------------------------------------------------------------------
# prioritised_backlog
# ---------------------------------------------------------------------------

class TestPrioritisedBacklog:
    def test_sorted_by_score_descending(self):
        cat = DebtCatalogue("Fintech")
        low = make_item("TD-001", risk_score=1, complexity_score=1, fix_effort_days=10.0)
        high = make_item("TD-002", risk_score=10, complexity_score=10, fix_effort_days=0.0)
        medium = make_item("TD-003", risk_score=5, complexity_score=5, fix_effort_days=5.0)
        cat.add(low)
        cat.add(high)
        cat.add(medium)
        backlog = cat.prioritised_backlog()
        scores = [i.priority_score for i in backlog]
        assert scores == sorted(scores, reverse=True)

    def test_resolved_excluded_by_default(self):
        cat = DebtCatalogue("Fintech")
        open_item = make_item("TD-001")
        resolved = make_item("TD-002", status=DebtStatus.RESOLVED)
        cat.add(open_item)
        cat.add(resolved)
        backlog = cat.prioritised_backlog()
        ids = [i.item_id for i in backlog]
        assert "TD-002" not in ids
        assert "TD-001" in ids

    def test_wont_fix_excluded_by_default(self):
        cat = DebtCatalogue("Fintech")
        wf = make_item("TD-001", status=DebtStatus.WONT_FIX)
        cat.add(wf)
        assert cat.prioritised_backlog() == []

    def test_include_resolved_flag(self):
        cat = DebtCatalogue("Fintech")
        resolved = make_item("TD-001", status=DebtStatus.RESOLVED)
        cat.add(resolved)
        backlog = cat.prioritised_backlog(include_resolved=True)
        assert len(backlog) == 1

    def test_in_progress_included_in_backlog(self):
        cat = DebtCatalogue("Fintech")
        item = make_item("TD-001", status=DebtStatus.IN_PROGRESS)
        cat.add(item)
        assert len(cat.prioritised_backlog()) == 1

    def test_empty_catalogue_returns_empty_list(self):
        cat = DebtCatalogue("Empty")
        assert cat.prioritised_backlog() == []


# ---------------------------------------------------------------------------
# items_by_category / items_by_priority
# ---------------------------------------------------------------------------

class TestFilterMethods:
    def _populated_catalogue(self):
        cat = DebtCatalogue("Fintech")
        cat.add(make_item("TD-001", category=DebtCategory.SECURITY, risk_score=10,
                          complexity_score=10, fix_effort_days=0.0))
        cat.add(make_item("TD-002", category=DebtCategory.PERFORMANCE, risk_score=1,
                          complexity_score=1, fix_effort_days=10.0))
        cat.add(make_item("TD-003", category=DebtCategory.SECURITY, risk_score=5,
                          complexity_score=5, fix_effort_days=3.0))
        return cat

    def test_items_by_category_security(self):
        cat = self._populated_catalogue()
        sec_items = cat.items_by_category(DebtCategory.SECURITY)
        assert len(sec_items) == 2
        assert all(i.category == DebtCategory.SECURITY for i in sec_items)

    def test_items_by_category_performance(self):
        cat = self._populated_catalogue()
        perf_items = cat.items_by_category(DebtCategory.PERFORMANCE)
        assert len(perf_items) == 1

    def test_items_by_priority_critical(self):
        cat = self._populated_catalogue()
        critical = cat.items_by_priority(DebtPriority.CRITICAL)
        # TD-001: score = 50 → CRITICAL
        assert any(i.item_id == "TD-001" for i in critical)

    def test_items_by_priority_low(self):
        cat = self._populated_catalogue()
        low = cat.items_by_priority(DebtPriority.LOW)
        # TD-002: score = 3+2-10 = -5 → LOW
        assert any(i.item_id == "TD-002" for i in low)


# ---------------------------------------------------------------------------
# total_fix_effort_days
# ---------------------------------------------------------------------------

class TestTotalFixEffort:
    def test_sums_open_items(self):
        cat = DebtCatalogue("Fintech")
        cat.add(make_item("TD-001", fix_effort_days=3.0))
        cat.add(make_item("TD-002", fix_effort_days=5.0))
        assert cat.total_fix_effort_days(open_only=True) == 8.0

    def test_excludes_resolved_when_open_only(self):
        cat = DebtCatalogue("Fintech")
        cat.add(make_item("TD-001", fix_effort_days=3.0))
        cat.add(make_item("TD-002", fix_effort_days=5.0, status=DebtStatus.RESOLVED))
        assert cat.total_fix_effort_days(open_only=True) == 3.0

    def test_includes_all_when_not_open_only(self):
        cat = DebtCatalogue("Fintech")
        cat.add(make_item("TD-001", fix_effort_days=3.0))
        cat.add(make_item("TD-002", fix_effort_days=5.0, status=DebtStatus.RESOLVED))
        assert cat.total_fix_effort_days(open_only=False) == 8.0

    def test_zero_for_empty_catalogue(self):
        cat = DebtCatalogue("Empty")
        assert cat.total_fix_effort_days() == 0.0


# ---------------------------------------------------------------------------
# generate_report
# ---------------------------------------------------------------------------

class TestGenerateReport:
    def _catalogue_with_items(self):
        cat = DebtCatalogue("Fintech Platform v2")
        cat.add(make_item("TD-001", category=DebtCategory.SECURITY,
                          risk_score=10, complexity_score=10, fix_effort_days=0.0))
        cat.add(make_item("TD-002", category=DebtCategory.PERFORMANCE,
                          risk_score=1, complexity_score=1, fix_effort_days=5.0,
                          status=DebtStatus.RESOLVED))
        cat.add(make_item("TD-003", category=DebtCategory.MAINTAINABILITY,
                          risk_score=6, complexity_score=5, fix_effort_days=2.0))
        return cat

    def test_report_has_expected_keys(self):
        cat = self._catalogue_with_items()
        report = cat.generate_report()
        for key in ["platform", "total_items", "open_items", "resolved_items",
                    "total_open_effort_days", "by_priority", "by_category", "top_5_by_priority"]:
            assert key in report

    def test_report_platform_name(self):
        cat = self._catalogue_with_items()
        assert cat.generate_report()["platform"] == "Fintech Platform v2"

    def test_report_total_items(self):
        cat = self._catalogue_with_items()
        assert cat.generate_report()["total_items"] == 3

    def test_report_open_items(self):
        cat = self._catalogue_with_items()
        assert cat.generate_report()["open_items"] == 2

    def test_report_resolved_items(self):
        cat = self._catalogue_with_items()
        assert cat.generate_report()["resolved_items"] == 1

    def test_report_top5_is_sorted(self):
        cat = self._catalogue_with_items()
        top5 = cat.generate_report()["top_5_by_priority"]
        scores = [entry["score"] for entry in top5]
        assert scores == sorted(scores, reverse=True)

    def test_report_by_priority_has_all_bands(self):
        cat = self._catalogue_with_items()
        by_priority = cat.generate_report()["by_priority"]
        assert set(by_priority.keys()) == {"Critical", "High", "Medium", "Low"}

    def test_report_by_category_has_all_categories(self):
        cat = self._catalogue_with_items()
        by_category = cat.generate_report()["by_category"]
        assert set(by_category.keys()) == {
            "Security", "Performance", "Maintainability", "Reliability", "Architecture"
        }
