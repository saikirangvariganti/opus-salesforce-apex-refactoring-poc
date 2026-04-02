"""
debt_catalogue.py — Technical debt tracking and prioritisation for Salesforce platforms.

Models:
- DebtItem: individual debt item with risk, complexity, effort scores
- DebtCatalogue: collection with prioritisation logic and reporting

Prioritisation formula:
  priority_score = (risk_score * 3) + (complexity_score * 2) - (fix_effort_days * 1)

Higher score = higher priority. Risk is weighted most heavily because
high-risk items in fintech (governor limits, security gaps) carry regulatory consequences.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class DebtStatus(Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    DEFERRED = "Deferred"
    WONT_FIX = "Won't Fix"


class DebtCategory(Enum):
    SECURITY = "Security"           # FLS gaps, sharing violations, hardcoded IDs
    PERFORMANCE = "Performance"     # SOQL in loops, unindexed queries
    MAINTAINABILITY = "Maintainability"  # God Classes, duplication, low coverage
    RELIABILITY = "Reliability"     # Missing null checks, unhandled exceptions
    ARCHITECTURE = "Architecture"   # Tight coupling, missing patterns


class DebtPriority(Enum):
    CRITICAL = "Critical"   # Fix immediately — regulatory/security risk
    HIGH = "High"           # Fix this sprint
    MEDIUM = "Medium"       # Fix next sprint
    LOW = "Low"             # Backlog


@dataclass
class DebtItem:
    item_id: str
    title: str
    description: str
    category: DebtCategory
    affected_class: str
    risk_score: int          # 1–10: production impact if not fixed
    complexity_score: int    # 1–10: code complexity of affected area
    fix_effort_days: float   # Estimated engineering days to fix
    status: DebtStatus = DebtStatus.OPEN
    assignee: Optional[str] = None
    anti_pattern_type: Optional[str] = None

    @property
    def priority_score(self) -> float:
        return (self.risk_score * 3) + (self.complexity_score * 2) - (self.fix_effort_days * 1)

    @property
    def priority(self) -> DebtPriority:
        if self.priority_score >= 40:
            return DebtPriority.CRITICAL
        if self.priority_score >= 25:
            return DebtPriority.HIGH
        if self.priority_score >= 12:
            return DebtPriority.MEDIUM
        return DebtPriority.LOW


class DebtCatalogue:
    """
    Tracks and prioritises technical debt items across a Salesforce org.

    Usage:
        catalogue = DebtCatalogue("Fintech Platform v2")
        catalogue.add(DebtItem("TD-001", "SOQL in loop", ..., risk_score=9, ...))
        report = catalogue.generate_report()
        prioritised = catalogue.prioritised_backlog()
    """

    def __init__(self, platform_name: str) -> None:
        self.platform_name = platform_name
        self._items: Dict[str, DebtItem] = {}

    def add(self, item: DebtItem) -> None:
        self._items[item.item_id] = item

    def get(self, item_id: str) -> Optional[DebtItem]:
        return self._items.get(item_id)

    def resolve(self, item_id: str) -> bool:
        item = self._items.get(item_id)
        if item is None:
            return False
        item.status = DebtStatus.RESOLVED
        return True

    def assign(self, item_id: str, assignee: str) -> bool:
        item = self._items.get(item_id)
        if item is None:
            return False
        item.assignee = assignee
        item.status = DebtStatus.IN_PROGRESS
        return True

    def prioritised_backlog(self, include_resolved: bool = False) -> List[DebtItem]:
        """Returns open items sorted by priority_score descending."""
        items = list(self._items.values())
        if not include_resolved:
            items = [i for i in items if i.status not in {DebtStatus.RESOLVED, DebtStatus.WONT_FIX}]
        return sorted(items, key=lambda i: i.priority_score, reverse=True)

    def items_by_category(self, category: DebtCategory) -> List[DebtItem]:
        return [i for i in self._items.values() if i.category == category]

    def items_by_priority(self, priority: DebtPriority) -> List[DebtItem]:
        return [i for i in self._items.values() if i.priority == priority]

    def total_fix_effort_days(self, open_only: bool = True) -> float:
        items = self._items.values()
        if open_only:
            items = [i for i in items if i.status == DebtStatus.OPEN]
        return sum(i.fix_effort_days for i in items)

    def generate_report(self) -> Dict[str, Any]:
        all_items = list(self._items.values())
        open_items = [i for i in all_items if i.status == DebtStatus.OPEN]
        resolved_items = [i for i in all_items if i.status == DebtStatus.RESOLVED]
        return {
            "platform": self.platform_name,
            "total_items": len(all_items),
            "open_items": len(open_items),
            "resolved_items": len(resolved_items),
            "total_open_effort_days": self.total_fix_effort_days(open_only=True),
            "by_priority": {
                p.value: len(self.items_by_priority(p)) for p in DebtPriority
            },
            "by_category": {
                c.value: len(self.items_by_category(c)) for c in DebtCategory
            },
            "top_5_by_priority": [
                {"id": i.item_id, "title": i.title, "priority": i.priority.value,
                 "score": i.priority_score}
                for i in self.prioritised_backlog()[:5]
            ],
        }
