"""
conftest.py — pytest configuration for opus-salesforce-apex-refactoring-poc tests.

No heavy external dependencies to stub here; all modules are pure Python.
This file ensures tests/ is a proper package and provides shared fixtures.
"""
import sys
import types
import pytest


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def minimal_apex_source():
    """A minimal valid Apex class with sharing declared."""
    return """
public with sharing class AccountService {
    public void processAccounts(List<Account> accounts) {
        for (Account acc : accounts) {
            acc.Name = acc.Name + ' - Updated';
        }
        update accounts;
    }
}
"""


@pytest.fixture
def apex_with_soql_in_loop():
    return """
public with sharing class BadAccountService {
    public void loadRelated(List<Account> accounts) {
        for (Account acc : accounts) {
            List<Contact> contacts = [SELECT Id FROM Contact WHERE AccountId = :acc.Id];
            System.debug(contacts.size());
        }
    }
}
"""


@pytest.fixture
def apex_with_hardcoded_id():
    return """
public with sharing class HardcodedIdService {
    private static final String RT_ID = '0120O000001AbCdEfG';
    public void run() {
        RecordType rt = [SELECT Id FROM RecordType WHERE Id = :RT_ID];
    }
}
"""


@pytest.fixture
def apex_no_sharing():
    return """
public class NoSharingClass {
    public void doWork() {
        List<Account> accs = [SELECT Id FROM Account];
    }
}
"""


@pytest.fixture
def apex_god_class():
    """300+ lines, 21+ methods."""
    methods = "\n".join(
        f"    public void method{i}() {{ System.debug({i}); }}"
        for i in range(25)
    )
    filler = "\n".join(f"    // line {i}" for i in range(280))
    return f"public with sharing class GodClass {{\n{methods}\n{filler}\n}}"
