"""The browser extension's local Never record check uses the server's rule.

The extension drops listed websites and titles before it assembles or queues
evidence. If its rule matched less than the server's, listed activity would
sit in the offline queue until ingest dropped it; if it matched more, it
would lose activity the server keeps.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from shared.core.browser_privacy import _matches_any, host_is_excluded

ROOT = Path(__file__).resolve().parents[1]

HOST_ENTRIES = [
    "example.com", ".contoso.example", "*.fabrikam.example", "northwind", "^hr\\.",
    "payroll(", "Bank.Example", "(?:intra|wiki)\\.corp\\.example$", "*", "",
]
HOSTS = [
    "example.com", "docs.example.com", "notexample.com", "example.com.attacker.net",
    "contoso.example", "a.b.contoso.example", "fabrikam.example", "x.fabrikam.example",
    "crm.northwind.example", "hr.example.org", "ehr.example.org", "payroll(.example",
    "payroll.example", "bank.example", "mybank.example", "BANK.EXAMPLE.", "intra.corp.example",
    "intra.corp.example.net", "unrelated.org", "",
]
TITLE_ENTRIES = ["salary", "\\bQ[1-4] bonus\\b", "patient [", "Anna \\S+", "(?:offer|contract) letter"]
TITLES = [
    "Salary review", "Draft q3 BONUS letter", "Q5 bonus", "Patient [draft]", "patient notes",
    "Note for Anna Svensson", "Anna  ", "Offer letter", "Letter of offer", "",
]

SCRIPT = r"""
const fs = require("fs"), vm = require("vm");
const table = JSON.parse(process.argv[1]);
const ext = {storage: {local: {get: async () => ({})}, onChanged: {addListener() {}}}};
const context = vm.createContext({browser: ext});
vm.runInContext(fs.readFileSync("browser_extension/browser_capture_exclusions.js", "utf8"), context);
const rules = context.OWGBrowserExclusions;
process.stdout.write(JSON.stringify({
  hosts: table.hosts.map(host => table.host_entries.map(entry => rules.matchesHost(host, [entry]))),
  titles: table.titles.map(title => table.title_entries.map(entry => rules.matchesText(title, [entry]))),
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS integration checks")
def test_extension_and_server_agree_on_every_host_and_title_entry():
    table = {"host_entries": HOST_ENTRIES, "hosts": HOSTS, "title_entries": TITLE_ENTRIES, "titles": TITLES}
    result = subprocess.run(["node", "-e", SCRIPT, json.dumps(table)], cwd=ROOT,
                            capture_output=True, text=True, timeout=40)
    assert result.returncode == 0, result.stderr
    extension = json.loads(result.stdout)
    server_hosts = [[host_is_excluded(host, {"excluded_browser_host_patterns": [entry]})
                     for entry in HOST_ENTRIES] for host in HOSTS]
    server_titles = [[_matches_any(title, [entry]) for entry in TITLE_ENTRIES] for title in TITLES]
    host_mismatches = [(host, entry, extension["hosts"][i][j])
                       for i, host in enumerate(HOSTS) for j, entry in enumerate(HOST_ENTRIES)
                       if extension["hosts"][i][j] != server_hosts[i][j]]
    title_mismatches = [(title, entry, extension["titles"][i][j])
                        for i, title in enumerate(TITLES) for j, entry in enumerate(TITLE_ENTRIES)
                        if extension["titles"][i][j] != server_titles[i][j]]
    assert host_mismatches == [] and title_mismatches == []
    # The table exercises both outcomes for every kind of entry.
    assert any(map(any, server_hosts)) and not all(map(all, server_hosts))
    assert any(map(any, server_titles)) and not all(map(all, server_titles))
