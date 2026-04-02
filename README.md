# opus-salesforce-apex-refactoring-poc

Salesforce Apex modernisation toolkit demonstrating large-scale refactoring patterns, automated testing frameworks, technical debt analysis, and Java integration contract validation.

## What This Demonstrates

- **Refactoring pattern library**: Service Layer, Repository, Strategy, Builder patterns applied to Apex anti-patterns (God Classes, SOQL-in-loops, hardcoded IDs)
- **Technical debt analyser**: complexity scoring, anti-pattern detection, risk prioritisation, debt catalogue generation
- **Integration contract validator**: validates Salesforce REST API contracts against Java middleware expectations
- **CI/CD quality gate engine**: coverage threshold + static analysis enforcement for Apex deployments

## Structure

```
refactoring_patterns/
  __init__.py
  apex_refactoring_analyzer.py   # Anti-pattern detection + complexity scoring
  integration_contract.py        # Salesforce ↔ Java API contract validator
tech_debt/
  __init__.py
  debt_catalogue.py              # Technical debt item tracking + prioritisation
tests/
  conftest.py
  test_refactoring_analyzer.py
  test_debt_catalogue.py
  test_integration_contract.py
```

## Tests

```bash
pip install -r requirements.txt
pytest tests/ -v
```

## Key Design Decisions

- **Pattern detection in Python**: simulates what PMD + SonarQube custom rules do for Apex — detects anti-patterns by AST-level heuristics
- **Debt prioritisation**: combines risk score (prod frequency), complexity score (McCabe proxy), and fix effort to produce a prioritised backlog
- **Contract validation**: validates that Java integration POJOs match Salesforce field mappings — catches type mismatches before deployment
- **Coverage gate**: hard-fails on any class below threshold — same enforcement as Apex CI/CD gate
