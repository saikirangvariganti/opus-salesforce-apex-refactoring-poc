"""
integration_contract.py — Salesforce ↔ Java integration contract validator.

Validates that a Java middleware payload structure matches the Salesforce
field mapping contract. Catches type mismatches, missing required fields,
and field name discrepancies before deployment.

Used in CI/CD to validate that Java integration POJOs haven't drifted
from the Salesforce API field list.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class FieldDataType(Enum):
    STRING = "String"
    INTEGER = "Integer"
    DECIMAL = "Decimal"
    BOOLEAN = "Boolean"
    DATE = "Date"
    DATETIME = "Datetime"
    ID = "Id"
    ANY = "Any"


class ViolationType(Enum):
    MISSING_IN_JAVA = "MISSING_IN_JAVA"         # Required Salesforce field not in Java POJO
    EXTRA_IN_JAVA = "EXTRA_IN_JAVA"             # Java field not in Salesforce contract
    TYPE_MISMATCH = "TYPE_MISMATCH"             # Field exists but type differs
    NULLABLE_VIOLATION = "NULLABLE_VIOLATION"   # Non-nullable field has null value


@dataclass
class FieldMapping:
    salesforce_field: str
    java_field: str
    data_type: FieldDataType
    required: bool = True
    nullable: bool = True


@dataclass
class ContractViolation:
    violation_type: ViolationType
    field: str
    expected: Optional[str] = None
    actual: Optional[str] = None
    message: str = ""


@dataclass
class ContractValidationResult:
    contract_name: str
    is_valid: bool
    violations: List[ContractViolation] = field(default_factory=list)

    @property
    def breaking_violations(self) -> List[ContractViolation]:
        return [v for v in self.violations
                if v.violation_type in {ViolationType.MISSING_IN_JAVA, ViolationType.TYPE_MISMATCH}]

    @property
    def warnings(self) -> List[ContractViolation]:
        return [v for v in self.violations if v.violation_type == ViolationType.EXTRA_IN_JAVA]


_JAVA_TO_SF_TYPE: Dict[str, FieldDataType] = {
    "String": FieldDataType.STRING,
    "str": FieldDataType.STRING,
    "int": FieldDataType.INTEGER,
    "Integer": FieldDataType.INTEGER,
    "float": FieldDataType.DECIMAL,
    "Decimal": FieldDataType.DECIMAL,
    "double": FieldDataType.DECIMAL,
    "Double": FieldDataType.DECIMAL,
    "bool": FieldDataType.BOOLEAN,
    "Boolean": FieldDataType.BOOLEAN,
    "boolean": FieldDataType.BOOLEAN,
    "Date": FieldDataType.DATE,
    "LocalDate": FieldDataType.DATE,
    "Datetime": FieldDataType.DATETIME,
    "LocalDateTime": FieldDataType.DATETIME,
    "ZonedDateTime": FieldDataType.DATETIME,
    "Id": FieldDataType.ID,
}


class IntegrationContractValidator:
    """
    Validates Java payload dicts against a Salesforce field mapping contract.

    contract_name: human-readable name (e.g. "AccountSyncContract")
    field_mappings: list of FieldMapping definitions

    Usage:
        mappings = [
            FieldMapping("Id", "accountId", FieldDataType.ID),
            FieldMapping("Name", "accountName", FieldDataType.STRING),
            FieldMapping("AnnualRevenue__c", "annualRevenue", FieldDataType.DECIMAL, required=False),
        ]
        validator = IntegrationContractValidator("AccountSync", mappings)
        result = validator.validate(java_payload)
        assert result.is_valid
    """

    def __init__(self, contract_name: str, field_mappings: List[FieldMapping]) -> None:
        self.contract_name = contract_name
        self._mappings: Dict[str, FieldMapping] = {m.java_field: m for m in field_mappings}

    def validate(self, java_payload: Dict[str, Any]) -> ContractValidationResult:
        violations: List[ContractViolation] = []

        # Check required SF fields are present in Java payload
        for java_field, mapping in self._mappings.items():
            if mapping.required and java_field not in java_payload:
                violations.append(ContractViolation(
                    violation_type=ViolationType.MISSING_IN_JAVA,
                    field=java_field,
                    expected=mapping.salesforce_field,
                    message=f"Required field '{java_field}' (maps to SF '{mapping.salesforce_field}') is missing",
                ))

        # Check types and nullable violations for present fields
        for java_field, value in java_payload.items():
            mapping = self._mappings.get(java_field)
            if mapping is None:
                violations.append(ContractViolation(
                    violation_type=ViolationType.EXTRA_IN_JAVA,
                    field=java_field,
                    message=f"Java field '{java_field}' has no corresponding Salesforce field in contract",
                ))
                continue

            if value is None:
                if not mapping.nullable:
                    violations.append(ContractViolation(
                        violation_type=ViolationType.NULLABLE_VIOLATION,
                        field=java_field,
                        expected="non-null",
                        actual="null",
                        message=f"Field '{java_field}' is non-nullable but received null",
                    ))
                continue

            # Type check
            if mapping.data_type != FieldDataType.ANY:
                actual_type = type(value).__name__
                expected_sf_type = mapping.data_type
                inferred_type = _JAVA_TO_SF_TYPE.get(actual_type)
                # Numeric compatibility: int is valid for Decimal
                if actual_type == "int" and expected_sf_type == FieldDataType.DECIMAL:
                    inferred_type = FieldDataType.DECIMAL
                # String compatibility: str is valid for Id (IDs are always strings in JSON)
                if actual_type == "str" and expected_sf_type == FieldDataType.ID:
                    inferred_type = FieldDataType.ID
                if inferred_type and inferred_type != expected_sf_type:
                    violations.append(ContractViolation(
                        violation_type=ViolationType.TYPE_MISMATCH,
                        field=java_field,
                        expected=expected_sf_type.value,
                        actual=actual_type,
                        message=f"Field '{java_field}': expected {expected_sf_type.value}, got {actual_type}",
                    ))

        breaking = any(
            v.violation_type in {ViolationType.MISSING_IN_JAVA, ViolationType.TYPE_MISMATCH,
                                  ViolationType.NULLABLE_VIOLATION}
            for v in violations
        )
        return ContractValidationResult(
            contract_name=self.contract_name,
            is_valid=not breaking,
            violations=violations,
        )
