"""
test_integration_contract.py — Tests for IntegrationContractValidator.

Covers:
- Valid payload passes
- Missing required field → MISSING_IN_JAVA violation
- Extra Java field → EXTRA_IN_JAVA violation (warning, not breaking)
- Type mismatch → TYPE_MISMATCH violation
- Null on nullable field → passes
- Null on non-nullable field → NULLABLE_VIOLATION
- Numeric int-to-Decimal compatibility
- is_valid semantics (breaking vs warning)
- breaking_violations and warnings properties
- ContractValidationResult.contract_name
"""
import pytest
from refactoring_patterns import (
    IntegrationContractValidator,
    FieldMapping,
    ContractValidationResult,
)
from refactoring_patterns.integration_contract import (
    FieldDataType,
    ViolationType,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def account_mappings():
    return [
        FieldMapping("Id", "accountId", FieldDataType.ID),
        FieldMapping("Name", "accountName", FieldDataType.STRING),
        FieldMapping("AnnualRevenue__c", "annualRevenue", FieldDataType.DECIMAL, required=False),
        FieldMapping("IsActive__c", "isActive", FieldDataType.BOOLEAN),
        FieldMapping("CreatedDate", "createdDate", FieldDataType.ANY, required=False, nullable=True),
        FieldMapping("Description", "description", FieldDataType.STRING,
                     required=False, nullable=False),
    ]


@pytest.fixture
def validator(account_mappings):
    return IntegrationContractValidator("AccountSyncContract", account_mappings)


@pytest.fixture
def valid_payload():
    return {
        "accountId": "001000000000001AAA",
        "accountName": "Acme Corp",
        "annualRevenue": 1000000.0,
        "isActive": True,
        "createdDate": "2024-01-15T10:00:00Z",
        "description": "A test account",
    }


# ---------------------------------------------------------------------------
# Valid payloads
# ---------------------------------------------------------------------------

class TestValidPayload:
    def test_valid_payload_passes(self, validator, valid_payload):
        result = validator.validate(valid_payload)
        assert result.is_valid is True
        assert result.violations == []

    def test_valid_payload_contract_name(self, validator, valid_payload):
        result = validator.validate(valid_payload)
        assert result.contract_name == "AccountSyncContract"

    def test_optional_field_absent_still_valid(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "isActive": True,
            "createdDate": None,
        }
        result = validator.validate(payload)
        assert result.is_valid is True

    def test_nullable_field_with_none_passes(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "isActive": True,
            "createdDate": None,
        }
        result = validator.validate(payload)
        assert result.is_valid is True


# ---------------------------------------------------------------------------
# Missing required field
# ---------------------------------------------------------------------------

class TestMissingRequiredField:
    def test_missing_required_field_is_invalid(self, validator):
        payload = {
            "accountName": "Acme Corp",
            "isActive": True,
        }
        result = validator.validate(payload)
        assert result.is_valid is False

    def test_missing_required_field_violation_type(self, validator):
        payload = {
            "accountName": "Acme Corp",
            "isActive": True,
        }
        result = validator.validate(payload)
        missing = [v for v in result.violations
                   if v.violation_type == ViolationType.MISSING_IN_JAVA]
        assert any(v.field == "accountId" for v in missing)

    def test_missing_violation_is_breaking(self, validator):
        payload = {"accountName": "Acme Corp", "isActive": True}
        result = validator.validate(payload)
        assert len(result.breaking_violations) >= 1

    def test_missing_optional_field_still_valid(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "isActive": True,
        }
        result = validator.validate(payload)
        assert result.is_valid is True


# ---------------------------------------------------------------------------
# Extra Java field
# ---------------------------------------------------------------------------

class TestExtraJavaField:
    def test_extra_field_is_warning_not_breaking(self, validator, valid_payload):
        valid_payload["extraUnknownField"] = "surprise"
        result = validator.validate(valid_payload)
        assert result.is_valid is True  # extra field is not breaking
        extra = [v for v in result.violations
                 if v.violation_type == ViolationType.EXTRA_IN_JAVA]
        assert any(v.field == "extraUnknownField" for v in extra)

    def test_extra_field_in_warnings(self, validator, valid_payload):
        valid_payload["bonusField"] = 42
        result = validator.validate(valid_payload)
        assert any(v.field == "bonusField" for v in result.warnings)

    def test_extra_field_not_in_breaking_violations(self, validator, valid_payload):
        valid_payload["bonusField"] = 42
        result = validator.validate(valid_payload)
        assert not any(v.field == "bonusField" for v in result.breaking_violations)


# ---------------------------------------------------------------------------
# Type mismatch
# ---------------------------------------------------------------------------

class TestTypeMismatch:
    def test_string_field_with_int_value_is_mismatch(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": 12345,  # should be string
            "isActive": True,
        }
        result = validator.validate(payload)
        assert result.is_valid is False
        type_mismatches = [v for v in result.violations
                           if v.violation_type == ViolationType.TYPE_MISMATCH]
        assert any(v.field == "accountName" for v in type_mismatches)

    def test_type_mismatch_is_breaking(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": 12345,
            "isActive": True,
        }
        result = validator.validate(payload)
        assert len(result.breaking_violations) >= 1

    def test_bool_field_with_string_is_mismatch(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme",
            "isActive": "yes",  # should be bool
        }
        result = validator.validate(payload)
        type_mismatches = [v for v in result.violations
                           if v.violation_type == ViolationType.TYPE_MISMATCH]
        assert any(v.field == "isActive" for v in type_mismatches)

    def test_int_value_for_decimal_field_passes(self, validator):
        """int is compatible with Decimal (numeric upcasting)."""
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "annualRevenue": 500000,  # int, but field is DECIMAL
            "isActive": True,
        }
        result = validator.validate(payload)
        # Should NOT be a type mismatch for int→Decimal
        type_mismatches = [v for v in result.violations
                           if v.violation_type == ViolationType.TYPE_MISMATCH
                           and v.field == "annualRevenue"]
        assert type_mismatches == []


# ---------------------------------------------------------------------------
# Nullable violations
# ---------------------------------------------------------------------------

class TestNullableViolation:
    def test_null_on_non_nullable_field_is_violation(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "isActive": True,
            "description": None,  # nullable=False
        }
        result = validator.validate(payload)
        assert result.is_valid is False
        nullable_v = [v for v in result.violations
                      if v.violation_type == ViolationType.NULLABLE_VIOLATION]
        assert any(v.field == "description" for v in nullable_v)

    def test_null_on_nullable_field_is_fine(self, validator):
        payload = {
            "accountId": "001000000000001AAA",
            "accountName": "Acme Corp",
            "isActive": True,
            "createdDate": None,  # nullable=True
        }
        result = validator.validate(payload)
        nullable_v = [v for v in result.violations
                      if v.violation_type == ViolationType.NULLABLE_VIOLATION]
        assert nullable_v == []


# ---------------------------------------------------------------------------
# ContractValidationResult properties
# ---------------------------------------------------------------------------

class TestContractValidationResult:
    def test_breaking_violations_excludes_extras(self, validator, valid_payload):
        valid_payload["unknownField"] = "x"
        result = validator.validate(valid_payload)
        # EXTRA_IN_JAVA should not be in breaking_violations
        for v in result.breaking_violations:
            assert v.violation_type != ViolationType.EXTRA_IN_JAVA

    def test_warnings_only_contains_extras(self, validator, valid_payload):
        valid_payload["unknownField"] = "x"
        result = validator.validate(valid_payload)
        for v in result.warnings:
            assert v.violation_type == ViolationType.EXTRA_IN_JAVA

    def test_empty_payload_missing_all_required(self, validator):
        result = validator.validate({})
        assert result.is_valid is False
        missing = [v for v in result.violations
                   if v.violation_type == ViolationType.MISSING_IN_JAVA]
        # accountId, accountName, isActive are required
        assert len(missing) >= 3

    def test_minimal_valid_payload(self):
        mappings = [
            FieldMapping("Id", "id", FieldDataType.ID),
            FieldMapping("Name", "name", FieldDataType.STRING),
        ]
        v = IntegrationContractValidator("MinimalContract", mappings)
        result = v.validate({"id": "abc123abc123abc", "name": "Test"})
        assert result.is_valid is True
        assert result.contract_name == "MinimalContract"
